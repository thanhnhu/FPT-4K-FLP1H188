# Armbian / custom Linux trên Hi3798MV200 (bản CA) — ghi chú & lộ trình

## Tóm tắt
- **Build Armbian/mainline cho Hi3798MV200: được** (SoC có hỗ trợ trong mainline Linux dòng
  `hisilicon,hi3798` + DTS cộng đồng; đã có người chạy Armbian trên dòng này).
- **Vấn đề không phải build mà là BOOT** trên bản **CA** (secure boot fuse OTP):
  - Bootrom chỉ chạy miniboot **có chữ ký FPT**; không có khóa ⇒ **không thay bootloader được**.
  - `bootm`/miniboot **ép chữ ký ADVCA** ⇒ không boot image không ký **từ flash**.
  - Lối chạy code không-ký **duy nhất**: `go <addr>` (RAM, không ghi flash).

> 🔎 **Cập nhật sau tra cứu (xem mục "Kết quả tra cứu" cuối file):** việc "chỉ cần `booti`
> một kernel từ RAM" **KHÔNG chạy được ngay** trên chip này. Vướng **boot protocol** chứ
> không phải chữ ký: arm64 **không hỗ trợ appended-DTB**, và loader HiSilicon **không truyền
> con trỏ DTB qua `x0`** cho kernel. Phải đi qua chuỗi boot đúng (stage1 → TF-A → U-Boot).

## Cách A — Boot từ RAM/USB mỗi lần (AN TOÀN, rủi ro ~0)
Dùng U-Boot cộng đồng đang chạy (`fastboot#`, nạp qua `go`). U-Boot này **thường KHÔNG ép
chữ ký** như miniboot. Nhưng để boot kernel mainline cần giải quyết vấn đề truyền DTB (`x0`)
— xem mục tra cứu. Không ghi 1 byte vào eMMC.

Cần có (build sẵn trên PC): `Image` (kernel ARM64), `*.dtb` (DTB đúng cho Hi3798MV200 +
board này), `rootfs` (initramfs nhỏ, hoặc rootfs trên USB).

Ví dụ (nạp qua tftp từ PC):
```
# tại fastboot# :
setenv serverip 192.168.2.6; setenv ipaddr 192.168.2.10
tftp 0x4000000 Image
tftp 0x6000000 hi3798mv200.dtb
tftp 0x8000000 initramfs.cpio.gz     # hoặc dùng rootfs trên USB + root=/dev/sdaX
setenv bootargs 'console=ttyAMA0,115200 earlycon ... rootwait'
booti 0x4000000 0x8000000 0x6000000  # booti <kernel> <initrd> <dtb>
```
Hoặc nạp từ USB: `usb start; fatload usb 0 0x4000000 Image; ...`.

> **Phải TEST trước (không phá):** bước đầu chỉ cần xem U-Boot có chịu `booti` kernel không
> ký không, và kernel có lên được `console=ttyAMA0` không. Chưa cần ghi flash.

## Cách B — Persistent qua "chainload `go`" (ghi flash, rủi ro THẤP nếu đúng)
Ý tưởng: **không đụng bootloader**; lợi dụng `go` để chạy chuỗi boot không-ký **mỗi lần**.
1. Ghi kernel/dtb/rootfs Armbian vào **partition trống** (ví dụ `rootfsbak`, `Reserved`,
   `data`, `download`) bằng `emmctool.py restore --blocks ...` (vùng non-bootloader).
2. Đặt `bootcmd` kiểu: `mmc read 0 <addr> <blk> <cnt>; booti ...` (hoặc nạp 1 payload rồi `go`).
3. **Điều kiện:** env `bootcmd` phải **ghi & lưu được** (`saveenv`) và miniboot cho phép `go`
   trong bootcmd — **cần kiểm chứng** trên box này.
- **Tuyệt đối không** ghi `boot/loader/loaderbak/trustedcore` (block `[0, 0x53000)`).
- Luôn giữ `emmc_full.img` để `restore` nếu hỏng (soft-brick cứu được).

## Kernel / DTS / nguồn
- Mainline: platform `hisilicon` STB (họ "Poplar" = Hi3798**C**V200; MV200 dùng DTS cộng đồng).
- Tham khảo chính: https://github.com/shengshimeiyan/ec6109u-histb-research
  (bootloader, DDR, cách `go`, layout — rất sát dòng Hi3798MV200).
- DDR board của box này = **mv2dma** (DDR3-1866/1GB) — chọn DTB/U-Boot khớp RAM.

## Lộ trình an toàn (đề xuất)
1. ✅ Có sẵn `emmctool.py restore` (lưới an toàn) — **xong**.
2. ⏳ Test Cách A: `booti` 1 kernel Armbian từ RAM/USB (không ghi flash).
3. ⏳ Nếu A chạy ổn → mới cân nhắc Cách B (persistent), chỉ ghi partition trống.
4. Luôn chừa đường về: không đụng bootloader, giữ `emmc_full.img`.

