#!/usr/bin/env python3
"""
fptbox.py - one front-end for everything done to the FPT FLP1H188 (Hi3798MV200 CA)
over its UART: stop at miniboot, dump/restore the eMMC, RAM-boot the mainline
chain, store that chain on the eMMC ("install") and boot it from there.

Run without arguments for an interactive menu, or name an action:

    python tools/fptbox.py                      # menu
    python tools/fptbox.py status
    python tools/fptbox.py catch                # power-cycle (or Linux reboot) -> miniboot#
    python tools/fptbox.py probe                # read-only: miniboot `help` / `printenv`
    python tools/fptbox.py fastboot             # miniboot# -> XMODEM U-Boot -> fastboot#
    python tools/fptbox.py ram-boot             # fastboot# -> tftp blob/bl31/Image -> go
    python tools/fptbox.py install              # fastboot# -> write chain to eMMC `Reserved`
    python tools/fptbox.py emmc-boot            # boot the installed chain straight from miniboot#
    python tools/fptbox.py emmc-boot --via-fastboot   # ... through fastboot# (XMODEM) instead
    python tools/fptbox.py dump --part kernel   # or --all, or --blocks START:COUNT
    python tools/fptbox.py restore --part configs --image emmc_full.img

Each action starts from the prompt it needs and, with --auto, walks there first
(catch -> fastboot). Nothing here writes the bootloader region [0, 0x53000):
install only writes inside the `Reserved` partition and restore refuses that
region exactly like emmctool.

The chain stored by `install` (partition `Reserved`, block 0x2B9000, 64 MiB):
    +0      header block  (magic FLP1BOOT, per file: rel. block, size, crc32)
    +1 MiB  blob.bin  -> 0x02000000   (stage1 + zero BL31 slot + DTB)
    +2 MiB  bl31.bin  -> 0x02001000   (TF-A BL31, loaded after the blob)
    +3 MiB  Image     -> 0x08000000   (kernel + initramfs)
"""
import argparse
import hashlib
import json
import os
import socket
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emmctool as E                                   # noqa: E402
from boxsh import lan_connect                          # noqa: E402
import serial                                          # noqa: E402
from serial.tools import list_ports                    # noqa: E402

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BUILD = os.path.join(REPO, 'boot', 'build')
FASTBOOT_BIN = os.path.join(REPO, 'firmware', 'fastboot-hi3798mv2dma-64.bin')
LOGDIR = os.path.join(REPO, 'logs')
BOX_IP = '192.168.2.10'

# name: (start block, size in blocks); 512-byte blocks, from docs/partition-layout.md
PARTS = {
    'boot': (0x0, 0x800), 'bootargs': (0x800, 0x800), 'baseparam': (0x1000, 0x2000),
    'pqparam': (0x3000, 0x2000), 'logo': (0x5000, 0x2000), 'deviceinfo': (0x7000, 0x2000),
    'softwareinfo': (0x9000, 0x2000), 'loaderdb': (0xB000, 0x2000), 'loaderdbbak': (0xD000, 0x2000),
    'loader': (0xF000, 0x20000), 'loaderbak': (0x2F000, 0x20000), 'trustedcore': (0x4F000, 0x4000),
    'kernel': (0x53000, 0x20000), 'kernelbak': (0x73000, 0x20000), 'browser': (0x93000, 0xF0000),
    'rootfsbak': (0x183000, 0xF0000), 'configs': (0x273000, 0x40000), 'sysflag1': (0x2B3000, 0x2000),
    'sysflag2': (0x2B5000, 0x2000), 'otp_area': (0x2B7000, 0x2000), 'Reserved': (0x2B9000, 0x20000),
    'tango': (0x2F9000, 0x80000), 'mnt': (0x379000, 0x100000), 'download': (0x459000, 0x100000),
    'cadata': (0x559000, 0x4000), 'trustedcorebak': (0x55D000, 0x5000),
    'securestore': (0x562000, 0xA000), 'data': (0x56C000, 0x20000), 'usrdata': (0x58C000, 0x20000),
    'others': (0x5AC000, E.TOTAL_BLOCKS - 0x5AC000),
}

