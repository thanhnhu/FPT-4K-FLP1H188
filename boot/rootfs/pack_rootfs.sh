#!/bin/bash
set -e
R=/root/hb/deb-rootfs
OUT=/root/hb/out
DST=$(cd "$(dirname "$0")/../.." && pwd)/boot/build   # gitignored
mkdir -p "$OUT" "$DST"
rm -f "$OUT/rootfs.ext4" "$OUT/rootfs.ext4.gz"

echo "=== mke2fs -d (480M, fits p24=512M) ==="
mke2fs -q -t ext4 -L flp1root -d "$R" -F "$OUT/rootfs.ext4" 480M
echo "=== fsck sanity ==="
e2fsck -fn "$OUT/rootfs.ext4" | tail -3 || true

echo "=== gzip ==="
gzip -1 -c "$OUT/rootfs.ext4" > "$OUT/rootfs.ext4.gz"
ls -l "$OUT/rootfs.ext4" "$OUT/rootfs.ext4.gz"

echo "=== copy .gz to boot/build for the HTTP server ==="
cp "$OUT/rootfs.ext4.gz" "$DST/rootfs.ext4.gz"
sha256sum "$OUT/rootfs.ext4.gz"
ls -l "$DST/rootfs.ext4.gz"
echo "DONE pack_rootfs"
