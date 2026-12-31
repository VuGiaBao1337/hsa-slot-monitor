<div align="center">
  <img src="assets/hsa_bot_logo.png" alt="HSA Exam Slot Monitor Logo" width="128" />
  <h1>HSA Exam Slot Monitor & Local-First Helper</h1>
  <p>Hệ sinh thái săn ca thi HSA gồm <strong>Userscript v3.0.0 Local-First</strong> (tự chủ 0ms ngay trên trình duyệt cho giờ mở cổng 08:00) kết hợp <strong>Bot Python Discord</strong> chạy ngầm 24/7 săn ca nhả ghế hủy.</p>
</div>

> [!CAUTION]
> **Miễn trừ trách nhiệm (Disclaimer)**
> - Đây là **dự án mã nguồn mở độc lập** phục vụ mục đích học tập, nghiên cứu cá nhân và hỗ trợ theo dõi thông tin công khai.
> - Dự án này **KHÔNG trực thuộc, KHÔNG liên kết, KHÔNG được tài trợ hoặc xác nhận** bởi **Đại học Quốc gia Hà Nội (VNU / ĐHQGHN)**, **Viện Quản lý chất lượng và Khảo thí**, hay **Ban tổ chức Kỳ thi Đánh giá năng lực (HSA)**. Mọi tên gọi, ký hiệu và nhãn hiệu thuộc quyền sở hữu của chủ sở hữu tương ứng.
> - Công cụ **không** vượt CAPTCHA và **không** vượt phòng chờ (waiting room) — tự động dừng và nhường lại cho người dùng thao tác tay khi xuất hiện xác minh/hàng chờ. Người dùng tự chịu hoàn toàn trách nhiệm khi sử dụng, bao gồm việc tuân thủ quy chế kỳ thi và điều khoản dịch vụ của hệ thống.

---

## Kiến trúc khuyến nghị (2 giai đoạn)

| Giai đoạn | Công cụ dùng | Lý do tối ưu |
| :--- | :--- | :--- |
| **Giờ vàng mở cổng (`08:00:00`)** | Chỉ cần cài **1 file Userscript `v3.0.0`** chế độ **`⚡ Local`** *(tắt Bot Python)* | Đọc thẳng JSON `/periods` & `/availability` từ chính trình duyệt (`<1ms`), **0 request thừa**, không cộng dồn rate-limit `429` IP, không phụ thuộc server local |
| **Sau ngày mở cổng (canh ghế hủy / quá hạn 96h)** | Bật **Bot Python + Discord** 24/7 *(có thể bật **`🔗 Bot`** Hybrid trên Userscript)* | Quét ngầm liên tục kể cả khi tắt trình duyệt, bắn thông báo Discord ngay khi có ca nhả ghế |

---

## Tính năng chính

### 1. Userscript `v3.0.0 Local-First` ([`scripts/hsa_monitor_helper.user.js`](scripts/hsa_monitor_helper.user.js))
- **Tự chủ hoàn toàn (`⚡ Local` — mặc định)**:
  - Chạy ở `@run-at document-start`, hook read-only `fetch`/`XHR` ngay từ mili-giây 0 để bắt JSON `GET /v1/exam/periods` (lấy luôn `serverTime` đồng bộ đồng hồ chuẩn HSA) và `GET /v1/exam/batches/{id}/availability`.
  - Tự xếp hạng toàn bộ ca trống trong RAM trình duyệt (`<1ms`): cặp 2 đợt cách nhau **≥ 28 ngày** (`703+705`, `702+704`), danh sách điểm thi ưu tiên (mặc định 12 điểm Hà Nội), ca/ngày đẹp, tự đổi sang đợt kế nếu đợt hiện tại hết chỗ.
  - Bấm **`⚙️`** trên thanh HUD góc phải dưới để chỉnh bộ lọc trực tiếp (lưu bền qua `GM_setValue`), hoặc bấm **`⚡ Local` ↔ `🔗 Bot`** để đổi chế độ.
