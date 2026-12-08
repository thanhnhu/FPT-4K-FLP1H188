# Boot chain (Hướng 1): stage1 → TF-A BL31 → kernel — RAM only, không ghi flash

Mục tiêu: chạy mainline Linux trên box bằng chuỗi **histb-mainline** nạp hoàn toàn qua RAM
(`go` từ `fastboot#`), **không ghi eMMC** ⇒ tắt/bật là về ROM gốc.

```
vendor fastboot (fastboot#) --go 0x02000000--> stage1 (ARM32, EL3)
   └ arm SP805 watchdog, giữ core phụ, ghi RVBAR=0x02001000, chuyển AArch64, wfi (warm reset)
        --> TF-A BL31 (0x02001000, EL3) --> BL33 = kernel Image (0x08000000), DTB ở x0 (0x02016000)
```

## Bản đồ nạp (contract giữa stage1 ↔ TF-A ↔ DTB)
| Địa chỉ | Nội dung | File |
|---|---|---|
| `0x02000000` | stage1 + (slot BL31 = 0) + DTB ở đuôi | `build/blob.bin` |
| `0x02001000` | TF-A BL31 (RESET_TO_BL31) | `build/bl31.bin` |
| `0x02016000` | DTB (BL31 truyền địa chỉ này vào `x0`) | (đã nằm trong blob) |
| `0x08000000` | BL33 = arm64 kernel Image (kèm initramfs) | *(vòng 2)* |

## ⚠️ Giả định cần kiểm (quan trọng)
`blob.bin` hiện build với chip header **`hi3798mv200h`** (bản TF-A/stage1 đã verify trên box
Skyworth MV200**H**). Box ta là Hi3798MV200 (giống EC6109U). Các địa chỉ CRG/UART/GIC **khớp**
với số liệu EC6109U, nhưng **địa chỉ CPU bring-up** (`REG_RVBARADDR=0xf8a80034`,
`REG_AARCH_MODE=0xf8a80030`, `REG_CPU_RST=0xf8a22050`) **chưa verify trên box ta**. Vòng test
đầu tiên chính là phép thử các địa chỉ này (xem markers bên dưới).

## Vòng 1 — test stage1 → BL31 (chưa cần kernel)
Chỉ cần `blob.bin` + `bl31.bin`. BL31 không parse DTB, nên thấy **banner TF-A** = chuỗi chạy OK.

1. **PC** (phục vụ file qua TFTP — emmctool server đọc file theo tên):
   ```
   python ../tools/emmctool.py --server-ip 192.168.2.6 server --out ./build
   ```
2. **Box** đang ở `fastboot#` (dùng `emmctool bootstrap` để vào), set mạng như lúc dump rồi:
   ```
   setenv ipaddr 192.168.2.10; setenv serverip 192.168.2.6
   tftp 0x02000000 blob.bin
   tftp 0x02001000 bl31.bin
   go 0x02000000
   ```
3. **Theo dõi UART.** stage1 in marker:
   - `[T1]` vào stage1 (kèm nhãn chip) · `[T1.2]` đã ghi vector+mode · `[T1.5]` sắp `wfi`.
   - **Im lặng sau `[T1.5]` là ĐÚNG** (warm reset xảy ra). Nếu chuỗi chạy, tiếp theo hiện
     **banner TF-A**: `NOTICE:  BL31: v2.x(...)`.
   - Nếu hiện **`[T1!]`** = `wfi` trả về (warm reset **không** xảy ra) ⇒ vector/địa chỉ CPU
     chưa đúng cho box ta ⇒ cần sửa `chips/hi3798mv200.h` (đo lại RVBAR/AARCH_MODE/CPU_RST).

**Kết quả mong đợi vòng 1:** thấy banner BL31 ⇒ stage1→BL31 chạy được trên phần cứng ta.
BL31 sau đó nhảy BL33=`0x08000000`; vòng 1 chưa nạp kernel nên sẽ dừng/fault sau banner — **OK**.

### ✅ VÒNG 1 — ĐÃ PASS (2026-12-08)
Chạy thật trên box (blob.bin 91729B, bl31.bin 20484B, `go 0x02000000`):
```
[T1  ] hi3798mv200h stage1 entered in ARM state
[T1.8] REG_CPU_RST secondaries held = 0x01C1EE00
[T1.2] RVBAR/AARCH_MODE written
[T1.5] HVBAR trick, wfi now
NOTICE:  BL31: v2.15.0(release):b5bc39c
NOTICE:  BL31: Built : 17:51:22, Dec  7 2026
```
⇒ Chuỗi stage1→TF-A BL31 chạy trên phần cứng ta, và **địa chỉ chip header `hi3798mv200h`
(RVBAR/AARCH_MODE/CPU_RST) ĐÚNG cho box MV200 này** — không cần sửa. Sau banner BL31 nhảy
BL33=0x08000000 (chưa nạp kernel) nên dừng; cần power-cycle + `emmctool bootstrap` cho vòng sau.

## ✅ Vòng 2 — kernel → shell: ĐÃ PASS (2026-12-08)
Mainline **Linux 7.4.0-rc5** + 129 patch histb-mainline, **4 core qua PSCI**, ngắt hoạt động,
lên **BusyBox shell trên ttyAMA0**, chạy ổn định >220 s (không bị SP805 reset).
```
NOTICE:  BL31: v2.15.0(release):b5bc39c
[    0.000000] Machine model: FPT Play Box 4K FLP1H188 (Hi3798MV200)
[    0.000000] psci: PSCIv1.1 detected in firmware.
[    0.071162] smp: Brought up 1 node, 4 CPUs
...
=== shell on ttyAMA0
~ # uname -a
Linux (none) 7.4.0-rc5-flp1h188 #2 SMP PREEMPT_DYNAMIC ... aarch64 GNU/Linux
```
Transcript: [`../logs/round2_kboot.txt`](../logs/round2_kboot.txt).

