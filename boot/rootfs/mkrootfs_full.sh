#!/bin/bash
# Build a full-usable Debian bookworm arm64 rootfs in ~/hb/deb-rootfs via qemu chroot.
set -e
R=~/hb/deb-rootfs
cp /usr/bin/qemu-aarch64-static "$R/usr/bin/qemu-aarch64-static"
cp /etc/resolv.conf "$R/etc/resolv.conf"

# bind mounts for apt (proc for some maintainer scripts)
mount -t proc proc "$R/proc" 2>/dev/null || true
mount -o bind /sys "$R/sys" 2>/dev/null || true
mount -o bind /dev "$R/dev" 2>/dev/null || true
mount -o bind /dev/pts "$R/dev/pts" 2>/dev/null || true

run() { chroot "$R" /usr/bin/qemu-aarch64-static /bin/bash -c "$1"; }

echo "=== os-release ==="; run 'grep PRETTY /etc/os-release'

echo "=== apt update + install ==="
run 'export DEBIAN_FRONTEND=noninteractive; \
  apt-get update -qq && \
  apt-get install -y --no-install-recommends \
    systemd-sysv udev dbus \
    openssh-server \
    ifupdown iproute2 iputils-ping isc-dhcp-client \
    ca-certificates \
    nano less \
    kmod \
  && apt-get clean'

echo "=== hostname ==="
run 'echo flp1h188 > /etc/hostname; printf "127.0.0.1\tlocalhost\n127.0.1.1\tflp1h188\n" > /etc/hosts'

echo "=== root password (root) ==="
run 'echo "root:root" | chpasswd'

echo "=== sshd: allow root login ==="
run 'mkdir -p /etc/ssh/sshd_config.d; printf "PermitRootLogin yes\nPasswordAuthentication yes\n" > /etc/ssh/sshd_config.d/10-flp.conf; systemctl enable ssh'

echo "=== network: end0 static .10 ==="
run 'mkdir -p /etc/network/interfaces.d; cat > /etc/network/interfaces <<EOF
auto lo
iface lo inet loopback

auto end0
iface end0 inet static
    address 192.168.2.10
    netmask 255.255.255.0
    gateway 192.168.2.1
EOF
systemctl enable networking 2>/dev/null || true'

echo "=== fstab ==="
run 'cat > /etc/fstab <<EOF
/dev/mmcblk0p24  /  ext4  defaults,noatime  0  1
EOF'

echo "=== serial getty on ttyAMA0 (systemd auto via console= but enable explicitly) ==="
run 'systemctl enable serial-getty@ttyAMA0.service 2>/dev/null || true'

echo "=== cleanup qemu + resolv (leave a sane resolv) ==="
run 'printf "nameserver 192.168.2.1\n" > /etc/resolv.conf'

umount "$R/dev/pts" 2>/dev/null || true
umount "$R/dev" 2>/dev/null || true
umount "$R/sys" 2>/dev/null || true
umount "$R/proc" 2>/dev/null || true
rm -f "$R/usr/bin/qemu-aarch64-static"

echo "=== final size ==="
du -sh "$R"
echo "DONE mkrootfs_full"