- **Chống nghẽn & hồi phục sự cố hạ tầng (đã kiểm chứng 10/10 trên Headless Chromium)**:
  - **Hồi phục `502`/`504` HTML Gateway** (kể cả khi `GET /v1/exam/periods` sập vượt quá `retry: 2` của React Query) bằng `offline → online` reconnect trên `PAGE_WIN`, không phải reload lại 3MB JS.
  - **Bóng ma CDN 25s (`409 EXAM_SLOT_FULL`)**: nhảy sang ca/địa điểm dự phòng trong `0ms`, bỏ qua nhanh cả địa điểm đã hết chỗ.
  - **Rớt TCP sau khi server đã commit (`ERR_NETWORK` → `409 EXAM_ALREADY_REGISTERED`)**: tự gọi `/v1/exam/registrations/me` đồng bộ Ca 1 và chuyển thẳng sang săn Ca 2.
  - **Hết hạn access token `401 UNAUTHENTICATED` giữa `POST`**: không dừng giả — để Axios tự gọi `/v1/auth/refresh` và retry mượt; chỉ cảnh báo dừng hẳn khi gặp `SESSION_REVOKED`.
  - **Lệch đồng hồ `EXAM_REGISTRATION_NOT_YET_OPEN`**: chờ 1s thử lại mà **không** blacklist nhầm mục tiêu #1.
  - **Khóa chống double-submit** khi server phản hồi chậm (`ant-btn-loading`), giữ nguyên `Idempotency-Key` khi retry `409 IDEMPOTENCY_IN_PROGRESS`.
  - **Né bẫy `payThenLogout`**: tự bấm **"Để sau"** sau Ca 1 để chốt nốt Ca 2 rồi mới mở màn hình thanh toán **VietQR** (có thể bật/tắt bằng nút **`🤖 ON / OFF`** hoặc phím tắt `Alt+A`).
- **Pre-flight Check (`🩺`) & Phím tắt**:
  - Kiểm tra phiên đăng nhập, xác thực SĐT, đủ ảnh hồ sơ/CCCD, trạng thái duyệt khuôn mặt, chống nhầm tài khoản theo email, đồng hồ server và mốc mở cổng kế tiếp.
  - Phím tắt: `Alt+A` bật/tắt AUTO · `Alt+P` tạm dừng · `Alt+S` bỏ qua ca hiện tại · `Alt+G` nhảy SPA tới `/dang-ky-thi`.

### 2. Bot Python & Discord (20 Slash Commands `/`)
- **Quản lý 100% trên Discord**: tự dựng bộ kênh (`#🔔-san-ca-thi`, `#🎮-dieu-khien`, `#📅-lich-va-diem-tin`, `#🧾-live-logs`) khi mời vào server riêng.
- **Đánh thức chính xác sát giờ G**: tự căn mốc `registerOpenAt + 0.25s`, chuyển burst scan 5–8s trong 120s đầu sau khi mở cổng và tự tiết kiệm tài nguyên khi chưa tới đợt.
- **Multi-Profile không giới hạn**: quét chung 1 luồng API công khai, mỗi hồ sơ (`acc1`, `acc2`...) có riêng bộ lọc điểm thi, ca đẹp, cặp đợt ≥28 ngày và kênh/tag Discord riêng.
- **Chuẩn hóa ảnh hồ sơ tích hợp (`/photo` & Dashboard)**: tự crop chân dung `3:4` (`≥600×800`, `<1MB`) và nén CCCD (`<3MB`).

---

## Bắt đầu nhanh