### Chạy lại vòng 2 (một lệnh)
Box ở `fastboot#` (xem PROGRESS.md: `catch` → `bootstrap`), rồi:
```
python tools/emmctool.py --port COM6 kboot --watch 120 --cmd "uname -a"
```
`kboot` tự: set mạng, tftp `blob.bin→0x02000000`, `bl31.bin→0x02001000`, `Image→0x08000000`
(server TFTP nội bộ, đọc từ `boot/build/`), `go 0x02000000`, stream console, gõ `--cmd` khi
shell lên. Không ghi flash.

### Build (WSL Debian, ~2 phút với 22 core)
```
wsl -d Debian -u root -- bash /mnt/d/.../boot/scripts/build-round2.sh
```
- Kernel tree `~/hb/kt` = Linux `fe6ff8d5d675` (7.4-rc5, theo `~/hb/patches/baseline`) +
  `quilt push -a` 129 patch. Config = **debug line** của `histb-mainline/linux-config`
  (`alldefconfig` + `01-arch-arm64` + `02-select-y` + `03-debug-common` + `04-debug-arm64`) +
  lớp riêng (initramfs embedded, nokaslr, IKCONFIG).
- DTS board: [`dts/hi3798mv200-fpt-flp1h188-psci.dts`](dts/hi3798mv200-fpt-flp1h188-psci.dts)
  (RAM 937 MiB như `mem=937M` gốc, reserve BL31, eMMC/SD **tắt**, femac **tắt**, wdg0 bật).
- Initramfs: busybox-static arm64 + [`initramfs/init`](initramfs/init) (in chẩn đoán GIC/IRQ ra
  `/dev/kmsg` rồi mở shell).
- `blob.bin` build lại với DTB board (stage1 đặt DTB ở 0x02016000).
- Đổi bootargs không cần build kernel: `boot/scripts/restage-blob.sh "<bootargs>"`
  (`""` = mặc định của DTS).

### ⚠️ Bản vá TF-A bắt buộc cho box CA: [`patches/tfa-0001-...`](patches/tfa-0001-hi3798mv200h-hand-all-interrupts-to-group1.patch)
BL31 `hi3798mv200h` upstream **cố ý không đụng GIC** (đúng cho Skyworth MV200H). Trên box ta
GIC-400 bật Security Extensions (`GICD_TYPER=0xfc65`, bit10) và:
1. mọi INTID reset về **Group 0** → kernel non-secure đọc `ITARGETSR` = 0 ("GIC CPU mask not
   found"), không bật được ngắt nào;
2. `GICC_PMR` reset = 0 và **ghi PMR từ non-secure bị bỏ qua khi PMR secure < 0x80** → mọi ngắt
   bị mask (đo được: `arch_timer` 0 ngắt, PMR=0, SPI UART pending).
Triệu chứng: treo ở `smp: Bringing up secondary CPUs ...` (chờ completion không có tick); với
`maxcpus=1` thì userspace treo ở `sleep`/tty. Vá: EL3 ghi `GICD_IGROUPRn = ~0` (SPI lúc cold
boot, IGROUPR0 banked cho từng core) và `GICC_PMR = 0xff` cho từng core (cold boot +
`pwr_domain_on_finish`). Còn lại để kernel tự lập trình.

### Còn mở (vòng 3)
- **`hisi_femac` probe treo cứng bus** (initcall_debug: dừng ở `hisi_femac_driver_init`). Nghi
  reset FEPHY `CRG 0x388`, thiếu `hisilicon,perictrl` (EC6109U có), hoặc TZPC chặn trên chip CA.
- eMMC (`&emmc`) chưa bật — chỉ đọc trước, tuyệt đối không ghi `[0, 0x53000)`.
- Watchdog `HiSilicon STB Watchdog` báo `inactive` dù stage1 đã arm SP805 170 s, và box
  **không** reset sau 220 s → kiểm lại SP805 thực sự có chạy không trước khi tin vào nó.
- Bootargs DTS có `keep_bootcon` (giữ earlycon polled để debug) → log kernel in 2 lần; bỏ đi
  khi không còn cần.

## An toàn
Tất cả trong RAM, dùng `go`, **không `mmc write`**, **không `saveenv`**. Mất điện là về ROM gốc.
Nếu cần khôi phục bất cứ thứ gì: `emmctool.py restore --image emmc_full.img`.

## Build lại artifacts (WSL Debian)
```sh
# toolchain: apt install gcc-arm-linux-gnueabihf gcc-aarch64-linux-gnu device-tree-compiler build-essential bison flex libssl-dev bc python3-pyelftools
# TF-A BL31:
cd tfa && make PLAT=hi3798mv200h RESET_TO_BL31=1 CROSS_COMPILE=aarch64-linux-gnu- bl31
#   -> build/hi3798mv200h/release/bl31.bin   (entry 0x02001000, đã verify)
# DTB test + stage1 blob:
dtc -I dts -O dtb -o mv200-test.dtb boot/hi3798mv200-stage1test.dts
cd histb-stage1 && make CHIP=hi3798mv200h DTB=/abs/mv200-test.dtb ACROSS=arm-linux-gnueabihf-
#   -> build/hi3798mv200h/blob.bin
```
Nguồn: `third_party/histb-stage1`, `third_party/ec6109u-histb-research`, tổ chức
https://github.com/histb-mainline . Các file nhị phân trong `build/` bị `.gitignore` (tái tạo được).
