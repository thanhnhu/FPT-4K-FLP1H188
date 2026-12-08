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
| **Hướng 1 — Vòng 2: kernel → shell** | ✅ **PASS** (2026-12-08): mainline 7.4-rc5, 4 core, BusyBox shell |
| **Hướng 1 — Vòng 3: ethernet / eMMC / rootfs** | ⏳ **CHƯA LÀM** (chỗ cần tiếp tục) |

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
Sau vòng 2, box **đang chạy Linux mainline trong RAM** (shell trên UART). Vô hại.
**Để dùng lại: rút điện, cắm lại, rồi bắt `fastboot#`** (xem bước dưới).

---

## Cách trở lại `fastboot#` (bắt đầu mọi vòng test)
UART = **COM6 @ 115200** (adapter CH341; trước đây là COM7 — số COM đổi theo cổng USB, kiểm bằng
`python -m serial.tools.list_ports`; mọi lệnh dưới thêm `--port COM6`).
Server/laptop Wi-Fi = **192.168.2.6**, box = **192.168.2.10**.
1. Chạy bắt miniboot rồi cắm điện: `python tools/emmctool.py --port COM6 catch`  (flood Ctrl+C)
2. Nạp U-Boot cộng đồng vào RAM (~90 s XMODEM):
   `python tools/emmctool.py --port COM6 bootstrap --fastboot firmware/fastboot-hi3798mv2dma-64.bin`
   → tới dấu nhắc `fastboot#`.
3. Boot kernel (vòng 2): `python tools/emmctool.py --port COM6 kboot --watch 120 --cmd "uname -a"`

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

## ✅ Vòng 2 ĐÃ LÀM (2026-12-08) — kernel → shell
Mainline **Linux 7.4.0-rc5** (+129 patch histb-mainline) boot trong RAM: PSCI v1.1, **4 core**,
timer/UART/IPI có ngắt, **BusyBox shell trên ttyAMA0**, ổn định >220 s. Chi tiết, cách build/chạy
lại và giải thích lỗi: [`boot/README.md`](boot/README.md) mục "Vòng 2". Transcript:
`logs/round2_kboot.txt`.

**Phát hiện quan trọng (box CA):** BL31 upstream `hi3798mv200h` không đụng GIC → trên box ta
không có ngắt nào (Group 0 + `GICC_PMR`=0 bị khoá phía secure). Đã vá TF-A:
`boot/patches/tfa-0001-hi3798mv200h-hand-all-interrupts-to-group1.patch` (đã áp trong `~/hb/tfa`).

Artifacts (`boot/build/`, gitignored, tái tạo bằng `boot/scripts/build-round2.sh`):
`Image` (14.6MB, initramfs nhúng), `hi3798mv200-fpt-flp1h188-psci.dtb`, `blob.bin` (106KB,
mang DTB board), `bl31.bin` (đã vá GIC), `kernel.config`.

## ⏳ VÒNG 3 — việc tiếp theo
1. **Ethernet:** `hisi_femac` probe **treo cứng** (đang `status="disabled"` trong DTS). Thử: thêm
   `hisilicon,perictrl = <&perictrl>` (như EC6109U), soi reset `CRG 0x388 bit4` (FEPHY), đọc thử
   các thanh ghi femac/CRG bằng `devmem` từ shell trước khi bật driver.
2. **eMMC đọc-only:** bật `&emmc` (tham số EC6109U: 50 MHz, bus 8bit, không HS400), kiểm
   `blkdevparts` → thấy phân vùng; **không ghi**.
3. **Watchdog:** `watchdog0` = HiSilicon STB WDT báo `inactive`, box không reset sau 170 s →
   xác minh SP805 stage1 có chạy thật.
4. Sau đó: USB (EHCI/OHCI/xHCI — xem patch 0003 EC6109U), rootfs Debian/Armbian từ USB/eMMC.

