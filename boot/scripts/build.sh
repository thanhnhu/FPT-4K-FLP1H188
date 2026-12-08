#!/bin/bash
# Build the whole FLP1H188 boot chain from pinned sources (boot/sources.env):
#   TF-A BL31 (+ boot/patches/tfa-*.patch), Linux Image with an embedded busybox
#   initramfs (+ histb-mainline patch store + boot/patches/linux-*.patch), the
#   board DTB, and the histb-stage1 blob carrying that DTB.
#
# Runs on Debian trixie (WSL or the CI container). Everything is idempotent:
# sources are fetched once into $HB and patches are only applied when missing.
#
#   HB    work dir           (default ~/hb)
#   OUTB  where results go   (default <repo>/boot/build)
#   JOBS  make -j            (default nproc)
set -euo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
HB=${HB:-$HOME/hb}
OUTB=${OUTB:-$REPO/boot/build}
JOBS=${JOBS:-$(nproc)}
KT=$HB/kt
OUT=$HB/out
DTSNAME=hi3798mv200-fpt-flp1h188-psci
X="ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-"
# shellcheck source=../sources.env
. "$REPO/boot/sources.env"
mkdir -p "$HB" "$OUT" "$OUTB"

# --- 0. sources at their pinned commits ------------------------------------
fetch() { # dir url sha
	if [ "$(git -C "$1" rev-parse HEAD 2>/dev/null)" != "$3" ]; then
		rm -rf "$1" && git init -q "$1"
		git -C "$1" fetch -q --depth 1 "$2" "$3"
		git -C "$1" checkout -q FETCH_HEAD
	fi
	echo "src $(basename "$1") @ ${3:0:12}"
}
fetch "$HB/patches" "$PATCHES_URL" "$PATCHES_SHA"
fetch "$HB/lcfg" "$LCFG_URL" "$LCFG_SHA"
fetch "$HB/stage1" "$STAGE1_URL" "$STAGE1_SHA"
fetch "$HB/tfa" "$TFA_URL" "$TFA_SHA"

