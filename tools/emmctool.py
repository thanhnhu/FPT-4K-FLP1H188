#!/usr/bin/env python3
"""
emmctool.py - Non-destructive eMMC dump & restore for HiSilicon Hi3798MV200
             "CA" (secure-boot / OTP-locked) TV boxes, over UART only.

Target proven on: FPT 4K FLP1H188 (Hi3798MV200, Samsung KLM8G1GETF eMMC,
                  user area = 15,269,888 x 512B = 7,818,182,656 bytes).

WHY THIS EXISTS
---------------
On a CA box the bootrom is OTP-locked (HiBurn/HiTool serial download refused)
and secure boot is fused, so the signed miniboot rejects unsigned images
(`bootm` -> "Not hisilicon ADVCA image"). The ONLY unsigned-exec path is
miniboot's `go <addr>`, which runs raw code already in RAM without any
signature check. So we:
   1. catch the signed `miniboot#` prompt (flood Ctrl+C at power-on),
   2. XMODEM-load a full community U-Boot into RAM (fastboot-hi3798mv2dma-64.bin),
   3. `go` into it to get a rich `fastboot#` U-Boot (mmc + tftp + net),
   4. loop mmc<->tftp to copy the eMMC to/from a PC, 64 MB at a time.
Nothing is written to flash during a dump. Restore writes only the blocks you
ask for and REFUSES the bootloader region by default (see SAFETY).

SAFETY (read before `restore`)
-------------------------------
Overwriting the signed first-stage bootloader with anything unsigned = HARD
BRICK with no software recovery (bootrom won't run it AND bootrom download is
OTP-locked; only an eMMC programmer / chip-off can recover). Therefore restore
skips blocks [0, PROTECT_END_MB) by default (boot, bootargs, *param, loader,
loaderbak, trustedcore). Those never change, so skipping them is both safe and
correct. Override only if you truly know what you are doing:
   --allow-bootloader  (plus the explicit --i-understand-brick-risk flag)

U-BOOT QUIRKS (learned the hard way)
------------------------------------
* This U-Boot parses mmc block/count as HEX (miniboot parses DECIMAL).
* NEVER run `mmc rescan` - it hangs the mmc controller (CMD8 EXT_CSD timeout).
  This tool never issues it; the fresh U-Boot reads the card without it.
* The box's `loadx` only accepts 128-byte XMODEM (SOH) blocks, not 1K (STX).
* A Python TFTP server on Windows hits WinError 10055 after millions of UDP
  ACKs - every sendto here is wrapped in a retry (see safe_sendto).

USAGE
-----
  # 0) start a serial viewer if you like, then at power-on:
  python emmctool.py catch                  # flood Ctrl+C -> miniboot#
  python emmctool.py bootstrap --fastboot ../firmware/fastboot-hi3798mv2dma-64.bin
  # now at fastboot# :
  python emmctool.py dump   --out ./emmc_dump                 # full card
  python emmctool.py dump   --out ./emmc_dump --blocks 0:131072   # one 64MB chunk
  python emmctool.py restore --image ./emmc_dump/emmc_full.img    # safe (skips bootloader)
  python emmctool.py restore --image emmc_full.img --blocks 602112:131072  # one partition
Requires: pyserial, a wired LAN between box and PC (or via a router).
"""

import argparse, serial, socket, struct, sys, os, time, threading

# ---- fixed geometry / addresses -------------------------------------------
TOTAL_BLOCKS   = 15269888          # eMMC user area, from Linux EXT_CSD (authoritative)
BLOCK          = 512
CHUNK_BLOCKS   = 131072            # 64 MiB per transfer
LOAD_ADDR      = 0x1000000         # where the RAM U-Boot is placed (loadx + go)
BUF_ADDR       = 0x2000000         # scratch RAM for mmc <-> tftp
PROTECT_END_MB = 166               # protect boot..trustedcore from writes on restore
PROTECT_END_BLOCK = PROTECT_END_MB * 1024 * 1024 // BLOCK   # 339968

