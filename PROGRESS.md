# PROGRESS / HANDOFF — FPT 4K FLP1H188 (Hi3798MV200)

> File bàn giao để **phiên làm việc mới** nắm ngay: đã làm gì, đang ở đâu, tiếp tục thế nào.
> Cập nhật lần cuối: **2026-12-08**. Đọc kèm: [`README.md`](README.md),
> [`boot/README.md`](boot/README.md), [`docs/`](docs/).

---

## TL;DR trạng thái
| Hạng mục | Trạng thái |
|---|---|
| Dump eMMC đầy đủ (7.28 GiB) | ✅ Xong, verified (SHA256), là **lưới an toàn chống brick** |
| Soi khóa/mật khẩu | ✅ Xong (không có login plaintext; secrets để local, ngoài git) |
| Repo + tooling (`emmctool.py` dump/restore) | ✅ Xong |
| **Hướng 1 — Vòng 1: stage1 → TF-A BL31 (RAM)** | ✅ **PASS trên phần cứng** (2026-12-08) |
| **Hướng 1 — Vòng 2: kernel → shell** | ⏳ **CHƯA LÀM** (chỗ cần tiếp tục) |

**Mục tiêu đang theo đuổi:** chạy mainline Linux/Armbian trên box qua chuỗi **histb-mainline**
nạp hoàn toàn qua RAM (`go` từ `fastboot#`), **không ghi flash** → tắt/bật là về ROM gốc.

---

## ⚠️ An toàn (đọc trước khi đụng box)
- Box là **Hi3798MV200 CA** (secure boot fuse OTP). **Ghi hỏng bootloader = hard-brick không cứu
  được bằng phần mềm.** TUYỆT ĐỐI không `mmc write` vào block `[0, 0x53000)` (boot/loader/
  loaderbak/trustedcore). `emmctool.py restore` đã khóa vùng này theo mặc định.
- Mọi việc Hướng 1 đều **RAM-only** (`go`, không `saveenv`, không `mmc write`) ⇒ an toàn.
- Lỡ hỏng gì (vùng non-bootloader): khôi phục bằng `emmctool.py restore --image emmc_full.img`.
- Dump gốc: `D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\emmc_dump\emmc_full.img`
  (ngoài repo). SHA256 `ac0f665df77399156c8745dba49862f9eec4c021dd8c19542075d88266009ebf`.

---

## Trạng thái BOX hiện tại
Sau vòng 1, box **kẹt sau BL31** (đã nhảy BL33=0x08000000 rỗng). Vô hại (RAM).
**Để dùng lại: rút điện, cắm lại, rồi bắt `fastboot#`** (xem bước dưới).

---

## Cách trở lại `fastboot#` (bắt đầu mọi vòng test)
UART = **COM7 @ 115200**. Server/laptop Wi-Fi = **192.168.2.6**, box = **192.168.2.10**.
1. Chạy bắt miniboot rồi cắm điện: `python tools/emmctool.py catch`  (flood Ctrl+C)
2. Nạp U-Boot cộng đồng vào RAM:
   `python tools/emmctool.py bootstrap --fastboot firmware/fastboot-hi3798mv2dma-64.bin`
   → tới dấu nhắc `fastboot#`.
   *(Lưu ý: suốt phiên vừa rồi box **không hề reboot**, vẫn ở `fastboot#` sẵn — nếu còn vậy thì
   bỏ qua bước 1–2.)*

---

## ✅ Vòng 1 ĐÃ LÀM (để khỏi làm lại)
Build (trong WSL Debian) + chạy thật, cho ra:
```
go 0x02000000 → [T1] hi3798mv200h stage1 entered in ARM state
              → [T1.8] REG_CPU_RST secondaries held = 0x01C1EE00
              → [T1.2] RVBAR/AARCH_MODE written → [T1.5] wfi
              → NOTICE: BL31: v2.15.0(release)     ← TF-A chạy = PASS
```
Kết luận: chuỗi `go→stage1→BL31` chạy trên box ta; **địa chỉ chip header `hi3798mv200h`
(RVBAR 0xf8a80034 / AARCH_MODE 0xf8a80030 / CPU_RST 0xf8a22050) ĐÚNG cho MV200 của ta** —
không cần sửa. Chi tiết + cách chạy lại vòng 1: [`boot/README.md`](boot/README.md).

Artifacts (gitignored, tái tạo được) ở `boot/build/`: `blob.bin` (91729B), `bl31.bin` (20484B),
`mv200-test.dtb`, `ec6109u-embedded.dtb` (DTB trích từ kernel EC6109U, 17KB — có thể tái dùng).

---

## ⏳ VÒNG 2 — việc tiếp theo (kernel → shell)
Mục tiêu: nạp `tftp 0x08000000 Image` (kernel arm64 + initramfs) trước `go` → lên console
ttyAMA0 rồi shell. Deploy: `blob.bin→0x02000000`, `bl31.bin→0x02001000`, `Image→0x08000000`,
`go 0x02000000`.

