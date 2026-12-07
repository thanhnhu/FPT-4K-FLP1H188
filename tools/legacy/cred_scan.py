import re, sys
IMG=r"D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\emmc_dump\emmc_full.img"
M=1024*1024
PARTS=[("boot",0,1),("bootargs",1,1),("baseparam",2,4),("pqparam",6,4),("logo",10,4),
 ("deviceinfo",14,4),("softwareinfo",18,4),("loaderdb",22,4),("loaderdbbak",26,4),
 ("loader",30,64),("loaderbak",94,64),("trustedcore",158,8),("kernel",166,64),
 ("kernelbak",230,64),("browser",294,480),("rootfsbak",774,480),("configs",1254,128),
 ("sysflag1",1382,4),("sysflag2",1386,4),("otp_area",1390,4),("Reserved",1394,64),
 ("tango",1458,256),("mnt",1714,512),("download",2226,512),("cadata",2738,8),
 ("trustedcorebak",2746,10),("securestore",2756,20),("data",2776,64),("usrdata",2840,64),
 ("others",2904,99999)]
def pname(off):
    mb=off//M
    for n,s,sz in PARTS:
        if s<=mb<s+sz: return n
    return "?"

# high-value patterns
pats=[
 ("PEM_PRIVKEY", re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----')),
 ("PEM_CERT",    re.compile(rb'-----BEGIN CERTIFICATE-----')),
 ("OPENSSH_KEY", re.compile(rb'-----BEGIN OPENSSH PRIVATE KEY-----')),
 ("SSH_PUB",     re.compile(rb'ssh-(?:rsa|ed25519|dss) [A-Za-z0-9+/]{20,}')),
 ("CRYPT_HASH",  re.compile(rb'\$(?:1|2[aby]|5|6|y)\$[./A-Za-z0-9]{6,}\$?[./A-Za-z0-9]{0,86}')),
 ("SHADOW_LINE", re.compile(rb'[a-zA-Z0-9_]{1,24}:\$(?:1|5|6|y)\$[^\s:]{6,}:')),
 ("ROOT_PLAIN",  re.compile(rb'root:[^:\r\n\x00]{0,20}:0:0:')),
 ("WPA_PSK",     re.compile(rb'(?:psk|wpa_passphrase|wifi[_-]?pass\w*)\s*[=:]\s*[^\r\n\x00]{6,63}', re.I)),
 ("PASSWORD_KV", re.compile(rb'(?:password|passwd|passphrase|pwd)\s*[=:]\s*[^\r\n\x00&"<]{3,64}', re.I)),
 ("TOKEN_KV",    re.compile(rb'(?:api[_-]?key|apikey|secret|token|access[_-]?key|auth[_-]?token)\s*[=:]\s*[A-Za-z0-9._\-]{8,}', re.I)),
 ("USER_KV",     re.compile(rb'(?:username|user|login|account)\s*[=:]\s*[A-Za-z0-9._@\-]{2,40}', re.I)),
]
# noise filter for KV: skip values that are obvious placeholders/empty/paths/urls
NOISE=re.compile(rb'(?i)^(=|:|\s|null|none|false|true|0|1|\{|\$\{|%|/|http|@string|@null|TODO|xxx|<|\*)')

CHUNK=16*M; OVL=4096
seen=set()
out=[]
with open(IMG,'rb') as f:
    pos=0; prev=b''
    while True:
        buf=f.read(CHUNK)
        if not buf: break
        data=prev+buf
        base=pos-len(prev)
        for tag,rx in pats:
            for m in rx.finditer(data):
                off=base+m.start()
                frag=m.group(0)
                # KV noise filter
                if tag in ("PASSWORD_KV","TOKEN_KV","USER_KV","WPA_PSK"):
                    val=re.split(rb'[=:]',frag,1)[-1].strip()
                    if NOISE.match(val) or len(val)<3: continue
                key=(tag,off//16)
                if key in seen: continue
                seen.add(key)
                snip=frag[:120]
                s=''.join(chr(c) if 32<=c<127 else '.' for c in snip)
                out.append((off,tag,pname(off),s))
        prev=data[-OVL:]
        pos+=len(buf)
        print("scanned %d MB\r"%(pos//M),end="",file=sys.stderr,flush=True)
print("\nTOTAL HITS:",len(out),file=sys.stderr)
out.sort()
for off,tag,pn,s in out:
    print("0x%09x %-14s %-13s %s"%(off,tag,pn,s))