# XMODEM control bytes
SOH,STX,EOT,ACK,NAK,CAN,CRC = 0x01,0x02,0x04,0x06,0x15,0x18,0x43
# TFTP opcodes
RRQ,WRQ,DATA,TACK,ERR,OACK = 1,2,3,4,5,6


def log(logfile, s):
    if not logfile: return
    try:
        with open(logfile,'a',encoding='utf-8',errors='replace') as f: f.write(s)
    except Exception: pass


# =========================================================================
# Serial driver
# =========================================================================
class Box:
    def __init__(self, port, baud, logfile=None):
        self.s = serial.Serial(port, baud, timeout=0.1)
        self.logfile = logfile
    def close(self):
        try: self.s.close()
        except Exception: pass
    def _log(self, s): log(self.logfile, s)
    def cmd(self, c, quiet_after=2.0, until=None, maxw=40, prompt='fastboot#'):
        """Send a line, collect output until `until` appears, or until the
        prompt reappears after quiet_after seconds, or maxw elapses."""
        self.s.reset_input_buffer()
        self.s.write((c+'\r').encode())
        self._log('\n>> %s\n' % c)
        buf = ''; t0 = time.time()
        while time.time()-t0 < maxw:
            d = self.s.read(4096)
            if d:
                t = d.decode('latin1'); buf += t; self._log(t)
            if until and until in buf: break
            if time.time()-t0 > quiet_after and prompt and prompt in buf[len(c):]:
                break
        return buf
    def ctrlc_flood(self, secs, want):
        """Flood Ctrl+C and watch for `want` in the stream (e.g. 'miniboot#')."""
        self.s.timeout = 0.02; self.s.reset_input_buffer()
        buf = ''; got = False; end = time.time()+secs
        while time.time() < end:
            self.s.write(b'\x03')
            d = self.s.read(4096)
            if d:
                t = d.decode('latin1'); buf += t; self._log(t)
            if want in buf[-400:]:
                got = True
                for _ in range(3): self.s.write(b'\r'); time.sleep(0.05)
                break
            time.sleep(0.02)
        self.s.timeout = 0.1
        return got, buf
    def abort_tftp(self):
        """Ctrl+C a stuck in-box tftp back to the prompt."""
        self.s.timeout = 0.02
        for _ in range(60): self.s.write(b'\x03'); time.sleep(0.03)
        self.s.write(b'\r'); time.sleep(0.5)
        self.s.timeout = 0.1; self.s.read(8192)


# =========================================================================
# XMODEM sender (128-byte blocks + CRC16) for miniboot `loadx <addr> <len>`
# =========================================================================
def crc16(b):
    crc = 0
    for ch in b:
        crc ^= ch << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xffff if crc & 0x8000 else (crc << 1) & 0xffff
    return crc

def xmodem_send(ser, data):
    # wait for the receiver's start char (C = CRC mode, or NAK = checksum)
    start = time.time(); crcmode = True; kick = None
    while time.time()-start < 12:
        b = ser.read(1)
        if not b: continue
        if b[0] == CRC: crcmode = True; kick = CRC; break
        if b[0] == NAK: crcmode = False; kick = NAK; break
    if kick is None:
        raise RuntimeError("XMODEM: receiver never sent C/NAK (loadx not ready?)")
    pos = 0; blk = 1; total = len(data); t0 = time.time()
    # Wait generously for each ACK: the box ACKs a good block in ~10 ms, so a
    # patient read returns immediately in the common case and only stalls on a
    # slow block. The old 0.1 s timeout made us re-blast the 131-byte packet up
    # to 8 times while the box was still draining the previous one, overflowing
    # its RX FIFO -> CRC error -> NAK storm -> spurious "too many retries".
    old_to = ser.timeout; ser.timeout = 1.0
    try:
        while pos < total:
            chunk = data[pos:pos+128]
            if len(chunk) < 128: chunk = chunk + b'\x1a'*(128-len(chunk))
            hdr = bytes([SOH, blk & 0xff, 0xff-(blk & 0xff)])
            tail = struct.pack('>H', crc16(chunk)) if crcmode else bytes([sum(chunk) & 0xff])
            pkt = hdr+chunk+tail
            for _ in range(16):
                ser.write(pkt); ser.flush(); r = ser.read(1)
                if r and r[0] == ACK: break
                if r and r[0] == CAN: raise RuntimeError("XMODEM: CAN at blk %d" % blk)
                # NAK / timeout / garbage: drop any late ACK or NAK and the box's
                # stale bytes before resending (a resent block is deduped by blk#).
                ser.reset_input_buffer(); time.sleep(0.02)
            else:
                raise RuntimeError("XMODEM: too many retries at blk %d" % blk)
            pos += 128; blk += 1
            # brief pacing: let the box's UART FIFO / loady drain before the
            # next block, which steadies marginal CH341 links mid-transfer.
            time.sleep(0.0015)
    finally:
        ser.timeout = old_to
    # The receiver may take well over the 0.1 s port timeout to ACK the EOT;
    # returning early lets the next command's bytes be swallowed by XMODEM.
    old_to = ser.timeout; ser.timeout = 2.0
    for _ in range(5):
        ser.write(bytes([EOT]))
        r = ser.read(1)
        if r and r[0] == ACK: break
    ser.timeout = old_to
    return time.time()-t0


