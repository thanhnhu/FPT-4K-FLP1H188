"""Minimal TFTP server for receiving uploads (WRQ) from u-boot `tftp` put.
Writes each uploaded file into OUTDIR. Supports blksize/tsize/timeout options (OACK).
Usage: python tftpd.py <outdir> [bind_ip]
"""
import socket, struct, sys, os, time

OUTDIR=sys.argv[1]
BIND=sys.argv[2] if len(sys.argv)>2 else '0.0.0.0'
os.makedirs(OUTDIR,exist_ok=True)

RRQ,WRQ,DATA,ACK,ERR,OACK=1,2,3,4,5,6

def safe_sendto(sock, data, addr):
    # Windows WSAENOBUFS(10055)/WSAEWOULDBLOCK(10035) under heavy UDP: retry with backoff
    for _ in range(50000):
        try:
            sock.sendto(data, addr); return
        except OSError as e:
            if getattr(e,'winerror',None) in (10055,10035) or getattr(e,'errno',None) in (10055,10035,55,11):
                time.sleep(0.0005); continue
            raise

srv=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
srv.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
srv.bind((BIND,69))
print("TFTP server on %s:69  outdir=%s"%(BIND,OUTDIR),flush=True)

def parse_opts(parts):
    opts={}
    # parts: filename, mode, then opt,val pairs
    i=2
    while i+1<len(parts):
        opts[parts[i].lower()]=parts[i+1]
        i+=2
    return opts

while True:
    try:
        data,cli=srv.recvfrom(65535)
    except Exception as e:
        print("recv err",e,flush=True); continue
    op=struct.unpack('!H',data[:2])[0]
    if op!=WRQ:
        # ignore RRQ/others for now
        continue
    parts=data[2:].split(b'\x00')
    parts=[p.decode('latin1') for p in parts]
    fname=os.path.basename(parts[0])
    opts=parse_opts(parts)
    blksize=int(opts.get('blksize','512'))
    path=os.path.join(OUTDIR,fname)
    # dedicated socket for this transfer
    ts=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    ts.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    ts.bind((BIND,0))
    ts.settimeout(5)
    f=open(path,'wb')
    t0=time.time(); nbytes=0
    # respond
    if opts:
        oack=b''
        for k in ('blksize','tsize','timeout'):
            if k in opts:
                v=opts[k]
                oack+=k.encode()+b'\x00'+v.encode()+b'\x00'
        safe_sendto(ts,struct.pack('!H',OACK)+oack,cli)
    else:
        safe_sendto(ts,struct.pack('!H',ACK)+struct.pack('!H',0),cli)
    expected=1
    done=False
    retries=0
    while not done:
        try:
            pkt,addr=ts.recvfrom(blksize+4+16)
        except socket.timeout:
            retries+=1
            if retries>6: print("TIMEOUT on",fname,"after",nbytes,"bytes",flush=True); break
            # resend last ACK
            safe_sendto(ts,struct.pack('!H',ACK)+struct.pack('!H',(expected-1)&0xffff),cli)
            continue
        retries=0
        o=struct.unpack('!H',pkt[:2])[0]
        if o!=DATA: continue
        blk=struct.unpack('!H',pkt[2:4])[0]
        payload=pkt[4:]
        if blk==(expected&0xffff):
            f.write(payload); nbytes+=len(payload)
            safe_sendto(ts,struct.pack('!H',ACK)+struct.pack('!H',blk),cli)
            expected+=1
            if len(payload)<blksize:
                done=True
        else:
            # duplicate/out-of-order: re-ack previous
            safe_sendto(ts,struct.pack('!H',ACK)+struct.pack('!H',blk),cli)
    f.close(); ts.close()
    dur=time.time()-t0
    print("RECV %s : %d bytes in %.1fs (%.2f MB/s)"%(fname,nbytes,dur,nbytes/max(dur,0.01)/1e6),flush=True)