INSTALL_PART = 'Reserved'
MAGIC = b'FLP1BOOT'
SLOTS = [  # (file, load address, block offset inside the partition, max bytes)
    ('blob.bin', 0x02000000, 0x800, 1 << 20),
    ('bl31.bin', 0x02001000, 0x1000, 1 << 20),
    ('Image', 0x08000000, 0x1800, (64 - 3) << 20),
]
WRITE_BUF = 0x10000000      # fastboot RAM staging for install (clear of its 0xF900000.. blocks)
VERIFY_BUF = 0x14000000

# What the fastboot U-Boot's network init leaves behind and miniboot does not
# (logs/crg_perictrl_mini_vs_fast.json). Without it the internal FEPHY answers
# at MDIO address 1, the kernel finds phy_id 0 at address 2, and `ip link set
# eth0 up` wedges a CPU. Order: clocks, then FEPHY clock+reset release, then
# the FEPHY address (latched by the PHY reset the kernel pulses at probe).
ETH_FIXUP = [
    (0xf8a220d0, 0x00000003),   # CRG: ETH mac + bus clocks
    (0xf8a22118, 0x00420001),   # CRG: ETH/FEPHY related gate
    (0xf8a22388, 0x00000001),   # CRG: FEPHY clock on, reset released
    (0xf8a20118, 0x03000002),   # perictrl: FEPHY MDIO address = 2
]


# --------------------------------------------------------------------------- helpers
def say(msg):
    print(msg, flush=True)


def log_path(name):
    os.makedirs(LOGDIR, exist_ok=True)
    return os.path.join(LOGDIR, name)


def find_port(pref=None):
    """--port, then $FPTBOX_PORT, then the first CH34x adapter, then COM6."""
    if pref:
        return pref
    if os.environ.get('FPTBOX_PORT'):
        return os.environ['FPTBOX_PORT']
    for p in list_ports.comports():
        if (p.vid, p.pid) in ((0x1A86, 0x5523), (0x1A86, 0x7523), (0x1A86, 0x55D3)):
            return p.device
    return 'COM6'


def ns(a, **kw):
    """emmctool's do_* take an argparse namespace; build one from ours."""
    base = dict(port=a.port, baud=115200, log=a.log, box_ip=BOX_IP, server_ip=a.server_ip,
                gateway='192.168.2.1', netmask='255.255.255.0', ethaddr='02:11:22:33:44:55',
                blksize=1468, total=E.TOTAL_BLOCKS, chunk=E.CHUNK_BLOCKS, start=0, blocks=None)
    base.update(kw)
    return argparse.Namespace(**base)


def run_em(fn, n):
    """emmctool actions end with sys.exit(); turn that into a bool."""
    try:
        fn(n)
    except SystemExit as e:
        return e.code in (0, None)
    return True


def telnet_alive(timeout=1.5):
    try:
        lan_connect(BOX_IP, 23, timeout).close()
        return True
    except OSError:
        return False


def prompt_state(a):
    """Which prompt is the box at? Sends Ctrl+C and a line holding one space:
    never a bare CR, which U-Boot treats as "repeat the previous command"
    (a space is a non-empty, empty command - miniboot does not answer Ctrl+C)."""
    try:
        s = serial.Serial(a.port, 115200, timeout=0.2)
    except serial.SerialException as e:
        return 'no-port (%s)' % e
    try:
        s.reset_input_buffer()
        s.write(b'\x03')
        time.sleep(0.3)
        s.write(b' \r')
        time.sleep(0.8)
        t = s.read(8192).decode('latin1')
    finally:
        s.close()
    for key, st in (('fastboot#', 'fastboot'), ('miniboot#', 'miniboot'), ('~ #', 'linux'),
                    ('/ #', 'linux'), ('login:', 'stock-rom')):
        if key in t:
            return st
    return 'silent' if not t.strip() else 'unknown: %r' % t[-80:]


