# FPT 4K FLP1H188 (HiSilicon Hi3798MV200) — Dump & Research

Quá trình **dump toàn bộ eMMC** của box FPT 4K model **FLP1H188** (chip HiSilicon
**Hi3798MV200** bản **CA** — secure boot khóa OTP) chỉ qua cổng **UART**, hoàn toàn
**không ghi/không brick**, cùng bộ công cụ dump/restore và phân tích nội dung.

> 📌 **Đang làm tới đâu & cách tiếp tục (phiên mới đọc trước):** [`PROGRESS.md`](PROGRESS.md).

> ⚠️ **An toàn:** box này là bản **CA (secure boot đã fuse OTP)**. Ghi đè nhầm
> bootloader = **hard-brick không cứu được bằng phần mềm**. Đọc kỹ mục
> [Rủi ro brick & khôi phục](#rủi-ro-brick--khôi-phục) trước khi `restore`.

---

## 1. Phần cứng

| Thành phần | Chi tiết |
|---|---|
| Model | FPT 4K **FLP1H188** |
| SoC | HiSilicon **Hi3798MV200** (`Hi3798MRBCV201MD200`), bản **CA** — secure boot/ADVCA |
| RAM | 1 GB DDR3-1866 (board type **mv2dma**) |
| eMMC | Samsung **KLM8G1GETF-B041** (eMMC 5.1) — user area **15,269,888 × 512B = 7,818,182,656 B (7.28 GiB)** |
| Kết nối | UART TTL 3.3V @ **115200 8N1**, + LAN để chuyển dữ liệu |
| Định danh | Serial `FM025xxxxx`, MAC `CC:ED:DC:xx:xx:xx`, SDK `2.1.1746` |

---

## 2. Bài toán & ràng buộc

Box khi bật dừng ở prompt bootloader `miniboot#` (đã có log phân vùng qua UART).
Mục tiêu: **dump nguyên khối eMMC** để backup/nghiên cứu, **không được ghi** lên eMMC
(không thể khôi phục nếu brick trên box CA khóa OTP).

Các con đường bị chặn (và **lý do** không dùng được):

| Cách | Vì sao KHÔNG dùng được |
|---|---|
| HiBurn/HiTool nạp qua UART/USB | Bootrom bản CA **khóa OTP**, từ chối serial download → "Failed to send type frame" |
| `bootm` chạy kernel/image tự tạo | Secure boot ép chữ ký ADVCA → "**Not hisilicon ADVCA image**" |
| Đọc `/etc/passwd`, `/etc/shadow` để lấy login | Rootfs OS nằm trong **initramfs kernel đã mã hóa/ký**, không có bản plaintext |
| `mmc rescan` trong u-boot | **Treo** controller mmc (CMD8 EXT_CSD timeout) — tuyệt đối tránh |

Con đường **duy nhất** chạy được code không-ký: lệnh **`go <addr>`** của miniboot — nhảy
vào code đã nạp sẵn trong RAM, **không kiểm chữ ký, không ghi flash**.

---

## 3. Giải pháp (và vì sao chọn từng bước)

```
power-on ──(flood Ctrl+C)──▶ miniboot#  (bootloader ký gốc, bootdelay=0 nên phải "bắt")
     │
     │ loadx 0x1000000 <len>  +  XMODEM-128  (nạp full U-Boot vào RAM)
     ▼
   go 0x1000000  +  flood Ctrl+C
     │
     ▼
 fastboot#  (U-Boot cộng đồng: có mmc + tftp + net)
     │
     │  vòng lặp 64MB:  mmc read 0 <buf> <blk> <cnt>   →   tftp <buf> part.bin <bytes>
     ▼
   PC (TFTP server)  ──▶  emmc_full.img (nối 117 khúc)
```

**Lý do từng lựa chọn:**

1. **Bắt `miniboot#` bằng cách flood Ctrl+C lúc bật nguồn** — `bootdelay=0` nên box tự
   boot thẳng vào Linux; phải spam Ctrl+C ngay khi cấp điện mới dừng được ở bootloader.
2. **Nạp một U-Boot "xịn" vào RAM rồi `go`** thay vì cố dùng miniboot — miniboot thiếu
   `tftp`/`net`/`ping`, và `go` là lối chạy code **không ký** duy nhất → không đụng chữ ký,
   không ghi flash ⇒ **không thể brick** ở bước này.
3. **Dùng `fastboot-hi3798mv2dma-64.bin`** (U-Boot "Fastboot 3.3.0", từ pack *TTL-hi3798mv200-64*)
   — biến thể **`dma` = DDR3-1866/1GB**, khớp đúng RAM của box này (bảng DDR ở offset `0x4a0`).
   Các biến thể `dmb..dmp` là RAM khác (DDR4/2GB…) nên **không copy** vào repo này.
4. **XMODEM 128-byte (SOH)** — `loadx` của box **từ chối** block 1K (STX); và `loadx` bắt buộc
   có cả `<addr>` lẫn `<len>`.
5. **`mmc read` + `tftp` upload theo khúc 64MB** — nhanh (~0.85 MB/s qua Wi-Fi), có thể
   resume từng khúc nếu lỗi; chỉ **đọc**, không bao giờ `mmc write` khi dump.
6. **Không bao giờ `mmc rescan`** — U-Boot mới đọc được card ngay, còn `rescan` làm treo mmc.

**Các "bẫy" đã gặp & cách xử lý** (ghi lại để khỏi dẫm lại):

- **HEX vs DEC:** U-Boot này parse block/count của `mmc` theo **HEX**; miniboot theo **DEC**.
- **Dung lượng:** tự dò bằng `mmc read` ra số rác (đọc vòng), nên lấy **15,269,888 block**
  theo EXT_CSD của Linux làm chuẩn.
- **TFTP server Windows crash `WinError 10055`** (WSAENOBUFS) sau vài triệu gói ACK UDP →
  bọc mọi `sendto` trong vòng retry (xem `safe_sendto`).
- **Box kẹt tftp khi script dừng giữa chừng** → **Ctrl+C** cho box bỏ tftp, quay lại `fastboot#`,
  rồi **resume từ khúc dang dở**.

Tham khảo nền tảng (rất giá trị cho dòng Hi3798MV200):
**https://github.com/shengshimeiyan/ec6109u-histb-research**

---

## 4. Bộ công cụ

### `tools/fptbox.py` — front-end menu cho mọi thao tác (khuyến nghị)

```bash
python tools/fptbox.py              # menu tiếng Việt
python tools/fptbox.py emmc-boot --auto   # tự reboot box -> miniboot -> boot chuỗi mainline từ eMMC (~15 s)
```
Gồm: dừng ở miniboot (tự reboot từ xa: `reset` / telnet / SysRq), vào fastboot, dump/restore
theo phân vùng, nạp ROM vào RAM (tftp) hoặc vào eMMC (`Reserved`, có xác minh), boot từ eMMC,
dò lệnh miniboot, shell telnet. Chi tiết: [`PROGRESS.md`](PROGRESS.md) mục "Tool chính".
Dùng lại các hàm của `emmctool.py` bên dưới.

### `tools/emmctool.py` — CLI hợp nhất (khuyến nghị dùng cái này)

Tự chứa: serial + XMODEM + **TFTP server 2 chiều** (nhận cho `dump`, gửi cho `restore`) +
**khóa an toàn chặn ghi vùng bootloader**. Cần `pyserial` và một đường LAN giữa box ↔ PC.

```bash
# 1) Bật nguồn box rồi bắt miniboot
python emmctool.py --port COM7 catch

# 2) Nạp U-Boot vào RAM và vào fastboot#
python emmctool.py --port COM7 bootstrap --fastboot ../firmware/fastboot-hi3798mv2dma-64.bin

# 3a) Dump toàn bộ (tự chạy TFTP server, ~2–2.5h)
python emmctool.py --port COM7 --server-ip 192.168.2.6 --box-ip 192.168.2.10 \
       dump --out ./emmc_dump
#     (nối các khúc: cat part_0000.bin .. part_0116.bin > emmc_full.img)

# 3b) Dump 1 khúc / resume từ block:  --blocks START:COUNT (hex ok) hoặc --start
python emmctool.py --port COM7 dump --out ./emmc_dump --start 6291456

# 4) RESTORE (an toàn: tự BỎ QUA vùng bootloader blocks [0, 339968))
python emmctool.py --port COM7 restore --image ./emmc_dump/emmc_full.img

# 4b) Restore chỉ 1 partition (vd 'browser' @ 294MB=blk 0x93000, 480MB=0xF0000 blocks):
python emmctool.py --port COM7 restore --image emmc_full.img --blocks 0x93000:0xF0000
```

Tham số mạng mặc định: box `192.168.2.10`, server/PC `192.168.2.6`, gateway `192.168.2.1`.
Đổi bằng `--box-ip/--server-ip/--gateway/--netmask`.

### `tools/legacy/` — các script gốc dùng trong lần dump này

`drv.py` (serial + log trực tiếp), `xsend.py`/`xrecv.py` (XMODEM), `catch.py`, `abort.py`,
`dump_all.py` (vòng dump), `tftpd.py` (TFTP server đã vá 10055), `verify.py` (kiểm 117 khúc),
`inspect.py` (dò cấu trúc image), `cred_scan.py` (quét khóa/mật khẩu).
*(Giữ nguyên bản gốc để minh bạch; đường dẫn/`COM7` hardcode — `emmctool.py` là bản gọn đã tham số hóa.)*

---

## 5. Kết quả dump

- `emmc_full.img` = **7,818,182,656 B** (đúng 15,269,888 × 512), **117/117 khúc đủ, đúng size**.
- SHA256: `ac0f665df77399156c8745dba49862f9eec4c021dd8c19542075d88266009ebf`
- Kiểm tra cấu trúc: bootloader ký (entropy cao), `loader`/`loaderbak` khớp nhau,
  `kernel`/`kernelbak` có mặt, và **8 phân vùng EXT4 đọc được**.
- Chi tiết phân vùng: [`docs/partition-layout.md`](docs/partition-layout.md).
- Nội dung đáng chú ý / khóa / định danh: [`docs/findings.md`](docs/findings.md).

> Ảnh dump (`emmc_full.img`, thư mục `emmc_dump/`, `parts/`) **không** nằm trong repo
> (xem `.gitignore`) — quá lớn và chứa dữ liệu thiết bị. Chúng ở folder dump cục bộ.

---

## 6. Armbian & chuyện boot

- **Build Armbian cho Hi3798MV200:** được (kernel + rootfs có trong cộng đồng).
- **NHƯNG không flash kiểu box thường được:** secure boot fuse OTP ⇒ không thể nạp
  bootloader/kernel **không ký** lên flash và mong nó boot (không có khóa ký của FPT).
- **Cách chạy an toàn:** boot Armbian **từ RAM/USB mỗi lần** qua U-Boot (nạp bằng `go`),
  **không ghi 1 byte** vào eMMC. Hoặc làm **persistent** bằng mẹo *chainload `go`* từ
  `bootcmd` (ghi kernel/rootfs vào **partition trống**, **không đụng bootloader**).

Lộ trình đề xuất (từ an toàn → rủi ro): có `restore` sẵn → test RAM/USB-boot kernel →
mới tính persistent. Xem thêm [`docs/armbian-notes.md`](docs/armbian-notes.md).

---

## 7. Rủi ro brick & khôi phục

**Nguyên tắc vàng:** *tuyệt đối không ghi đè vùng bootloader* — block `[0, 339968)`
(boot/miniboot, *param, loader, loaderbak, trustedcore). `emmctool.py restore` **mặc định
bỏ qua** vùng này; muốn ghi phải thêm `--allow-bootloader --i-understand-brick-risk`.

| Tình huống | Cứu thế nào |
|---|---|
| **Soft-brick** (rootfs/Linux hỏng, bootloader còn nguyên) | Reach `miniboot#` → `bootstrap` → `emmctool.py restore --image emmc_full.img` (ghi lại từ backup qua tftp + `mmc write`). ✅ Cứu được |
| **Hard-brick** (lỡ ghi hỏng bootloader ký gốc) | Bootrom từ chối chạy **và** OTP khóa download ⇒ **phần mềm bó tay**; chỉ cứu bằng **máy nạp eMMC** (chip-off/ISP) phần cứng |

Vì đã có `emmc_full.img` đầy đủ, **mọi thí nghiệm không-đụng-bootloader đều khôi phục được**.

---

## 8. Cấu trúc repo

```
FPT-4K-FLP1H188/
├─ README.md
├─ .gitignore                      # chặn dump & secrets khỏi git
├─ firmware/
│  └─ fastboot-hi3798mv2dma-64.bin # U-Boot RAM, biến thể DDR3/1GB (đúng box này)
├─ tools/
│  ├─ emmctool.py                  # CLI hợp nhất: catch/bootstrap/dump/restore/server
│  └─ legacy/                      # script gốc của lần dump này
├─ logs/
│  └─ uart_boot_full.log           # log UART đầy đủ lúc boot (phân vùng, bootargs…)
└─ docs/
   ├─ partition-layout.md
   ├─ findings.md
   └─ armbian-notes.md
```

## Ghi công / nguồn tham khảo
- Nghiên cứu Hi3798MV200: https://github.com/shengshimeiyan/ec6109u-histb-research
- Pack U-Boot *TTL-hi3798mv200-64* (các biến thể `fastboot-hi3798mv2dm[a-g,p]-64.bin`).
