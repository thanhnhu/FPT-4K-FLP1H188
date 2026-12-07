"""XMODEM sender for miniboot 'loadx <addr>'. Sends a file to the box.
Usage: python xsend.py <hexaddr> <file> [--128]
Box is receiver (sends 'C' or NAK); we send SOH/STX blocks with CRC16.
"""
import serial, sys, time

addr=sys.argv[1]; path=sys.argv[2]
use128 = '--128' in sys.argv
LOG=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\session_live.log"
def log(s):
    try:
        open(LOG,'a',encoding='utf-8',errors='replace').write(s)
    except: pass

SOH=0x01; STX=0x02; EOT=0x04; ACK=0x06; NAK=0x15; CAN=0x18; C=0x43
data=open(path,'rb').read()
s=serial.Serial('COM7',115200,timeout=1)

def crc16(b):
    crc=0
    for ch in b:
        crc^=ch<<8
        for _ in range(8):
            crc=((crc<<1)^0x1021)&0xffff if crc&0x8000 else (crc<<1)&0xffff
    return crc

s.write(bytes([CAN,CAN,CAN])); time.sleep(0.4); s.write(b'\r'); time.sleep(0.4); s.read(3000)
s.reset_input_buffer()
log("\n>> loadx %s 0x%x  (sending %s, %d bytes)\n"%(addr,len(data),path,len(data)))
s.write(('loadx %s 0x%x\r'%(addr,len(data))).encode())
# wait for start char from receiver
start=time.time(); crcmode=True; kick=None
while time.time()-start<12:
    b=s.read(1)
    if not b: continue
    if b[0]==C: crcmode=True; kick=C; break
    if b[0]==NAK: crcmode=False; kick=NAK; break
if kick is None:
    print("NO_START (receiver didn't send C/NAK)");
    log("[xsend] no start char\n"); s.close(); sys.exit(1)

blocksz = 128 if use128 else 1024
pos=0; blk=1; total=len(data)
t0=time.time()
while pos<total:
    chunk=data[pos:pos+blocksz]
    if len(chunk)<blocksz:
        chunk=chunk+b'\x1a'*(blocksz-len(chunk))
    hdr = bytes([SOH if blocksz==128 else STX, blk&0xff, 0xff-(blk&0xff)])
    if crcmode:
        cc=crc16(chunk); tail=bytes([cc>>8, cc&0xff])
    else:
        tail=bytes([sum(chunk)&0xff])
    pkt=hdr+chunk+tail
    for attempt in range(8):
        s.write(pkt)
        r=s.read(1)
        if r and r[0]==ACK: break
        if r and r[0]==CAN: print("CAN at blk",blk); s.close(); sys.exit(1)
        # NAK or timeout -> retransmit
    else:
        print("too many retries at blk",blk); log("[xsend] retries fail blk %d\n"%blk); s.close(); sys.exit(1)
    pos+=blocksz; blk=(blk+1)&0xff if False else blk+1
# EOT
for _ in range(5):
    s.write(bytes([EOT]))
    r=s.read(1)
    if r and r[0]==ACK: break
dur=time.time()-t0
print("SENT ok bytes=%d dur=%.1fs rate=%.0fB/s blocksz=%d"%(total,dur,total/max(dur,0.01),blocksz))
log("[xsend] done %d bytes %.1fs\n"%(total,dur))
# read any trailing output
time.sleep(0.5); tail=s.read(2000)
if tail:
    try: print("tail:",tail.decode('latin1')[-200:])
    except: pass
s.close()