def need(a, want):
    """Make sure the box sits at `want` (miniboot/fastboot), walking there with --auto."""
    st = prompt_state(a)
    if st == want:
        return True
    if not a.auto:
        say('Box đang ở trạng thái "%s", cần "%s". Chạy bước trước (hoặc thêm --auto).' % (st, want))
        return False
    if want == 'miniboot' or (want == 'fastboot' and st != 'miniboot'):
        if not do_catch(a):
            return False
    if want == 'fastboot':
        return do_fastboot(a)
    return True


def payload_files():
    out = []
    for name, addr, rel, mx in SLOTS:
        p = os.path.join(BUILD, name)
        if not os.path.isfile(p):
            raise SystemExit('Thiếu %s - build trước (boot/scripts/build-round2.sh)' % p)
        data = open(p, 'rb').read()
        if len(data) > mx:
            raise SystemExit('%s lớn hơn slot (%d > %d)' % (name, len(data), mx))
        out.append((name, addr, rel, data))
    return out


def build_payload():
    """One contiguous image of the install slots, header first."""
    files = payload_files()
    end = max(rel * 512 + len(d) for _, _, rel, d in files)
    buf = bytearray(-(-end // 512) * 512)
    hdr = bytearray(512)
    struct.pack_into('<8sII', hdr, 0, MAGIC, 1, len(files))
    for i, (name, addr, rel, data) in enumerate(files):
        struct.pack_into('<16sIIII', hdr, 16 + i * 32, name.encode(), addr, rel, len(data),
                         zlib.crc32(data) & 0xffffffff)
        buf[rel * 512:rel * 512 + len(data)] = data
    buf[0:512] = hdr
    return bytes(buf), files


def manifest_path():
    return os.path.join(BUILD, 'emmc-install.json')


def stream(box, secs, until=None, cmds=None):
    """Print the console for `secs`; type `cmds` once the initramfs shell is up."""
    buf = ''
    t0 = time.time()
    pending = list(cmds or [])
    shell = False
    while time.time() - t0 < secs:
        d = box.s.read(4096)
        if d:
            t = d.decode('latin1', 'replace')
            buf += t
            E.log(box.logfile, t)
            sys.stdout.write(t)
            sys.stdout.flush()
        if not shell and '=== shell on ttyAMA0' in buf:
            shell = True
            time.sleep(1.5)
        if shell and pending and not d:
            box.s.write((pending.pop(0) + '\r').encode())
            time.sleep(0.3)
        if until and until in buf:
            break
    # a Debian rootfs on p24 ends at its login prompt instead of the shell
    return shell or 'flp1h188 login:' in buf


# --------------------------------------------------------------------------- actions
def do_status(a):
    say('Cổng serial:')
    for p in list_ports.comports():
        say('  %-6s %s%s' % (p.device, p.description, '   <== dùng' if p.device == a.port else ''))
    say('Trạng thái box (UART %s): %s' % (a.port, prompt_state(a)))
    say('Telnet %s:23: %s' % (BOX_IP, 'mở' if telnet_alive() else 'không'))
    say('Artifacts %s:' % BUILD)
    for name, _, _, _ in SLOTS:
        p = os.path.join(BUILD, name)
        say('  %-9s %s' % (name, '%d B' % os.path.getsize(p) if os.path.isfile(p) else 'THIẾU'))
    if os.path.isfile(manifest_path()):
        m = json.load(open(manifest_path()))
        say('Đã install lên eMMC lúc %s (Image sha256 %s...)' % (m['when'], m['files']['Image']['sha256'][:12]))
    return True


def sysrq_reboot(a):
    """Magic SysRq over the UART: BREAK then 'b' reboots a running Linux on
    ttyAMA0 (stock ROM 4.4 and our mainline both honour it). Harmless at a
    U-Boot prompt: the stray 'b' is cleared by the Ctrl+C flood that follows."""
    try:
        s = serial.Serial(a.port, 115200, timeout=0.05)
        s.send_break(0.3)
        time.sleep(0.05)
        s.write(b'b')
        time.sleep(0.2)
        s.close()
    except serial.SerialException:
        pass


def do_catch(a):
    """Reach miniboot#: reboot a running mainline Linux over telnet, else a
    running Linux (stock ROM or ours) with SysRq over the UART; a manual
    power-cycle is only needed when the box is hard-hung."""
    st = prompt_state(a)
    if st in ('fastboot', 'miniboot'):
        say('Box đang ở %s# -> lệnh `reset`.' % st)
        try:
            s = serial.Serial(a.port, 115200, timeout=0.2)
            s.write(b'reset\r')
            time.sleep(0.2)
            s.close()
        except serial.SerialException:
            pass
    elif telnet_alive():
        say('Linux mainline đang chạy -> gửi `reboot -f` qua telnet.')
        try:
            s = lan_connect(BOX_IP, 23, 3)
            time.sleep(0.8)
            s.sendall(b'reboot -f\r\n')
            time.sleep(0.3)
            s.close()
        except OSError:
            pass
    else:
        say('Gửi SysRq (BREAK + b) qua UART để reboot từ xa...')
        sysrq_reboot(a)
        say('(Nếu box treo cứng thì SysRq không ăn: RÚT điện, chờ 3 giây, CẮM lại - đang đợi %d giây)' % a.secs)
    ok = run_em(E.do_catch, ns(a, secs=a.secs))
    say('miniboot#: %s' % ('OK' if ok else 'KHÔNG bắt được'))
    return ok


def do_probe(a):
    """Read-only survey of miniboot's command set, saved for later decisions
    (direct eMMC boot, autoboot via bootcmd)."""
    if not need(a, 'miniboot'):
        return False
    box = E.Box(a.port, 115200, a.log)
    out = []
    for c in ('help', 'printenv', 'version', 'mmc', 'help mmc'):
        r = box.cmd(c, 1.5, maxw=8, prompt='miniboot#')
        out.append('>> %s\n%s' % (c, r))
        say(out[-1])
    box.close()
    p = log_path('miniboot_probe.txt')
    open(p, 'w', encoding='utf-8').write('\n'.join(out))
    say('Đã lưu %s' % p)
    return True


def do_fastboot(a):
    st = prompt_state(a)
    if st == 'fastboot':
        say('Đã ở fastboot#.')
        return True
    if st != 'miniboot' and not need(a, 'miniboot'):
        return False
    say('Nạp U-Boot cộng đồng qua XMODEM (~90 giây)...')
    ok = run_em(E.do_bootstrap, ns(a, fastboot=FASTBOOT_BIN, secs=20))
    say('fastboot#: %s' % ('OK' if ok else 'THẤT BẠI'))
    return ok


def do_ram_boot(a):
    if not need(a, 'fastboot'):
        return False
    return run_em(E.do_kboot, ns(a, dir=BUILD, watch=a.watch, cmd=a.cmd))


def _range_ok(blk, cnt):
    s, n = PARTS[INSTALL_PART]
    return blk >= E.PROTECT_END_BLOCK and blk >= s and blk + cnt <= s + n


def do_install(a):
    payload, files = build_payload()
    base, _ = PARTS[INSTALL_PART]
    cnt = len(payload) // 512
    if not _range_ok(base, cnt):
        raise SystemExit('BUG: install range outside %s' % INSTALL_PART)
    say('Sẽ ghi %d B (%d block) vào phân vùng %s, block 0x%X..0x%X (ngoài vùng bootloader).'
        % (len(payload), cnt, INSTALL_PART, base, base + cnt))
    if not a.yes and input('Gõ YES để ghi eMMC: ').strip() != 'YES':
        say('Huỷ.')
        return False
    if not need(a, 'fastboot'):
        return False
    serve = os.path.join(BUILD, '_install_serve')
    os.makedirs(serve, exist_ok=True)
    open(os.path.join(serve, 'payload.bin'), 'wb').write(payload)
    tftp = E.Tftp(a.server_ip, serve, a.log)
    tftp.start()
    box = E.Box(a.port, 115200, a.log)
    try:
        E.net_setup(box, BOX_IP, a.server_ip, '192.168.2.1', '255.255.255.0', '02:11:22:33:44:55', 1468)
        r = box.cmd('tftp 0x%x payload.bin' % WRITE_BUF, 2, until='Bytes transferred', maxw=180)
        if 'Bytes transferred' not in r:
            box.abort_tftp()
            say('tftp payload thất bại:\n' + r[-300:])
            return False
        time.sleep(0.5)
        box.s.read(4096)
        r = box.cmd('mmc write 0 0x%x 0x%x 0x%x' % (WRITE_BUF, base, cnt), 2, until='written: OK', maxw=120)
        if 'written: OK' not in r:
            say('mmc write lỗi:\n' + r[-300:])
            return False
        say('Đã ghi. Đọc ngược lại để kiểm tra...')
        r = box.cmd('mmc read 0 0x%x 0x%x 0x%x' % (VERIFY_BUF, base, cnt), 2, until='read: OK', maxw=120)
        if 'read: OK' not in r:
            say('mmc read lỗi:\n' + r[-300:])
            return False
        time.sleep(0.5)
        box.s.read(4096)
        r = box.cmd('tftp 0x%x verify.bin 0x%x' % (VERIFY_BUF, len(payload)), 3, until='upload ok', maxw=240)
        back = os.path.join(serve, 'verify.bin')
        good = os.path.isfile(back) and open(back, 'rb').read() == payload
    finally:
        box.close()
        tftp.stop()
    if not good:
        say('XÁC MINH THẤT BẠI: dữ liệu đọc lại khác payload. Chạy lại install.')
        return False
    m = {'when': time.strftime('%Y-%m-%d %H:%M:%S'), 'partition': INSTALL_PART, 'base_block': base,
         'blocks': cnt, 'files': {}}
    for name, addr, rel, data in files:
        m['files'][name] = {'addr': addr, 'rel_block': rel, 'size': len(data),
                            'blocks': -(-len(data) // 512), 'sha256': hashlib.sha256(data).hexdigest(),
                            'word0': struct.unpack_from('<I', data, 0)[0]}
    json.dump(m, open(manifest_path(), 'w'), indent=1)
    say('INSTALL OK, đã xác minh từng byte. Manifest: %s' % manifest_path())
    return True


def do_emmc_boot(a):
    if not os.path.isfile(manifest_path()):
        say('Chưa install (không có %s).' % manifest_path())
        return False
    m = json.load(open(manifest_path()))
    order = [n for n, _, _, _ in SLOTS]          # blob before bl31: the blob's BL31 slot is zero
    if a.direct:
        # miniboot takes mmc block/count in DECIMAL; its syntax is assumed to be
        # U-Boot's `mmc read <dev> <addr> <blk> <cnt>` -- run `probe` first.
        if not need(a, 'miniboot'):
            return False
        prompt, fmt = 'miniboot#', 'mmc read 0 0x%x %d %d'
    else:
        if not need(a, 'fastboot'):
            return False
        prompt, fmt = 'fastboot#', 'mmc read 0 0x%x 0x%x 0x%x'
    box = E.Box(a.port, 115200, a.log)
    for n in order:
        f = m['files'][n]
        c = fmt % (f['addr'], m['base_block'] + f['rel_block'], f['blocks'])
        r = box.cmd(c, 2, maxw=60, prompt=prompt)
        say(r.strip())
        if 'read: OK' not in r:
            say('Đọc %s từ eMMC không thành công - dừng, KHÔNG go.' % n)
            box.close()
            return False
    # The blob's BL31 slot is overwritten by bl31.bin, so check the words that
    # must survive: blob @ +0 (stage1 entry), bl31 @ +0, Image @ +0.
    for n in order:
        f = m['files'][n]
        # miniboot's md length is in bytes (must be 4-aligned); U-Boot's md.l counts words
        md = 'md 0x%x 4' if prompt == 'miniboot#' else 'md.l 0x%x 1'
        r = box.cmd(md % f['addr'], 1, maxw=6, prompt=prompt)
        got = None
        for line in r.splitlines():
            if line.strip().lower().startswith('%08x:' % f['addr']):
                got = int(line.split(':')[1].split()[0], 16)
        if got != f.get('word0'):
            say('RAM %s @0x%x = %s, mong đợi 0x%08x - dừng, KHÔNG go.'
                % (n, f['addr'], None if got is None else '0x%08x' % got, f.get('word0', 0)))
            box.close()
            return False
    say('RAM khớp manifest.')
    if prompt == 'miniboot#':
        for addr, val in ETH_FIXUP:
            box.cmd('mw 0x%x 0x%x' % (addr, val), 0.5, maxw=5, prompt=prompt)
            r = box.cmd('md 0x%x 4' % addr, 0.5, maxw=5, prompt=prompt)
            ok = ('%08x' % val) in r.lower()
            say('  mw 0x%x = 0x%08x %s' % (addr, val, 'OK' if ok else '(đọc lại khác: %r)' % r[-60:]))
    say('go 0x02000000')
    box.s.reset_input_buffer()
    box.s.write(b'go 0x02000000\r')
    shell = stream(box, a.watch, cmds=a.cmd)
    box.close()
    say('\n[emmc-boot] booted: %s' % shell)
    return shell


def _dump_range(box, tftp, blk, cnt, out):
    with open(out, 'wb') as f:
        for b, c in E._chunks(blk, blk + cnt, E.CHUNK_BLOCKS):
            fn = 'chunk.bin'
            for attempt in range(3):
                r = box.cmd('mmc read 0 0x%x 0x%x 0x%x' % (E.BUF_ADDR, b, c), 2, until='read: OK', maxw=30)
                if 'read: OK' in r:
                    r = box.cmd('tftp 0x%x %s 0x%x' % (E.BUF_ADDR, fn, c * 512), 3, until='upload ok', maxw=240)
                    if 'upload ok' in r and tftp.last_recv and tftp.last_recv[1] == c * 512:
                        break
                box.abort_tftp()
            else:
                raise SystemExit('dump lỗi ở block 0x%x' % b)
            f.write(open(os.path.join(tftp.outdir, fn), 'rb').read())
            say('  0x%X +0x%X ok' % (b, c))


def do_dump(a):
    if not need(a, 'fastboot'):
        return False
    if a.all:
        return run_em(E.do_dump, ns(a, out=a.out))
    if a.part:
        blk, cnt = PARTS[a.part]
        name = a.part
    elif a.blocks:
        blk, cnt = E.blockspec(a.blocks)
        name = 'blk_%X_%X' % (blk, cnt)
    else:
        say('Cần --all, --part <tên> hoặc --blocks START:COUNT')
        return False
    os.makedirs(a.out, exist_ok=True)
    tftp = E.Tftp(a.server_ip, a.out, a.log)
    tftp.start()
    box = E.Box(a.port, 115200, a.log)
    try:
        E.net_setup(box, BOX_IP, a.server_ip, '192.168.2.1', '255.255.255.0', '02:11:22:33:44:55', 1468)
        out = os.path.join(a.out, name + '.img')
        _dump_range(box, tftp, blk, cnt, out)
    finally:
        box.close()
        tftp.stop()
    say('Xong: %s (sha256 %s)' % (out, hashlib.sha256(open(out, 'rb').read()).hexdigest()))
    return True


def do_restore(a):
    if not a.image or not os.path.isfile(a.image):
        say('Cần --image <emmc_full.img>')
        return False
    if a.part:
        blk, cnt = PARTS[a.part]
    elif a.blocks:
        blk, cnt = E.blockspec(a.blocks)
    else:
        say('Cần --part <tên> hoặc --blocks START:COUNT (restore toàn bộ: dùng emmctool restore)')
        return False
    if blk < E.PROTECT_END_BLOCK:
        say('TỪ CHỐI: vùng bootloader [0, 0x53000) không bao giờ được ghi.')
        return False
    say('Sẽ ghi lại block 0x%X..0x%X từ %s.' % (blk, blk + cnt, a.image))
    if not a.yes and input('Gõ YES để ghi eMMC: ').strip() != 'YES':
        say('Huỷ.')
        return False
    if not need(a, 'fastboot'):
        return False
    ok = True
    for b, c in E._chunks(blk, blk + cnt, E.CHUNK_BLOCKS):
        ok = run_em(E.do_restore, ns(a, image=a.image, blocks=(b, c), allow_bootloader=False)) and ok
    return ok


def do_shell(a):
    import boxsh
    if not telnet_alive():
        say('Không telnet được %s (Linux chưa chạy?).' % BOX_IP)
        return False
    sh = boxsh.BoxSh(BOX_IP)
    say('Gõ lệnh chạy trên box, dòng trống để thoát.')
    while True:
        c = input('box# ').strip()
        if not c:
            break
        out, rc = sh.run(c, 600)
        sys.stdout.write(out)
        if rc:
            say('[rc=%d]' % rc)
    sh.close()
    return True


def do_monitor(a):
    """Open a separate console window that follows the UART transcript live
    (the COM port itself can only be held by one program, the tool)."""
    import subprocess
    open(a.log, 'a').close()
    ps = ("$Host.UI.RawUI.WindowTitle = 'FPT box - UART live'; "
          "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
          "Get-Content -LiteralPath '%s' -Wait -Tail 60 -Encoding UTF8" % a.log)
    subprocess.Popen(['powershell.exe', '-NoExit', '-NoProfile', '-Command', ps],
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
    say('Đã mở cửa sổ "FPT box - UART live" (theo dõi %s).' % a.log)
    return True


def do_port(a):
    """Pick the UART port interactively."""
    ports = list(list_ports.comports())
    for i, p in enumerate(ports, 1):
        say(' %2d. %-6s %s%s' % (i, p.device, p.description, '   <== đang dùng' if p.device == a.port else ''))
    c = input('Chọn số hoặc gõ tên cổng (Enter = giữ %s): ' % a.port).strip()
    if c.isdigit() and 1 <= int(c) <= len(ports):
        a.port = ports[int(c) - 1].device
    elif c:
        a.port = c.upper() if c.lower().startswith('com') else c
    say('Cổng UART: %s' % a.port)
    return True


ACTIONS = [
    ('port', 'Chọn cổng UART (COM)', do_port),
    ('monitor', 'Mở cửa sổ xem log UART trực tiếp', do_monitor),
    ('status', 'Xem trạng thái (cổng COM, box đang ở đâu, file build)', do_status),
    ('catch', 'Dừng ở miniboot# (tự reboot: reset/telnet/SysRq; rút điện chỉ khi treo cứng)', do_catch),
    ('fastboot', 'Vào fastboot# (nạp U-Boot qua XMODEM, ~90s)', do_fastboot),
    ('ram-boot', 'Nạp ROM vào RAM qua tftp và boot (không ghi flash)', do_ram_boot),
    ('install', 'Nạp ROM vào eMMC (phân vùng Reserved) + xác minh', do_install),
    ('emmc-boot', 'Boot ROM đã nạp trong eMMC (thẳng từ miniboot, ~15s)', do_emmc_boot),
    ('dump', 'Dump eMMC (toàn bộ / 1 phân vùng / khoảng block)', do_dump),
    ('restore', 'Ghi lại 1 phân vùng từ bản dump (không đụng bootloader)', do_restore),
    ('probe', 'Dò lệnh của miniboot (chỉ đọc)', do_probe),
    ('shell', 'Chạy lệnh trên box qua telnet', do_shell),
]


def menu(a):
    while True:
        say('\n=== FPT FLP1H188 - %s - box: %s ===' % (a.port, prompt_state(a)))
        for i, (k, desc, _) in enumerate(ACTIONS, 1):
            say(' %2d. %-10s %s' % (i, k, desc))
        say('  0. Thoát')
        c = input('Chọn: ').strip()
        if c in ('0', 'q', ''):
            return
        if not c.isdigit() or not 1 <= int(c) <= len(ACTIONS):
            continue
        key, _, fn = ACTIONS[int(c) - 1]
        if key in ('port', 'monitor'):
            fn(a)
            continue
        a.auto = input('Tự đi tới bước cần thiết (catch/fastboot) nếu chưa ở đó? [Y/n] ').strip().lower() != 'n'
        if key == 'dump':
            p = input('Tên phân vùng (Enter = toàn bộ eMMC, ~2.5 giờ): ').strip()
            a.part, a.all = (p or None), not p
            if a.part and a.part not in PARTS:
                say('Không có phân vùng "%s". Có: %s' % (p, ', '.join(PARTS)))
                continue
        if key == 'restore':
            a.image = input('Đường dẫn bản dump emmc_full.img: ').strip().strip('"')
            a.part = input('Tên phân vùng cần ghi lại: ').strip()
            if a.part not in PARTS:
                say('Không có phân vùng "%s".' % a.part)
                continue
        if key == 'emmc-boot':
            a.direct = input('Boot thẳng từ miniboot (nhanh ~15s)? [Y/n] ').strip().lower() != 'n'
        try:
            fn(a)
        except KeyboardInterrupt:
            say('\n(ngắt)')
        except SystemExit as e:
            say(str(e))


def main():
    p = argparse.ArgumentParser(description='FPT FLP1H188 UART multitool (menu if no action given)')
    p.add_argument('action', nargs='?', choices=[k for k, _, _ in ACTIONS])
    p.add_argument('--port', default=None, help='COM port (default: $FPTBOX_PORT, else auto-detect CH34x, else COM6)')
    p.add_argument('--server-ip', default='192.168.2.6', help='this PC on the box LAN (TFTP server)')
    p.add_argument('--auto', action='store_true', help='walk to the needed prompt first (catch/fastboot)')
    p.add_argument('--yes', action='store_true', help='do not ask before writing the eMMC')
    p.add_argument('--secs', type=float, default=180, help='catch: seconds to wait for power-up')
    p.add_argument('--watch', type=float, default=90, help='boot: seconds of console to show')
    p.add_argument('--cmd', action='append', help='boot: shell command to type once up (repeatable)')
    p.add_argument('--via-fastboot', dest='direct', action='store_false',
                   help='emmc-boot: go through fastboot# (XMODEM) instead of straight from miniboot#')
    p.add_argument('--part', choices=list(PARTS), help='dump/restore: partition name')
    p.add_argument('--all', action='store_true', help='dump: whole eMMC (emmctool layout)')
    p.add_argument('--blocks', help='dump/restore: START:COUNT (hex ok)')
    p.add_argument('--image', help='restore: full dump image')
    p.add_argument('--out', default=os.path.join(REPO, 'dumps'), help='dump: output directory')
    a = p.parse_args()
    a.port = find_port(a.port)
    a.log = log_path('fptbox_uart.log')
    if not a.action:
        menu(a)
        return
    fn = {k: f for k, _, f in ACTIONS}[a.action]
    sys.exit(0 if fn(a) else 1)


if __name__ == '__main__':
    main()
