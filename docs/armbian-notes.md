# Armbian / custom Linux trên Hi3798MV200 (bản CA) — ghi chú & lộ trình

## Tóm tắt
- **Build Armbian/mainline cho Hi3798MV200: được** (SoC có hỗ trợ trong mainline Linux dòng
  `hisilicon,hi3798` + DTS cộng đồng; đã có người chạy Armbian trên dòng này).
- **Vấn đề không phải build mà là BOOT** trên bản **CA** (secure boot fuse OTP):
  - Bootrom chỉ chạy miniboot **có chữ ký FPT**; không có khóa ⇒ **không thay bootloader được**.
  - `bootm`/miniboot **ép chữ ký ADVCA** ⇒ không boot image không ký **từ flash**.
  - Lối chạy code không-ký **duy nhất**: `go <addr>` (RAM, không ghi flash).

## Cách A — Boot từ RAM/USB mỗi lần (AN TOÀN, rủi ro ~0)
Dùng U-Boot cộng đồng đang chạy (`fastboot#`, nạp qua `go`). U-Boot này **thường KHÔNG ép
chữ ký** như miniboot ⇒ có thể `booti`/`bootm` kernel Armbian **không ký** từ RAM/USB.
Không ghi 1 byte vào eMMC.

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
