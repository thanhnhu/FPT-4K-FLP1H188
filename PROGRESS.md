# PROGRESS / HANDOFF — FPT 4K FLP1H188 (Hi3798MV200)

> File bàn giao để **phiên làm việc mới** nắm ngay: đã làm gì, đang ở đâu, tiếp tục thế nào.
> Cập nhật lần cuối: **2026-12-13**. Đọc kèm: [`README.md`](README.md),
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
| **Hướng 1 — Vòng 3: ethernet / eMMC / watchdog** | ✅ **PASS** (2026-12-08): eth 90 Mbit/s, eMMC RO 44 MB/s, wdt, reboot |
| **HDMI (VDP)** | ❌ Chưa ra hình — cần viết driver VDP cho MV200 (xem "Màn hình đen") |
| **GitHub Actions → Release boot kit** | ✅ [v0.1.0](https://github.com/thanhnhu/FPT-4K-FLP1H188/releases/tag/v0.1.0) (CI ~8 phút); gói tải từ Release đã boot trên box |
| **Tool `fptbox.py` + boot từ eMMC qua miniboot** | ✅ (2026-12-08): ~15 s từ miniboot tới shell, reboot từ xa |
| **Vòng 4: rootfs Debian trên eMMC** | ✅ **ĐẠT** (2026-12-08): **Debian 12 (bookworm) arm64** boot từ eMMC p24, switch_root, chạy như root (`uname` 7.4.0-rc5-flp1h188, `/`=`/dev/mmcblk0p24`). USB host gác lại (treo clock). |
| &nbsp;&nbsp;↳ write-guard vùng boot ký (kernel) | ✅ (commit `3bafeb7`) chặn mọi write/erase xuống LBA < `0x53000` + boot-partition |
| **Treo khi GHI eMMC dưới tải** | ✅ (2026-12-13) hết treo với `linux-0003` (soak 30 phút sạch); cơ chế chưa giải thích được, xem mục 0b |

**Mục tiêu đang theo đuổi:** chạy mainline Linux/Armbian trên box qua chuỗi **histb-mainline**
nạp hoàn toàn qua RAM (`go` từ `fastboot#`), **không ghi flash** → tắt/bật là về ROM gốc.

---

## 🎯 VIỆC TIẾP THEO: ROM Armbian (phiên mới đọc mục này trước)

**Đích:** flash một lần, cắm điện là box tự lên Armbian, dùng được như mini server (LAN + SSH).
HDMI / Wi-Fi / USB là phần thêm, không chặn bản đầu.

**Đã có:** kernel 7.4-rc5 boot từ eMMC, Debian 12 systemd `running`, eth/eMMC/watchdog/reboot.
**Còn thiếu để gọi là ROM:** (1) tự boot không cần PC, (2) rootfs Armbian đủ chỗ, (3) kernel đủ tính
năng, (4) cài bằng một lệnh.

### Cách làm việc (đã đúc kết)
- Box nối UART COM6 với PC `192.168.2.6`, box `192.168.2.10`. `fptbox catch` tự reboot từ xa; chỉ treo
  cứng mới cần người rút điện.
- Bước dài: chạy **Bash nền** (xong tự báo). Không mở cửa sổ `cmd /k` rồi chờ file đánh dấu.
- Ghi eMMC chỉ bằng kernel đã vá. Không bao giờ ghi block `< 0x53000`.
- Trong Debian: `python tools/uartsh.py boot/rootfs/soak.cmds` (stress 30 phút) hoặc SSH.
- Được tự làm: build, ram-boot, `install` vào `Reserved`, ghi p24 và p30 (`others`).
  **Phải hỏi người dùng trước:** ghi phân vùng khác (nhất là `kernel`/`kernelbak`/`bootargs`),
  `saveenv`, mọi lệnh `ca ...`, mua/đấu phần cứng, commit/push/dời tag.

### Bước 1 — Tự boot (quyết định số phận của "ROM", làm trước)
Hiện miniboot không có `bootcmd` nên mỗi lần cắm điện phải có máy gõ lệnh qua UART.

**1a. Khảo sát, CHỈ ĐỌC — ĐÃ XONG (2026-12-13): KHÔNG khả thi.**
Trích `loader` (block `0xF000`, 64 MiB) và `kernel` (block `0x53000`, 64 MiB) từ `emmc_full.img`
(chỉ đọc, không đụng box), đo entropy. Cả hai: 16 byte header `[độ dài u32][cờ=1][đệm 0×8]` rồi
**ciphertext ngay (entropy ≈7.96/8 từ byte 0x10)** — không phải chỉ ký, mà **mã hóa bằng khóa OTP**
(so khớp: README mục 2 — bootrom bản CA khoá OTP từ chối nạp serial; log boot gốc in
`Not hisilicon ADVCA image` NHƯNG vẫn `Starting kernel` ⇒ có một bước giải mã trước đó mà log không
thấy, chỉ sau đó mới qua kiểm ADVCA). Không có khóa (không trích được qua UART) ⇒ **không tự ghép
được image hợp lệ vào `kernel`/`kernelbak`**; ghi plaintext vào đó chỉ cho ra rác khi loader "giải
mã". **Kết luận: không có đường đi nhờ autoboot gốc. Chuyển sang 1b.**

**1a2. Hướng mới, CHƯA THỬ (cần user/pass vào ROM gốc, đang KHÔNG có) — chainload bằng `kexec`.**
Root đang chạy không đọc được khóa OTP (khóa chỉ cấp cho khối mã hóa phần cứng lúc boot, không lộ ra
thanh ghi CPU đọc được), nên root **không** giúp tự ký/mã hóa lại `kernel`/`kernelbak`. Nhưng mở hướng
khác, không đụng gì tới vùng mã hóa:
- Để ROM gốc tự boot bình thường (đúng chuỗi ký/mã hóa, hợp lệ) tới khi Linux 4.4 chạy — CPU lúc đó
  đang chạy **bản đã giải mã**. Nếu kernel đó có `CONFIG_KEXEC=y` và không bật `CONFIG_KEXEC_SIG`
  (khả năng cao với kernel 4.4 đời STB — kiểm bằng `zcat /proc/config.gz | grep KEXEC` hoặc tìm binary
  `kexec` một khi có shell), root có thể **nạp thẳng kernel mainline của mình vào RAM rồi `kexec -e`
  nhảy sang** — không qua lại bước giải mã/kiểm ADVCA nào nữa. Tự boot thật sự mỗi lần cắm điện, không
  cần ESP/UART.
- Hướng phụ nếu không có `kexec`: vì kernel 4.4 đang chạy chính là **plaintext đã giải mã** nằm trong
  RAM, nếu root đọc được `/dev/mem`, so nó với bản ciphertext đã có sẵn trong dump (`kernel` partition,
  cùng nội dung, cùng độ dài) — **known-plaintext**. Nếu khóa là kiểu scramble/XOR tái dùng (khá phổ
  biến ở DRM STB giá rẻ, không phải AES thật — nên kiểm notes của `third_party/ec6109u-histb-research`
  xem họ có đụng tới chuyện này không) thì lộ luôn keystream, cho phép tự "mã hóa" kernel của mình để
  ghi vào `kernel`/`kernelbak`, tốt hơn `kexec` (ROM gốc boot thẳng vào ROM mình, không qua bước trung
  gian nào).
- Bế tắc từ gốc: **chưa có user/pass vào ROM gốc.** Cổng UART của nó đòi `(none) login:`, chưa dò được
  gì (serial/MAC trong `deviceinfo`/`configs` chỉ là dữ liệu của box, không chắc là mật khẩu — đáng thử
  nhưng đừng coi là chắc). Việc thử login không phá gì cả (không ghi, không `saveenv`) nên tự làm được,
  không cần hỏi trước.
- **Đã cân nhắc và XẾP SAU:** JTAG (dừng CPU giữa chừng, đọc RAM trước khi kiểm chữ ký). Lý do xếp sau:
  bản CA thường khóa luôn JTAG bằng fuse (không biết trước được, phải có đầu dò vật lý mới biết); không
  có datasheet/pinout công khai cho chip/board này nên phải dò mù; không biết thời điểm chính xác trong
  mili-giây để đặt breakpoint vì bootROM không dump được. Tốn công nhất, xác suất thành công thấp nhất
  trong 3 hướng (1a2 kexec, 1b ESP, JTAG) — chỉ quay lại nếu cả hai hướng kia bế tắc.

**Hướng 2 — CHƯA THỬ (cũng cần user/pass vào ROM gốc): chroot Debian/Armbian lên kernel gốc,
không đụng gì tới `kernel`/`loader`.** Khác 1a2 ở chỗ: không cần thay hẳn kernel, chỉ cần cho
userland của mình chạy đè lên trên kernel Linux 4.4 gốc (đang tự boot hợp lệ, có sẵn HDMI/USB
hoạt động — 2 thứ mainline đang vướng). Có root thì mọi file trong initramfs ký/mã hóa của ROM
gốc đọc được **ở dạng đã giải mã** (CPU đang chạy plaintext), kể cả không ghi lại được —
mở ra việc đọc script init gốc mà trước giờ (đọc dump nguội) chỉ thấy ciphertext.
- Ý tưởng: debootstrap một rootfs Debian/Armbian tối giản, bỏ vào phân vùng ghi được, không bảo
  vệ (`others`/p30 hoặc `download`/p24 — đang dùng cho Debian mainline, có thể dùng chung hoặc
  tách), rồi tìm một **hook có sẵn** trong chuỗi init gốc đọc/chạy gì đó từ phân vùng ghi được
  (ví dụ script update `check_for_update_fpt.sh`, hoặc rc script cuối cùng) để mình chèn lệnh
  `chroot`/`pivot_root` vào đó — tự động mỗi lần boot, không cần biết kernel gốc đó có
  `CONFIG_KEXEC` hay không.
- Lợi nếu thành: ăn trọn 3 thứ kernel gốc đã có sẵn mà mainline đang thiếu — **HDMI, USB host,
  và tự boot không cần ESP/UART** (chuỗi ký của ROM gốc tự chạy đúng mỗi lần cắm điện).
- Giới hạn đã biết trước: (1) vẫn đứng sau cùng bế tắc "chưa có user/pass ROM gốc" như 1a2;
  (2) **chưa biết có hook nào thật sự tồn tại** — phải có root rồi mới đọc được init script gốc
  để kiểm; nếu không có, phải tìm cách khác (ví dụ raw hook ở mức sớm hơn) hoặc bỏ hướng này;
  (3) userland gốc nhiều khả năng là BusyBox + middleware kiểu Android (thấy `ashmem`, TEE agent
  trong log), không phải distro có `apt` — chỉ tự mang theo binary/môi trường của mình, không
  "cài gói" theo kiểu Debian thường; (4) kernel nền vẫn là bản cũ 4.4.176 của hãng, không phải
  mainline thật.
- **Việc tiếp theo khi có root:** đọc thử các script trong chuỗi init gốc (tìm bằng `ps`, xem
  `/etc/init.d` hoặc tương đương, theo dõi log boot) xem có cái nào tham chiếu tới phân vùng ghi
  được không, trước khi quyết định hướng này có khả thi hay phải bỏ.

**1b. Phương án chắc ăn nếu 1a không được: mạch ESP làm "người gõ phím".** ESP32/ESP8266 (người dùng
đã quen, xem repo `hass`) nối TX/RX/GND 3.3 V vào UART box. Lúc bật điện: flood Ctrl+C → đợi
`miniboot#` → 3 × `mmc read` → 4 × `mw` (ETH_FIXUP trong `tools/fptbox.py`) → `go 0x02000000`.
- Firmware không nên phụ thuộc manifest: dùng **số block cố định**, thử bằng `fptbox` trước và kiểm
  chồng lấn (blob ≤ 256 block, bl31 ≤ 64 để không đè DTB ở `0x02016000`, Image dư chỗ).
- Đọc lại `do_emmc_boot()` để biết đúng cú pháp (miniboot dùng số **thập phân**).
- Cân nhắc đưa ETH_FIXUP vào TF-A/kernel để ESP gõ ít hơn.
- **Xong khi:** rút/cắm điện 10 lần, 10 lần SSH được mà PC không nối UART.

### Bước 2 — Rootfs sang `others` (p30, 4,45 GiB, dump toàn số 0 nên không mất gì)
- Thêm `fptbox rootfs --image X.ext4.gz [--part others]`: boot shell provisioning → tải qua HTTP →
  `dd` → đọc lại so md5 → đặt `fptroot=/dev/mmcblk0p30`. Hiện đang làm tay (xem mục 0b); muốn về shell
  provisioning thì dựng blob bỏ `fptroot=` (`boot/rootfs/`, `boot/scripts/restage-blob.sh`).
- Đổi `fptroot=` mặc định trong DTS sang p30, `resize2fs` lần boot đầu, thêm zram swap (RAM 937 MiB).
- **Xong khi:** Debian chạy từ p30, `soak.cmds` sạch.

### Bước 3 — Kernel đủ cho Armbian (`boot/kconfig/05-flp1h188.txt`)
Đang **tắt**: `MODULES`, `OVERLAY_FS`, `NETFILTER`/`NF_TABLES`, `BRIDGE`, `TUN`, `ZRAM`, `BPF_SYSCALL`,
`FANOTIFY`, `WIREGUARD`. Bật chúng, đối chiếu thêm với config kernel arm64 của Armbian.
- Bật `MODULES` thì `build.sh` phải `modules_install` và đưa `/lib/modules` vào rootfs.
- Chạy lại soak sau mỗi lần đổi config (lỗi treo eMMC chưa giải thích được, có thể quay lại).
- **Xong khi:** soak sạch, `nft`, `docker` hoặc container cơ bản chạy.

### Bước 4 — Rootfs Armbian thật
- Đọc tài liệu Armbian build framework hiện hành trước (đừng làm theo trí nhớ). Host build: WSL
  Debian hiện có có thể không được hỗ trợ; kiểm yêu cầu, khả năng cần Ubuntu/Docker.
- Đi 2 nấc: (4a) Armbian dựng **rootfs** cho board userpatches `flp1h188` (arm64, không bootloader),
  kernel vẫn từ `boot/scripts/build.sh`, chặn apt thay kernel; (4b) sau này đưa kernel + patch store
  histb thành một kernel family của Armbian.
- Mạng: DHCP (đừng giữ IP tĩnh `.10`), đặt MAC riêng theo box (đang cố định `02:11:22:33:44:55`),
  ép đổi mật khẩu lần đầu, không để `root/root`. NIC tên `end0`.
- **Xong khi:** `armbian` boot tới SSH, `systemctl is-system-running` = `running`, soak sạch.

### Bước 5 — Đóng gói phát hành
CI xuất boot kit + ảnh rootfs; `fptbox` cài trọn bộ bằng một lệnh; README cho người chưa biết gì.
Ảnh rootfs **không** được chứa khoá/MAC/dữ liệu từ dump. Chỉ giữ một Release `v0.1.0` (dời tag).

### Phần thêm (sau bản đầu)
1. **USB host** (mở rộng ổ đĩa, Wi-Fi USB): `ehci_run()` treo vì bus clock chưa ungate (mục "1. USB
   host"); đối chiếu patch `0003-phy-hisi-inno-usb2-use-MV200...` trong EC6109U.
2. **HDMI**: viết khởi tạo VDP cho MV200 (mục "Màn hình đen").
3. eMMC DDR52 (đọc 45 → 84 MB/s theo EC6109U): chỉ sau khi ổn định lâu.
4. Nhiệt độ/cpufreq: patch `0005-thermal` của EC6109U.

---

## ⚠️ An toàn (đọc trước khi đụng box)
- Box là **Hi3798MV200 CA** (secure boot fuse OTP). **Ghi hỏng bootloader = hard-brick không cứu
  được bằng phần mềm.** TUYỆT ĐỐI không `mmc write` vào block `[0, 0x53000)` (boot/loader/
  loaderbak/trustedcore). `emmctool.py restore` đã khóa vùng này theo mặc định.
- Hướng 1 chạy trong RAM (`go`). **Ngoại lệ duy nhất đã làm:** `fptbox install` ghi chuỗi boot
  (~18 MB) vào phân vùng **`Reserved`** (p21, block `0x2B9000`, rỗng trong dump, ngoài vùng
  bootloader) — có đọc lại xác minh từng byte; ROM gốc vẫn boot bình thường.
- Lỡ hỏng gì (vùng non-bootloader): khôi phục bằng `emmctool.py restore --image emmc_full.img`.
- Dump gốc: `D:\Softwares\Why\Tv Box\FPT FLP1H188 (Hi3798MV200)\emmc_dump\emmc_full.img`
  (ngoài repo). SHA256 `ac0f665df77399156c8745dba49862f9eec4c021dd8c19542075d88266009ebf`.

---

## Trạng thái BOX hiện tại
Chuỗi trong `Reserved` = kernel đã vá (`install` 2026-12-13). Đang chạy **Debian 12 systemd** từ
`emmc-boot`: `systemctl is-system-running` = `running`, SSH `192.168.2.10` (root/root), telnet tắt.
`fptbox catch` từ Debian đi bằng SysRq qua UART (đã thử). `fptbox shell` chỉ dùng được ở shell
initramfs; trong Debian dùng SSH.

---

## ⭐ Tool chính: `tools/fptbox.py` (menu tiếng Việt, hoặc gọi lệnh con)
| Lệnh | Việc |
|---|---|
| `status` | cổng COM (tự dò CH34x), box đang ở đâu (miniboot/fastboot/linux/stock-rom), file build |
| `catch` | về `miniboot#` **từ xa**: `reset` (nếu ở U-Boot) / `reboot -f` qua telnet (Linux mainline) / **SysRq BREAK+b qua UART** (ROM gốc hoặc Linux); rút điện chỉ khi treo cứng |
| `fastboot` | miniboot → XMODEM U-Boot cộng đồng → `fastboot#` (~90 s) |
| `ram-boot` | fastboot → tftp blob/bl31/Image → `go` (không ghi flash) |
| `install` | fastboot → ghi chuỗi boot vào **`Reserved`** + đọc lại so từng byte; manifest `boot/build/emmc-install.json` |
| `emmc-boot` | **thẳng từ miniboot**: `mmc read`×3 → `md` kiểm word đầu → `mw` ETH fixup → `go` (~15 s); `--via-fastboot` nếu cần |
| `dump` / `restore` | theo tên phân vùng / khoảng block / toàn bộ; restore từ chối vùng bootloader |
| `probe` | dò lệnh miniboot (chỉ đọc) → `logs/miniboot_probe.txt` |
| `shell` | chạy lệnh trên box qua telnet |
Thêm `--auto` để tool tự đi tới prompt cần (catch → fastboot).

> **Chạy trong cửa sổ terminal HIỆN RÕ** (không chạy ngầm) để theo dõi trực tiếp từng bước và
> luồng UART — XMODEM ~90 s, ram-boot watch 100-160 s là dài. Windows: mở console riêng
> (`cmd /c start "FPT box" cmd /k "cd /d <repo> && python tools\fptbox.py ..."`). Cổng COM chỉ 1
> chương trình giữ được ⇒ khi cửa sổ đó đang chạy thì **đừng** gọi `fptbox`/`status` ở nơi khác.
> Tool tee vào `logs/fptbox_uart.log` — đọc file này để phân tích sau khi xong.

**Miniboot (đã dò):** có `mmc read/write` (block **thập phân**), `md` (độ dài **byte**, chia hết 4),
`mw`, `setenv`, `go`, `usb`, `loadx`, `reset`, `bootm` (ép ADVCA). **Không** có `help`, `tftp`,
`crc32`, `cmp`, `fatload`; env **không có `bootcmd`** ⇒ không thể tự boot chuỗi của ta khi cắm
điện — **UART vẫn bắt buộc** mỗi lần boot (chỉ còn Ctrl+C + vài lệnh, ~15 s).

**ETH fixup khi boot từ miniboot:** miniboot không khởi tạo FEPHY (PHY ở MDIO addr 1, clock
tắt) ⇒ kernel thấy `phy_id=0`, `ip link set eth0 up` treo 1 CPU. `fptbox` ghi lại 4 thanh ghi mà
fastboot để lại (`logs/crg_perictrl_mini_vs_fast.json`, `boot/scripts/snap_regs.py`):
CRG `0xd0=0x3`, `0x118=0x420001`, `0x388=0x1`, perictrl `0x118=0x3000002` (FEPHY addr 2).
Việc sau: đưa vào kernel/BL31 để khỏi phụ thuộc tool.

---
## Cách trở lại `fastboot#` (bắt đầu mọi vòng test)
UART = **COM6 @ 115200** (adapter CH341; trước đây là COM7 — số COM đổi theo cổng USB, kiểm bằng
`python -m serial.tools.list_ports`; mọi lệnh dưới thêm `--port COM6`).
Server/laptop Wi-Fi = **192.168.2.6**, box = **192.168.2.10**.
1. Chạy bắt miniboot rồi cắm điện: `python tools/emmctool.py --port COM6 catch`  (flood Ctrl+C)
2. Nạp U-Boot cộng đồng vào RAM (~90 s XMODEM):
   `python tools/emmctool.py --port COM6 bootstrap --fastboot firmware/fastboot-hi3798mv2dma-64.bin`
   → tới dấu nhắc `fastboot#`.
3. Boot kernel: `python tools/emmctool.py --port COM6 kboot --watch 60`
4. Điều khiển qua mạng (nhanh hơn UART): `python tools/boxsh.py "uname -a" "cat /proc/partitions"`
   (telnet 192.168.2.10:23, không mật khẩu — chỉ LAN).
5. **Khởi động lại KHÔNG cần rút điện** (khi box còn sống): bật `catch` rồi gửi `reboot -f` qua
   telnet → PSCI SYSTEM_RESET → box reset → bắt được miniboot. Chỉ treo cứng mới phải rút điện.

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

Artifacts (`boot/build/`, gitignored, tái tạo bằng `boot/scripts/build.sh`):
`Image` (14.6MB, initramfs nhúng), `hi3798mv200-fpt-flp1h188-psci.dtb`, `blob.bin` (106KB,
mang DTB board), `bl31.bin` (đã vá GIC), `kernel.config`.

## ✅ Vòng 3 ĐÃ LÀM (2026-12-08) — ethernet / eMMC / watchdog
Chi tiết: [`boot/README.md`](boot/README.md) mục "Vòng 3". Tóm tắt:
- **Ethernet OK**: `hisi_femac` + FEPHY addr 2, link 100M/Full, **≈90 Mbit/s** (wget 15 MB/1.37 s).
  "Treo" ở vòng 2 thật ra là do chưa có ngắt timer (PHY reset ngủ 520 ms mãi không dậy).
  `/init` đặt IP tĩnh 192.168.2.10/24 và mở `telnetd`.
- **eMMC đọc-only OK**: 50 MHz SDR 8-bit, **≈44 MB/s**, đủ 30 phân vùng qua `blkdevparts=`;
  `/init` chờ `mmcblk0` rồi `force_ro=1` (đã kiểm `ro=1`). md5 trùng dump ở `bootargs`, `kernel`,
  `rootfsbak`; chỉ khác trong `configs` (p17, ROM gốc tự ghi) ⇒ đọc chính xác.
- **Watchdog OK**: SP805 stage1 bật thật sự chạy (box reset sau ~340 s = 2×170 s). Vá driver
  `boot/patches/linux-0001-watchdog-histb-adopt-a-running-counter.patch` để kernel nhận và ping.
- **reboot OK** qua PSCI SYSTEM_RESET.
- **HDMI chưa được**: VDP probe/bind, DRM ép HDMI-A-1 1280x720, nhưng toàn bộ thanh ghi VDP đọc 0
  (`vblank wait timed out`). `CRG54`=0x400d0019 (bit30 VOU_SRST_REQ bật bởi driver); xoá bit30 khi
  HD domain đang có clock ⇒ **treo bus** (giống mô tả MV200H trong driver, khác EC6109U).
  Chuỗi của ta không có ai khởi tạo hiển thị trước kernel (logo chỉ có khi loader gốc chạy).
  Đang `disabled` trong DTS.

## Màn hình đen (HDMI) — đã điều tra (2026-12-08)
- **Logo FPT do miniboot vẽ khi autoboot**, ngay sau `Press Ctrl+C quit autoboot` (đo: tín hiệu HDMI
  xuất hiện ở 5,5 s, trước khi nạp Secure OS) — `boot/scripts/logo_timeline.py` + capture card.
  Chuỗi của ta bắt miniboot **trước** đó ⇒ phần cứng hiển thị nguội: `CRG54=0x40000000`
  (VOU reset bit30 bật, mọi clock tắt), không có prompt nào sau lúc vẽ logo để "mượn" trạng thái.
- `ca ca_logo` có trong danh sách nhưng bản này trả "Not support this command".
- Driver mainline `histb-vdp4` viết cho **MV200H** (bit30 phải BẬT); trên MV200 của ta (giống
  EC6109U) VDP đọc toàn 0, xoá bit30 khi có clock ⇒ treo bus. ⇒ **Cần viết lại phần khởi tạo VDP/HDMI
  cho MV200** theo SDK HiSTB (`HiSTBLinuxV100R005`, drv disp/hdmi) — việc driver lớn, làm riêng.
- Kiểm tra hình tự động: `python tools/grabframe.py` (capture card "USB Video", index 0, 1080p;
  đóng app Camera trước).

## GitHub Actions
`.github/workflows/build.yml` (runner Ubuntu + container `debian:trixie`): `boot/scripts/build.sh`
→ đóng gói **boot kit** `flp1h188-bootkit-<kernel>-<ngày>-r<run>.tar.xz` (cấu trúc giống repo:
`boot/build`, `tools`, `firmware`, `README.md` = `boot/kit-README.md`) → artifact; tag `v*` hoặc
chạy tay + `publish` → GitHub Release. Nguồn ghim ở `boot/sources.env`.
**Chỉ giữ một Release `v0.1.0`** (ý người dùng): ra bản mới thì commit, push, rồi dời tag:
`git tag -f -a v0.1.0 -m ... && git push -f origin v0.1.0`. Workflow tự xoá Release cũ của tag.
Repo: https://github.com/thanhnhu/FPT-4K-FLP1H188 (public). Trên git chỉ có `logs/uart_boot_full.log`;
mọi transcript/ảnh khác trong `logs/` là **cục bộ** (gitignore).

## ✅ VÒNG 4 — Debian thật trên eMMC (ĐẠT 2026-12-08)
### 0. Thành quả
Box chạy **Debian 12 (bookworm) arm64** thật từ eMMC, tương tác qua UART như root:
```
Linux 7.4.0-rc5-flp1h188 aarch64
PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"
uid=0(root)   /dev/mmcblk0p24  396M  226M  140M  62% /
```
Chuỗi: vendor fastboot `go` → stage1 → TF-A BL31 → kernel mainline (RAM) → initramfs →
**switch_root vào eMMC p24** (`download`, 512M, nằm trên write-guard `0x53000` nên ghi an toàn).

**Quy trình provisioning (đã chạy, lặp lại được):**
1. `debootstrap` Debian bookworm arm64 minbase trong WSL (qemu-aarch64-static binfmt) → `~/hb/deb-rootfs`.
2. Đóng gói ext4: `mke2fs -d deb-rootfs -t ext4 out/rootfs.ext4 440M` → `gzip` → `out/rootfs.ext4.gz` (107M).
3. Serve HTTP tại `.6`: `python -m http.server 8080 --bind 192.168.2.6` (thư mục chứa `rootfs.ext4.gz`).
4. RAM-boot kernel (initramfs shell), rồi trên box:
   `echo 0 > /sys/block/mmcblk0/force_ro` → `wget -O- http://192.168.2.6:8080/rootfs.ext4.gz | gunzip | dd of=/dev/mmcblk0p24 bs=1M`.
5. Boot kernel với bootarg `fptroot=/dev/mmcblk0p24` → `/init` tự mount + `switch_root`.
   Dùng `fptinit=/bin/sh` để kiểm rootfs trần (chưa có systemd); bỏ đi để chạy `/sbin/init`.

**`/init` handoff** (`boot/initramfs/init`): đọc `fptroot=`/`fptinit=` từ cmdline, clear `force_ro`,
mount, `mount --move` dev/proc/sys, `exec switch_root`. Mount lỗi → rơi về shell initramfs (fallback an toàn).
**KHÔNG có feeder watchdog userspace** — USB tắt nên box ổn định, watchdog core tự ping SP805
(`CONFIG_WATCHDOG_OPEN_TIMEOUT=0`); feeder nền bị `switch_root` bỏ rơi rồi spin → đã gỡ hẳn.

**DTS mặc định** hiện có `fptroot=/dev/mmcblk0p24 fptinit=/bin/sh` → box boot thẳng vào Debian eMMC.
Bỏ 2 token này (restage-blob) để quay về shell initramfs.

### 0b. Nâng lên Debian systemd đầy đủ (2026-12-08) — ĐÃ CHẠY, còn 1 blocker eMMC
Rootfs minbase đã nâng thành **Debian systemd đủ dùng** (chroot qemu cài `systemd-sysv openssh-server
ifupdown iproute2 dbus udev`; hostname `flp1h188`; pass root `root`; `PermitRootLogin yes`;
getty `ttyAMA0`; fstab p24). Script: `boot/rootfs/mkrootfs_full.sh` → `boot/rootfs/pack_rootfs.sh` (ảnh ra `boot/build/`) (mke2fs -d 480M).
- **Kernel cần `CONFIG_CGROUPS`** cho systemd (thiếu → "Failed to mount API filesystems" → freeze).
  Đã thêm CGROUPS + controllers vào `boot/kconfig/05-flp1h188.txt` + check trong build.sh. **systemd
  boot đầy đủ**: multi-user.target, serial-getty@ttyAMA0 (login `flp1h188 login:`), ssh.service active.
- **NIC đổi tên `eth0 → end0`** (systemd predictable naming) → `networking.service` (ifupdown eth0) FAIL.
  Sửa `/etc/network/interfaces` dùng `end0` tĩnh `.10`. Đưa lên bằng `ip` (nhẹ) OK; **`systemctl restart
  networking` thì gây treo** (xem dưới). Đã **đăng nhập SSH root/root từ PC** (`end0 192.168.2.10`,
  banner OpenSSH 9.2p1) — xác nhận SSH + getty hoạt động.

### Treo khi GHI eMMC dưới tải — đã hết với `linux-0003` (2026-12-13)
Bản vá `boot/patches/linux-0003-mmc-dw_mmc-load-tolerant-watchdog-margin.patch` (lấy từ
`third_party/ec6109u-histb-research`, cùng SoC): nới biên watchdog phần mềm của `dw_mmc`.
Kèm `CONFIG_SOFTLOCKUP_DETECTOR` + `CONFIG_DETECT_HUNG_TASK` để lần sau treo còn có log.

| Phép thử | Kernel cũ (#12) | Kernel mới (#13) |
|---|---|---|
| initramfs, 40 × ghi 64 MB + CPU + mạng | qua (1 lần `Data timeout`) | qua (1 lần `Data timeout`) |
| systemd, ghi 32 MB + fsync nhỏ liên tục | **treo** (`rcu_preempt stall`, CPU1 không nhận NMI) | 5 phút 95/95 và **30 phút 566/566**, `dmesg` sạch |
| initramfs, `dd` ghi lại rootfs 480 MB | **treo** 1 lần (lần trước đó qua) | qua |

**Chưa chắc chắn:** trước khi kernel cũ treo không có dòng `Data timeout` nào, nên chưa giải thích được
vì sao nới biên watchdog lại hết treo. Kernel mới khác kernel cũ ở `linux-0003` + 2 detector. Nếu treo
lại: xem log softlockup, rồi thử ro + overlay tmpfs (cần bật `CONFIG_OVERLAY_FS` và tự dựng overlay
trong `boot/initramfs/init`; `systemd.volatile=overlay` chỉ có tác dụng trong initrd chạy systemd nên
**không dùng được** với initramfs BusyBox của ta).

**Luôn provisioning (ghi p24) bằng kernel đã vá.** Rootfs ghi lại như cũ: blob provisioning
(`boot/scripts/restage_prov.sh`) → `ram-boot` → HTTP `.6` (`python -m http.server 8080 --bind 192.168.2.6 --directory boot/build`) → `wget | gunzip | dd of=/dev/mmcblk0p24` →
đọc lại so md5 → `restage-blob.sh ""` → `ram-boot`. md5 ảnh giải nén (480 MiB):
`3869b01d5b315eceac6ca431a8b9d25b`.

**Đã xử lý thêm trong `boot/initramfs/init`:**
- Mount thử p24 chỉ đọc; chỉ `switch_root` khi có init, không thì về shell (box chưa cài Debian
  giữ nguyên dữ liệu ROM gốc trong p24).
- Trước `switch_root`: tắt `telnetd` (root shell không mật khẩu) và gỡ IP khỏi NIC (không thì
  `ifup` fail "Address already assigned").

**Còn lại:** ảnh `rootfs.ext4.gz` hiện có vẫn ghi `eth0` (NIC là `end0`). Sau khi ghi lại ảnh, sửa:
`sed -i 's/\\beth0\\b/end0/g' /etc/network/interfaces`. `boot/rootfs/mkrootfs_full.sh` đã sửa cho
lần build ảnh sau (rootfs không nằm trong boot kit).

### 0c. Nạp U-Boot qua XMODEM hay đứt giữa chừng — ĐÃ VÁ
`tools/emmctool.py xmodem_send`: chờ ACK rộng (1s, không chậm ca tốt) + drain input trước khi gửi lại +
16 lần thử/block + pacing 1.5ms/block → link CH341 không còn đứt. `do_bootstrap` tự thử `loadx` lại
tối đa 6 lần **tại miniboot#** (flood Ctrl+C giành prompt) nên 1 lần cắm điện là đủ, không rơi ROM gốc.

### 1. USB host — THỬ RỒI, treo khi boot (tạm gác)
Patch store đã có đủ USB2 MV200: `205-*` (inno-usb2 PHY), `265-*` (quirk suspend EHCI/OHCI), dtsi mô tả
`usb2_phy1`@9865000, `ohci`@9880000, `ehci`@9890000. Kernel đã built-in `PHY_HISI_INNO_USB2`,
ehci/ohci-platform, `USB_STORAGE`, SCSI/sd, ext4/vfat.

Bật `&usb2_phy1/&ehci/&ohci = okay` → trên phần cứng: **inno-phy probe ("Support 2 ports")**, ehci/ohci
**map được irq+iomem**, NHƯNG `ehci_run()` **treo cứng CPU ở AXI read** (không bao giờ tới
`USB 2.0 started`) → đơ → watchdog reset ~58s. (4 CPU thì thấy `rcu_preempt stall` lúc 22s; `maxcpus=1`
cũng treo y hệt ngay tại `ehci ... irq, io mem`.) **Reset "58s" ở các vòng debug trước đều do đúng cái
này** — KHÔNG phải watchdog/init/SMP (đã chẩn nhầm 2 lần).

Gốc rễ (theo patch `265-02`): EHCI+OHCI của 1 cụm cổng USB2 **chung 1 bus-clock + 1 reset**; nếu
functional-clock chưa ungate thì **mọi MMIO treo CPU ở AXI**. Tức CRG MV200 (`510-02`) hoặc inno-phy chưa
bật bus-clock trước khi ehci đọc thanh ghi. **Sửa clock SoC = việc riêng để sau.** → Đã **revert USB về
disabled** trong DTS cho boot ổn định lại như Vòng 3.

> NFS-root (phương án xét ban đầu) bỏ: Win 11 Home không có Server for NFS, WSL NAT (172.20.x)
> không tới `.6`. eMMC + HTTP (mục 0) ít can thiệp hơn và bền hơn → đã chọn và làm xong.

**Tooling note:** `fptbox catch` đôi khi báo "KHÔNG bắt được" nhưng box VẪN vào miniboot# (false-negative).
Sau catch chạy `status` xác nhận `UART: miniboot` rồi `fastboot` + `ram-boot`.

### 2. (cũ) các mục còn lại
- **HDMI** (tuỳ chọn, khó): thử đúng thứ tự EC6109U (xoá bit30 TRƯỚC khi bật clock HD / pixel),
   đo `md.l 0xf8a220d8`/`0xf8cc0000` ở `fastboot#` khi KHÔNG ngắt miniboot sớm (để loader dựng
   logo) rồi so; hoặc simple-framebuffer trên logo của loader. Kiểm hình: HDMI → capture card
   "USB Video" trên laptop, chụp bằng OpenCV (đóng app Camera trước).
- **USB3** (nếu cổng dùng là USB3): build lại kernel thêm `CONFIG_USB_DWC3=y` +
   `CONFIG_PHY_HISTB_COMBPHY=y`, rồi bật `&usb2_phy2 / &combphy / &xhci = okay` trong DTS.
- Cân nhắc boot không cần UART: hiện mỗi lần vẫn phải `catch`+`bootstrap` qua COM6.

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
  HB=/root/hb bash /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/scripts/build.sh   # nguồn ghim boot/sources.env
  # chỉ đổi bootargs / DTS (build lại dtb + blob):
  HB=/root/hb bash /mnt/d/Working/Projects/tvbox/FPT-4K-FLP1H188/boot/scripts/restage-blob.sh "<bootargs hoặc rỗng>"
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
- **Tailscale trên PC** quảng bá route `192.168.2.0/24` (metric 5) đè route LAN: ping `.10` ra TTL=63,
  telnet/SSH bị từ chối. `boxsh.py`/`fptbox.py` đã bind nguồn `192.168.2.6`; SSH tay thì tắt Tailscale
  hoặc `ssh -b 192.168.2.6`.
- `python` là shim pyenv-win: tham số chứa `< > |` hay nhiều dòng bị cmd nuốt → để lệnh trong file.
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
- Fastboot in `N blocks written: OK` (không phải `write: OK`) — đã sửa trong emmctool/fptbox.
- **Đừng đưa `reset` vào danh sách lệnh dò** ở miniboot: nó reboot ngay (đã lỡ một lần, vô hại).
- Miniboot: `?` liệt kê lệnh (và `<lệnh> ?` liệt kê lệnh con). **TUYỆT ĐỐI KHÔNG** gõ `ca otpwrite`,
  `ca burnflash`, `ca aa_BurnFlashName`, `ca encryptboot`, `saveenv`, `clearenv` (OTP/flash, không đảo ngược).
- codeload GitHub trả **429** khi tải tarball dồn dập → `build.sh` retry rồi fallback `git fetch --depth 1`.
- **Treo bus (MMIO kẹt) thì watchdog không reset được** → chỉ rút điện mới gỡ. Đừng thử `devmem`
  vào khối chưa chắc (VDP/CRG54 bit30) khi không có người ở cạnh box.
- `force_ro` phải đặt SAU khi `mmcblk0` xuất hiện (mmc probe async, có thể muộn hơn `/init`).
- Lệnh dài qua telnet bị line-editor busybox ngắt dòng khi echo → `boxsh.py` bọc output bằng
  marker riêng, không parse phần echo.
- `boot/patches/linux-*.patch` + `tfa-*.patch` được `build.sh` tự áp (idempotent); patch nào không áp được
  sẽ làm build dừng.

---

## Lịch sử commit
`git log --oneline` trong repo. Mốc chính: Initial (tooling/dump) → research → boot-chain
artifacts → VONG 1 PASSED → VONG 2 PASSED (kernel → shell) → **VONG 3 PASSED** (eth/eMMC/wdt).

## Memory (tự nạp ở phiên sau của project này)
`tvbox-armbian-h1-boot-chain`, `hi3798mv200-ca-emmc-dump-method`, `fpt-flp1h188-box-identity`
(ở `C:\Users\Admin\.claude\projects\d--Working-Projects-hass\memory\`).
