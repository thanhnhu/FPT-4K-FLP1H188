#!/bin/bash
# Round 2 build (WSL Debian, root): kernel Image with embedded busybox
# initramfs + FLP1H188 board DTB + stage1 blob carrying that DTB.
#
# Expects (see PROGRESS.md): ~/hb/kt = Linux at histb patches' BASE_SHA with
# the whole series pushed (quilt), ~/hb/lcfg, ~/hb/stage1, ~/hb/tfa built.
# Outputs are copied to boot/build/ of the repo.
set -euo pipefail

REPO=/mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188
HB=/root/hb
KT=$HB/kt
OUT=$HB/out
DTSNAME=hi3798mv200-fpt-flp1h188-psci
X="ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-"
mkdir -p "$OUT"

# --- 1. busybox (static, arm64) -------------------------------------------
BB=$OUT/busybox-arm64
if [ ! -x "$BB" ]; then
	dpkg --print-foreign-architectures | grep -qx arm64 || dpkg --add-architecture arm64
	apt-get update -qq
	rm -rf "$OUT/bbdeb" && mkdir -p "$OUT/bbdeb" && cd "$OUT/bbdeb"
	apt-get download busybox-static:arm64
	dpkg-deb -x busybox-static_*_arm64.deb x
	cp x/usr/bin/busybox "$BB"
fi
file "$BB"

# --- 2. initramfs tree ------------------------------------------------------
IR=$OUT/initramfs
rm -rf "$IR"
mkdir -p "$IR"/{bin,sbin,dev,proc,sys,tmp,etc,root,mnt,run}
cp "$BB" "$IR/bin/busybox"
cp "$REPO/boot/initramfs/init" "$IR/init"
chmod 755 "$IR/init" "$IR/bin/busybox"
# Device nodes come from a cpio list so the build needs no mknod privileges.
cat > "$OUT/initramfs.list" <<EOF
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
nod /dev/null 0666 0 0 c 1 3
nod /dev/ttyAMA0 0600 0 0 c 204 64
EOF

# --- 3. board DTS + local kernel patches into the tree ---------------------
D=$KT/arch/arm64/boot/dts/hisilicon
cp "$REPO/boot/dts/$DTSNAME.dts" "$D/"
grep -q "$DTSNAME.dtb" "$D/Makefile" || \
	echo "dtb-\$(CONFIG_ARCH_HISI) += $DTSNAME.dtb" >> "$D/Makefile"
for p in "$REPO"/boot/patches/linux-*.patch; do
	if (cd "$KT" && patch -p1 -R -s -f --dry-run < "$p" > /dev/null 2>&1); then
		echo "already applied: $(basename "$p")"
	else
		(cd "$KT" && patch -p1 -s -f < "$p") && echo "applied: $(basename "$p")"
	fi
done

# --- 4. config: debug line (alldefconfig + 01 + 02-y + 03-debug + 04-debug) -
CFG=$OUT/kernel.config
rm -f "$CFG"
KCONFIG_CONFIG=$CFG make -C "$KT" $X alldefconfig < /dev/null > /dev/null
cat > "$OUT/05-flp1h188-round2.txt" <<EOF
CONFIG_INITRAMFS_SOURCE="$IR $OUT/initramfs.list"
CONFIG_INITRAMFS_COMPRESSION_GZIP=y
CONFIG_RANDOMIZE_BASE=n
CONFIG_WATCHDOG_HANDLE_BOOT_ENABLED=y
CONFIG_LOCALVERSION="-flp1h188"
CONFIG_IKCONFIG=y
CONFIG_IKCONFIG_PROC=y
CONFIG_IP_PNP=y
CONFIG_IP_PNP_DHCP=y
CONFIG_PARTITION_ADVANCED=y
CONFIG_CMDLINE_PARTITION=y
CONFIG_MSDOS_PARTITION=y
CONFIG_EFI_PARTITION=y
CONFIG_MMC_BLOCK_MINORS=32
CONFIG_EXT4_FS=y
CONFIG_SQUASHFS=y
CONFIG_SQUASHFS_XZ=y
CONFIG_SQUASHFS_ZLIB=y
CONFIG_SQUASHFS_LZO=y
CONFIG_SQUASHFS_LZ4=y
CONFIG_SQUASHFS_ZSTD=y
CONFIG_VFAT_FS=y
CONFIG_SCSI=y
CONFIG_BLK_DEV_SD=y
CONFIG_USB_STORAGE=y
CONFIG_DRM_FBDEV_EMULATION=y
CONFIG_DRM_CLIENT_DEFAULT_FBDEV=y
CONFIG_FRAMEBUFFER_CONSOLE=y
CONFIG_FRAMEBUFFER_CONSOLE_DETECT_PRIMARY=y
CONFIG_FONT_8x16=y
CONFIG_LOGO=y
EOF
cd $HB/lcfg
KCONFIG_CONFIG=$CFG KDIR=$KT ./merge-layers.sh arm64 \
	01-arch-arm64.txt 02-select-y.txt 03-debug-common.txt 04-debug-arm64.txt \
	"$OUT/05-flp1h188-round2.txt" > "$OUT/merge.log" 2>&1 || { tail -40 "$OUT/merge.log"; exit 1; }
for s in ARCH_HISI COMMON_CLK_HI3798MV200 SERIAL_AMBA_PL011_CONSOLE ARM_SP805_WATCHDOG \
	HISTB_WATCHDOG HISI_FEMAC BLK_DEV_INITRD ARM_PSCI_FW DEVTMPFS RANDOMIZE_BASE INITRAMFS_SOURCE \
	CMDLINE_PARTITION MMC_BLOCK_MINORS MMC_DW_HI3798MV200 EXT4_FS SQUASHFS; do
	grep -E "^(# )?CONFIG_$s[= ]" "$CFG" || echo "MISSING CONFIG_$s"
done

# --- 5. build ---------------------------------------------------------------
cd "$KT"
make $X KCONFIG_CONFIG="$CFG" -j"$(nproc)" Image dtbs > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }
ls -la arch/arm64/boot/Image "$D/$DTSNAME.dtb"

# --- 6. stage1 blob with the real DTB --------------------------------------
cd $HB/stage1
make clean > /dev/null
make CHIP=hi3798mv200h DTB="$D/$DTSNAME.dtb" ACROSS=arm-linux-gnueabihf- > "$OUT/stage1.log" 2>&1 || { cat "$OUT/stage1.log"; exit 1; }

# --- 7. stage to repo -------------------------------------------------------
B=$REPO/boot/build
mkdir -p "$B"
cp "$KT/arch/arm64/boot/Image" "$B/Image"
cp "$D/$DTSNAME.dtb" "$B/$DTSNAME.dtb"
cp $HB/stage1/build/hi3798mv200h/blob.bin "$B/blob.bin"
cp $HB/tfa/build/hi3798mv200h/release/bl31.bin "$B/bl31.bin"
cp "$CFG" "$B/kernel.config"
cd "$B" && ls -la && sha256sum Image blob.bin bl31.bin "$DTSNAME.dtb"
echo BUILD_OK
