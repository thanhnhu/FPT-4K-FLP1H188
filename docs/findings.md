# Nội dung tìm được trong eMMC

> ⚠️ **Giá trị bí mật (khóa riêng, keybox DRM, hash) KHÔNG để trong repo.** File dưới đây
> chỉ ghi **tên + vị trí**, không ghi nội dung khóa. Các file thật nằm ở folder dump cục bộ
> và bị `.gitignore` chặn. **Đừng commit/đẩy chúng lên GitHub** — lộ khóa riêng của FPT /
> keybox DRM có thể bị lạm dụng.

## Định danh thiết bị
- Serial: `FM025xxxxx`  (partition `deviceinfo`)
- MAC: `CC:ED:DC:xx:xx:xx`  (partition `configs/system_setting.ini`)
- SDK: `2.1.1746`, chip báo `Hi3798`
- OUI (deviceinfo): `00000003`

## Cấu hình (không bí mật)
- `configs/netcfg.ini`: `ethmode=dynamic`, fallback tĩnh `ipaddr=192.168.2.15`, `dns1=192.168.2.142`.
- `configs/system_setting.ini`: âm lượng, HDMI/HDCP, chế độ hiển thị 1280×720, MAC, SDK.
- `tango/app/apiconfig.json`: các endpoint FPT Play (công khai):
  `api-iptv.fptplay.net`, `api.fptplay.net`, `firmware.fbox.fpt.vn/fboxapi`,
  `logs.fbox.fpt.vn/box/`, `api3.vnexpress.net` … (các field `"key"` chỉ là **tên** service,
  không phải secret).

## Khóa / chứng chỉ (⛔ nhạy cảm — chỉ ghi vị trí)
| File | Partition | Loại | Ghi chú |
|---|---|---|---|
| `usb_private_key.pem` | `tango/app/` | **RSA private key** (PKCS#8, ~RSA-4096) | khóa riêng app FPT Play — **nhạy cảm nhất** |
| `ssl_cert.pem` | `tango/app/` | Chứng chỉ SSL thiết bị | đi kèm key trên |
| `logfile.key` | `tango/app/` | Khóa 32 ký tự ASCII | ký/mã hóa log gửi `logs.fbox.fpt.vn` |
| `cacerts.pem` | `tango/app/` | Bộ CA gốc công khai | **không** bí mật (~182 KB CA roots) |
| `cert.bin` | `usrdata/` | Chứng chỉ thiết bị DRM (protobuf, kiểu Widevine keybox) | nhị phân, không đọc text |

## Login console (UART) — KHÔNG lấy được
Không có `/etc/passwd` / `/etc/shadow` dạng plaintext trong bất kỳ partition EXT4 nào.
Rootfs hệ điều hành (nơi chứa login của UART) nằm trong **initramfs bên trong kernel đã
ký/mã hóa** → không rút ra bằng cách đọc filesystem. Đây là giới hạn cố hữu của box CA.

## Quét toàn ảnh — kết quả
`tools/legacy/cred_scan.py` quét toàn bộ `emmc_full.img` (7.28 GiB). **282 hit**, trong đó:

| Loại | Số | Kết luận |
|---|--:|---|
| `PEM_CERT` | 259 | Bộ **CA gốc công khai** (`cacerts.pem` trong `browser` + `tango`) — **không** bí mật |
| `PEM_PRIVKEY` | 2 | Chính là `usb_private_key.pem` (partition `tango`) đã nêu ở trên |
| `WPA_PSK` | 4 | **Nhiễu** — là chuỗi cipher-suite OpenSSL (`PSK:!ECDSA+SHA1`…), **không** phải mật khẩu WiFi |
| `PASSWORD_KV` | 15 | **Nhiễu** — `passwd: files` là `nsswitch.conf`; còn lại là rác nhị phân |
| `TOKEN_KV` | 2 | 1 nhiễu (`Token: unrecognized`) + **1 api-key thật** trong `tango` (giá trị ở `cred_scan.txt` cục bộ, **không** đưa vào repo) |
| `CRYPT_HASH` / `SHADOW` / `ROOT` / `SSH` | **0** | **Không có** hash `/etc/shadow` hay khóa SSH ở bất kỳ đâu dạng plaintext |

➡️ **Xác nhận dứt khoát:** không có mật khẩu/hash đăng nhập dạng plaintext trong eMMC →
login console UART **không lấy được** bằng đọc filesystem (nằm trong initramfs kernel mã hóa).

Kết quả đầy đủ (kèm giá trị) ở `emmc_dump/cred_scan.txt` — **local, bị `.gitignore` chặn**.
