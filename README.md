# HSA Exam Slot Monitor (Multi-Account + Discord Bot Edition)

Bot Python 100% bất đồng bộ (`aiohttp` + SQLite WAL + FastAPI) giám sát slot đăng ký thi **HSA — Đánh giá năng lực ĐHQG Hà Nội** (`id.hsa.edu.vn` / `api.hsa.edu.vn`), chạy mượt trên cả **Windows/macOS/Linux PC** và **Termux (Android)**.

Hỗ trợ **không giới hạn số tài khoản** (`acc1`, `acc2`, `acc3`...), điều khiển & nhận cảnh báo qua **Discord Bot** (Slash Commands `/...` + Embed + nút bấm mở thẳng `/dang-ky-thi`), kết nối 2 chiều với **Userscript `v2.0.0`** trên từng Chrome Profile.

---

## Cấu trúc thư mục

```text
hsa-slot-monitor/
├── main.py                  # Entrypoint (python3 main.py | --setup | --check)
├── requirements.txt
├── .env.example
├── src/
│   ├── bot.py               # Core HSA scanner + Discord Bot + Auto-Provision
│   ├── config.py            # Cấu hình, lịch HSA 2027 (QĐ 6886), Slash Commands
│   ├── storage.py           # SQLite3 WAL (auto-checkpoint)
│   ├── dashboard.py         # FastAPI Dashboard (127.0.0.1:8000)
│   ├── photo_prep.py        # Cắt ảnh chân dung 3:4 (<1MB) & nén CCCD (<3MB)
│   └── recaptcha.py         # Điều phối reCAPTCHA thủ công
├── scripts/
│   ├── run.sh               # Khởi chạy nền Termux (tmux + wake-lock)
│   ├── run.bat              # Khởi chạy nhanh Windows PC
│   └── hsa_monitor_helper.user.js
├── assets/
│   └── hsa_bot_logo.png
└── docs/
    ├── API_VERIFICATION.md
    └── HSA_API_REPORT.pdf
```

---

## Lịch thi HSA 2027 chính thức (QĐ 6886/QĐ-ĐHQGHN — 25/12/2026)

- **Lập tài khoản dự thi**: `09:00 ngày 08/01/2027` → `17:00 ngày 23/01/2027`
- **Mở cổng ĐĂNG KÝ CA THI**: **`08:00 ngày 24/01/2027`** → `17:00 ngày 30/01/2027`
- **5 đợt thi**: `HSA 701` (`13–14/03`), `702` (`27–28/03`), `703` (`10–11/04`), `704` (`24–25/04`), `705` (`08–09/05`)
- **Quy chế**: Tối đa **2 lượt/năm**, cách nhau tối thiểu **28 ngày** (mặc định cặp `702+704,703+705`). Lệ phí **520.000đ/lượt** (nộp trong 96 giờ).

---

## Tính năng nổi bật

- **Không giới hạn Multi-Account (`acc1`, `acc2`, `acc3`, ... `accN`)**:
  - Dùng chung **1 luồng quét API công khai** (`/v1/exam/periods` + `/v1/exam/batches/{id}/availability`) — không nhân số request lên server HSA.
  - Mỗi tài khoản có bộ lọc riêng (`locations`, `shifts`, `periods`, `target_pairs`), tiến độ `0/2 → 2/2` riêng, và tùy chọn **Discord Channel ID / User ID tag riêng**.
  - Chia sẻ chung cooldown **90 giây** khi bất kỳ tài khoản nào gặp ca hết chỗ trên web.
- **Discord Bot thuần `aiohttp` (không cần `discord.py`)**:
  - Gửi Embed đẹp kèm nút link **`🔗 Mở trang đăng ký HSA`** + tag `<@DISCORD_UID>`.
  - Tự động đăng ký **Slash Commands (`/status`, `/profiles`, `/filter`, `/pair`, `/booked`, `/schedule`, `/locations`, `/scan`, `/pause`, `/resume`, `/test`, `/relogin`, `/recaptcha`, `/help`)** và hỗ trợ cả lệnh `!` (tự fallback nếu quên bật *Message Content Intent*).
- **Userscript `v2.0.0` (`hsa_monitor_helper.user.js`)**:
  - Mỗi **Chrome Profile** lưu riêng 1 mã tài khoản (`acc1`, `acc2`, `acc3`...) — chạy song song nhiều cửa sổ không xung đột.
  - Tự bấm dẫn đường nhanh (`Kỳ → Đợt → Điểm → Ca` khớp chuẩn `data-slot-code`) và **dừng ngay tại nút `Xác nhận và đăng ký`** để bạn tự bấm xác nhận.
  - Tự phát hiện hết chỗ → báo bot đổi ca; tự đọc popup hạn nộp lệ phí 96h & đồng bộ `/danh-sach-dang-ky`; **kêu bíp + nháy đỏ ngay nếu rớt phiên đăng nhập (`hsa_csrf`)** trước giờ G.
