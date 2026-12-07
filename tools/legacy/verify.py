import os, sys
d=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\emmc_dump"
N=117
FULL=67108864
LAST=33554432
TOTAL_EXPECT=15269888*512  # 7818182656
bad=[]; total=0; missing=[]
for i in range(N):
    fn="part_%04d.bin"%i
    p=os.path.join(d,fn)
    if not os.path.exists(p):
        missing.append(fn); continue
    sz=os.path.getsize(p)
    total+=sz
    exp = LAST if i==N-1 else FULL
    if sz!=exp:
        bad.append((fn,sz,exp))
print("files found:", N-len(missing), "of", N)
print("missing:", missing)
print("wrong size:", bad)
print("total bytes:", total, "expected:", TOTAL_EXPECT, "match:", total==TOTAL_EXPECT)