### Cách 1: Chỉ dùng Userscript `v3.0.0` cho ngày mở cổng (nhanh nhất, không cần cài Python)
1. Cài tiện ích **Tampermonkey** (Chrome / Edge / Brave / Firefox / Kiwi / Lemur).
2. Cài file [`scripts/hsa_monitor_helper.user.js`](scripts/hsa_monitor_helper.user.js).
3. Đăng nhập `https://id.hsa.edu.vn` trước giờ mở cổng (khoảng 7h30–7h45), mở `/dang-ky-thi`:
   - Bấm **`🩺`** để chắc chắn hồ sơ & phiên đều xanh (`✓`).
   - Bấm **`⚙️`** để kiểm tra/chỉnh thứ tự ưu tiên đợt, địa điểm, ca đẹp.
   - Đảm bảo thanh HUD đang ở **`⚡ Local`** và **`🤖 ON`** (hoặc tắt **`🤖 OFF`** nếu muốn tự tay bấm nút xác nhận cuối). Đúng `08:00:00` script tự đánh thức danh sách đợt (0ms SPA) và chạy.

### Cách 2: Chạy thêm Bot Python + Discord (săn ca hủy 24/7)

#### 1. Tạo Discord Bot
1. Vào [Discord Developer Portal](https://discord.com/developers/applications) → **New Application** → tab **Bot** → **Reset Token** để lấy `DISCORD_TOKEN` *(khuyên tắt **Public Bot** và bật **Message Content Intent**)*.
2. Mở tab **OAuth2 → URL Generator** → chọn `bot` + `applications.commands` → cấp quyền **Administrator** (nếu mời vào server trống riêng để bot tự dựng kênh) hoặc `Send Messages` + `Embed Links` + `Read Message History`.

#### 2. Cài đặt & chạy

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

**Chạy trực tiếp / Cloud (Render, Koyeb, VPS):**
```bash
pip install -r requirements.txt
python3 main.py --setup   # Dán DISCORD_TOKEN (không cần sửa file thủ công)
python3 main.py --check   # Kiểm tra nhanh cấu hình & kết nối API
python3 main.py           # Khởi chạy bot + Dashboard (127.0.0.1:8000 / $PORT)
```

#### 3. Các lệnh Discord hay dùng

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
├── main.py                          # Entrypoint (main.py | --setup | --check)
├── requirements.txt                 # Thư viện Python (aiohttp, fastapi, uvicorn, Pillow)
├── .env.example                     # Mẫu biến môi trường
├── src/
│   ├── bot.py                       # Core scanner, Discord Gateway/REST & Auto-Provision
│   ├── config.py                    # BotConfig, lịch HSA 2027, Slash Commands, bộ lọc tiếng Việt
│   ├── storage.py                   # SQLite3 WAL (auto-checkpoint)
│   ├── dashboard.py                 # FastAPI Dashboard (127.0.0.1:8000 / $PORT)
│   ├── photo_prep.py                # Xử lý ảnh chân dung 3:4 & CCCD
│   └── recaptcha.py                 # Điều phối nhập X-Recaptcha-Token thủ công
├── scripts/
│   ├── run.sh                       # Launcher Termux (tmux + wake-lock)
│   ├── run.bat                      # Launcher Windows PC
│   └── hsa_monitor_helper.user.js   # Userscript v3.0.0 Local-First + Hybrid Bot
├── assets/
│   └── hsa_bot_logo.png
└── docs/
    ├── API_VERIFICATION.md          # Tài liệu kỹ thuật & JSON mẫu các endpoint
    └── HSA_API_REPORT.pdf           # Bản tổng hợp báo cáo API dạng PDF
```

---

## Dành cho Developer

- Toàn bộ HTTP/WebSocket trong bot sử dụng **1 `aiohttp.ClientSession` duy nhất**, lưu trạng thái bằng **SQLite3 WAL**.
- Bộ mô phỏng mở cổng thực tế (~170k thí sinh, bóng ma CDN, 502/504 HTML, TCP drop...) để stress test Userscript nằm tại repo đồng hành: [`VuGiaBao1337/hsa-opening-simulator`](https://github.com/VuGiaBao1337/hsa-opening-simulator).
- Chi tiết endpoint, schema JSON, cookie/CSRF và DOM trang đăng ký nằm tại [`docs/API_VERIFICATION.md`](docs/API_VERIFICATION.md) và [`docs/HSA_API_REPORT.pdf`](docs/HSA_API_REPORT.pdf).