# =========================================================================
# Bidirectional TFTP server (WRQ=receive for dump, RRQ=send for restore)
# =========================================================================
class Tftp:
    def __init__(self, bind_ip, outdir, logfile=None):
        self.bind = bind_ip; self.outdir = outdir; self.logfile = logfile
        os.makedirs(outdir, exist_ok=True)
        self.payload = b''          # bytes served on any RRQ (set by restore loop)
        self.last_recv = None       # (name, nbytes) of last completed WRQ
        self.last_sent_ok = False
        self._stop = False
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind((bind_ip, 69)); self.srv.settimeout(0.5)
    @staticmethod
    def safe_sendto(sock, data, addr):
        for _ in range(50000):
            try: sock.sendto(data, addr); return
            except OSError as e:
                if getattr(e,'winerror',None) in (10055,10035) or getattr(e,'errno',None) in (10055,10035,55,11):
                    time.sleep(0.0005); continue
                raise
    def _log(self, s): log(self.logfile, s)
    def start(self):
        self.t = threading.Thread(target=self._loop, daemon=True); self.t.start()
    def stop(self):
        self._stop = True
        try: self.srv.close()
        except Exception: pass
    @staticmethod
    def _opts(parts):
        o = {}; i = 2
        while i+1 < len(parts): o[parts[i].lower()] = parts[i+1]; i += 2
        return o
    def _loop(self):
        while not self._stop:
            try: data, cli = self.srv.recvfrom(65535)
            except socket.timeout: continue
            except OSError: break
            op = struct.unpack('!H', data[:2])[0]
            parts = [p.decode('latin1') for p in data[2:].split(b'\x00')]
            fname = os.path.basename(parts[0]); opts = self._opts(parts)
            if op == WRQ: self._recv(cli, fname, opts)
            elif op == RRQ: self._send(cli, fname, opts)
    def _mksock(self):
        ts = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        ts.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ts.bind((self.bind, 0)); ts.settimeout(5); return ts
    def _recv(self, cli, fname, opts):                  # u-boot PUT (dump)
        blksize = int(opts.get('blksize', '512'))
        ts = self._mksock(); f = open(os.path.join(self.outdir, fname), 'wb')
        nbytes = 0
        if opts:
            o = b''
            for k in ('blksize','tsize','timeout'):
                if k in opts: o += k.encode()+b'\x00'+opts[k].encode()+b'\x00'
            self.safe_sendto(ts, struct.pack('!H',OACK)+o, cli)
        else:
            self.safe_sendto(ts, struct.pack('!H',TACK)+struct.pack('!H',0), cli)
        expected = 1; done = False; retries = 0
        while not done:
            try: pkt, _ = ts.recvfrom(blksize+32)
            except socket.timeout:
                retries += 1
                if retries > 6: break
                self.safe_sendto(ts, struct.pack('!H',TACK)+struct.pack('!H',(expected-1)&0xffff), cli); continue
            retries = 0
            if struct.unpack('!H',pkt[:2])[0] != DATA: continue
            blk = struct.unpack('!H',pkt[2:4])[0]; payload = pkt[4:]
            if blk == (expected & 0xffff):
                f.write(payload); nbytes += len(payload)
                self.safe_sendto(ts, struct.pack('!H',TACK)+struct.pack('!H',blk), cli)
                expected += 1
                if len(payload) < blksize: done = True
            else:
                self.safe_sendto(ts, struct.pack('!H',TACK)+struct.pack('!H',blk), cli)
        f.close(); ts.close(); self.last_recv = (fname, nbytes)
    def _send(self, cli, fname, opts):                  # u-boot GET (restore payload, or file from outdir)
        payload = self.payload
        if not payload:                                 # server mode: serve the requested file by name
            try:
                with open(os.path.join(self.outdir, os.path.basename(fname)), 'rb') as f:
                    payload = f.read()
            except OSError:
                payload = b''
        blksize = int(opts.get('blksize', '512'))
        ts = self._mksock(); self.last_sent_ok = False
        # OACK negotiation if the client offered options
        if opts:
            o = b''
            for k in ('blksize','timeout'):
                if k in opts: o += k.encode()+b'\x00'+opts[k].encode()+b'\x00'
            if 'tsize' in opts: o += b'tsize\x00'+str(len(payload)).encode()+b'\x00'
            self.safe_sendto(ts, struct.pack('!H',OACK)+o, cli)
            try:
                pkt,_ = ts.recvfrom(1024)   # expect ACK(0)
            except socket.timeout:
                ts.close(); return
        # send DATA blocks
        total = len(payload); blk = 1; off = 0
        while True:
            seg = payload[off:off+blksize]
            for _ in range(8):
                self.safe_sendto(ts, struct.pack('!H',DATA)+struct.pack('!H',blk & 0xffff)+seg, cli)
                try:
                    pkt,_ = ts.recvfrom(1024)
                except socket.timeout:
                    continue
                if struct.unpack('!H',pkt[:2])[0]==TACK and struct.unpack('!H',pkt[2:4])[0]==(blk & 0xffff):
                    break
            else:
                ts.close(); return
            off += len(seg); blk += 1
            if len(seg) < blksize:   # final (possibly empty) block acked => done
                self.last_sent_ok = True; break
        ts.close()


