# Bảng phân vùng eMMC — FPT FLP1H188 (Hi3798MV200)

Lấy từ `bootargs` (log UART, `logs/uart_boot_full.log`) + dò chữ ký trên `emmc_full.img`
(`tools/legacy/inspect.py`). Block = 512 B, nên **block offset = offset_MB × 2048**.

| # | Tên | Offset (MB) | Block offset (hex) | Size (MB) | Size (blocks hex) | Loại/Chữ ký | Ghi chú |
|--:|------|------:|------:|------:|------:|------|------|
| 0 | boot (miniboot) | 0 | 0x0 | 1 | 0x800 | bootloader ký | ⛔ **bảo vệ** |
| 1 | bootargs | 1 | 0x800 | 1 | 0x800 | env | ⛔ bảo vệ |
| 2 | baseparam | 2 | 0x1000 | 4 | 0x2000 | param (`###`) | ⛔ bảo vệ |
| 3 | pqparam | 6 | 0x3000 | 4 | 0x2000 | param | ⛔ bảo vệ |
| 4 | logo | 10 | 0x5000 | 4 | 0x2000 | ảnh boot | ⛔ bảo vệ |
| 5 | deviceinfo | 14 | 0x7000 | 4 | 0x2000 | serial/OUI/MAC | ⛔ bảo vệ |
| 6 | softwareinfo | 18 | 0x9000 | 4 | 0x2000 | info | ⛔ bảo vệ |
| 7 | loaderdb | 22 | 0xB000 | 4 | 0x2000 | (rỗng) | ⛔ bảo vệ |
| 8 | loaderdbbak | 26 | 0xD000 | 4 | 0x2000 | (rỗng) | ⛔ bảo vệ |
| 9 | loader | 30 | 0xF000 | 64 | 0x20000 | U-Boot ký | ⛔ **bảo vệ** |
| 10 | loaderbak | 94 | 0x2F000 | 64 | 0x20000 | U-Boot ký (khớp #9) | ⛔ **bảo vệ** |
| 11 | trustedcore | 158 | 0x4F000 | 8 | 0x4000 | TEE ký | ⛔ **bảo vệ** |
| — | **(hết vùng bảo vệ)** | 166 | **0x53000** | | | | `PROTECT_END_BLOCK = 339968` |
| 12 | kernel | 166 | 0x53000 | 64 | 0x20000 | kernel ký/mã hóa | rootfs OS (initramfs) nằm trong đây |
| 13 | kernelbak | 230 | 0x73000 | 64 | 0x20000 | kernel ký (dự phòng) | |
| 14 | browser | 294 | 0x93000 | 480 | 0xF0000 | **EXT4** | app Cobalt (YouTube/HTML5), mount `/browser` |
| 15 | rootfsbak | 774 | 0x183000 | 480 | 0xF0000 | (rỗng) | dự phòng |
| 16 | configs | 1254 | 0x273000 | 128 | 0x40000 | **EXT4** | `netcfg.ini`, `system_setting.ini`, `LogModule.ini` |
| 17 | sysflag1 | 1382 | 0x2B3000 | 4 | 0x2000 | flag | |
| 18 | sysflag2 | 1386 | 0x2B5000 | 4 | 0x2000 | flag | |
| 19 | otp_area | 1390 | 0x2B7000 | 4 | 0x2000 | otp mirror | |
| 20 | Reserved | 1394 | 0x2B9000 | 64 | 0x20000 | (rỗng) | |
| 21 | tango | 1458 | 0x2F9000 | 256 | 0x80000 | **EXT4** | middleware FPT Play: `app/` (apiconfig, keys, ngôn ngữ) |
| 22 | mnt | 1714 | 0x379000 | 512 | 0x100000 | **EXT4** | |
| 23 | download | 2226 | 0x459000 | 512 | 0x100000 | **EXT4** | |
| 24 | cadata | 2738 | 0x559000 | 8 | 0x4000 | CA/DRM | |
| 25 | trustedcorebak | 2746 | 0x55D000 | 10 | 0x5000 | TEE dự phòng | |
| 26 | securestore | 2756 | 0x562000 | 20 | 0xA000 | **EXT4** (secure store) | |
| 27 | data | 2776 | 0x56C000 | 64 | 0x20000 | **EXT4** | gần rỗng |
| 28 | usrdata | 2840 | 0x58C000 | 64 | 0x20000 | **EXT4** | `cert.bin` (DRM keybox) |
| 29 | others | 2904 | 0x5AC000 | hết card | — | — | phần còn lại tới block 15,269,888 |

**Cắt 1 phân vùng ra file** (ví dụ `tango`):
```bash
dd if=emmc_full.img of=tango.ext4 bs=1M skip=1458 count=256 status=none
# mở bằng 7-Zip (bản ≥ 21.x đọc EXT4):  "7z.exe" l tango.ext4
```

**Đọc EXT4 trên Windows:** 7-Zip 25.x đọc trực tiếp (`7z l` / `7z x`). Không cần mount.
