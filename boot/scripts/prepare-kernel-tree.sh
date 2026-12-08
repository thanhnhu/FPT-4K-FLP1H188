#!/bin/bash
# Recreate ~/hb/kt: Linux at the histb patch store's BASE_SHA + the whole
# series pushed with quilt. Needs ~/hb/patches (histb-mainline/patches clone).
set -euo pipefail
apt-get install -y quilt cpio xz-utils > /tmp/apt.log 2>&1
cd ~/hb
SHA=$(sed -n 's/^BASE_SHA := //p' patches/baseline)
if [ ! -f linux-$SHA.tar.gz ]; then
	curl -fL -o linux-$SHA.tar.gz.part https://codeload.github.com/torvalds/linux/tar.gz/$SHA
	mv linux-$SHA.tar.gz.part linux-$SHA.tar.gz
fi
rm -rf kt && mkdir kt && tar -xzf linux-$SHA.tar.gz -C kt --strip-components=1
(cd patches && ls *.patch > series)
cd kt && quilt --quiltrc=/root/hb/patches/quilt.conf push -a -q > /tmp/quilt.log
quilt --quiltrc=/root/hb/patches/quilt.conf applied | wc -l
head -5 Makefile