# =========================================================================
# Network setup on the box
# =========================================================================
def net_setup(box, box_ip, server_ip, gateway, netmask, ethaddr, blksize):
    for c in ("setenv ethaddr %s"%ethaddr, "setenv ipaddr %s"%box_ip,
              "setenv serverip %s"%server_ip, "setenv netmask %s"%netmask,
              "setenv gatewayip %s"%gateway, "setenv tftpblocksize %d"%blksize):
        box.cmd(c, 0.5)
    r = box.cmd("ping %s"%gateway, 5, until="is alive", maxw=8)
    return "is alive" in r


# =========================================================================
# Subcommands
# =========================================================================
def do_catch(a):
    box = Box(a.port, a.baud, a.log)
    print("Power-cycle the box NOW - flooding Ctrl+C for %ss ..."%a.secs, flush=True)
    got,_ = box.ctrlc_flood(a.secs, 'miniboot#')
    print("miniboot reached:", got, flush=True); box.close()
    sys.exit(0 if got else 1)

def do_bootstrap(a):
    data = open(a.fastboot,'rb').read()
    box = Box(a.port, a.baud, a.log)
    print("Sending %s (%d bytes) via XMODEM to 0x%x ..."%(a.fastboot,len(data),LOAD_ADDR), flush=True)
    # XMODEM over this CH341 link sometimes dies mid-transfer (the box's loadx
    # cancels on a corrupted block). Rather than fall through to the stock boot
    # and need a power-cycle, abort loadx, grab miniboot# again with a short
    # Ctrl+C flood, and retry the whole transfer in place.
    tries = int(getattr(a, 'xmodem_tries', 6) or 6)
    dur = None
    for attempt in range(1, tries+1):
        box.s.write(bytes([CAN,CAN,CAN])); time.sleep(0.4); box.s.write(b'\r'); time.sleep(0.4); box.s.read(4096)
        box.s.reset_input_buffer()
        box.s.write(('loadx 0x%x 0x%x\r'%(LOAD_ADDR,len(data))).encode())
        try:
            dur = xmodem_send(box.s, data); break
        except RuntimeError as e:
            print("  XMODEM attempt %d/%d failed: %s"%(attempt,tries,e), flush=True)
            if attempt == tries: box.close(); raise
            # Cancel the box's half-done loadx and return to a CLEAN prompt:
            # 10x CAN aborts the xmodem receiver, then drain everything the box
            # spews (partial data echo, error text) for ~1.5 s so the next
            # loadx's 'C' is not mistaken for a stale byte, then confirm #.
            box.s.write(bytes([CAN]*10)); box.s.flush(); time.sleep(0.5)
            box.s.write(b'\r'); time.sleep(0.3)
            t_end = time.time()+1.5; box.s.timeout = 0.1
            while time.time() < t_end: box.s.read(8192)
            got,_ = box.ctrlc_flood(8, 'miniboot#')
            if not got: print("  (lost miniboot# - retrying loadx anyway)", flush=True)
            box.s.reset_input_buffer(); time.sleep(0.3)
    print("  loaded in %.1fs (attempt %d)"%(dur, attempt), flush=True)
    time.sleep(0.5); box.s.read(8192)
    print("go 0x%x + Ctrl+C flood to reach fastboot# ..."%LOAD_ADDR, flush=True)
    box.s.write(('go 0x%x\r'%LOAD_ADDR).encode()); time.sleep(0.2)
    got,_ = box.ctrlc_flood(a.secs, 'fastboot#')
    print("fastboot# reached:", got, flush=True); box.close()
    sys.exit(0 if got else 1)