- **Radar giờ G + Auto-Turbo CDN sync**: tự đo độ lệch đồng hồ server (`clock_skew_ms`), nhắc T-15p/T-5p/T-1p, đồng bộ nhịp Turbo theo `Age`/`s-maxage=30`, báo ngay khi `/v1/config` đổi cờ `waitingRoom` / `recaptcha`.
- **Chuẩn hóa ảnh hồ sơ HSA tích hợp sẵn (`photo_prep.py` + Dashboard)**: tự crop tỉ lệ `3:4` (`≥600×800`, `<1MB`) cho ảnh chân dung và nén `<3MB` cho ảnh CCCD đúng thông số từ `GET /v1/config` (dùng trực tiếp trên Dashboard `127.0.0.1:8000` hoặc CLI `python3 photo_prep.py portrait in.jpg out.jpg`).
- **Tự kiểm tra cấu hình (`python3 main.py --check`)**: test nhanh `.env`, thư viện Pillow, kết nối live tới `https://api.hsa.edu.vn` và độ lệch đồng hồ trước giờ G.

---

## 1. Tạo Discord Bot (mất 2 phút)

1. Vào **[Discord Developer Portal](https://discord.com/developers/applications)** → **New Application** → đặt tên (VD `HSA Monitor`).
2. Vào tab **Bot** → bấm **Reset Token** → copy **Bot Token** dán vào `DISCORD_TOKEN`.
   - *(Tùy chọn)* Bật **Message Content Intent** nếu muốn gõ thêm lệnh `!status` trong kênh server (Slash Commands `/status` luôn hoạt động kể cả khi tắt).
3. Vào tab **OAuth2 → URL Generator**:
   - Scopes: tích **`bot`** và **`applications.commands`**.
   - Bot Permissions: tích **`Send Messages`**, **`Embed Links`**, **`Read Message History`**.
   - Mở link vừa tạo để mời bot vào Server Discord riêng của bạn.
4. Trong Discord, vào **Settings → Advanced → bật Developer Mode**:
   - Chuột phải kênh muốn nhận thông báo → **Copy Channel ID** → dán vào `DISCORD_CHANNEL_ID`.
   - Chuột phải avatar của bạn → **Copy User ID** → dán vào `DISCORD_UID`.

---

## 2. Chạy trên Windows PC (Khuyên dùng sáng 24/01)

1. Cài **Python 3.11+** (nhớ tích *Add python.exe to PATH*).
2. Copy file `.env.example` thành `.env` và điền `DISCORD_TOKEN`, `DISCORD_CHANNEL_ID`, `DISCORD_UID`.
3. Double-click **`scripts/run.bat`** — tự cài thư viện, hỏi 3 thông tin Discord lần đầu, mở Dashboard `http://127.0.0.1:8000` và chạy bot.
4. Tạo **2 (hoặc nhiều) Chrome Profile** cho từng tài khoản HSA:
   - Cài **Tampermonkey** trên mỗi Chrome Profile → bấm nút **`🧩 Userscript`** trên Dashboard để cài `hsa_monitor_helper.user.js`.
   - Mở `https://id.hsa.edu.vn/dang-ky-thi` → bấm vào nhãn **`acc1`** trên thanh mini góc dưới phải để đặt mã profile khớp với Dashboard (`acc1`, `acc2`, `acc3`...).

---

## 3. Chạy trên Termux (Android — Treo 24/7)

```bash
pkg update && pkg upgrade -y
pkg install -y python tmux termux-api
cd ~/hsa-slot-monitor
pip install -r requirements.txt
cp .env.example .env && nano .env
chmod +x scripts/run.sh
./scripts/run.sh start
```

Các lệnh quản lý trên Termux:
```bash
./scripts/run.sh status   # Xem trạng thái
./scripts/run.sh attach   # Xem console tmux (thoát nền: Ctrl+B rồi D)
./scripts/run.sh logs     # Xem file log hsa_monitor.log
./scripts/run.sh stop     # Dừng bot & nhả termux-wake-unlock
```

---

## 4. Lấy `X-Recaptcha-Token` thủ công (chỉ khi bật `HSA_USE_AUTH=true`)

Ở chế độ `/v1/` mặc định, quét lịch thi **không cần đăng nhập**. Nếu sau này bật đăng nhập + reCAPTCHA:
1. Mở Chrome → `https://id.hsa.edu.vn` → `F12` → tab **Network** → lọc `login`.
2. Đăng nhập → chọn request `login` → **Request Headers** → copy `x-recaptcha-token`.
3. Gửi trên Discord: `/recaptcha token:<token_vừa_copy>` (hoặc `!recaptcha <token>`).
