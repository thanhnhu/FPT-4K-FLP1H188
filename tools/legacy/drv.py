"""Serial driver with live transcript logging to a shared file the user can watch.
Subcommands:
  python drv.py cmd "<text>" [wait]     send a line, log response
  python drv.py catch [secs]            flood Ctrl+C to catch miniboot, log live
  python drv.py listen [secs]           passive listen, log live
"""
import serial, sys, time, os

PORT='COM7'; BAUD=115200
LOG=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\session_live.log"

def log(s):
    with open(LOG,'a',encoding='utf-8',errors='replace') as f:
        f.write(s)

def logbytes(prefix, b):
    try: t=b.decode('utf-8','replace')
    except: t=repr(b)
    log(t)

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'cmd'
    s=serial.Serial(PORT,BAUD,timeout=0.1)
    if mode=='cmd':
        cmd=sys.argv[2] if len(sys.argv)>2 else ''
        wait=float(sys.argv[3]) if len(sys.argv)>3 else 2.0
        s.reset_input_buffer()
        log("\n>> %s\n"%cmd)
        s.write(cmd.encode()+b'\r')
        end=time.time()+wait; buf=b''
        while time.time()<end:
            d=s.read(4096)
            if d:
                buf+=d; logbytes('',d)
                end=max(end,time.time()+0.6)
        sys.stdout.buffer.write(buf)
    elif mode=='catch':
        secs=float(sys.argv[2]) if len(sys.argv)>2 else 60
        log("\n[CATCH] flooding Ctrl+C %ss - power-cycle box now\n"%secs)
        s.timeout=0.02; s.reset_input_buffer()
        buf=b''; got=False; end=time.time()+secs
        while time.time()<end:
            s.write(b'\x03')
            d=s.read(4096)
            if d: buf+=d; logbytes('',d)
            if b'miniboot#' in buf[-300:]:
                got=True
                for _ in range(3): s.write(b'\r'); time.sleep(0.1);
                break
            time.sleep(0.02)
        log("\n[CATCH] miniboot=%s\n"%got)
        print("MINIBOOT:",got)
    elif mode=='listen':
        secs=float(sys.argv[2]) if len(sys.argv)>2 else 10
        end=time.time()+secs
        while time.time()<end:
            d=s.read(8192)
            if d: logbytes('',d); sys.stdout.buffer.write(d)
    s.close()

main()
