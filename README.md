<div align="center">
  <img src="assets/hsa_bot_logo.png" alt="HSA Exam Slot Monitor Logo" width="128" />
  <h1>HSA Exam Slot Monitor</h1>
  <p>Bot Python bất đồng bộ theo dõi lịch mở đăng ký & chỗ trống ca thi HSA, điều khiển 100% qua <strong>Discord Bot</strong>, hỗ trợ nhiều tài khoản và kèm Userscript hỗ trợ thao tác nhanh.</p>
</div>

> [!CAUTION]
> **Miễn trừ trách nhiệm (Disclaimer)**
> - Đây là **dự án mã nguồn mở độc lập** phục vụ mục đích học tập, nghiên cứu cá nhân và hỗ trợ theo dõi thông tin công khai.
> - Dự án này **KHÔNG trực thuộc, KHÔNG liên kết, KHÔNG được tài trợ hoặc xác nhận** bởi **Đại học Quốc gia Hà Nội (VNU / ĐHQGHN)**, **Viện Quản lý chất lượng và Khảo thí**, hay **Ban tổ chức Kỳ thi Đánh giá năng lực (HSA)**. Mọi tên gọi, ký hiệu và nhãn hiệu thuộc quyền sở hữu của chủ sở hữu tương ứng.
> - Công cụ **không** vượt CAPTCHA, **không** vượt phòng chờ (waiting room) và **không** tự động gửi đăng ký/nộp bài hộ thí sinh — người dùng tự thao tác xác nhận thủ công và tự chịu hoàn toàn trách nhiệm khi sử dụng, bao gồm việc tuân thủ quy chế kỳ thi và điều khoản dịch vụ của hệ thống.

---

## Tính năng chính

- **Quản lý 100% trên Discord (20 Slash Commands `/`)**:
  - Tự động dọn kênh mặc định, gắn role Owner và dựng sẵn bộ kênh (`#🔔-san-ca-thi`, `#🎮-dieu-khien`, `#📅-lich-va-diem-tin`, `#🧾-live-logs`) ngay khi mời bot vào server riêng.
  - Đẩy log hoạt động trực tiếp về Discord, nút bấm 1 chạm mở nhanh trang tạo tài khoản / hồ sơ / đăng ký ca thi.
- **Tự nhận diện giai đoạn theo ngày (`/today`)**:
  - Đối chiếu ngày hiện tại (UTC+7) với lịch QĐ 6886/QĐ-ĐHQGHN (2027) và cờ API công khai (`/v1/config`, `/v1/exam/periods`), tự chuyển chế độ tiết kiệm pin ngày chưa mở cổng và tự bật Turbo sát giờ G.
- **Không giới hạn nhiều hồ sơ lọc (Multi-Profile)**:
  - Quét chung 1 luồng API công khai, mỗi hồ sơ (`acc1`, `acc2`,...) có riêng ưu tiên địa điểm (trái → phải, hỗ trợ cả tiếng Việt không dấu), ca đẹp, cặp 2 đợt cách nhau ≥28 ngày (`702+704`, `703+705`) và kênh/tag Discord riêng.
- **Chuẩn hóa ảnh hồ sơ HSA tích hợp (`/photo` & Dashboard)**:
  - Tự crop ảnh chân dung `3:4` (`≥600×800`, `<1MB`) và nén ảnh CCCD (`<3MB`) ngay trong Discord hoặc trên Dashboard local.
- **Userscript hỗ trợ trình duyệt (`scripts/hsa_monitor_helper.user.js`)**:
  - Kết nối 2 chiều với Dashboard local (`127.0.0.1:8000`), tự dẫn đến đúng ca ưu tiên và **dừng tại nút `Xác nhận và đăng ký`** để người dùng tự xác nhận.

---

## Bắt đầu nhanh (3 bước)