---
## Môi trường build (WSL Debian 13 — còn nguyên)
- Chạy root không cần mật khẩu: `wsl.exe -d Debian -u root -- bash -lc '<lệnh 1 dòng>'`.
  **Lệnh nhiều dòng / có biến / vòng lặp qua wsl.exe hay lỗi** — dùng lệnh 1 dòng nối `&&`,
  hoặc để script thành file trên `/mnt/d/...` rồi `wsl ... bash /mnt/d/.../x.sh`.
- Toolchain đã cài: `gcc-arm-linux-gnueabihf` (stage1), `gcc-aarch64-linux-gnu` (TF-A/kernel),
  `device-tree-compiler`, `build-essential bison flex libssl-dev bc python3-pyelftools u-boot-tools`.
- Thư mục `~/hb/` (WSL): `tfa` (TF-A, **BL31 đã build** `build/hi3798mv200h/release/bl31.bin`),
  `stage1` (histb-stage1, blob đã build), `linux` (fork rỗng — bỏ), `lcfg` (linux-config),
  `patches` (129 patch, `series` đã tạo), `kt` (**kernel tree 7.4-rc5 đã quilt push -a**), `out/` (config, initramfs, busybox arm64, log build).
- Build lại nhanh:
  ```sh
  # TF-A BL31:
  cd ~/hb/tfa && make PLAT=hi3798mv200h RESET_TO_BL31=1 CROSS_COMPILE=aarch64-linux-gnu- bl31
  # stage1 blob (DTB bất kỳ hợp lệ, reserve BL31 window):
  dtc -I dts -O dtb -o ~/hb/out/t.dtb /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/hi3798mv200-stage1test.dts
  cd ~/hb/stage1 && make CHIP=hi3798mv200h DTB=/root/hb/out/t.dtb ACROSS=arm-linux-gnueabihf-
  # Vòng 2 - tất cả (initramfs + kernel + dtb + blob + bl31 -> boot/build):
  bash /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/scripts/build-round2.sh
  # chỉ đổi bootargs / DTS (build lại dtb + blob):
  bash /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/scripts/restage-blob.sh "<bootargs hoặc rỗng>"
  ```

---

## Bản đồ nạp RAM (contract stage1 ↔ TF-A ↔ DTB)
| Addr | Nội dung | File |
|---|---|---|
| `0x02000000` | stage1 + slot BL31(=0) + DTB ở đuôi | `boot/build/blob.bin` |
| `0x02001000` | TF-A BL31 (RESET_TO_BL31, entry khớp) | `boot/build/bl31.bin` |
| `0x02016000` | DTB (BL31 truyền vào `x0`) | (trong blob) |
| `0x08000000` | BL33 = arm64 kernel Image (+initramfs) | `boot/build/Image` |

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
- **Không gửi dòng trống (CR) ở `fastboot#`**: U-Boot **lặp lại lệnh trước** (đã từng làm tftp
  chạy lại chen ngang `go`). `kboot` dò prompt bằng Ctrl+C.
- XMODEM `loadx`: miniboot ACK gói EOT **chậm** (>0.1 s) — nếu không chờ, lệnh `go` kế tiếp bị
  XMODEM nuốt (bootstrap báo "fastboot# reached: False"). `xmodem_send` đã chờ 2 s.
- Debug treo sớm: dùng `keep_bootcon` (earlycon polled, in đồng bộ); không có nó, log dừng ngay
  lúc chuyển sang console PL011 thật (printk qua kthread) và không biết treo ở đâu. Thêm
  `initcall_debug` để chỉ ra driver thủ phạm; ghi chẩn đoán userspace ra `/dev/kmsg`.
- Box CA: GIC cần EL3 mở Group 1 + `GICC_PMR` (xem vá TF-A ở trên).

---

## Lịch sử commit
`git log --oneline` trong repo. Mốc chính: Initial (tooling/dump) → research → boot-chain
artifacts → VONG 1 PASSED → **VONG 2 PASSED** (kernel mainline → shell).

## Memory (tự nạp ở phiên sau của project này)
`tvbox-armbian-h1-boot-chain`, `hi3798mv200-ca-emmc-dump-method`, `fpt-flp1h188-box-identity`
(ở `C:\Users\Admin\.claude\projects\d--Working-Projects-hass\memory\`).
