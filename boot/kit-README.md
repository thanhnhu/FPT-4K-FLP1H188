# FPT Play Box 4K FLP1H188 — mainline boot kit

Mainline Linux cho box **FPT FLP1H188 (Hi3798MV200 bản CA, secure boot)**, chạy qua chuỗi
`miniboot` (của hãng, đã ký) → `go` → histb-stage1 → TF-A BL31 → kernel + BusyBox initramfs.
**Không đụng bootloader**; ROM FPT vẫn boot bình thường khi cắm điện.

## Cần có
- Dây USB-TTL (CH340/CH341, 3.3 V) nối UART của box (TX/RX/GND), 115200 8N1.
- Box và PC cùng mạng LAN `192.168.2.x` (PC `192.168.2.6`, box `192.168.2.10`) — chỉ cần cho
  `install` / `ram-boot` / telnet. Đổi bằng `--server-ip`.
- Python 3 + `pip install pyserial` (thêm `opencv-python` nếu muốn chụp màn hình qua capture card).

## Dùng
```
python tools/fptbox.py            # menu tiếng Việt
```
1. **install** — nạp ROM (blob/bl31/Image, ~18 MB) vào phân vùng eMMC `Reserved` (rỗng, ngoài vùng
   bootloader), đọc lại so từng byte. Làm 1 lần cho mỗi bản kit.
2. **emmc-boot** — mỗi lần muốn chạy Linux: tool tự reboot box, bắt `miniboot#` qua UART, đọc ROM
   từ eMMC vào RAM và `go` (~15 giây tới shell). Shell trên UART và telnet `192.168.2.10`.
   Nếu phân vùng `download` (p24) đã có rootfs Debian thì boot thẳng vào đó (đăng nhập UART/SSH,
   telnet bị tắt); chưa có thì dừng ở shell initramfs, p24 không bị đụng tới.
3. **ram-boot** — thử bản mới mà không ghi eMMC (nạp qua tftp, ~2,5 phút).
4. **monitor** — mở cửa sổ xem log UART trực tiếp.

UART là bắt buộc mỗi lần boot: miniboot không có `bootcmd`, cắm điện là boot ROM FPT.

## Trạng thái phần cứng (bản này)
| Khối | |
|---|---|
| 4 core (PSCI), RAM 937 MiB, UART, watchdog, reboot | ✅ |
| Ethernet 100M | ✅ |
| eMMC | ✅ chỉ đọc (initramfs đặt `force_ro`) |
| HDMI | ❌ chưa có hình |
| USB, Wi-Fi, SD | chưa bật |

## An toàn
- Tool **không bao giờ ghi** vùng bootloader `[0, 0x53000)` của eMMC — ghi hỏng vùng đó trên bản
  CA là brick vĩnh viễn.
- Trong miniboot **đừng gõ** `ca otpwrite`, `ca burnflash`, `ca encryptboot`, `saveenv`, `clearenv`.
- Nên dump eMMC trước (`fptbox dump` → toàn bộ) để có đường khôi phục.

File: `boot/build/{blob.bin,bl31.bin,Image,*.dtb,kernel.config,sha256sums}`,
`firmware/fastboot-hi3798mv2dma-64.bin` (U-Boot cộng đồng, chỉ nạp vào RAM), `tools/`.