if [ ! -f "$KT/.flp1h188-tree-$LINUX_SHA" ]; then
	TGZ=$HB/linux-$LINUX_SHA.tar.gz
	if [ ! -f "$TGZ" ]; then
		# codeload rate-limits (HTTP 429); retry, then fall back to a shallow git fetch.
		if ! curl -fsSL --retry 5 --retry-delay 20 --retry-all-errors -o "$TGZ.part" \
			"https://codeload.github.com/torvalds/linux/tar.gz/$LINUX_SHA"; then
			echo "tarball download failed, using git fetch --depth 1"
			rm -rf "$HB/linux-git" && git init -q "$HB/linux-git"
			git -C "$HB/linux-git" fetch -q --depth 1 https://github.com/torvalds/linux "$LINUX_SHA"
			git -C "$HB/linux-git" archive --prefix="linux-$LINUX_SHA/" FETCH_HEAD | gzip -1 > "$TGZ.part"
			rm -rf "$HB/linux-git"
		fi
		mv "$TGZ.part" "$TGZ"
	fi
	rm -rf "$KT" && mkdir -p "$KT"
	tar -xzf "$TGZ" -C "$KT" --strip-components=1
	(cd "$HB/patches" && ls ./*.patch | sed 's|^\./||' > series)
	(cd "$KT" && quilt --quiltrc="$HB/patches/quilt.conf" push -a -q > "$OUT/quilt.log")
	touch "$KT/.flp1h188-tree-$LINUX_SHA"
fi
echo "kernel tree: $(cd "$KT" && quilt --quiltrc="$HB/patches/quilt.conf" applied | wc -l) store patches"

apply() { # tree patch (git-style a/ b/ paths)
	if (cd "$1" && patch -p1 -R -s -f --dry-run < "$2" > /dev/null 2>&1); then
		echo "already applied: $(basename "$2")"
	else
		(cd "$1" && patch -p1 -s -f < "$2") && echo "applied: $(basename "$2")"
	fi
}
for p in "$REPO"/boot/patches/linux-*.patch; do apply "$KT" "$p"; done
for p in "$REPO"/boot/patches/tfa-*.patch; do apply "$HB/tfa" "$p"; done

# --- 1. TF-A BL31 -------------------------------------------------------------
make -C "$HB/tfa" PLAT=hi3798mv200h RESET_TO_BL31=1 CROSS_COMPILE=aarch64-linux-gnu- -j"$JOBS" bl31 \
	> "$OUT/tfa.log" 2>&1 || { tail -40 "$OUT/tfa.log"; exit 1; }

# --- 2. busybox (static, arm64) ---------------------------------------------
BB=$OUT/busybox-arm64
if [ ! -x "$BB" ]; then
	dpkg --print-foreign-architectures | grep -qx arm64 || dpkg --add-architecture arm64
	apt-get update -qq
	rm -rf "$OUT/bbdeb" && mkdir -p "$OUT/bbdeb"
	(cd "$OUT/bbdeb" && apt-get download -q busybox-static:arm64 && dpkg-deb -x busybox-static_*_arm64.deb x)
	cp "$OUT/bbdeb/x/usr/bin/busybox" "$BB"
fi

# --- 3. initramfs tree --------------------------------------------------------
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

# --- 4. board DTS into the tree ----------------------------------------------
D=$KT/arch/arm64/boot/dts/hisilicon
cp "$REPO/boot/dts/$DTSNAME.dts" "$D/"
grep -q "$DTSNAME.dtb" "$D/Makefile" || \
	echo "dtb-\$(CONFIG_ARCH_HISI) += $DTSNAME.dtb" >> "$D/Makefile"

# --- 5. config: debug line (alldefconfig + 01 + 02-y + 03-debug + 04-debug + ours)
CFG=$OUT/kernel.config
rm -f "$CFG"
KCONFIG_CONFIG=$CFG make -C "$KT" $X alldefconfig < /dev/null > /dev/null
sed "s|@INITRAMFS@|$IR $OUT/initramfs.list|" "$REPO/boot/kconfig/05-flp1h188.txt" > "$OUT/05-flp1h188.txt"
(cd "$HB/lcfg" && KCONFIG_CONFIG=$CFG KDIR=$KT ./merge-layers.sh arm64 \
	01-arch-arm64.txt 02-select-y.txt 03-debug-common.txt 04-debug-arm64.txt \
	"$OUT/05-flp1h188.txt" > "$OUT/merge.log" 2>&1) || { tail -40 "$OUT/merge.log"; exit 1; }
miss=0
for s in ARCH_HISI COMMON_CLK_HI3798MV200 SERIAL_AMBA_PL011_CONSOLE HISTB_WATCHDOG HISI_FEMAC \
	BLK_DEV_INITRD ARM_PSCI_FW DEVTMPFS CMDLINE_PARTITION MMC_DW_HI3798MV200 EXT4_FS SQUASHFS CGROUPS; do
	grep -q "^CONFIG_$s=y" "$CFG" || { echo "MISSING CONFIG_$s"; miss=1; }
done
[ $miss = 0 ] || exit 1

# --- 6. kernel ----------------------------------------------------------------
make -C "$KT" $X KCONFIG_CONFIG="$CFG" -j"$JOBS" Image dtbs > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }

# --- 7. stage1 blob with the real DTB ------------------------------------------
make -C "$HB/stage1" clean > /dev/null
make -C "$HB/stage1" CHIP=hi3798mv200h DTB="$D/$DTSNAME.dtb" ACROSS=arm-linux-gnueabihf- \
	> "$OUT/stage1.log" 2>&1 || { cat "$OUT/stage1.log"; exit 1; }

# --- 8. results ---------------------------------------------------------------
cp "$KT/arch/arm64/boot/Image" "$OUTB/Image"
cp "$D/$DTSNAME.dtb" "$OUTB/$DTSNAME.dtb"
cp "$HB/stage1/build/hi3798mv200h/blob.bin" "$OUTB/blob.bin"
cp "$HB/tfa/build/hi3798mv200h/release/bl31.bin" "$OUTB/bl31.bin"
cp "$CFG" "$OUTB/kernel.config"
make -C "$KT" $X KCONFIG_CONFIG="$CFG" -s kernelrelease > "$OUTB/kernelrelease"
cd "$OUTB" && sha256sum Image blob.bin bl31.bin "$DTSNAME.dtb" | tee sha256sums
echo "BUILD_OK $(cat "$OUTB/kernelrelease")"
