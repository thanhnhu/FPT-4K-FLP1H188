#!/bin/bash
# Rebuild boot/build/blob.bin from the board DTB with an overridden
# /chosen/bootargs (bench toggles, no kernel rebuild needed).
#   usage: restage-blob.sh "<bootargs>"     (empty string = DTS default)
set -euo pipefail
REPO=/mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188
DTSNAME=hi3798mv200-fpt-flp1h188-psci
SRC=/root/hb/kt/arch/arm64/boot/dts/hisilicon/$DTSNAME.dtb
DTB=/root/hb/out/$DTSNAME-staged.dtb
cp "$REPO/boot/dts/$DTSNAME.dts" /root/hb/kt/arch/arm64/boot/dts/hisilicon/
make -C /root/hb/kt ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KCONFIG_CONFIG=/root/hb/out/kernel.config \
	hisilicon/$DTSNAME.dtb > /root/hb/out/dtb.log 2>&1 || { cat /root/hb/out/dtb.log; exit 1; }
cp "$SRC" "$REPO/boot/build/$DTSNAME.dtb"
cp "$SRC" "$DTB"
if [ -n "${1:-}" ]; then fdtput -t s "$DTB" /chosen bootargs "$1"; fi
fdtget "$DTB" /chosen bootargs
cd /root/hb/stage1 && make clean > /dev/null
make CHIP=hi3798mv200h DTB="$DTB" ACROSS=arm-linux-gnueabihf- > /root/hb/out/stage1.log 2>&1 || { cat /root/hb/out/stage1.log; exit 1; }
cp build/hi3798mv200h/blob.bin "$REPO/boot/build/blob.bin"
ls -la "$REPO/boot/build/blob.bin"
