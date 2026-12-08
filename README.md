# FPT 4K FLP1H188 (HiSilicon Hi3798MV200) â€” Dump & Research

QuÃ¡ trÃ¬nh **dump toÃ n bá»™ eMMC** cá»§a box FPT 4K model **FLP1H188** (chip HiSilicon
**Hi3798MV200** báº£n **CA** â€” secure boot khÃ³a OTP) chá»‰ qua cá»•ng **UART**, hoÃ n toÃ n
**khÃ´ng ghi/khÃ´ng brick**, cÃ¹ng bá»™ cÃ´ng cá»¥ dump/restore vÃ  phÃ¢n tÃ­ch ná»™i dung.

> ðŸ“Œ **Äang lÃ m tá»›i Ä‘Ã¢u & cÃ¡ch tiáº¿p tá»¥c (phiÃªn má»›i Ä‘á»c trÆ°á»›c):** [`PROGRESS.md`](PROGRESS.md).

> âš ï¸ **An toÃ n:** box nÃ y lÃ  báº£n **CA (secure boot Ä‘Ã£ fuse OTP)**. Ghi Ä‘Ã¨ nháº§m
> bootloader = **hard-brick khÃ´ng cá»©u Ä‘Æ°á»£c báº±ng pháº§n má»m**. Äá»c ká»¹ má»¥c
> [Rá»§i ro brick & khÃ´i phá»¥c](#rá»§i-ro-brick--khÃ´i-phá»¥c) trÆ°á»›c khi `restore`.

---

## 1. Pháº§n cá»©ng

| ThÃ nh pháº§n | Chi tiáº¿t |
|---|---|
| Model | FPT 4K **FLP1H188** |
| SoC | HiSilicon **Hi3798MV200** (`Hi3798MRBCV201MD200`), báº£n **CA** â€” secure boot/ADVCA |
| RAM | 1 GB DDR3-1866 (board type **mv2dma**) |
| eMMC | Samsung **KLM8G1GETF-B041** (eMMC 5.1) â€” user area **15,269,888 Ã— 512B = 7,818,182,656 B (7.28 GiB)** |
| Káº¿t ná»‘i | UART TTL 3.3V @ **115200 8N1**, + LAN Ä‘á»ƒ chuyá»ƒn dá»¯ liá»‡u |
| Äá»‹nh danh | Serial `FM025xxxxx`, MAC `CC:ED:DC:xx:xx:xx`, SDK `2.1.1746` |

---

## 2. BÃ i toÃ¡n & rÃ ng buá»™c

Box khi báº­t dá»«ng á»Ÿ prompt bootloader `miniboot#` (Ä‘Ã£ cÃ³ log phÃ¢n vÃ¹ng qua UART).
Má»¥c tiÃªu: **dump nguyÃªn khá»‘i eMMC** Ä‘á»ƒ backup/nghiÃªn cá»©u, **khÃ´ng Ä‘Æ°á»£c ghi** lÃªn eMMC
(khÃ´ng thá»ƒ khÃ´i phá»¥c náº¿u brick trÃªn box CA khÃ³a OTP).

CÃ¡c con Ä‘Æ°á»ng bá»‹ cháº·n (vÃ  **lÃ½ do** khÃ´ng dÃ¹ng Ä‘Æ°á»£c):

| CÃ¡ch | VÃ¬ sao KHÃ”NG dÃ¹ng Ä‘Æ°á»£c |
|---|---|
| HiBurn/HiTool náº¡p qua UART/USB | Bootrom báº£n CA **khÃ³a OTP**, tá»« chá»‘i serial download â†’ "Failed to send type frame" |
| `bootm` cháº¡y kernel/image tá»± táº¡o | Secure boot Ã©p chá»¯ kÃ½ ADVCA â†’ "**Not hisilicon ADVCA image**" |
| Äá»c `/etc/passwd`, `/etc/shadow` Ä‘á»ƒ láº¥y login | Rootfs OS náº±m trong **initramfs kernel Ä‘Ã£ mÃ£ hÃ³a/kÃ½**, khÃ´ng cÃ³ báº£n plaintext |
| `mmc rescan` trong u-boot | **Treo** controller mmc (CMD8 EXT_CSD timeout) â€” tuyá»‡t Ä‘á»‘i trÃ¡nh |

Con Ä‘Æ°á»ng **duy nháº¥t** cháº¡y Ä‘Æ°á»£c code khÃ´ng-kÃ½: lá»‡nh **`go <addr>`** cá»§a miniboot â€” nháº£y
vÃ o code Ä‘Ã£ náº¡p sáºµn trong RAM, **khÃ´ng kiá»ƒm chá»¯ kÃ½, khÃ´ng ghi flash**.

---

## 3. Giáº£i phÃ¡p (vÃ  vÃ¬ sao chá»n tá»«ng bÆ°á»›c)

```
power-on â”€â”€(flood Ctrl+C)â”€â”€â–¶ miniboot#  (bootloader kÃ½ gá»‘c, bootdelay=0 nÃªn pháº£i "báº¯t")
     â”‚
     â”‚ loadx 0x1000000 <len>  +  XMODEM-128  (náº¡p full U-Boot vÃ o RAM)
     â–¼
   go 0x1000000  +  flood Ctrl+C
     â”‚
     â–¼
 fastboot#  (U-Boot cá»™ng Ä‘á»“ng: cÃ³ mmc + tftp + net)
     â”‚
     â”‚  vÃ²ng láº·p 64MB:  mmc read 0 <buf> <blk> <cnt>   â†’   tftp <buf> part.bin <bytes>
     â–¼
   PC (TFTP server)  â”€â”€â–¶  emmc_full.img (ná»‘i 117 khÃºc)
```

**LÃ½ do tá»«ng lá»±a chá»n:**

1. **Báº¯t `miniboot#` báº±ng cÃ¡ch flood Ctrl+C lÃºc báº­t nguá»“n** â€” `bootdelay=0` nÃªn box tá»±
   boot tháº³ng vÃ o Linux; pháº£i spam Ctrl+C ngay khi cáº¥p Ä‘iá»‡n má»›i dá»«ng Ä‘Æ°á»£c á»Ÿ bootloader.
2. **Náº¡p má»™t U-Boot "xá»‹n" vÃ o RAM rá»“i `go`** thay vÃ¬ cá»‘ dÃ¹ng miniboot â€” miniboot thiáº¿u
   `tftp`/`net`/`ping`, vÃ  `go` lÃ  lá»‘i cháº¡y code **khÃ´ng kÃ½** duy nháº¥t â†’ khÃ´ng Ä‘á»¥ng chá»¯ kÃ½,
   khÃ´ng ghi flash â‡’ **khÃ´ng thá»ƒ brick** á»Ÿ bÆ°á»›c nÃ y.
3. **DÃ¹ng `fastboot-hi3798mv2dma-64.bin`** (U-Boot "Fastboot 3.3.0", tá»« pack *TTL-hi3798mv200-64*)
   â€” biáº¿n thá»ƒ **`dma` = DDR3-1866/1GB**, khá»›p Ä‘Ãºng RAM cá»§a box nÃ y (báº£ng DDR á»Ÿ offset `0x4a0`).
   CÃ¡c biáº¿n thá»ƒ `dmb..dmp` lÃ  RAM khÃ¡c (DDR4/2GBâ€¦) nÃªn **khÃ´ng copy** vÃ o repo nÃ y.
4. **XMODEM 128-byte (SOH)** â€” `loadx` cá»§a box **tá»« chá»‘i** block 1K (STX); vÃ  `loadx` báº¯t buá»™c
   cÃ³ cáº£ `<addr>` láº«n `<len>`.
5. **`mmc read` + `tftp` upload theo khÃºc 64MB** â€” nhanh (~0.85 MB/s qua Wi-Fi), cÃ³ thá»ƒ
   resume tá»«ng khÃºc náº¿u lá»—i; chá»‰ **Ä‘á»c**, khÃ´ng bao giá» `mmc write` khi dump.
6. **KhÃ´ng bao giá» `mmc rescan`** â€” U-Boot má»›i Ä‘á»c Ä‘Æ°á»£c card ngay, cÃ²n `rescan` lÃ m treo mmc.

**CÃ¡c "báº«y" Ä‘Ã£ gáº·p & cÃ¡ch xá»­ lÃ½** (ghi láº¡i Ä‘á»ƒ khá»i dáº«m láº¡i):

- **HEX vs DEC:** U-Boot nÃ y parse block/count cá»§a `mmc` theo **HEX**; miniboot theo **DEC**.
- **Dung lÆ°á»£ng:** tá»± dÃ² báº±ng `mmc read` ra sá»‘ rÃ¡c (Ä‘á»c vÃ²ng), nÃªn láº¥y **15,269,888 block**
  theo EXT_CSD cá»§a Linux lÃ m chuáº©n.
- **TFTP server Windows crash `WinError 10055`** (WSAENOBUFS) sau vÃ i triá»‡u gÃ³i ACK UDP â†’
  bá»c má»i `sendto` trong vÃ²ng retry (xem `safe_sendto`).
- **Box káº¹t tftp khi script dá»«ng giá»¯a chá»«ng** â†’ **Ctrl+C** cho box bá» tftp, quay láº¡i `fastboot#`,
  rá»“i **resume tá»« khÃºc dang dá»Ÿ**.

Tham kháº£o ná»n táº£ng (ráº¥t giÃ¡ trá»‹ cho dÃ²ng Hi3798MV200):
**https://github.com/shengshimeiyan/ec6109u-histb-research**

---

## 4. Bá»™ cÃ´ng cá»¥

### `tools/fptbox.py` â€” front-end menu cho má»i thao tÃ¡c (khuyáº¿n nghá»‹)

```bash
python tools/fptbox.py              # menu tiáº¿ng Viá»‡t
python tools/fptbox.py emmc-boot --auto   # tá»± reboot box -> miniboot -> boot chuá»—i mainline tá»« eMMC (~15 s)
```
Gá»“m: dá»«ng á»Ÿ miniboot (tá»± reboot tá»« xa: `reset` / telnet / SysRq), vÃ o fastboot, dump/restore
theo phÃ¢n vÃ¹ng, náº¡p ROM vÃ o RAM (tftp) hoáº·c vÃ o eMMC (`Reserved`, cÃ³ xÃ¡c minh), boot tá»« eMMC,
dÃ² lá»‡nh miniboot, shell telnet. Chi tiáº¿t: [`PROGRESS.md`](PROGRESS.md) má»¥c "Tool chÃ­nh".
DÃ¹ng láº¡i cÃ¡c hÃ m cá»§a `emmctool.py` bÃªn dÆ°á»›i.

### `tools/emmctool.py` â€” CLI há»£p nháº¥t (khuyáº¿n nghá»‹ dÃ¹ng cÃ¡i nÃ y)

Tá»± chá»©a: serial + XMODEM + **TFTP server 2 chiá»u** (nháº­n cho `dump`, gá»­i cho `restore`) +
**khÃ³a an toÃ n cháº·n ghi vÃ¹ng bootloader**. Cáº§n `pyserial` vÃ  má»™t Ä‘Æ°á»ng LAN giá»¯a box â†” PC.

```bash
# 1) Báº­t nguá»“n box rá»“i báº¯t miniboot
python emmctool.py --port COM7 catch

# 2) Náº¡p U-Boot vÃ o RAM vÃ  vÃ o fastboot#
python emmctool.py --port COM7 bootstrap --fastboot ../firmware/fastboot-hi3798mv2dma-64.bin

# 3a) Dump toÃ n bá»™ (tá»± cháº¡y TFTP server, ~2â€“2.5h)
python emmctool.py --port COM7 --server-ip 192.168.2.6 --box-ip 192.168.2.10 \
       dump --out ./emmc_dump
#     (ná»‘i cÃ¡c khÃºc: cat part_0000.bin .. part_0116.bin > emmc_full.img)

# 3b) Dump 1 khÃºc / resume tá»« block:  --blocks START:COUNT (hex ok) hoáº·c --start
python emmctool.py --port COM7 dump --out ./emmc_dump --start 6291456

# 4) RESTORE (an toÃ n: tá»± Bá»Ž QUA vÃ¹ng bootloader blocks [0, 339968))
python emmctool.py --port COM7 restore --image ./emmc_dump/emmc_full.img

# 4b) Restore chá»‰ 1 partition (vd 'browser' @ 294MB=blk 0x93000, 480MB=0xF0000 blocks):
python emmctool.py --port COM7 restore --image emmc_full.img --blocks 0x93000:0xF0000
```

Tham sá»‘ máº¡ng máº·c Ä‘á»‹nh: box `192.168.2.10`, server/PC `192.168.2.6`, gateway `192.168.2.1`.
Äá»•i báº±ng `--box-ip/--server-ip/--gateway/--netmask`.

### `tools/legacy/` â€” cÃ¡c script gá»‘c dÃ¹ng trong láº§n dump nÃ y

`drv.py` (serial + log trá»±c tiáº¿p), `xsend.py`/`xrecv.py` (XMODEM), `catch.py`, `abort.py`,
`dump_all.py` (vÃ²ng dump), `tftpd.py` (TFTP server Ä‘Ã£ vÃ¡ 10055), `verify.py` (kiá»ƒm 117 khÃºc),
`inspect.py` (dÃ² cáº¥u trÃºc image), `cred_scan.py` (quÃ©t khÃ³a/máº­t kháº©u).
*(Giá»¯ nguyÃªn báº£n gá»‘c Ä‘á»ƒ minh báº¡ch; Ä‘Æ°á»ng dáº«n/`COM7` hardcode â€” `emmctool.py` lÃ  báº£n gá»n Ä‘Ã£ tham sá»‘ hÃ³a.)*

---

## 5. Káº¿t quáº£ dump

- `emmc_full.img` = **7,818,182,656 B** (Ä‘Ãºng 15,269,888 Ã— 512), **117/117 khÃºc Ä‘á»§, Ä‘Ãºng size**.
- SHA256: `ac0f665df77399156c8745dba49862f9eec4c021dd8c19542075d88266009ebf`
- Kiá»ƒm tra cáº¥u trÃºc: bootloader kÃ½ (entropy cao), `loader`/`loaderbak` khá»›p nhau,
  `kernel`/`kernelbak` cÃ³ máº·t, vÃ  **8 phÃ¢n vÃ¹ng EXT4 Ä‘á»c Ä‘Æ°á»£c**.
- Chi tiáº¿t phÃ¢n vÃ¹ng: [`docs/partition-layout.md`](docs/partition-layout.md).
- Ná»™i dung Ä‘Ã¡ng chÃº Ã½ / khÃ³a / Ä‘á»‹nh danh: [`docs/findings.md`](docs/findings.md).

> áº¢nh dump (`emmc_full.img`, thÆ° má»¥c `emmc_dump/`, `parts/`) **khÃ´ng** náº±m trong repo
> (xem `.gitignore`) â€” quÃ¡ lá»›n vÃ  chá»©a dá»¯ liá»‡u thiáº¿t bá»‹. ChÃºng á»Ÿ folder dump cá»¥c bá»™.

---

## 6. Armbian & chuyá»‡n boot

- **Build Armbian cho Hi3798MV200:** Ä‘Æ°á»£c (kernel + rootfs cÃ³ trong cá»™ng Ä‘á»“ng).
- **NHÆ¯NG khÃ´ng flash kiá»ƒu box thÆ°á»ng Ä‘Æ°á»£c:** secure boot fuse OTP â‡’ khÃ´ng thá»ƒ náº¡p
  bootloader/kernel **khÃ´ng kÃ½** lÃªn flash vÃ  mong nÃ³ boot (khÃ´ng cÃ³ khÃ³a kÃ½ cá»§a FPT).
- **CÃ¡ch cháº¡y an toÃ n:** boot Armbian **tá»« RAM/USB má»—i láº§n** qua U-Boot (náº¡p báº±ng `go`),
  **khÃ´ng ghi 1 byte** vÃ o eMMC. Hoáº·c lÃ m **persistent** báº±ng máº¹o *chainload `go`* tá»«
  `bootcmd` (ghi kernel/rootfs vÃ o **partition trá»‘ng**, **khÃ´ng Ä‘á»¥ng bootloader**).

Lá»™ trÃ¬nh Ä‘á» xuáº¥t (tá»« an toÃ n â†’ rá»§i ro): cÃ³ `restore` sáºµn â†’ test RAM/USB-boot kernel â†’
má»›i tÃ­nh persistent. Xem thÃªm [`docs/armbian-notes.md`](docs/armbian-notes.md).

---

## 7. Rá»§i ro brick & khÃ´i phá»¥c

**NguyÃªn táº¯c vÃ ng:** *tuyá»‡t Ä‘á»‘i khÃ´ng ghi Ä‘Ã¨ vÃ¹ng bootloader* â€” block `[0, 339968)`
(boot/miniboot, *param, loader, loaderbak, trustedcore). `emmctool.py restore` **máº·c Ä‘á»‹nh
bá» qua** vÃ¹ng nÃ y; muá»‘n ghi pháº£i thÃªm `--allow-bootloader --i-understand-brick-risk`.

| TÃ¬nh huá»‘ng | Cá»©u tháº¿ nÃ o |
|---|---|
| **Soft-brick** (rootfs/Linux há»ng, bootloader cÃ²n nguyÃªn) | Reach `miniboot#` â†’ `bootstrap` â†’ `emmctool.py restore --image emmc_full.img` (ghi láº¡i tá»« backup qua tftp + `mmc write`). âœ… Cá»©u Ä‘Æ°á»£c |
| **Hard-brick** (lá»¡ ghi há»ng bootloader kÃ½ gá»‘c) | Bootrom tá»« chá»‘i cháº¡y **vÃ ** OTP khÃ³a download â‡’ **pháº§n má»m bÃ³ tay**; chá»‰ cá»©u báº±ng **mÃ¡y náº¡p eMMC** (chip-off/ISP) pháº§n cá»©ng |

VÃ¬ Ä‘Ã£ cÃ³ `emmc_full.img` Ä‘áº§y Ä‘á»§, **má»i thÃ­ nghiá»‡m khÃ´ng-Ä‘á»¥ng-bootloader Ä‘á»u khÃ´i phá»¥c Ä‘Æ°á»£c**.

---

## 8. Cáº¥u trÃºc repo

```
FPT-4K-FLP1H188/
â”œâ”€ README.md
â”œâ”€ .gitignore                      # cháº·n dump & secrets khá»i git
â”œâ”€ firmware/
â”‚  â””â”€ fastboot-hi3798mv2dma-64.bin # U-Boot RAM, biáº¿n thá»ƒ DDR3/1GB (Ä‘Ãºng box nÃ y)
â”œâ”€ tools/
â”‚  â”œâ”€ emmctool.py                  # CLI há»£p nháº¥t: catch/bootstrap/dump/restore/server
â”‚  â””â”€ legacy/                      # script gá»‘c cá»§a láº§n dump nÃ y
â”œâ”€ logs/
â”‚  â””â”€ uart_boot_full.log           # log UART Ä‘áº§y Ä‘á»§ lÃºc boot (phÃ¢n vÃ¹ng, bootargsâ€¦)
â””â”€ docs/
   â”œâ”€ partition-layout.md
   â”œâ”€ findings.md
   â””â”€ armbian-notes.md
```

## Ghi cÃ´ng / nguá»“n tham kháº£o
- NghiÃªn cá»©u Hi3798MV200: https://github.com/shengshimeiyan/ec6109u-histb-research
- Pack U-Boot *TTL-hi3798mv200-64* (cÃ¡c biáº¿n thá»ƒ `fastboot-hi3798mv2dm[a-g,p]-64.bin`).