def _chunks(start, total, cstep):
    b = start
    while b < total:
        yield b, min(cstep, total-b)
        b += cstep

def do_dump(a):
    os.makedirs(a.out, exist_ok=True)
    tftp = Tftp(a.server_ip, a.out, a.log); tftp.start()
    box = Box(a.port, a.baud, a.log)
    if not net_setup(box, a.box_ip, a.server_ip, a.gateway, a.netmask, a.ethaddr, a.blksize):
        print("WARNING: ping gateway failed - continuing anyway", flush=True)
    if a.blocks:
        s,c = a.blocks; ranges=[(s,c)]
    else:
        ranges = list(_chunks(a.start, a.total, a.chunk))
    t_all = time.time(); i0 = a.start//a.chunk
    for n,(blk,cnt) in enumerate(ranges):
        idx = blk//a.chunk if not a.blocks else n
        fn = "part_%04d.bin"%idx; nbytes = cnt*BLOCK; ok=False
        for attempt in range(3):
            r = box.cmd("mmc read 0 0x%x 0x%x 0x%x"%(BUF_ADDR,blk,cnt), 2, until="read: OK", maxw=30)
            if "read: OK" not in r:
                box.abort_tftp(); continue
            r = box.cmd("tftp 0x%x %s 0x%x"%(BUF_ADDR,fn,nbytes), 3, until="upload ok", maxw=240)
            if "upload ok" in r and tftp.last_recv and tftp.last_recv[1]==nbytes:
                ok=True; break
            box.abort_tftp()
        if not ok:
            print("FAILED chunk blk=0x%x - stopping"%blk, flush=True); box.close(); tftp.stop(); sys.exit(2)
        el=time.time()-t_all
        print("ok %s blk=0x%x bytes=%d (%.0fs)"%(fn,blk,nbytes,el), flush=True)
    box.close(); tftp.stop()
    print("DUMP DONE -> %s"%a.out, flush=True)

