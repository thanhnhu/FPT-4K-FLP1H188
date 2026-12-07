"""XMODEM receiver for miniboot 'uploadx <addr> <len>'.
Usage: python xrecv.py <hexaddr> <declen_bytes> <outfile>
Box is the sender; we are the receiver (send 'C' for CRC, ACK each block)."""
import serial, sys, time

addr = sys.argv[1]
declen = int(sys.argv[2], 0)
outf = sys.argv[3]

SOH=0x01; STX=0x02; EOT=0x04; ACK=0x06; NAK=0x15; CAN=0x18; C=0x43

s = serial.Serial('COM7', 115200, timeout=0.5)

def drain():
    s.timeout=0.2
    while s.read(4096): pass
    s.timeout=0.5

# abort any pending xmodem, get clean prompt
s.write(bytes([CAN,CAN,CAN])); time.sleep(0.3)
s.write(b'\r'); time.sleep(0.3); drain()

cmd = ('uploadx %s 0x%x\r' % (addr, declen)).encode()
s.write(cmd)
# wait for the "Send data ... now" banner
t0=time.time(); banner=b''
while time.time()-t0 < 5:
    d=s.read(256)
    if d: banner+=d
    if b'now' in banner or b'xmodem' in banner.lower(): break

def crc16(data):
    crc=0
    for b in data:
        crc ^= b<<8
        for _ in range(8):
            crc = ((crc<<1)^0x1021) & 0xffff if (crc & 0x8000) else (crc<<1)&0xffff
    return crc

data=bytearray()
# kick receiver: send 'C'
mode_crc=True
got_block=False
start=time.time()
# send C until first packet
for _ in range(20):
    s.write(bytes([C]))
    b=s.read(1)
    if b and b[0] in (SOH,STX):
        first=b[0]; break
    if b and b[0]==EOT:
        first=EOT; break
    time.sleep(0.2)
else:
    print("NO_START banner=%r" % banner[-120:]); s.close(); sys.exit(1)

expected=1
cur=first
t_start=time.time()
while True:
    if cur==EOT:
        s.write(bytes([ACK])); break
    if cur in (SOH,STX):
        n=128 if cur==SOH else 1024
        hdr=s.read(2)
        while len(hdr)<2:
            x=s.read(2-len(hdr));
            if not x: break
            hdr+=x
        payload=b''
        need=n+2  # data + crc16
        while len(payload)<need:
            x=s.read(need-len(payload))
            if not x: break
            payload+=x
        if len(hdr)<2 or len(payload)<need:
            s.write(bytes([NAK]))
        else:
            blk=hdr[0]; blkc=hdr[1]; body=payload[:n]; rcrc=(payload[n]<<8)|payload[n+1]
            if (blk+blkc)&0xff==0xff and crc16(body)==rcrc:
                data+=body
                s.write(bytes([ACK]))
            else:
                s.write(bytes([NAK]))
    # next header
    b=s.read(1)
    if not b:
        b=s.read(1)
        if not b:
            s.write(bytes([NAK])); b=s.read(1)
            if not b: print("TIMEOUT got=%d"%len(data)); break
    cur=b[0]
    if cur==CAN: print("CANCELLED"); break

dur=time.time()-t_start
out=bytes(data[:declen])
open(outf,'wb').write(out)
print("OK bytes=%d dur=%.1fs rate=%.0fB/s -> %s" % (len(out), dur, len(out)/max(dur,0.01), outf))
s.close()