### 1. Tạo Discord Bot
1. Vào [Discord Developer Portal](https://discord.com/developers/applications) → **New Application** → tab **Bot** → **Reset Token** để lấy `DISCORD_TOKEN` *(khuyên tắt **Public Bot** và bật **Message Content Intent**)*.
2. Mở tab **OAuth2 → URL Generator** → chọn `bot` + `applications.commands` → cấp quyền **Administrator** (nếu mời vào server trống riêng để bot tự dựng kênh) hoặc `Send Messages` + `Embed Links` + `Read Message History`.

### 2. Cài đặt & chạy

**Windows PC:**
```bat
pip install -r requirements.txt
scripts\run.bat
```

**Termux (Android) / Linux:**
```bash
pip install -r requirements.txt
chmod +x scripts/run.sh
./scripts/run.sh start
```

**Chạy trực tiếp / Cloud (Render, Koyeb, VPS, Pterodactyl):**
```bash
pip install -r requirements.txt
python3 main.py --setup   # Dán DISCORD_TOKEN (không cần sửa file thủ công)
python3 main.py --check   # Kiểm tra nhanh cấu hình & kết nối API
python3 main.py           # Khởi chạy bot + Dashboard (tự nhận biến PORT nếu có)
```

> Lần chạy đầu chưa có `.env`, trình cài nhanh sẽ hỏi `DISCORD_TOKEN`. Khi mời bot vào server trống riêng, bot tự lưu ID kênh & Owner vào SQLite (`hsa_monitor.db`).

### 3. Các lệnh Discord hay dùng

| Lệnh | Công dụng |
| :--- | :--- |
| `/today` | Xem hôm nay đã mở lập tài khoản / đăng ký ca thi chưa |
| `/links` | Hiện dàn nút bấm 1 chạm vào các trang Tạo TK / Hồ sơ / ĐK ca thi |
| `/photo` | Gửi ảnh từ điện thoại để cắt chân dung `3:4 (<1MB)` hoặc nén CCCD `(<3MB)` |
| `/filter` | Chỉnh nóng địa điểm ưu tiên, ca đẹp, đợt thi cho từng hồ sơ |
| `/pair` · `/booked` | Chỉnh cặp 2 đợt cách ≥28 ngày & ghi nhận ca đã đăng ký |
| `/profiles` | Thêm / sửa kênh & tag riêng / xóa hồ sơ (`acc1`, `acc2`...) |
| `/config` · `/logs` | Đổi nhịp quét, tiết kiệm pin, xem log & chế độ đẩy log live |
| `/status` · `/schedule` · `/locations` | Xem trạng thái bot, lịch thi 2027 & danh sách điểm thi |

---

## Cấu trúc dự án

```text
hsa-slot-monitor/
├── main.py                      # Entrypoint (main.py | --setup | --check)
├── requirements.txt             # Thư viện Python (aiohttp, fastapi, uvicorn, Pillow)
├── .env.example                 # Mẫu biến môi trường
├── src/
│   ├── bot.py                   # Core scanner, Discord Gateway/REST & Auto-Provision
│   ├── config.py                # BotConfig, lịch HSA 2027, Slash Commands, bộ lọc tiếng Việt
│   ├── storage.py               # SQLite3 WAL (auto-checkpoint)
│   ├── dashboard.py             # FastAPI Dashboard (127.0.0.1:8000 / $PORT)
│   ├── photo_prep.py            # Xử lý ảnh chân dung 3:4 & CCCD
│   └── recaptcha.py             # Điều phối nhập X-Recaptcha-Token thủ công
├── scripts/
│   ├── run.sh                   # Launcher Termux (tmux + wake-lock)
│   ├── run.bat                  # Launcher Windows PC
│   └── hsa_monitor_helper.user.js
├── assets/
│   └── hsa_bot_logo.png
└── docs/
    ├── API_VERIFICATION.md      # Tài liệu kỹ thuật & JSON mẫu các endpoint (dành cho Dev)
    └── HSA_API_REPORT.pdf       # Bản tổng hợp báo cáo API dạng PDF
```

---

## Dành cho Developer

- Toàn bộ HTTP/WebSocket sử dụng **1 `aiohttp.ClientSession` duy nhất** (không dùng `requests`, không dùng `discord.py`), lưu trạng thái bằng **SQLite3 WAL** và ghi log qua module `logging`.
- Chi tiết các endpoint công khai/xác thực, schema phản hồi JSON, cơ chế cookie/CSRF và cấu trúc DOM trang đăng ký được ghi rõ trong:
  - [`docs/API_VERIFICATION.md`](docs/API_VERIFICATION.md)
  - [`docs/HSA_API_REPORT.pdf`](docs/HSA_API_REPORT.pdf)
- Tham khảo đầy đủ biến môi trường tuỳ chọn tại [`.env.example`](.env.example).
