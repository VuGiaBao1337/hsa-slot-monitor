"""Configuration, constants, official HSA 2027 schedule, and parsing helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import os
import re
from typing import Any
import unicodedata

HSA_API_BASE = "https://api.hsa.edu.vn"
HSA_ORIGIN = "https://id.hsa.edu.vn"
HSA_REFERER = "https://id.hsa.edu.vn/"
HSA_REGISTER_PAGE = "https://id.hsa.edu.vn/dang-ky-thi"
HSA_SIGNUP_PAGE = "https://id.hsa.edu.vn/dang-ky"
HSA_LOGIN_PAGE = "https://id.hsa.edu.vn/dang-nhap"
HSA_PROFILE_PAGE = "https://id.hsa.edu.vn/ho-so"
HSA_MY_REGS_PAGE = "https://id.hsa.edu.vn/danh-sach-dang-ky"
DISCORD_API_BASE = "https://discord.com/api/v10"
DISCORD_GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
CSRF_COOKIE_NAME = "hsa_csrf"
VN_TZ = timezone(timedelta(hours=7))

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
)

# Official HSA 2027 schedule per Quyết định 6886/QĐ-ĐHQGHN (25/12/2026) — hsa.edu.vn
HSA_2027_SCHEDULE: dict[str, Any] = {
    "decision": "QĐ 6886/QĐ-ĐHQGHN (25/12/2026)",
    "fee_vnd": 520000,
    "max_attempts_per_year": 2,
    "min_days_between_exams": 28,
    "payment_ttl_hours": 96,
    "account_open_at": "2027-01-08T09:00:00+07:00",
    "account_close_at": "2027-01-23T17:00:00+07:00",
    "slot_open_at": "2027-01-24T08:00:00+07:00",
    "slot_close_at": "2027-01-30T17:00:00+07:00",
    "provinces": [
        "Hà Nội",
        "Hưng Yên",
        "Ninh Bình",
        "Hải Phòng",
        "Thái Nguyên",
        "Thanh Hóa",
        "Nghệ An",
    ],
    "batches": [
        {"code": "HSA 701", "dates": "13 – 14/03/2027", "start": "2027-03-13"},
        {"code": "HSA 702", "dates": "27 – 28/03/2027", "start": "2027-03-27"},
        {"code": "HSA 703", "dates": "10 – 11/04/2027", "start": "2027-04-10"},
        {"code": "HSA 704", "dates": "24 – 25/04/2027", "start": "2027-04-24"},
        {"code": "HSA 705", "dates": "08 – 09/05/2027", "start": "2027-05-08"},
    ],
}

# Discord Slash Command definitions registered on startup
DISCORD_SLASH_COMMANDS: list[dict[str, Any]] = [
    {"name": "today", "description": "Tự đọc ngày hôm nay: kiểm tra đã mở lập tài khoản / ĐK ca thi chưa"},
    {"name": "links", "description": "Gửi dàn nút bấm 1 chạm vào thẳng trang Tạo TK / Hồ sơ / Đăng ký ca thi HSA"},
    {
        "name": "photo",
        "description": "Cắt & nén ảnh chân dung (3:4 <1MB) hoặc CCCD (<3MB) chuẩn hồ sơ HSA ngay trên Discord",
        "options": [
            {
                "name": "image",
                "description": "Chọn ảnh từ điện thoại / máy tính để chuẩn hóa",
                "type": 11,
                "required": True,
            },
            {
                "name": "mode",
                "description": "Loại ảnh cần chuẩn hóa (mặc định: Chân dung 3:4)",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "Ảnh chân dung 3:4 (≥600×800, <1MB)", "value": "portrait"},
                    {"name": "Ảnh CCCD mặt trước/sau (<3MB)", "value": "cccd"},
                ],
            },
        ],
    },
    {"name": "status", "description": "Xem trạng thái bot, các tài khoản & số ca còn chỗ"},
    {"name": "schedule", "description": "Xem lịch thi HSA 2027 (QĐ 6886) & đếm ngược giờ G"},
    {"name": "locations", "description": "Xem danh sách điểm thi HSA hiện có"},
    {"name": "scan", "description": "Quét slot thi HSA ngay lập tức"},
    {"name": "pause", "description": "Tạm dừng quét định kỳ"},
    {"name": "resume", "description": "Tiếp tục quét định kỳ"},
    {"name": "test", "description": "Gửi thử thông báo Discord + rung Android"},
    {"name": "relogin", "description": "Xóa phiên HSA cũ và yêu cầu đăng nhập lại"},
    {"name": "help", "description": "Xem hướng dẫn toàn bộ lệnh bot"},
    {
        "name": "setup_server",
        "description": "Tự dọn kênh thừa, tạo role Owner & dựng đủ bộ kênh chuẩn cho server này",
        "options": [
            {
                "name": "confirm",
                "description": "Chọn True để xác nhận XÓA các kênh thừa và dựng lại kênh chuẩn",
                "type": 5,
                "required": True,
            }
        ],
    },
    {
        "name": "recaptcha",
        "description": "Nạp X-Recaptcha-Token thủ công để đăng nhập HSA",
        "options": [
            {"name": "token", "description": "Giá trị header x-recaptcha-token", "type": 3, "required": True}
        ],
    },
    {
        "name": "profiles",
        "description": "Quản lý nhiều tài khoản (acc1, acc2, acc3...)",
        "options": [
            {
                "name": "action",
                "description": "list | add | edit | delete",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "Danh sách tài khoản", "value": "list"},
                    {"name": "Thêm tài khoản mới", "value": "add"},
                    {"name": "Sửa tài khoản (tên/kênh/tag/bật-tắt)", "value": "edit"},
                    {"name": "Xóa tài khoản", "value": "delete"},
                ],
            },
            {"name": "id", "description": "Mã tài khoản (VD: acc2, minh)", "type": 3, "required": False},
            {"name": "label", "description": "Tên hiển thị (VD: Acc 2 - Nam)", "type": 3, "required": False},
            {"name": "email", "description": "Email HSA để Userscript khóa chống nhầm acc (gõ 'clear' để bỏ)", "type": 3, "required": False},
            {"name": "channel", "description": "Discord Channel ID riêng cho acc này (gõ 'default' để bỏ)", "type": 3, "required": False},
            {"name": "user_id", "description": "Discord User ID để tag riêng cho acc này (gõ 'default' để bỏ)", "type": 3, "required": False},
            {"name": "active", "description": "Bật/tắt nhận cảnh báo cho acc này", "type": 5, "required": False},
        ],
    },
    {
        "name": "config",
        "description": "Xem / chỉnh mọi cấu hình bot ngay trong Discord (không cần sửa file)",
        "options": [
            {"name": "scan_min", "description": "Thời gian quét tối thiểu (giây, >=10)", "type": 4, "required": False},
            {"name": "scan_max", "description": "Thời gian quét tối đa (giây)", "type": 4, "required": False},
            {"name": "turbo_min", "description": "Nhịp Turbo tối thiểu (giây, >=15)", "type": 4, "required": False},
            {"name": "turbo_max", "description": "Nhịp Turbo tối đa (giây)", "type": 4, "required": False},
            {"name": "heartbeat_hours", "description": "Gửi nhịp tim sống mỗi X giờ (0 = tắt)", "type": 4, "required": False},
            {"name": "alarm", "description": "Bật/tắt rung & thông báo Android Termux:API", "type": 5, "required": False},
            {"name": "auto_open_url", "description": "Tự mở link đăng ký trên ĐT khi có ca", "type": 5, "required": False},
            {"name": "smart_idle", "description": "Tự giảm nhịp quét (5-8p) ngày chưa mở cổng để tiết kiệm pin", "type": 5, "required": False},
            {
                "name": "log_stream",
                "description": "Chế độ tự động đẩy log về Discord",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "info (đẩy toàn bộ log live)", "value": "info"},
                    {"name": "warning (chỉ đẩy cảnh báo & lỗi - khuyên dùng)", "value": "warning"},
                    {"name": "error (chỉ đẩy lỗi nghiêm trọng)", "value": "error"},
                    {"name": "off (tắt tự động đẩy log)", "value": "off"},
                ],
            },
            {"name": "log_channel", "description": "Channel ID nhận log (gõ 'default' dùng kênh chính)", "type": 3, "required": False},
        ],
    },
    {
        "name": "logs",
        "description": "Xem log gần nhất hoặc bật/tắt tự đẩy log về Discord",
        "options": [
            {"name": "lines", "description": "Số dòng log muốn xem (mặc định 20, tối đa 60)", "type": 4, "required": False},
            {
                "name": "stream",
                "description": "Đổi chế độ tự động đẩy log về Discord",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "info (toàn bộ log live)", "value": "info"},
                    {"name": "warning (cảnh báo & lỗi)", "value": "warning"},
                    {"name": "error (chỉ lỗi)", "value": "error"},
                    {"name": "off (tắt)", "value": "off"},
                ],
            },
            {"name": "channel", "description": "Channel ID nhận log (gõ 'default' dùng kênh chính)", "type": 3, "required": False},
        ],
    },
    {
        "name": "filter",
        "description": "Chỉnh nóng bộ lọc chỗ đẹp / ca đẹp cho 1 tài khoản",
        "options": [
            {"name": "profile", "description": "Mã tài khoản (mặc định acc1)", "type": 3, "required": False},
            {"name": "locations", "description": "Địa điểm / Tỉnh (dấu phẩy, ưu tiên trái→phải)", "type": 3, "required": False},
            {"name": "shifts", "description": "Ca / Ngày đẹp (VD: sáng,thứ bảy)", "type": 3, "required": False},
            {"name": "periods", "description": "Đợt thi (VD: 702,704)", "type": 3, "required": False},
            {"name": "min_seats", "description": "Số chỗ tối thiểu", "type": 4, "required": False},
            {"name": "clear", "description": "Xóa hết bộ lọc của tài khoản này", "type": 5, "required": False},
        ],
    },
    {
        "name": "pair",
        "description": "Chỉnh cặp đợt săn 2 ca cách ≥28 ngày (VD: 702+704,703+705)",
        "options": [
            {"name": "pairs", "description": "Cặp đợt (VD: 702+704,703+705 hoặc 'clear')", "type": 3, "required": True},
            {"name": "profile", "description": "Mã tài khoản (mặc định acc1)", "type": 3, "required": False},
        ],
    },
    {
        "name": "booked",
        "description": "Xem / ghi nhận / reset ca đã đăng ký của 1 tài khoản",
        "options": [
            {"name": "profile", "description": "Mã tài khoản (mặc định acc1)", "type": 3, "required": False},
            {"name": "batch", "description": "Tên đợt đã ĐK (VD: HSA702) hoặc 'reset'", "type": 3, "required": False},
            {"name": "exam_date", "description": "Ngày thi DD/MM/YYYY (VD: 27/03/2027)", "type": 3, "required": False},
        ],
    },
]


class AuthExpiredError(Exception):
    """Raised when the HSA API returns 401/403 or authenticated session is missing."""


class APIRequestError(Exception):
    """Raised when an HSA API request fails after all retries."""


def _slugify_profile_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "", raw.strip().lower())
    return cleaned[:24] or "acc1"


def _vn_norm(text: str) -> str:
    """Normalize Vietnamese text to accent-stripped lowercase for forgiving matching."""
    low = text.lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", low)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _text_contains(haystack: str, needle: str) -> bool:
    """Match either exact lowercase substring or accent-insensitive Vietnamese substring."""
    if not needle:
        return True
    if needle in haystack:
        return True
    return _vn_norm(needle) in _vn_norm(haystack)


def _parse_csv(raw: str) -> list[str]:
    cleaned = raw.strip()
    if not cleaned:
        return []
    return [item.strip().lower() for item in cleaned.split(",") if item.strip()]


def _parse_csv_env(name: str) -> list[str]:
    return _parse_csv(os.getenv(name, ""))


def _parse_target_pairs(raw: str) -> list[list[str]]:
    pairs: list[list[str]] = []
    for chunk in raw.split(","):
        parts = [p.strip().lower() for p in chunk.split("+") if p.strip()]
        if len(parts) >= 2:
            pairs.append(parts[:2])
        elif len(parts) == 1:
            pairs.append([parts[0]])
    return pairs


def _parse_vn_date(date_str: str) -> datetime | None:
    cleaned = date_str.strip()
    if not cleaned:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=VN_TZ)
        except ValueError:
            continue
    return None


def _batch_matches_token(batch_name: str, period_name: str, token: str) -> bool:
    t = token.strip().lower()
    if not t:
        return False
    return t in f"{batch_name} {period_name}".lower()


def _parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        try:
            return int(float(str(value).strip()))
        except (ValueError, TypeError):
            return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(str(value).strip())
    except (ValueError, TypeError):
        return default


def _extract_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("items", "data", "content", "results", "list"):
            val = payload.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
            if isinstance(val, dict):
                for nested_key in ("items", "content", "list", "rows"):
                    nested = val.get(nested_key)
                    if isinstance(nested, list):
                        return [item for item in nested if isinstance(item, dict)]
    return []


def _first_non_empty(obj: dict[str, Any], keys: tuple[str, ...], default: str = "") -> str:
    for key in keys:
        val = obj.get(key)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return default


def _parse_iso_timestamp(iso_str: str) -> float | None:
    cleaned = iso_str.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    if "." in cleaned:
        head, tail = cleaned.split(".", 1)
        tz_pos = -1
        for sep in ("+", "-"):
            idx = tail.find(sep)
            if idx != -1:
                tz_pos = idx
                break
        if tz_pos != -1:
            cleaned = f"{head}.{tail[:tz_pos][:6]}{tail[tz_pos:]}"
        else:
            cleaned = f"{head}.{tail[:6]}"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _parse_iso_to_vn(iso_str: str) -> tuple[str, str]:
    ts = _parse_iso_timestamp(iso_str)
    if ts is None:
        return iso_str.strip(), ""
    vn_dt = datetime.fromtimestamp(ts, tz=VN_TZ)
    return vn_dt.strftime("%d/%m/%Y"), vn_dt.strftime("%H:%M")


def _format_ts(ts: float | None) -> str:
    if not ts:
        return "Chưa có"
    return datetime.fromtimestamp(ts, tz=VN_TZ).strftime("%H:%M:%S %d/%m/%Y")


def _format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}g {minutes}p"
    if hours > 0:
        return f"{hours}g {minutes}p"
    if minutes > 0:
        return f"{minutes}p {secs}s"
    return f"{secs}s"


@dataclass(slots=True)
class BotConfig:
    """Runtime configuration loaded exclusively from environment variables."""

    hsa_sdt: str
    hsa_pw: str
    discord_token: str
    discord_channel_id: str
    discord_uid: str
    allowed_discord_uids: set[str] = field(default_factory=set)
    discord_webhook_url: str = ""
    default_profiles: list[str] = field(default_factory=lambda: ["acc1"])
    api_mode: str = "v1"
    use_auth: bool = False
    recaptcha_version: str = "v3"
    filter_locations: list[str] = field(default_factory=list)
    filter_periods: list[str] = field(default_factory=list)
    filter_shifts: list[str] = field(default_factory=list)
    filter_min_seats: int = 1
    target_pairs: list[list[str]] = field(default_factory=lambda: [["702", "704"], ["703", "705"]])
    min_days_between_exams: int = 28
    max_attempts: int = 2
    scan_min_interval: int = 45
    scan_max_interval: int = 90
    turbo_min_interval: int = 30
    turbo_max_interval: int = 35
    scan_concurrency: int = 5
    session_max_age_hours: float = 12.0
    heartbeat_hours: float = 6.0
    termux_alert_enabled: bool = True
    termux_auto_open_url: bool = False
    termux_tts_enabled: bool = False
    smart_idle: bool = True
    auto_setup_server: bool = True
    schedule_channel_id: str = ""
    log_stream_level: str = "warning"
    log_channel_id: str = ""
    db_path: str = "hsa_monitor.db"
    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8000
    hsa_api_base: str = HSA_API_BASE
    hsa_origin: str = HSA_ORIGIN
    hsa_referer: str = HSA_REFERER
    hsa_register_url: str = HSA_REGISTER_PAGE
    discord_api_base: str = DISCORD_API_BASE
    discord_gateway_url: str = DISCORD_GATEWAY_URL
    max_retries: int = 3
    retry_base_delay: float = 1.0
    request_timeout: float = 20.0

    @classmethod
    def from_env(cls) -> "BotConfig":
        api_mode = (os.getenv("HSA_API_MODE", "v1").strip().lower() or "v1")
        if api_mode not in ("v1", "legacy"):
            api_mode = "v1"

        use_auth = _parse_bool_env("HSA_USE_AUTH", default=(api_mode == "legacy"))
        hsa_sdt = os.getenv("HSA_SDT", "").strip()
        hsa_pw = os.getenv("HSA_PW", "").strip()

        discord_token = os.getenv("DISCORD_TOKEN", "").strip()
        discord_channel_id = os.getenv("DISCORD_CHANNEL_ID", "").strip()
        discord_uid_raw = os.getenv("DISCORD_UID", "").strip()
        discord_webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()

        if not discord_token and not discord_webhook:
            raise ValueError(
                "Missing Discord credentials: set DISCORD_TOKEN "
                "(or DISCORD_WEBHOOK_URL for alert-only mode) in .env."
            )

        if api_mode == "legacy" or use_auth:
            missing_hsa = [k for k, v in (("HSA_SDT", hsa_sdt), ("HSA_PW", hsa_pw)) if not v]
            if missing_hsa:
                raise ValueError(f"Missing required HSA credentials: {', '.join(missing_hsa)}")

        uids = [u.strip() for u in discord_uid_raw.split(",") if u.strip()]
        primary_uid = uids[0] if uids else ""

        raw_profiles = [
            _slugify_profile_id(p)
            for p in os.getenv("DEFAULT_PROFILES", "acc1").split(",")
            if p.strip()
        ]
        default_profiles = list(dict.fromkeys(raw_profiles)) or ["acc1"]

        min_interval = max(10, _safe_int(os.getenv("SCAN_MIN_INTERVAL"), 45))
        max_interval = max(min_interval, _safe_int(os.getenv("SCAN_MAX_INTERVAL"), 90))
        turbo_min = max(15, _safe_int(os.getenv("TURBO_MIN_INTERVAL"), 30))
        turbo_max = max(turbo_min, _safe_int(os.getenv("TURBO_MAX_INTERVAL"), 35))
        concurrency = max(1, min(20, _safe_int(os.getenv("SCAN_CONCURRENCY"), 5)))
        min_seats = max(1, _safe_int(os.getenv("FILTER_MIN_SEATS"), 1))
        min_days = max(1, _safe_int(os.getenv("MIN_DAYS_BETWEEN_EXAMS"), 28))
        max_attempts = max(1, min(2, _safe_int(os.getenv("MAX_ATTEMPTS"), 2)))
        target_pairs = _parse_target_pairs(os.getenv("TARGET_PAIRS", "702+704,703+705").strip())
        session_max_age = max(0.5, _safe_float(os.getenv("SESSION_MAX_AGE_HOURS"), 12.0))
        heartbeat_hours = max(0.0, _safe_float(os.getenv("HEARTBEAT_HOURS"), 6.0))

        recap_ver = os.getenv("HSA_RECAPTCHA_VERSION", "v3").strip().lower()
        if recap_ver not in ("v2", "v3"):
            recap_ver = "v3"

        return cls(
            hsa_sdt=hsa_sdt,
            hsa_pw=hsa_pw,
            discord_token=discord_token,
            discord_channel_id=discord_channel_id,
            discord_uid=primary_uid,
            allowed_discord_uids=set(uids),
            discord_webhook_url=discord_webhook,
            default_profiles=default_profiles,
            api_mode=api_mode,
            use_auth=use_auth,
            recaptcha_version=recap_ver,
            filter_locations=_parse_csv_env("FILTER_LOCATIONS"),
            filter_periods=_parse_csv_env("FILTER_PERIODS"),
            filter_shifts=_parse_csv_env("FILTER_SHIFTS"),
            filter_min_seats=min_seats,
            target_pairs=target_pairs,
            min_days_between_exams=min_days,
            max_attempts=max_attempts,
            scan_min_interval=min_interval,
            scan_max_interval=max_interval,
            turbo_min_interval=turbo_min,
            turbo_max_interval=turbo_max,
            scan_concurrency=concurrency,
            session_max_age_hours=session_max_age,
            heartbeat_hours=heartbeat_hours,
            termux_alert_enabled=_parse_bool_env("TERMUX_ALERT_ENABLED", default=True),
            termux_auto_open_url=_parse_bool_env("TERMUX_AUTO_OPEN_URL", default=False),
            termux_tts_enabled=_parse_bool_env("TERMUX_TTS_ENABLED", default=False),
            smart_idle=_parse_bool_env("SMART_IDLE", default=True),
            auto_setup_server=_parse_bool_env("AUTO_SETUP_SERVER", default=True),
            schedule_channel_id=os.getenv("DISCORD_SCHEDULE_CHANNEL_ID", "").strip(),
            log_stream_level=(
                os.getenv("LOG_STREAM_LEVEL", "warning").strip().lower()
                if os.getenv("LOG_STREAM_LEVEL", "warning").strip().lower() in ("info", "warning", "error", "off")
                else "warning"
            ),
            log_channel_id=os.getenv("DISCORD_LOG_CHANNEL_ID", "").strip(),
            db_path=os.getenv("DB_PATH", "hsa_monitor.db").strip() or "hsa_monitor.db",
            dashboard_host=(
                os.getenv("DASHBOARD_HOST", "").strip()
                or ("0.0.0.0" if os.getenv("PORT", "").strip() else "127.0.0.1")
            ),
            dashboard_port=_safe_int(os.getenv("PORT") or os.getenv("DASHBOARD_PORT"), 8000),
            hsa_api_base=os.getenv("HSA_API_BASE", HSA_API_BASE).rstrip("/"),
            hsa_register_url=os.getenv("HSA_REGISTER_URL", HSA_REGISTER_PAGE).strip() or HSA_REGISTER_PAGE,
            discord_api_base=os.getenv("DISCORD_API_BASE", DISCORD_API_BASE).rstrip("/"),
            discord_gateway_url=os.getenv("DISCORD_GATEWAY_URL", DISCORD_GATEWAY_URL).strip() or DISCORD_GATEWAY_URL,
        )