def do_restore(a):
    img = open(a.image,'rb'); img.seek(0,2); isz=img.tell()
    serve = os.path.join(os.path.dirname(os.path.abspath(a.image)) or '.', '_restore_serve')
    tftp = Tftp(a.server_ip, serve, a.log); tftp.start()
    box = Box(a.port, a.baud, a.log)
    if not net_setup(box, a.box_ip, a.server_ip, a.gateway, a.netmask, a.ethaddr, a.blksize):
        print("WARNING: ping gateway failed - continuing anyway", flush=True)
    if a.blocks:
        s,c = a.blocks; ranges=[(s,c)]
    else:
        ranges = list(_chunks(a.start, a.total, a.chunk))
    protected=0; written=0
    for blk,cnt in ranges:
        end = blk+cnt
        if blk < PROTECT_END_BLOCK and not a.allow_bootloader:
            # skip (or clip) any range overlapping the protected bootloader region
            if end <= PROTECT_END_BLOCK:
                print("SKIP protected blk=0x%x cnt=0x%x (bootloader region)"%(blk,cnt), flush=True)
                protected+=1; continue
            new_blk = PROTECT_END_BLOCK; cnt = end-new_blk; blk = new_blk
            print("CLIP protected head -> blk=0x%x cnt=0x%x"%(blk,cnt), flush=True)
        off = blk*BLOCK; nbytes = cnt*BLOCK
        if off+nbytes > isz:
            print("ERROR: range past image end (blk=0x%x)"%blk, flush=True); break
        img.seek(off); tftp.payload = img.read(nbytes)
        ok=False
        for attempt in range(3):
            box.cmd("tftp 0x%x restore.bin"%BUF_ADDR, 3, until="Bytes transferred", maxw=240)
            if not tftp.last_sent_ok: box.abort_tftp(); continue
            # this U-Boot answers "N blocks written: OK"
            r = box.cmd("mmc write 0 0x%x 0x%x 0x%x"%(BUF_ADDR,blk,cnt), 2, until="written: OK", maxw=60)
            if "written: OK" in r: ok=True; break
            box.abort_tftp()
        if not ok:
            print("FAILED write blk=0x%x - stopping"%blk, flush=True); break
        written+=1
        print("wrote blk=0x%x cnt=0x%x bytes=%d"%(blk,cnt,nbytes), flush=True)
    box.close(); tftp.stop(); img.close()
    print("RESTORE DONE: %d chunks written, %d protected chunks skipped"%(written,protected), flush=True)

def do_kboot(a):
    """Hướng 1 RAM boot: from fastboot#, tftp blob/bl31/Image and `go` stage1,
    then stream the console (and optionally type commands into the shell)."""
    files = [('blob.bin', 0x02000000), ('bl31.bin', 0x02001000), ('Image', 0x08000000)]
    for n,_ in files:
        if not os.path.isfile(os.path.join(a.dir, n)): sys.exit("missing %s in %s" % (n, a.dir))
    tftp = Tftp(a.server_ip, a.dir, a.log); tftp.start()
    box = Box(a.port, a.baud, a.log)
    # Never send a bare CR at fastboot#: U-Boot repeats the previous command.
    box.abort_tftp()
    box.s.write(b'\x03'); time.sleep(0.5); r = box.s.read(4096).decode('latin1')
    if 'fastboot#' not in r:
        box.close(); tftp.stop()
        sys.exit("box is not at fastboot# (got %r) - power-cycle, catch, bootstrap first" % r[-200:])
    if not net_setup(box, a.box_ip, a.server_ip, a.gateway, a.netmask, a.ethaddr, a.blksize):
        print("warning: gateway ping failed, trying tftp anyway", flush=True)
    for n, addr in files:   # blob before bl31: the blob's BL31 slot is zero
        r = box.cmd('tftp 0x%x %s' % (addr, n), 2, until='Bytes transferred', maxw=120)
        if 'Bytes transferred' not in r:
            box.abort_tftp(); box.close(); tftp.stop()
            sys.exit("tftp %s failed:\n%s" % (n, r[-400:]))
        time.sleep(0.5); box.s.read(4096)
        print("loaded %s @0x%x" % (n, addr), flush=True)
    tftp.stop()
    box.s.reset_input_buffer()
    box.s.write(b'go 0x02000000\r'); log(a.log, '\n>> go 0x02000000\n')
    buf = ''; t0 = time.time(); pending = list(a.cmd or []); shell = False
    while time.time() - t0 < a.watch:
        d = box.s.read(4096)
        if d:
            t = d.decode('latin1', 'replace'); buf += t; log(a.log, t)
            sys.stdout.write(t); sys.stdout.flush()
        if not shell and '=== shell on ttyAMA0' in buf:
            shell = True; time.sleep(1.5)
        if shell and pending and not d:
            c = pending.pop(0); box.s.write((c + '\r').encode()); time.sleep(0.3)
    box.close()
    booted = shell or 'flp1h188 login:' in buf   # p24 rootfs: login instead of shell
    print("\n[kboot] booted: %s" % booted, flush=True)
    sys.exit(0 if booted else 1)

