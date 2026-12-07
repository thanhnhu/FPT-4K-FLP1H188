"""Full eMMC dump via Hinas u-boot: mmc read -> tftp upload, chunk by chunk.
u-boot parses block/count/size as HEX.
Usage: python dump_all.py <total_blocks> <chunk_blocks> [start_chunk]
Outputs part_XXXX.bin on the TFTP server (laptop dump dir).
"""
import serial, sys, time

TOTAL=int(sys.argv[1]); CHUNK=int(sys.argv[2])
START=int(sys.argv[3]) if len(sys.argv)>3 else 0
BUF=0x2000000
LOG=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\session_live.log"
def log(s):
    try: open(LOG,'a',encoding='utf-8',errors='replace').write(s)
    except: pass

s=serial.Serial('COM7',115200,timeout=0.3)
def cmd(c,w,until=None,maxw=40):
    s.reset_input_buffer(); s.write((c+'\r').encode())
    buf=""; t0=time.time()
    while time.time()-t0<maxw:
        d=s.read(2000)
        if d: buf+=d.decode('latin1')
        if until and until in buf: break
        if time.time()-t0>w and 'fastboot#' in buf[len(c):]: break
    return buf

# network env + phy up
for c in ["setenv ethaddr 02:11:22:33:44:55","setenv ipaddr 192.168.2.10",
          "setenv serverip 192.168.2.6","setenv netmask 255.255.255.0",
          "setenv gatewayip 192.168.2.1","setenv tftpblocksize 1468"]:
    cmd(c,0.5)
cmd("ping 192.168.2.1",5,until="is alive")

nch=(TOTAL+CHUNK-1)//CHUNK
log("\n==== DUMP START total=%d blocks, chunk=%d, chunks=%d ====\n"%(TOTAL,CHUNK,nch))
print("chunks:",nch,flush=True)
t_all=time.time()
i=START
while i<nch:
    blk=i*CHUNK
    cnt=min(CHUNK, TOTAL-blk)
    nbytes=cnt*512
    fn="part_%04d.bin"%i
    ok=False
    for attempt in range(3):
        r=cmd("mmc read 0 0x%x 0x%x 0x%x"%(BUF,blk,cnt),2,until="read: OK",maxw=30)
        if "read: OK" not in r:
            log("[chunk %d] mmc read FAIL attempt %d: %s\n"%(i,attempt,r[-80:])); continue
        r=cmd("tftp 0x%x %s 0x%x"%(BUF,fn,nbytes),3,until="upload ok",maxw=240)
        if "upload ok" in r:
            ok=True; break
        log("[chunk %d] tftp FAIL attempt %d: %s\n"%(i,attempt,r[-80:]))
    if not ok:
        print("CHUNK %d FAILED after retries, stopping at blk 0x%x"%(i,blk),flush=True)
        log("[chunk %d] GIVE UP\n"%i); break
    el=time.time()-t_all
    done=i+1
    print("chunk %d/%d blk=0x%x bytes=%d  (%.0fs elapsed, ~%.0fmin left)"%(
        done,nch,blk,nbytes,el, (el/done)*(nch-done)/60),flush=True)
    log("[chunk %d/%d] OK %s\n"%(done,nch,fn))
    i+=1
print("DONE up to chunk",i,"of",nch,flush=True)
s.close()