**Chưa có kernel.** Hai cách (đã khảo sát):
1. **Build từ source (khuyến nghị):** fork `histb-mainline/linux` **rỗng** (không dùng được) →
   phải tải mainline Linux đúng base rồi áp **130 patch** `histb-mainline/patches` (đã clone ở
   `third_party`? không — xem WSL `~/hb/patches`), merge config bằng `~/hb/lcfg/merge-layers.sh`
   (+ `fetch-debian-config.sh`), `make Image dtbs`, rồi làm **initramfs busybox** (nhúng vào
   Image qua `CONFIG_INITRAMFS_SOURCE`). Base/патch: xem README của `~/hb/patches`.
2. **Shortcut EC6109U (bất định):** kernel `third_party/ec6109u-histb-research/files/
   kernel-mainline-7.4.0-rc4.bin` đóng gói nén HiSilicon riêng (không phải gzip/xz chuẩn) — trích
   `Image` trần khó. DTB đã trích được (`boot/build/ec6109u-embedded.dtb`). Có thể thử boot thẳng
   nhưng chưa chắc.

**Lưu ý vòng 2:** DTS test `boot/hi3798mv200-stage1test.dts` có `/soc ranges` bị cảnh báo dtc —
dùng DTS thật từ cây kernel (hoặc ec6109u dts) cho vòng 2, đừng dùng DTS test.

---

## Môi trường build (WSL Debian 13 — còn nguyên)
- Chạy root không cần mật khẩu: `wsl.exe -d Debian -u root -- bash -lc '<lệnh 1 dòng>'`.
  **Lệnh nhiều dòng / có biến / vòng lặp qua wsl.exe hay lỗi** — dùng lệnh 1 dòng nối `&&`,
  hoặc để script thành file trên `/mnt/d/...` rồi `wsl ... bash /mnt/d/.../x.sh`.
- Toolchain đã cài: `gcc-arm-linux-gnueabihf` (stage1), `gcc-aarch64-linux-gnu` (TF-A/kernel),
  `device-tree-compiler`, `build-essential bison flex libssl-dev bc python3-pyelftools u-boot-tools`.
- Thư mục `~/hb/` (WSL): `tfa` (TF-A, **BL31 đã build** `build/hi3798mv200h/release/bl31.bin`),
  `stage1` (histb-stage1, blob đã build), `linux` (fork rỗng — bỏ), `lcfg` (linux-config),
  `patches` (130 patch), `out/` (dtb test).
- Build lại nhanh:
  ```sh
  # TF-A BL31:
  cd ~/hb/tfa && make PLAT=hi3798mv200h RESET_TO_BL31=1 CROSS_COMPILE=aarch64-linux-gnu- bl31
  # stage1 blob (DTB bất kỳ hợp lệ, reserve BL31 window):
  dtc -I dts -O dtb -o ~/hb/out/t.dtb /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/hi3798mv200-stage1test.dts
  cd ~/hb/stage1 && make CHIP=hi3798mv200h DTB=/root/hb/out/t.dtb ACROSS=arm-linux-gnueabihf-
  ```

---

## Bản đồ nạp RAM (contract stage1 ↔ TF-A ↔ DTB)
| Addr | Nội dung | File |
|---|---|---|
| `0x02000000` | stage1 + slot BL31(=0) + DTB ở đuôi | `boot/build/blob.bin` |
| `0x02001000` | TF-A BL31 (RESET_TO_BL31, entry khớp) | `boot/build/bl31.bin` |
| `0x02016000` | DTB (BL31 truyền vào `x0`) | (trong blob) |
| `0x08000000` | BL33 = arm64 kernel Image (+initramfs) | *(vòng 2)* |

---

## Gotchas đã học (đừng dẫm lại)
- U-Boot cộng đồng parse `mmc` block/count/size theo **HEX**; miniboot theo **DEC**.
- **KHÔNG BAO GIỜ `mmc rescan`** → treo controller mmc (CMD8 EXT_CSD timeout).
- **TFTP server Windows**: `SO_REUSEADDR` cho nhiều python cùng bind `:69` → gói tới nhầm tiến
  trình (TaskStop chỉ giết shell, không giết python con). Trước khi chạy server mới: kiểm
  `netstat -ano -p UDP | grep ":69 "` và `taskkill //F //PID <pid>` tiến trình thừa. Server dùng:
  scratchpad `tftp_serve.py <dir> 192.168.2.6` (phục vụ RRQ, verbose). Lỗi `WinError 10055` đã vá
  bằng retry trong `safe_sendto`.
- Nạp **blob TRƯỚC bl31** (slot BL31 trong blob là 0, nạp bl31 sau để không bị đè).
- `go` + flood Ctrl+C để vào `fastboot#`; nếu box kẹt tftp, Ctrl+C để về prompt.

---

## Lịch sử commit
`git log --oneline` trong repo. Mốc chính: Initial (tooling/dump) → research → boot-chain
artifacts → **VONG 1 PASSED**.

## Memory (tự nạp ở phiên sau của project này)
`tvbox-armbian-h1-boot-chain`, `hi3798mv200-ca-emmc-dump-method`, `fpt-flp1h188-box-identity`
(ở `C:\Users\Admin\.claude\projects\d--Working-Projects-hass\memory\`).