def do_server(a):
    tftp = Tftp(a.server_ip, a.out, a.log); tftp.start()
    print("TFTP server on %s:69 outdir=%s  (Ctrl+C to stop)"%(a.server_ip,a.out), flush=True)
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        tftp.stop()


# =========================================================================
def blockspec(s):
    a,b = s.split(':'); return (int(a,0), int(b,0))

def main():
    p = argparse.ArgumentParser(description="Hi3798MV200 CA-box eMMC dump/restore over UART")
    p.add_argument('--port', default='COM7'); p.add_argument('--baud', type=int, default=115200)
    p.add_argument('--log', default=None, help="append live transcript to this file")
    p.add_argument('--box-ip', default='192.168.2.10'); p.add_argument('--server-ip', default='192.168.2.6')
    p.add_argument('--gateway', default='192.168.2.1'); p.add_argument('--netmask', default='255.255.255.0')
    p.add_argument('--ethaddr', default='02:11:22:33:44:55'); p.add_argument('--blksize', type=int, default=1468)
    p.add_argument('--total', type=int, default=TOTAL_BLOCKS); p.add_argument('--chunk', type=int, default=CHUNK_BLOCKS)
    p.add_argument('--start', type=int, default=0, help="start block (resume)")
    p.add_argument('--blocks', type=blockspec, default=None, help="single range START:COUNT (hex ok, e.g. 0x92000:0x20000)")
    sub = p.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('catch'); c.add_argument('--secs', type=float, default=90); c.set_defaults(fn=do_catch)
    c = sub.add_parser('bootstrap'); c.add_argument('--fastboot', required=True); c.add_argument('--secs', type=float, default=10); c.set_defaults(fn=do_bootstrap)
    c = sub.add_parser('dump'); c.add_argument('--out', default='./emmc_dump'); c.set_defaults(fn=do_dump)
    c = sub.add_parser('restore'); c.add_argument('--image', required=True)
    c.add_argument('--allow-bootloader', action='store_true', help="DANGER: permit writing blocks [0,%d)"%PROTECT_END_BLOCK)
    c.add_argument('--i-understand-brick-risk', dest='ack', action='store_true')
    c.set_defaults(fn=do_restore)
    c = sub.add_parser('server'); c.add_argument('--out', default='./emmc_dump'); c.set_defaults(fn=do_server)
    c = sub.add_parser('kboot', help="RAM-boot stage1+BL31+kernel from fastboot# (no flash writes)")
    c.add_argument('--dir', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'boot', 'build'))
    c.add_argument('--watch', type=float, default=90, help="seconds to stream the console after go")
    c.add_argument('--cmd', action='append', help="shell command to type once the initramfs shell is up (repeatable)")
    c.set_defaults(fn=do_kboot)
    a = p.parse_args()
    if a.cmd=='restore' and a.allow_bootloader and not a.ack:
        p.error("--allow-bootloader also requires --i-understand-brick-risk")
    a.fn(a)

if __name__ == '__main__':
    main()
