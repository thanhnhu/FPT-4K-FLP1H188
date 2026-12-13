#!/usr/bin/env python3
"""Run shell commands on the box's mainline initramfs over telnet.

The initramfs /init starts `telnetd -l /bin/sh` on 192.168.2.10:23 (no login;
LAN-only bench image). Each command's output is printed after a unique end
marker comes back, so long-running commands (dd, md5sum) are waited for.

    python tools/boxsh.py "uname -a" "cat /proc/partitions"
"""
import argparse
import re
import socket
import sys
import time

IAC = 255
# This PC's address on the box LAN. Connections are bound to it so that a VPN
# route for the same subnet (e.g. Tailscale, lower metric) cannot steal them.
LAN_IP = '192.168.2.6'


def lan_connect(host, port, timeout, src=LAN_IP):
    try:
        return socket.create_connection((host, port), timeout=timeout, source_address=(src, 0))
    except OSError as e:
        if getattr(e, 'winerror', None) != 10049 and e.errno != 99:   # src not on this PC
            raise
        return socket.create_connection((host, port), timeout=timeout)


def strip_telnet(b):
    out = bytearray(); i = 0
    while i < len(b):
        if b[i] == IAC and i + 2 < len(b):
            i += 3; continue
        out.append(b[i]); i += 1
    return out.decode('latin1')


class BoxSh:
    def __init__(self, host, port=23, timeout=10):
        self.s = lan_connect(host, port, timeout)
        self._drain(1.0)

    def _drain(self, secs):
        self.s.settimeout(0.2); buf = b''; end = time.time() + secs
        while time.time() < end:
            try:
                d = self.s.recv(65536)
            except socket.timeout:
                continue
            if not d:
                break
            buf += d
        return buf

    def run(self, cmd, timeout=600):
        # Long command lines get wrapped by the shell's line editor when it
        # echoes them, so never parse the echo: bracket the real output with
        # markers whose output form ("S\r\n", "E<rc>") cannot occur in the echo.
        tag = '__%d__' % int(time.time() * 1000)
        start, end_re = tag + 'S', re.compile(re.escape(tag) + r'E(\d+)')
        self.s.sendall(('echo %s; %s; echo %sE$?\r\n' % (start, cmd, tag)).encode())
        buf = b''; end = time.time() + timeout; self.s.settimeout(0.5)
        while time.time() < end:
            try:
                d = self.s.recv(65536)
            except socket.timeout:
                continue
            if not d:
                break
            buf += d
            text = strip_telnet(buf).replace('\r', '')
            m = end_re.search(text)
            s = text.find(start + '\n')
            if m and s >= 0:
                return text[s + len(start) + 1:m.start()], int(m.group(1))
        raise TimeoutError(cmd)

    def close(self):
        self.s.close()


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--host', default='192.168.2.10')
    p.add_argument('--timeout', type=float, default=600)
    p.add_argument('cmd', nargs='+')
    a = p.parse_args()
    sh = BoxSh(a.host)
    rc = 0
    for c in a.cmd:
        out, rc = sh.run(c, a.timeout)
        sys.stdout.write(out)
        if rc:
            print('[rc=%d] %s' % (rc, c), file=sys.stderr)
    sh.close()
    sys.exit(rc)


if __name__ == '__main__':
    main()