## Rủi ro
Xem mục "Rủi ro brick & khôi phục" trong [`../README.md`](../README.md). Nhắc lại:
ghi hỏng bootloader ký gốc = **hard-brick**, chỉ cứu bằng máy nạp eMMC phần cứng.

---

# Kết quả tra cứu (2026-12-08)

## Kết luận lớn: KHÔNG có bản "ready-to-RAM-boot" cắm-là-chạy cho MV200
Lý do kỹ thuật (đã kiểm chứng qua tài liệu dự án cùng chip):
- **arm64 không hỗ trợ appended-DTB** (đó là đặc tính của arm32). Kernel mainline arm64
  **bắt buộc nhận con trỏ DTB qua thanh ghi `x0`**.
- **Loader HiSilicon không set `x0`**. Kernel gốc của hãng chạy được là nhờ payload của nó
  có **inner stub** tự đặt `x0=DTB` rồi nhảy vào kernel. Ghép "gzImage + DTB" trần thì thiếu
  stub này ⇒ kernel không thấy device tree ⇒ treo.
- ⇒ Muốn boot mainline phải đi **đúng chuỗi boot**, không `booti` một phát từ RAM được.

## Nguồn chuẩn: tổ chức `histb-mainline`
https://github.com/histb-mainline — port mainline cho dòng Hi3716/Hi3796/**Hi3798**. Gồm:

| Repo | Vai trò |
|---|---|
| **histb-stage1** | Cầu nối **từ fastboot của hãng → TF-A BL31**, **"Brought up from RAM only; nothing writes flash"** — đúng kiểu RAM-boot không phá ta cần. **Nhưng** mới cấu hình/kiểm chứng cho **Hi3798MV200H** (bản "H", box Skyworth), chưa có MV200 thường. Thêm chip cần "board measurements" (chip header: địa chỉ, bit, RAM layout, DTB). **Không có bản build sẵn.** |
| arm-trusted-firmware | TF-A (BL31), có `plat/hisilicon/hi3798mv200h` |
| u-boot | Bản mainline fork cho Hi3798 |
| l-loader | Loader cho dòng hi3798 (trừ cv100/mv100) |
| **hiloot** | Thay thế HiTool mã nguồn mở (nạp qua serial/USB) |
| patches / linux | 130 patch kernel + fork Linux |

➡️ Chuỗi boot đúng: **(vendor fastboot) → `go` histb-stage1 → TF-A BL31 → mainline U-Boot →
kernel**. RAM-only, không ghi flash. Đây chính là cách "test từ RAM" khả thi — và nó **cần
UART** để quan sát boot sớm (ta **đã có** UART).

## Tham chiếu vàng cùng RAM: `shengshimeiyan/ec6109u-histb-research`
Đã **clone về** `third_party/ec6109u-histb-research/` (gitignore). Box EC6109U = Hi3798MV200,
**1GB DDR3-1866 `mv2dma` — y hệt RAM box ta**. Trong đó:
- `files/kernel-mainline-7.4.0-rc4.bin` (23.6MB) — kernel mainline 7.4 **đã chạy thật** (log
  `docs/mainline-bringup-log.md` cho thấy Debian 11 chạy đủ: eth/USB/WiFi/BT/GPU-lima/thermal/
  DDR52). Định dạng **HiSilicon** (uImage load `0x2000000`, có inner stub), để **flash vào
  partition kernel**, không phải booti trần.
- `files/ec6109u-mainline.dts` — DTS board (cần `dtc` biên dịch ra `.dtb`).
- `files/config-7.4.0-rc4-*`, `patches/0001..0006` (PHY USB2 MV200, femac, thermal, mmc…),
  `tools/uimage_crc.py`, `uboot_md.py`.
- Nhiều "md.l" đọc thanh ghi phần cứng MV200 (CRG/DDR/UART base `0xf8a2xxxx`, RAM `0x40000000`)
  — chính là "board measurements" cần để port stage1 cho MV200 thường.

## Hai hướng khả thi (đều là việc kỹ thuật nhiều bước, cần cross-toolchain — có Docker)
1. **Chuỗi histb-mainline (RAM, không phá) — đúng bài nhất:** build `histb-stage1` cho MV200
   (viết chip header từ bản MV200H + số liệu MV200 trong repo EC6109U) + TF-A + mainline U-Boot,
   rồi `go` stage1 từ `fastboot#`. Rủi ro brick ~0 (RAM). Khó: cần build ARM, dò vài địa chỉ.
2. **Flash kernel mainline vào partition `kernel` (p-kernel, KHÔNG phải bootloader):** build
   kernel định dạng HiSilicon qua SDK (hoặc dùng thẳng bản EC6109U nếu DTS/driver tương thích),
   ghi bằng `emmctool.py restore --blocks <kernel>` (vùng non-bootloader ⇒ **khôi phục được**
   từ `emmc_full.img`). Có ghi flash nhưng an toàn nhờ backup.

**Chưa chạy được "một phát từ RAM" cho tới khi hoàn tất 1 trong 2 hướng trên.**
Cả hai cần đầu tư nhiều bước; nên chọn hướng rồi làm từng phần.

