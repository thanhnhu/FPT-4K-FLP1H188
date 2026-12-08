#!/bin/bash
# Rebuild boot/build/blob.bin from the board DTB with an overridden
# /chosen/bootargs (bench toggles, no kernel rebuild needed). Needs a tree
# prepared by build.sh (same HB / OUTB variables).
#   usage: restage-blob.sh "<bootargs>"     (empty string = DTS default)
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
HB=${HB:-$HOME/hb}
OUTB=${OUTB:-$REPO/boot/build}
DTSNAME=hi3798mv200-fpt-flp1h188-psci
D=$HB/kt/arch/arm64/boot/dts/hisilicon
DTB=$HB/out/$DTSNAME-staged.dtb
cp "$REPO/boot/dts/$DTSNAME.dts" "$D/"
make -C "$HB/kt" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KCONFIG_CONFIG="$HB/out/kernel.config" \
	"hisilicon/$DTSNAME.dtb" > "$HB/out/dtb.log" 2>&1 || { cat "$HB/out/dtb.log"; exit 1; }
cp "$D/$DTSNAME.dtb" "$OUTB/$DTSNAME.dtb"
cp "$D/$DTSNAME.dtb" "$DTB"
if [ -n "${1:-}" ]; then fdtput -t s "$DTB" /chosen bootargs "$1"; fi
fdtget "$DTB" /chosen bootargs
make -C "$HB/stage1" clean > /dev/null
make -C "$HB/stage1" CHIP=hi3798mv200h DTB="$DTB" ACROSS=arm-linux-gnueabihf- \
	> "$HB/out/stage1.log" 2>&1 || { cat "$HB/out/stage1.log"; exit 1; }
cp "$HB/stage1/build/hi3798mv200h/blob.bin" "$OUTB/blob.bin"
ls -la "$OUTB/blob.bin"
