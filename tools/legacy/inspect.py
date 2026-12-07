import os
p=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\emmc_dump\emmc_full.img"
f=open(p,'rb')
sz=os.path.getsize(p)
print("size:",sz)

# 1) boot area first 256 bytes
f.seek(0); head=f.read(256)
print("first16:",head[:16].hex())
print("boot ascii sample:",bytes(c if 32<=c<127 else 46 for c in head[:96]).decode())

# 2) nonzero fraction of first 1MB
f.seek(0); b=f.read(1024*1024)
nz=sum(1 for x in b if x)
print("first1MB nonzero %%: %.1f"%(100*nz/len(b)))

M=1024*1024
# known partition offsets (MB) from bootargs layout
parts=[("boot",0,1),("bootargs",1,1),("baseparam",2,4),("pqparam",6,4),("logo",10,4),
       ("deviceinfo",14,4),("softwareinfo",18,4),("loaderdb",22,4),("loaderdbbak",26,4),
       ("loader",30,64),("loaderbak",94,64),("trustedcore",158,8),("kernel",166,64),
       ("kernelbak",230,64),("browser(rootfs)",294,480),("rootfsbak",774,480),
       ("configs",1254,128),("sysflag1",1382,4),("sysflag2",1386,4),("otp_area",1390,4),
       ("Reserved",1394,64),("tango",1458,256),("mnt",1714,512),("download",2226,512),
       ("cadata",2738,8),("trustedcorebak",2746,10),("securestore",2756,20),
       ("data",2776,64),("usrdata",2840,64)]
def sig(off):
    f.seek(off); d=f.read(4096)
    nz=sum(1 for x in d if x)
    # ext4 superblock magic at +0x438 => 0x53EF
    f.seek(off+0x438); m=f.read(2)
    ext4 = m==b'\x53\xef'
    # squashfs magic 'hsqs'
    f.seek(off); first4=f.read(4)
    sq = first4==b'hsqs'
    # android sparse / kernel 'ANDROID!' 'UBI#' gzip 1f8b
    tag=""
    if ext4: tag="EXT4"
    elif sq: tag="SQUASHFS"
    elif first4[:2]==b'\x1f\x8b': tag="GZIP"
    elif first4==b'UBI#': tag="UBI"
    elif first4[:4]==b'\x27\x05\x19\x56': tag="uImage"
    return nz, tag, first4.hex()
print("\n%-18s %-10s %-8s %-6s %s"%("partition","off(MB)","size(MB)","nz/4K","type/first4"))
for name,mb,szmb in parts:
    off=mb*M
    if off>=sz:
        print("%-18s beyond image"%name); continue
    nz,tag,h=sig(off)
    print("%-18s %-10d %-8d %-6d %s %s"%(name,mb,szmb,nz,tag,h))
f.close()
