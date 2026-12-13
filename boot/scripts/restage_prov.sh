#!/bin/bash
# Build boot/build/blob.bin with a PROVISIONING bootargs: the DTS default
# minus the fptroot=/fptinit= tokens, so /init drops to the initramfs shell
# (p24 stays unmounted) for flashing.
set -e
REPO=$(cd "$(dirname "$0")/../.." && pwd)
DTS="$REPO/boot/dts/hi3798mv200-fpt-flp1h188-psci.dts"
PROV=$(grep -o 'bootargs = "[^"]*"' "$DTS" | sed -E 's/^bootargs = "(.*)"$/\1/; s/ fptroot=[^ ]*//; s/ fptinit=[^ ]*//')
echo "PROV bootargs:"; echo "$PROV"; echo "---"
HB=${HB:-/root/hb} bash "$REPO/boot/scripts/restage-blob.sh" "$PROV"
