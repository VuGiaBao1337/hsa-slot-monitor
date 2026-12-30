"""Core engine for HSA Exam Slot Monitor (Multi-Account + Discord Bot Edition).

Verified live against https://api.hsa.edu.vn (HSA / VNU Hanoi /v1/ API).

Key capabilities:
- Single shared ``aiohttp.ClientSession`` for ALL HSA HTTP, Discord REST v10,
  and Discord Gateway WebSocket connections (zero ``requests``, zero ``discord.py``)
- SQLite3 (WAL mode) persistence for session (cookies/CSRF/token), slots,
  per-profile notification dedupe, unlimited N-account profiles, events, and metadata
- Unlimited Multi-Account (Multi-Profile) support (acc1, acc2, acc3, ... accN):
  * 1 shared HSA API scanner (no request multiplication!)
  * Each profile owns independent filters (locations, periods, shifts, min_seats),
    2-attempt >=28-day target pairs (e.g. 702+704, 703+705), 0/2->2/2 attempt progress,
    pinned slot, and optional Discord channel/user mention override
  * Shared 90s full-slot cooldown across all accounts
- Discord Bot (REST v10 Embeds + Link Button + Gateway Slash Commands ``/...`` & ``!...``
  prefix commands with automatic fallback when Message Content Intent is disabled)
- Official HSA 2027 schedule radar (QĐ 6886/QĐ-ĐHQGHN): countdown reminders,
  server clock skew, CDN Age/s-maxage Turbo sync, config & new-batch alerts,
  optional Android Termux:API local notification/vibration, and Heartbeat
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
import json
import logging
import os
from pathlib import Path
import random
import re
import shutil
import sqlite3
import threading
import time
from typing import Any

import aiohttp
from yarl import URL

from photo_prep import format_hsa_photo
from recaptcha import (
    RecaptchaCoordinator,
    build_manual_instructions,
    mask_token,
)

logger = logging.getLogger("hsa_monitor.bot")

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


@dataclass(slots=True)
class SlotRecord:
    """Normalized HSA exam registration slot."""

    slot_key: str
    period_id: str
    period_name: str
    batch_id: str
    batch_name: str
    location_id: str
    location_name: str
    location_address: str
    province_code: str
    province_name: str
    slot_id: str
    slot_code: str
    slot_name: str
    exam_date: str
    exam_time: str
    registered_slots: int
    number_of_seats: int
    available_seats: int | None
    display_status: str
    is_available: bool
    matches_filter: bool
    raw: dict[str, Any]


class StateDB:
    """SQLite3 (WAL mode) storage for session, slots, per-profile dedupe, events, and metadata."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA foreign_keys=ON;")
            cur.execute("PRAGMA busy_timeout=5000;")

            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS session_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    account_id TEXT NOT NULL DEFAULT '',
                    token TEXT NOT NULL DEFAULT '',
                    cookies_json TEXT NOT NULL DEFAULT '[]',
                    updated_at REAL NOT NULL DEFAULT 0,
                    expires_at REAL NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS slots (
                    slot_key TEXT PRIMARY KEY,
                    period_id TEXT NOT NULL DEFAULT '',
                    period_name TEXT NOT NULL DEFAULT '',
                    batch_id TEXT NOT NULL DEFAULT '',
                    batch_name TEXT NOT NULL DEFAULT '',
                    location_id TEXT NOT NULL DEFAULT '',
                    location_name TEXT NOT NULL DEFAULT '',
                    location_address TEXT NOT NULL DEFAULT '',
                    province_code TEXT NOT NULL DEFAULT '',
                    province_name TEXT NOT NULL DEFAULT '',
                    slot_id TEXT NOT NULL DEFAULT '',
                    slot_code TEXT NOT NULL DEFAULT '',
                    slot_name TEXT NOT NULL DEFAULT '',
                    exam_date TEXT NOT NULL DEFAULT '',
                    exam_time TEXT NOT NULL DEFAULT '',
                    registered_slots INTEGER NOT NULL DEFAULT 0,
                    number_of_seats INTEGER NOT NULL DEFAULT 0,
                    available_seats INTEGER NULL,
                    display_status TEXT NOT NULL DEFAULT 'OPEN',
                    is_available INTEGER NOT NULL DEFAULT 0,
                    matches_filter INTEGER NOT NULL DEFAULT 1,
                    notified_at REAL NULL,
                    last_seen_at REAL NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL DEFAULT 0,
                    raw_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_slots_available
                    ON slots (is_available, matches_filter, available_seats DESC);

                CREATE TABLE IF NOT EXISTS profile_notifications (
                    profile_id TEXT NOT NULL,
                    slot_key TEXT NOT NULL,
                    notified_at REAL NOT NULL,
                    PRIMARY KEY (profile_id, slot_key)
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    level TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_events_created
                    ON events (created_at DESC);

                CREATE TABLE IF NOT EXISTS bot_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            existing_cols = {row["name"] for row in cur.execute("PRAGMA table_info(slots)").fetchall()}
            for col_name, col_ddl in (
                ("location_address", "TEXT NOT NULL DEFAULT ''"),
                ("province_code", "TEXT NOT NULL DEFAULT ''"),
                ("province_name", "TEXT NOT NULL DEFAULT ''"),
                ("slot_code", "TEXT NOT NULL DEFAULT ''"),
                ("display_status", "TEXT NOT NULL DEFAULT 'OPEN'"),
            ):
                if col_name not in existing_cols:
                    cur.execute(f"ALTER TABLE slots ADD COLUMN {col_name} {col_ddl}")
            self._conn.commit()
        logger.info("SQLite WAL database ready at %s", self.db_path)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Meta helpers ---

    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM bot_meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row is not None else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO bot_meta (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )
            self._conn.commit()

    def get_meta_json(self, key: str, default: Any = None) -> Any:
        raw = self.get_meta(key, "")
        if not raw:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return default

    def set_meta_json(self, key: str, value: Any) -> None:
        self.set_meta(key, json.dumps(value, ensure_ascii=False))

    # --- Session persistence ---

    def load_session(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT account_id, token, cookies_json, updated_at, expires_at "
                "FROM session_state WHERE id = 1"
            ).fetchone()
            if row is None:
                return None
            try:
                cookies = json.loads(row["cookies_json"] or "[]")
            except json.JSONDecodeError:
                cookies = []
            if not row["token"] and not cookies:
                return None
            return {
                "account_id": row["account_id"],
                "token": row["token"],
                "cookies": cookies,
                "updated_at": float(row["updated_at"]),
                "expires_at": float(row["expires_at"]),
            }

    def save_session(
        self, account_id: str, token: str, cookies: list[dict[str, Any]], max_age_seconds: float
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO session_state (id, account_id, token, cookies_json, updated_at, expires_at)
                VALUES (1, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    account_id = excluded.account_id,
                    token = excluded.token,
                    cookies_json = excluded.cookies_json,
                    updated_at = excluded.updated_at,
                    expires_at = excluded.expires_at
                """,
                (account_id, token, json.dumps(cookies, ensure_ascii=False), now, now + max_age_seconds),
            )
            self._conn.commit()

    def clear_session(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM session_state WHERE id = 1")
            self._conn.commit()

    # --- Slot state & per-profile dedupe ---

    def upsert_slot(self, slot: SlotRecord, now: float) -> None:
        """Upsert slot; if slot becomes unavailable, clear notified_at & all profile notifications."""
        raw_json = json.dumps(slot.raw, ensure_ascii=False)
        with self._lock:
            existing = self._conn.execute(
                "SELECT notified_at FROM slots WHERE slot_key = ?", (slot.slot_key,)
            ).fetchone()
            prev_notified_at = existing["notified_at"] if existing is not None else None
            new_notified_at = prev_notified_at if slot.is_available else None

            if not slot.is_available:
                self._conn.execute(
                    "DELETE FROM profile_notifications WHERE slot_key = ?", (slot.slot_key,)
                )

            self._conn.execute(
                """
                INSERT INTO slots (
                    slot_key, period_id, period_name, batch_id, batch_name,
                    location_id, location_name, location_address,
                    province_code, province_name,
                    slot_id, slot_code, slot_name, exam_date, exam_time,
                    registered_slots, number_of_seats, available_seats,
                    display_status, is_available, matches_filter,
                    notified_at, last_seen_at, updated_at, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_key) DO UPDATE SET
                    period_id = excluded.period_id,
                    period_name = excluded.period_name,
                    batch_id = excluded.batch_id,
                    batch_name = excluded.batch_name,
                    location_id = excluded.location_id,
                    location_name = excluded.location_name,
                    location_address = excluded.location_address,
                    province_code = excluded.province_code,
                    province_name = excluded.province_name,
                    slot_id = excluded.slot_id,
                    slot_code = excluded.slot_code,
                    slot_name = excluded.slot_name,
                    exam_date = excluded.exam_date,
                    exam_time = excluded.exam_time,
                    registered_slots = excluded.registered_slots,
                    number_of_seats = excluded.number_of_seats,
                    available_seats = excluded.available_seats,
                    display_status = excluded.display_status,
                    is_available = excluded.is_available,
                    matches_filter = excluded.matches_filter,
                    notified_at = excluded.notified_at,
                    last_seen_at = excluded.last_seen_at,
                    updated_at = excluded.updated_at,
                    raw_json = excluded.raw_json
                """,
                (
                    slot.slot_key,
                    slot.period_id,
                    slot.period_name,
                    slot.batch_id,
                    slot.batch_name,
                    slot.location_id,
                    slot.location_name,
                    slot.location_address,
                    slot.province_code,
                    slot.province_name,
                    slot.slot_id,
                    slot.slot_code,
                    slot.slot_name,
                    slot.exam_date,
                    slot.exam_time,
                    slot.registered_slots,
                    slot.number_of_seats,
                    slot.available_seats,
                    slot.display_status,
                    1 if slot.is_available else 0,
                    1 if slot.matches_filter else 0,
                    new_notified_at,
                    now,
                    now,
                    raw_json,
                ),
            )
            self._conn.commit()

    def is_profile_notified(self, profile_id: str, slot_key: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM profile_notifications WHERE profile_id = ? AND slot_key = ?",
                (profile_id, slot_key),
            ).fetchone()
            return row is not None

    def mark_profile_slots_notified(
        self, profile_id: str, slot_keys: list[str], notified_at: float | None = None
    ) -> None:
        if not slot_keys:
            return
        ts = notified_at if notified_at is not None else time.time()
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO profile_notifications (profile_id, slot_key, notified_at)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id, slot_key) DO UPDATE SET notified_at = excluded.notified_at
                """,
                [(profile_id, k, ts) for k in slot_keys],
            )
            placeholders = ",".join("?" for _ in slot_keys)
            self._conn.execute(
                f"UPDATE slots SET notified_at = ?, updated_at = ? WHERE slot_key IN ({placeholders})",
                [ts, ts, *slot_keys],
            )
            self._conn.commit()

    def clear_slot_notifications(self, slot_key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM profile_notifications WHERE slot_key = ?", (slot_key,))
            self._conn.execute("UPDATE slots SET notified_at = NULL WHERE slot_key = ?", (slot_key,))
            self._conn.commit()

    def delete_profile_notifications(self, profile_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM profile_notifications WHERE profile_id = ?", (profile_id,))
            self._conn.commit()

    def mark_unseen_slots_unavailable(self, seen_keys: set[str], now: float) -> int:
        with self._lock:
            rows = self._conn.execute(
                "SELECT slot_key FROM slots WHERE is_available = 1 OR notified_at IS NOT NULL"
            ).fetchall()
            stale_keys = [r["slot_key"] for r in rows if r["slot_key"] not in seen_keys]
            if not stale_keys:
                return 0
            placeholders = ",".join("?" for _ in stale_keys)
            self._conn.execute(
                f"DELETE FROM profile_notifications WHERE slot_key IN ({placeholders})",
                stale_keys,
            )
            self._conn.execute(
                f"""
                UPDATE slots
                SET is_available = 0,
                    available_seats = 0,
                    display_status = 'CLOSED',
                    notified_at = NULL,
                    updated_at = ?
                WHERE slot_key IN ({placeholders})
                """,
                [now, *stale_keys],
            )
            self._conn.commit()
            return len(stale_keys)

    def get_slots(self, available_only: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT slot_key, period_id, period_name, batch_id, batch_name,
                   location_id, location_name, location_address,
                   province_code, province_name,
                   slot_id, slot_code, slot_name, exam_date, exam_time,
                   registered_slots, number_of_seats, available_seats,
                   display_status, is_available, matches_filter,
                   notified_at, last_seen_at, updated_at
            FROM slots
        """
        if available_only:
            query += " WHERE is_available = 1"
        query += (
            " ORDER BY is_available DESC, matches_filter DESC, "
            "COALESCE(available_seats, 999999) DESC, period_name ASC, "
            "province_name ASC, location_name ASC, exam_date ASC, slot_name ASC"
        )
        with self._lock:
            rows = self._conn.execute(query).fetchall()
            return [dict(row) for row in rows]

    def get_locations_summary(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT location_id, location_name, location_address, province_code, province_name,
                       COUNT(*) AS total_slots,
                       SUM(CASE WHEN is_available = 1 THEN 1 ELSE 0 END) AS available_slots,
                       SUM(CASE WHEN is_available = 1 AND matches_filter = 1 THEN 1 ELSE 0 END) AS matching_slots
                FROM slots
                GROUP BY location_id, location_name, location_address, province_code, province_name
                ORDER BY available_slots DESC, province_name ASC, location_name ASC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def get_slot_counts(self) -> dict[str, int]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN is_available = 1 THEN 1 ELSE 0 END) AS available,
                    SUM(CASE WHEN is_available = 1 AND matches_filter = 1 THEN 1 ELSE 0 END) AS matching_available,
                    SUM(CASE WHEN notified_at IS NOT NULL THEN 1 ELSE 0 END) AS notified
                FROM slots
                """
            ).fetchone()
            return {
                "total": int(row["total"] or 0),
                "available": int(row["available"] or 0),
                "matching_available": int(row["matching_available"] or 0),
                "notified": int(row["notified"] or 0),
            }

    # --- Event log ---

    def add_event(
        self,
        level: str,
        event_type: str,
        message: str,
        details: dict[str, Any] | None = None,
        max_events: int = 500,
    ) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (created_at, level, event_type, message, details_json) VALUES (?, ?, ?, ?, ?)",
                (now, level.upper(), event_type, message, json.dumps(details or {}, ensure_ascii=False)),
            )
            self._conn.execute(
                "DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT ?)",
                (max_events,),
            )
            self._conn.commit()

    def get_events(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(200, limit))
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, created_at, level, event_type, message, details_json FROM events ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    details = json.loads(r["details_json"] or "{}")
                except json.JSONDecodeError:
                    details = {}
                out.append({
                    "id": r["id"],
                    "created_at": r["created_at"],
                    "level": r["level"],
                    "event_type": r["event_type"],
                    "message": r["message"],
                    "details": details,
                })
            return out


class HSAMonitorBot:
    """Async Multi-Account HSA Exam Slot Monitor + Discord Bot."""

    def __init__(
        self,
        config: BotConfig,
        db: StateDB | None = None,
        recaptcha: RecaptchaCoordinator | None = None,
    ) -> None:
        self.config = config
        self.db = db or StateDB(config.db_path)
        self.recaptcha = recaptcha or RecaptchaCoordinator()

        self._session: aiohttp.ClientSession | None = None
        self._semaphore = asyncio.Semaphore(config.scan_concurrency)
        self._scan_lock = asyncio.Lock()
        self._auth_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._wake_event = asyncio.Event()

        self._started_at = time.time()
        self._token: str | None = None
        self._session_updated_at: float | None = None
        self._session_valid: bool = False
        self._is_scanning: bool = False
        self._next_scan_at: float | None = None
        self._relogin_requested: bool = False
        self._last_recaptcha_alert_at: float = 0.0
        self._remote_config: dict[str, Any] = {}
        self._v1_auth_required: bool = config.use_auth
        self._province_map: dict[str, str] = {}
        self._live_batches: list[dict[str, Any]] = []
        self._clock_skew_ms: float | None = None
        self._turbo_active: bool = False
        self._last_cdn_age: float | None = None
        self._last_cdn_s_maxage: float | None = None

        # Multi-account profiles (unlimited N profiles!) + per-profile RAM target cache
        self._profiles: dict[str, dict[str, Any]] = {}
        self._target_cache: dict[str, dict[str, Any]] = {}
        self._reported_full: dict[str, float] = {}

        # Discord Gateway & Live Log Stream state
        self._discord_app_id: str = ""
        self._discord_bot_user_id: str = ""
        self._discord_connected: bool = False
        self._startup_notified: bool = False
        self._provision_lock = asyncio.Lock()
        self._log_buffer: deque[str] = deque(maxlen=200)
        self._log_flush_event = asyncio.Event()
        self._discord_log_handler: logging.Handler | None = None

        # Optional Termux:API binaries
        self._termux_notif_bin = shutil.which("termux-notification")
        self._termux_vibrate_bin = shutil.which("termux-vibrate")
        self._termux_tts_bin = shutil.which("termux-tts-speak")
        self._termux_open_url_bin = shutil.which("termux-open-url")

        self._load_runtime_config()
        self._load_profiles()

        self._paused: bool = self.db.get_meta("paused", "0") == "1"
        self._total_scans: int = _safe_int(self.db.get_meta("total_scans", "0"), 0)
        self._last_scan_at: float | None = (
            float(val) if (val := self.db.get_meta("last_scan_at", "")) else None
        )
        self._last_scan_duration: float | None = (
            float(val) if (val := self.db.get_meta("last_scan_duration", "")) else None
        )
        self._last_error: str = self.db.get_meta("last_error", "")
        self._last_heartbeat_at: float = _safe_float(
            self.db.get_meta("last_heartbeat_at", ""), time.time()
        )
        self._last_config_poll_at: float = 0.0

    # --- Runtime Config Overrides (Editable 100% inside Discord, Persisted in SQLite) ---

    def _load_runtime_config(self) -> None:
        saved = self.db.get_meta_json("runtime_config")
        if not isinstance(saved, dict):
            return
        if "scan_min_interval" in saved:
            self.config.scan_min_interval = max(10, _safe_int(saved["scan_min_interval"], self.config.scan_min_interval))
        if "scan_max_interval" in saved:
            self.config.scan_max_interval = max(
                self.config.scan_min_interval,
                _safe_int(saved["scan_max_interval"], self.config.scan_max_interval),
            )
        if "turbo_min_interval" in saved:
            self.config.turbo_min_interval = max(15, _safe_int(saved["turbo_min_interval"], self.config.turbo_min_interval))
        if "turbo_max_interval" in saved:
            self.config.turbo_max_interval = max(
                self.config.turbo_min_interval,
                _safe_int(saved["turbo_max_interval"], self.config.turbo_max_interval),
            )
        if "heartbeat_hours" in saved:
            self.config.heartbeat_hours = max(0.0, _safe_float(saved["heartbeat_hours"], self.config.heartbeat_hours))
        if "termux_alert_enabled" in saved:
            self.config.termux_alert_enabled = bool(saved["termux_alert_enabled"])
        if "termux_auto_open_url" in saved:
            self.config.termux_auto_open_url = bool(saved["termux_auto_open_url"])
        if "smart_idle" in saved:
            self.config.smart_idle = bool(saved["smart_idle"])
        if "log_stream_level" in saved:
            lv = str(saved["log_stream_level"]).strip().lower()
            if lv in ("info", "warning", "error", "off"):
                self.config.log_stream_level = lv
        if "log_channel_id" in saved:
            self.config.log_channel_id = str(saved["log_channel_id"] or "").strip()
        if "discord_channel_id" in saved and str(saved["discord_channel_id"] or "").strip():
            if not self.config.discord_channel_id:
                self.config.discord_channel_id = str(saved["discord_channel_id"]).strip()
        if "schedule_channel_id" in saved and str(saved["schedule_channel_id"] or "").strip():
            if not self.config.schedule_channel_id:
                self.config.schedule_channel_id = str(saved["schedule_channel_id"]).strip()
        if "discord_uid" in saved and str(saved["discord_uid"] or "").strip():
            saved_uid = str(saved["discord_uid"]).strip()
            if not self.config.discord_uid:
                self.config.discord_uid = saved_uid
            self.config.allowed_discord_uids.add(saved_uid)

    def _save_runtime_config(self) -> None:
        self.db.set_meta_json(
            "runtime_config",
            {
                "scan_min_interval": self.config.scan_min_interval,
                "scan_max_interval": self.config.scan_max_interval,
                "turbo_min_interval": self.config.turbo_min_interval,
                "turbo_max_interval": self.config.turbo_max_interval,
                "heartbeat_hours": self.config.heartbeat_hours,
                "termux_alert_enabled": self.config.termux_alert_enabled,
                "termux_auto_open_url": self.config.termux_auto_open_url,
                "smart_idle": self.config.smart_idle,
                "log_stream_level": self.config.log_stream_level,
                "log_channel_id": self.config.log_channel_id,
                "discord_channel_id": self.config.discord_channel_id,
                "schedule_channel_id": self.config.schedule_channel_id,
                "discord_uid": self.config.discord_uid,
            },
        )

    def update_runtime_config(self, source: str = "discord", **kwargs: Any) -> dict[str, Any]:
        changed: list[str] = []
        if "scan_min" in kwargs and kwargs["scan_min"] is not None:
            self.config.scan_min_interval = max(10, _safe_int(kwargs["scan_min"], self.config.scan_min_interval))
            if self.config.scan_max_interval < self.config.scan_min_interval:
                self.config.scan_max_interval = self.config.scan_min_interval
            changed.append(f"scan_min={self.config.scan_min_interval}s")
        if "scan_max" in kwargs and kwargs["scan_max"] is not None:
            self.config.scan_max_interval = max(
                self.config.scan_min_interval,
                _safe_int(kwargs["scan_max"], self.config.scan_max_interval),
            )
            changed.append(f"scan_max={self.config.scan_max_interval}s")
        if "turbo_min" in kwargs and kwargs["turbo_min"] is not None:
            self.config.turbo_min_interval = max(15, _safe_int(kwargs["turbo_min"], self.config.turbo_min_interval))
            if self.config.turbo_max_interval < self.config.turbo_min_interval:
                self.config.turbo_max_interval = self.config.turbo_min_interval
            changed.append(f"turbo_min={self.config.turbo_min_interval}s")
        if "turbo_max" in kwargs and kwargs["turbo_max"] is not None:
            self.config.turbo_max_interval = max(
                self.config.turbo_min_interval,
                _safe_int(kwargs["turbo_max"], self.config.turbo_max_interval),
            )
            changed.append(f"turbo_max={self.config.turbo_max_interval}s")
        if "heartbeat_hours" in kwargs and kwargs["heartbeat_hours"] is not None:
            self.config.heartbeat_hours = max(0.0, _safe_float(kwargs["heartbeat_hours"], self.config.heartbeat_hours))
            changed.append(f"heartbeat={self.config.heartbeat_hours:g}h")
        if "alarm" in kwargs and kwargs["alarm"] is not None:
            self.config.termux_alert_enabled = bool(kwargs["alarm"])
            changed.append(f"alarm={'ON' if self.config.termux_alert_enabled else 'OFF'}")
        if "auto_open_url" in kwargs and kwargs["auto_open_url"] is not None:
            self.config.termux_auto_open_url = bool(kwargs["auto_open_url"])
            changed.append(f"auto_open_url={'ON' if self.config.termux_auto_open_url else 'OFF'}")
        if "smart_idle" in kwargs and kwargs["smart_idle"] is not None:
            self.config.smart_idle = bool(kwargs["smart_idle"])
            changed.append(f"smart_idle={'ON' if self.config.smart_idle else 'OFF'}")
        if "log_stream" in kwargs and kwargs["log_stream"] is not None:
            lv = str(kwargs["log_stream"]).strip().lower()
            if lv in ("info", "warning", "error", "off"):
                self.config.log_stream_level = lv
                changed.append(f"log_stream={lv}")
        if "log_channel" in kwargs and kwargs["log_channel"] is not None:
            ch = str(kwargs["log_channel"]).strip()
            self.config.log_channel_id = "" if ch.lower() in ("default", "clear", "none") else ch
            changed.append(f"log_channel={self.config.log_channel_id or 'mặc định'}")

        if changed:
            self._save_runtime_config()
            self._wake_event.set()
            summary = ", ".join(changed)
            self.db.add_event("INFO", "config_updated", f"Cập nhật cấu hình ({source}): {summary}")
            return {"ok": True, "changed": changed, "message": f"Đã lưu vào SQLite: `{summary}`"}
        return {"ok": True, "changed": [], "message": "Không có thay đổi."}

    def _log_stream_min_level(self) -> int:
        lv = self.config.log_stream_level
        if lv == "info":
            return logging.INFO
        if lv == "warning":
            return logging.WARNING
        if lv == "error":
            return logging.ERROR
        return logging.CRITICAL + 100  # off

    def _attach_discord_log_handler(self) -> None:
        if self._discord_log_handler is not None:
            return
        bot_ref = self

        class _DiscordLogHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    if record.name == "hsa_monitor.discord_log":
                        return
                    if record.levelno < bot_ref._log_stream_min_level():
                        return
                    ts = datetime.fromtimestamp(record.created, tz=VN_TZ).strftime("%H:%M:%S")
                    short_name = record.name.replace("hsa_monitor.", "")
                    line = f"[{ts}] {record.levelname:<7} {short_name}: {record.getMessage()}"
                    if len(line) > 300:
                        line = line[:297] + "..."
                    bot_ref._log_buffer.append(line)
                    if record.levelno >= logging.WARNING or len(bot_ref._log_buffer) >= 8:
                        try:
                            bot_ref._log_flush_event.set()
                        except Exception:
                            pass
                except Exception:
                    pass

        handler = _DiscordLogHandler()
        logging.getLogger("hsa_monitor").addHandler(handler)
        self._discord_log_handler = handler

    def _detach_discord_log_handler(self) -> None:
        if self._discord_log_handler is not None:
            logging.getLogger("hsa_monitor").removeHandler(self._discord_log_handler)
            self._discord_log_handler = None

    def _read_recent_log_lines(self, max_lines: int = 20) -> str:
        n = max(1, min(60, max_lines))
        candidates = [
            Path(self.config.db_path).resolve().parent / "hsa_monitor.log",
            Path(__file__).resolve().parent / "hsa_monitor.log",
        ]
        log_file = next((p for p in candidates if p.is_file()), None)
        if not log_file:
            return "Chưa có file log `hsa_monitor.log`."
        try:
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = lines[-n:]
            text = "\n".join(tail)
            if len(text) > 3800:
                text = "...\n" + text[-3790:]
            return f"```log\n{text}\n```"
        except Exception as exc:
            return f"Không đọc được file log: {exc}"

    async def discord_log_flush_loop(self) -> None:
        """Batch and forward live bot logs to Discord without rate-limit spam."""
        dlog = logging.getLogger("hsa_monitor.discord_log")
        while not self._stop_event.is_set():
            try:
                try:
                    await asyncio.wait_for(self._log_flush_event.wait(), timeout=4.0)
                except asyncio.TimeoutError:
                    pass
                self._log_flush_event.clear()

                if self._stop_event.is_set() or not self._log_buffer:
                    continue
                if self.config.log_stream_level == "off":
                    self._log_buffer.clear()
                    continue
                target_channel = self.config.log_channel_id or self.config.discord_channel_id
                if not target_channel and not self.config.discord_webhook_url:
                    self._log_buffer.clear()
                    continue

                # Drain up to ~1700 chars per Discord message
                batch: list[str] = []
                total_len = 0
                while self._log_buffer and total_len < 1700:
                    item = self._log_buffer[0]
                    if batch and total_len + len(item) + 1 > 1750:
                        break
                    self._log_buffer.popleft()
                    batch.append(item)
                    total_len += len(item) + 1

                if not batch:
                    continue

                body = "```log\n" + "\n".join(batch) + "\n```"
                has_err = any(" ERROR " in ln or " CRITICAL " in ln for ln in batch)
                has_warn = any(" WARNING " in ln for ln in batch)
                color = 0xEF4444 if has_err else (0xF59E0B if has_warn else 0x64748B)
                title = "🧾 Live Log — HSA Monitor"
                try:
                    await self.send_discord(
                        title=title,
                        description=body,
                        color=color,
                        channel_id=target_channel,
                    )
                except Exception as exc:
                    dlog.debug("Failed to push Discord log batch: %s", exc)
                await asyncio.sleep(1.2)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                dlog.debug("discord_log_flush_loop error: %s", exc)
                await asyncio.sleep(3.0)

    # --- Multi-Account Profile Engine (Unlimited N Accounts) ---

    def _make_default_profile(self, pid: str, label: str = "") -> dict[str, Any]:
        slug = _slugify_profile_id(pid)
        return {
            "id": slug,
            "label": label.strip() or slug.upper(),
            "active": True,
            "locations": list(self.config.filter_locations),
            "periods": list(self.config.filter_periods),
            "shifts": list(self.config.filter_shifts),
            "min_seats": self.config.filter_min_seats,
            "target_pairs": [list(p) for p in self.config.target_pairs],
            "min_days_between_exams": self.config.min_days_between_exams,
            "max_attempts": self.config.max_attempts,
            "registered_attempts": [],
            "pinned_slot_key": "",
            "discord_channel_id": "",
            "discord_user_id": "",
        }

    def _normalize_profile(self, pid: str, raw: dict[str, Any]) -> dict[str, Any]:
        base = self._make_default_profile(pid, str(raw.get("label") or ""))
        base["active"] = bool(raw.get("active", True))
        if isinstance(raw.get("locations"), list):
            base["locations"] = [str(x).strip().lower() for x in raw["locations"] if str(x).strip()]
        if isinstance(raw.get("periods"), list):
            base["periods"] = [str(x).strip().lower() for x in raw["periods"] if str(x).strip()]
        if isinstance(raw.get("shifts"), list):
            base["shifts"] = [str(x).strip().lower() for x in raw["shifts"] if str(x).strip()]
        base["min_seats"] = max(1, _safe_int(raw.get("min_seats"), base["min_seats"]))
        if isinstance(raw.get("target_pairs"), list):
            pairs: list[list[str]] = []
            for p in raw["target_pairs"]:
                if isinstance(p, list):
                    cleaned = [str(x).strip().lower() for x in p if str(x).strip()]
                    if cleaned:
                        pairs.append(cleaned[:2])
                elif isinstance(p, str):
                    pairs.extend(_parse_target_pairs(p))
            base["target_pairs"] = pairs
        base["min_days_between_exams"] = max(
            1, _safe_int(raw.get("min_days_between_exams"), self.config.min_days_between_exams)
        )
        base["max_attempts"] = max(1, min(2, _safe_int(raw.get("max_attempts"), self.config.max_attempts)))
        if isinstance(raw.get("registered_attempts"), list):
            base["registered_attempts"] = [a for a in raw["registered_attempts"] if isinstance(a, dict)]
        base["pinned_slot_key"] = str(raw.get("pinned_slot_key") or "").strip()
        base["discord_channel_id"] = str(raw.get("discord_channel_id") or "").strip()
        base["discord_user_id"] = str(raw.get("discord_user_id") or "").strip()
        return base

    def _load_profiles(self) -> None:
        saved = self.db.get_meta_json("profiles")
        if isinstance(saved, dict) and saved:
            for pid, raw in saved.items():
                if isinstance(raw, dict):
                    slug = _slugify_profile_id(pid)
                    self._profiles[slug] = self._normalize_profile(slug, raw)
        else:
            # Migrate legacy single-profile settings if present
            legacy_filters = self.db.get_meta_json("runtime_filters")
            legacy_attempts = self.db.get_meta_json("registered_attempts", [])
            for idx, pid in enumerate(self.config.default_profiles):
                prof = self._make_default_profile(pid, f"Acc {idx + 1}" if pid == f"acc{idx + 1}" else pid.upper())
                if idx == 0 and isinstance(legacy_filters, dict):
                    prof = self._normalize_profile(pid, {**prof, **legacy_filters})
                if idx == 0 and isinstance(legacy_attempts, list):
                    prof["registered_attempts"] = [a for a in legacy_attempts if isinstance(a, dict)]
                self._profiles[prof["id"]] = prof
            self._save_profiles()

        if not self._profiles:
            self._profiles["acc1"] = self._make_default_profile("acc1", "Acc 1")
            self._save_profiles()

    def _save_profiles(self) -> None:
        self.db.set_meta_json("profiles", self._profiles)
        self._invalidate_target_cache()

    def _invalidate_target_cache(self, profile_id: str | None = None) -> None:
        if profile_id:
            self._target_cache.pop(profile_id, None)
        else:
            self._target_cache.clear()

    def default_profile_id(self) -> str:
        return next(iter(self._profiles.keys()), "acc1")

    def get_profile(self, profile_id: str | None = None, *, auto_create: bool = False) -> dict[str, Any]:
        if not profile_id:
            return self._profiles[self.default_profile_id()]
        slug = _slugify_profile_id(profile_id)
        if slug in self._profiles:
            return self._profiles[slug]
        if auto_create:
            self._profiles[slug] = self._make_default_profile(slug, slug.upper())
            self._save_profiles()
            self.db.add_event("INFO", "profile_created", f"Tự tạo hồ sơ tài khoản mới: {slug}")
            return self._profiles[slug]
        return self._profiles[self.default_profile_id()]

    def list_profiles(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for pid, p in self._profiles.items():
            out.append({
                "id": pid,
                "label": p["label"],
                "active": p["active"],
                "locations": p["locations"],
                "periods": p["periods"],
                "shifts": p["shifts"],
                "min_seats": p["min_seats"],
                "target_pairs": ["+".join(pair) for pair in p["target_pairs"]],
                "min_days_between_exams": p["min_days_between_exams"],
                "max_attempts": p["max_attempts"],
                "registered_attempts": p["registered_attempts"],
                "attempts_count": len(p["registered_attempts"]),
                "completed": len(p["registered_attempts"]) >= p["max_attempts"],
                "pinned_slot_key": p["pinned_slot_key"],
                "discord_channel_id": p["discord_channel_id"],
                "discord_user_id": p["discord_user_id"],
            })
        return out

    def upsert_profile(
        self,
        profile_id: str,
        *,
        label: str | None = None,
        active: bool | None = None,
        locations: list[str] | None = None,
        periods: list[str] | None = None,
        shifts: list[str] | None = None,
        min_seats: int | None = None,
        target_pairs: list[list[str]] | None = None,
        discord_channel_id: str | None = None,
        discord_user_id: str | None = None,
        source: str = "system",
    ) -> dict[str, Any]:
        slug = _slugify_profile_id(profile_id)
        created = slug not in self._profiles
        prof = self._profiles.get(slug) or self._make_default_profile(slug, label or slug.upper())

        if label is not None and label.strip():
            prof["label"] = label.strip()[:40]
        if active is not None:
            prof["active"] = bool(active)
        if locations is not None:
            prof["locations"] = [x.strip().lower() for x in locations if x.strip()]
        if periods is not None:
            prof["periods"] = [x.strip().lower() for x in periods if x.strip()]
        if shifts is not None:
            prof["shifts"] = [x.strip().lower() for x in shifts if x.strip()]
        if min_seats is not None:
            prof["min_seats"] = max(1, int(min_seats))
        if target_pairs is not None:
            prof["target_pairs"] = [[t.strip().lower() for t in pair if t.strip()][:2] for pair in target_pairs if pair]
        if discord_channel_id is not None:
            prof["discord_channel_id"] = discord_channel_id.strip()
        if discord_user_id is not None:
            prof["discord_user_id"] = discord_user_id.strip()

        self._profiles[slug] = prof
        self._save_profiles()
        action = "Tạo tài khoản mới" if created else "Cập nhật tài khoản"
        self.db.add_event("INFO", "profile_updated", f"{action} [{slug}] ({prof['label']}) từ {source}")
        self._wake_event.set()
        return {
            "ok": True,
            "created": created,
            "profile": next(x for x in self.list_profiles() if x["id"] == slug),
            "message": f"Đã lưu cấu hình cho [{slug}] ({prof['label']})!",
        }

    def delete_profile(self, profile_id: str, source: str = "system") -> dict[str, Any]:
        slug = _slugify_profile_id(profile_id)
        if slug not in self._profiles:
            return {"ok": False, "message": f"Không tìm thấy tài khoản '{slug}'."}
        if len(self._profiles) <= 1:
            return {"ok": False, "message": "Không thể xóa tài khoản cuối cùng."}
        removed = self._profiles.pop(slug)
        self.db.delete_profile_notifications(slug)
        self._save_profiles()
        self.db.add_event("INFO", "profile_deleted", f"Đã xóa tài khoản [{slug}] ({removed['label']}) từ {source}")
        return {"ok": True, "message": f"Đã xóa tài khoản [{slug}]."}

    def add_registered_attempt(
        self,
        *,
        profile_id: str | None = None,
        batch_name: str,
        exam_date: str,
        location_name: str = "",
        slot_name: str = "",
        slot_code: str = "",
        slot_key: str = "",
        payment_deadline: str = "",
        source: str = "system",
    ) -> dict[str, Any]:
        prof = self.get_profile(profile_id, auto_create=bool(profile_id))
        pid = prof["id"]
        attempts: list[dict[str, Any]] = prof["registered_attempts"]

        for existing in attempts:
            if slot_key and existing.get("slot_key") == slot_key:
                return {"ok": True, "profile_id": pid, "attempts": attempts, "message": f"[{pid}] Ca này đã được ghi nhận trước đó."}
            if slot_code and existing.get("slot_code") and existing["slot_code"].lower() == slot_code.lower():
                return {"ok": True, "profile_id": pid, "attempts": attempts, "message": f"[{pid}] Mã ca này đã được ghi nhận."}
            if batch_name and exam_date and existing.get("batch_name") == batch_name and existing.get("exam_date") == exam_date:
                return {"ok": True, "profile_id": pid, "attempts": attempts, "message": f"[{pid}] Đợt & ngày thi này đã được ghi nhận."}

        entry = {
            "attempt": len(attempts) + 1,
            "batch_name": batch_name,
            "exam_date": exam_date,
            "location_name": location_name,
            "slot_name": slot_name,
            "slot_code": slot_code,
            "slot_key": slot_key,
            "payment_deadline": payment_deadline,
            "recorded_at": time.time(),
            "source": source,
        }
        attempts.append(entry)
        if prof["pinned_slot_key"] and prof["pinned_slot_key"] == slot_key:
            prof["pinned_slot_key"] = ""
        self._save_profiles()
        self.db.add_event(
            "INFO",
            "attempt_booked",
            f"[{prof['label']}] Chốt Ca {entry['attempt']}/{prof['max_attempts']}: {batch_name} · {location_name} · {slot_name} ({exam_date})",
            {"profile_id": pid, **entry},
        )
        self._wake_event.set()
        return {
            "ok": True,
            "profile_id": pid,
            "attempts": attempts,
            "completed": len(attempts) >= prof["max_attempts"],
            "all_profiles_completed": self._all_active_profiles_completed(),
            "message": f"[{prof['label']}] Đã ghi nhận Ca {entry['attempt']}/{prof['max_attempts']} ({batch_name} · {exam_date}).",
        }

    def clear_registered_attempts(self, profile_id: str | None = None, source: str = "system") -> dict[str, Any]:
        prof = self.get_profile(profile_id)
        prof["registered_attempts"] = []
        self._save_profiles()
        self.db.add_event("INFO", "attempts_reset", f"[{prof['label']}] Reset tiến độ về 0/{prof['max_attempts']} ({source})")
        self._wake_event.set()
        return {"ok": True, "profile_id": prof["id"], "attempts": [], "message": f"[{prof['label']}] Đã reset về 0/{prof['max_attempts']}."}

    def sync_registered_attempts(
        self, items: list[dict[str, Any]], profile_id: str | None = None, source: str = "userscript_list"
    ) -> dict[str, Any]:
        prof = self.get_profile(profile_id, auto_create=bool(profile_id))
        pid = prof["id"]
        cleaned: list[dict[str, Any]] = []
        seen_codes: set[str] = set()
        all_slots = self.db.get_slots()

        for raw in items:
            code = str(raw.get("slot_code") or "").strip()
            batch = str(raw.get("batch_name") or "").strip()
            exam_date = str(raw.get("exam_date") or "").strip()
            loc = str(raw.get("location_name") or "").strip()
            sname = str(raw.get("slot_name") or "").strip()
            deadline = str(raw.get("payment_deadline") or "").strip()
            slot_key = str(raw.get("slot_key") or "").strip()

            if code:
                code_l = code.lower()
                if code_l in seen_codes:
                    continue
                seen_codes.add(code_l)
                matched = next(
                    (s for s in all_slots if (s.get("slot_code") or "").strip().lower() == code_l),
                    None,
                )
                if matched:
                    slot_key = slot_key or matched["slot_key"]
                    batch = batch or str(matched.get("batch_name") or "")
                    exam_date = exam_date or str(matched.get("exam_date") or "")
                    loc = loc or str(matched.get("location_name") or "")
                    sname = sname or str(matched.get("slot_name") or "")

            if not (code or batch):
                continue
            cleaned.append({
                "attempt": len(cleaned) + 1,
                "batch_name": batch,
                "exam_date": exam_date,
                "location_name": loc,
                "slot_name": sname,
                "slot_code": code,
                "slot_key": slot_key,
                "payment_deadline": deadline,
                "recorded_at": time.time(),
                "source": source,
            })

        prof["registered_attempts"] = cleaned[: prof["max_attempts"]]
        self._save_profiles()
        self.db.add_event(
            "INFO",
            "attempts_synced",
            f"[{prof['label']}] Đồng bộ {len(prof['registered_attempts'])}/{prof['max_attempts']} ca từ /danh-sach-dang-ky",
        )
        return {
            "ok": True,
            "synced_count": len(prof["registered_attempts"]),
            "message": f"[{prof['label']}] Đã đồng bộ {len(prof['registered_attempts'])}/{prof['max_attempts']} ca.",
            **self.get_userscript_target(pid),
        }

    def pin_userscript_target(self, slot_key: str, profile_id: str | None = None) -> dict[str, Any]:
        prof = self.get_profile(profile_id, auto_create=bool(profile_id))
        prof["pinned_slot_key"] = slot_key.strip()
        self._save_profiles()
        data = self.get_userscript_target(prof["id"])
        tgt = data.get("target")
        msg = (
            f"[{prof['label']}] Đã ghim: {tgt['batch_name']} · {tgt['location_name']} — {tgt['slot_name']}"
            if tgt
            else f"[{prof['label']}] Đã bỏ ghim mục tiêu."
        )
        return {"ok": True, "message": msg, **data}

    def _all_active_profiles_completed(self) -> bool:
        active_profs = [p for p in self._profiles.values() if p.get("active", True)]
        if not active_profs:
            return False
        return all(len(p["registered_attempts"]) >= p["max_attempts"] for p in active_profs)

    # --- Per-Profile Filter, Pair & 28-Day Evaluation ---

    @staticmethod
    def _allowed_tokens_for_profile(prof: dict[str, Any]) -> tuple[list[str], bool]:
        pairs: list[list[str]] = prof.get("target_pairs", [])
        attempts: list[dict[str, Any]] = prof.get("registered_attempts", [])
        if not attempts:
            if not pairs:
                return [], False
            tokens: list[str] = []
            for pair in pairs:
                for tok in pair:
                    if tok not in tokens:
                        tokens.append(tok)
            return tokens, False

        if not pairs:
            return [], True

        b_batch = str(attempts[0].get("batch_name") or "")
        partner_tokens: list[str] = []
        for pair in pairs:
            if len(pair) >= 2:
                if _batch_matches_token(b_batch, "", pair[0]):
                    if pair[1] not in partner_tokens:
                        partner_tokens.append(pair[1])
                elif _batch_matches_token(b_batch, "", pair[1]):
                    if pair[0] not in partner_tokens:
                        partner_tokens.append(pair[0])
        return partner_tokens, True

    @classmethod
    def _profile_passes_28d_and_pair(
        cls, prof: dict[str, Any], period_name: str, batch_name: str, exam_date: str
    ) -> tuple[bool, int | None]:
        attempts = prof.get("registered_attempts", [])
        if len(attempts) >= prof["max_attempts"]:
            return False, None

        allowed_tokens, enforce_gap = cls._allowed_tokens_for_profile(prof)
        if allowed_tokens and not any(
            _batch_matches_token(batch_name, period_name, tok) for tok in allowed_tokens
        ):
            return False, None

        gap_days: int | None = None
        if enforce_gap and attempts:
            slot_dt = _parse_vn_date(exam_date)
            for booked in attempts:
                b_batch = str(booked.get("batch_name") or "").strip().lower()
                if b_batch and b_batch == batch_name.strip().lower():
                    return False, 0
                booked_dt = _parse_vn_date(str(booked.get("exam_date") or ""))
                if slot_dt and booked_dt:
                    diff = abs((slot_dt - booked_dt).days)
                    gap_days = diff if gap_days is None else min(gap_days, diff)
                    if diff < prof["min_days_between_exams"]:
                        return False, diff
        return True, gap_days

    @classmethod
    def _slot_matches_profile(
        cls,
        prof: dict[str, Any],
        *,
        period_name: str,
        batch_name: str,
        location_name: str,
        location_address: str,
        province_name: str,
        slot_name: str,
        slot_code: str,
        exam_date: str,
        exam_time: str,
        available_seats: int | None,
        is_available: bool,
    ) -> tuple[bool, int | None]:
        if not is_available or not prof.get("active", True):
            return False, None
        if prof["periods"]:
            p_hay = f"{period_name} {batch_name}".lower()
            if not any(n in p_hay for n in prof["periods"]):
                return False, None
        if prof["locations"]:
            l_hay = f"{location_name} {location_address} {province_name}".lower()
            if not any(n in l_hay for n in prof["locations"]):
                return False, None
        if prof["shifts"]:
            s_hay = f"{slot_name} {slot_code} {exam_date} {exam_time}".lower()
            if not any(n in s_hay for n in prof["shifts"]):
                return False, None
        if available_seats is not None and available_seats < prof["min_seats"]:
            return False, None
        return cls._profile_passes_28d_and_pair(prof, period_name, batch_name, exam_date)

    @classmethod
    def _slot_priority_rank_for_profile(
        cls, prof: dict[str, Any], slot: dict[str, Any]
    ) -> tuple[int, int, int, int, str]:
        loc_hay = f"{slot.get('location_name', '')} {slot.get('location_address', '')} {slot.get('province_name', '')}".lower()
        loc_rank = 0 if not prof["locations"] else 999
        for i, needle in enumerate(prof["locations"]):
            if needle in loc_hay:
                loc_rank = i
                break

        shift_hay = f"{slot.get('slot_name', '')} {slot.get('slot_code', '')} {slot.get('exam_date', '')} {slot.get('exam_time', '')}".lower()
        shift_rank = 0 if not prof["shifts"] else 999
        for i, needle in enumerate(prof["shifts"]):
            if needle in shift_hay:
                shift_rank = i
                break

        batch_hay = f"{slot.get('batch_name', '')} {slot.get('period_name', '')}".lower()
        flat_tokens, _ = cls._allowed_tokens_for_profile(prof)
        pair_rank = 0 if not flat_tokens else 999
        for i, tok in enumerate(flat_tokens):
            if tok in batch_hay:
                pair_rank = i
                break

        avail_seats = slot.get("available_seats")
        seat_sort = -(avail_seats if avail_seats is not None else 0)
        return (loc_rank, shift_rank, pair_rank, seat_sort, str(slot.get("slot_code") or ""))

    def _union_eligible_batch_tokens(self) -> list[str] | None:
        """Return union of batch tokens needed across ALL active incomplete profiles,
        or None if at least one active profile wants ALL batches."""
        union_tokens: list[str] = []
        active_incomplete = [
            p
            for p in self._profiles.values()
            if p.get("active", True) and len(p["registered_attempts"]) < p["max_attempts"]
        ]
        if not active_incomplete:
            return None
        for prof in active_incomplete:
            tokens, _ = self._allowed_tokens_for_profile(prof)
            if not tokens:
                return None  # At least one profile monitors all batches
            for tok in tokens:
                if tok not in union_tokens:
                    union_tokens.append(tok)
        return union_tokens

    # --- Lifecycle ---

    async def start(self) -> None:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(limit=20, ttl_dns_cache=300, keepalive_timeout=60)
            timeout = aiohttp.ClientTimeout(total=self.config.request_timeout)
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                cookie_jar=aiohttp.CookieJar(unsafe=True),
            )
            logger.info(
                "Shared aiohttp.ClientSession created (api_mode=%s, profiles=%d)",
                self.config.api_mode,
                len(self._profiles),
            )

        self._attach_discord_log_handler()

        self.db.add_event(
            "INFO",
            "startup",
            f"HSA Exam Slot Monitor (Discord + {len(self._profiles)} tài khoản) đã khởi động",
        )

        if self.config.api_mode == "v1":
            await asyncio.gather(
                self.refresh_remote_config(notify_changes=False),
                self.load_provinces(),
            )

        if self._needs_auth():
            restored = await self.try_restore_session()
            if restored:
                self.db.add_event("INFO", "session_restored", "Khôi phục phiên HSA từ SQLite thành công")
            else:
                self.db.add_event("WARNING", "session_missing", "Chưa có phiên HSA hợp lệ, cần đăng nhập")
        else:
            saved = self.db.load_session()
            if saved and self._is_session_age_valid(saved["updated_at"]):
                self._token = saved["token"] or None
                self._session_updated_at = saved["updated_at"]
                self._restore_cookies(saved.get("cookies", []))
                self._session_valid = True

    async def close(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        self._log_flush_event.set()
        self._detach_discord_log_handler()
        self.recaptcha.cancel_wait()

        if self._session is not None and not self._session.closed:
            await self._session.close()
            logger.info("Shared aiohttp.ClientSession closed")

        self.db.close()
        logger.info("SQLite database closed")

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            raise RuntimeError("HSAMonitorBot.start() must be called before making HTTP requests")
        return self._session

    def _needs_auth(self) -> bool:
        return self.config.api_mode == "legacy" or self._v1_auth_required

    async def load_provinces(self) -> dict[str, str]:
        try:
            data = await self._hsa_request("GET", "/v1/directory/provinces", authenticated=False)
            mapping = {
                _first_non_empty(item, ("code", "id")): _first_non_empty(item, ("name", "title"))
                for item in _extract_list(data)
            }
            mapping = {k: v for k, v in mapping.items() if k and v}
            if mapping:
                self._province_map = mapping
        except Exception as exc:
            logger.debug("Could not load provinces: %s", exc)
        return self._province_map

    async def refresh_remote_config(self, *, notify_changes: bool = True) -> dict[str, Any]:
        self._last_config_poll_at = time.time()
        try:
            cfg = await self._hsa_request("GET", "/v1/config", authenticated=False)
            if not isinstance(cfg, dict):
                return self._remote_config

            new_flags = {
                "signIn": bool((cfg.get("signIn") or {}).get("enabled", True)),
                "signUp": bool((cfg.get("signUp") or {}).get("enabled", False)),
                "recaptcha": bool((cfg.get("recaptcha") or {}).get("enabled", False)),
                "waitingRoomLogin": bool(
                    (((cfg.get("waitingRoom") or {}).get("gates") or {}).get("auth.login") or {}).get("enabled", False)
                ),
            }
            self._remote_config = cfg
            prev_flags = self.db.get_meta_json("last_remote_config_flags")
            if isinstance(prev_flags, dict) and prev_flags != new_flags and notify_changes:
                labels = {
                    "signIn": "Đăng nhập (signIn)",
                    "signUp": "Tạo tài khoản (signUp)",
                    "recaptcha": "reCAPTCHA",
                    "waitingRoomLogin": "Phòng chờ đăng nhập (Waiting Room)",
                }
                diffs = [
                    f"• {labels.get(k, k)}: **{'BẬT ✅' if v else 'TẮT ⭕'}**"
                    for k, v in new_flags.items()
                    if prev_flags.get(k) != v
                ]
                if diffs:
                    self.db.add_event("WARNING", "config_changed", "; ".join(diffs), new_flags)
                    btns = self._hsa_action_buttons("signup") if new_flags.get("signUp") and not prev_flags.get("signUp") else self._hsa_action_buttons("slot")
                    await asyncio.gather(
                        self.send_discord(
                            title="⚙️ CẤU HÌNH SERVER HSA VỪA THAY ĐỔI!",
                            description="\n".join(diffs),
                            color=0xF59E0B,
                            mention=True,
                            buttons=btns,
                        ),
                        self._notify_termux_local("HSA Server thay đổi cấu hình!", " | ".join(diffs)),
                    )
            self.db.set_meta_json("last_remote_config_flags", new_flags)
            return cfg
        except Exception as exc:
            logger.debug("Could not fetch /v1/config: %s", exc)
        return self._remote_config

    # --- Official HSA 2027 Schedule & Countdown Radar ---

    def _update_clock_skew(self, server_time_iso: str | None) -> None:
        if not server_time_iso:
            return
        server_ts = _parse_iso_timestamp(server_time_iso)
        if server_ts is not None:
            self._clock_skew_ms = round((server_ts - time.time()) * 1000.0, 1)

    def _get_upcoming_openings(self, now: float) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        acct_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["account_open_at"])
        slot_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["slot_open_at"])
        if acct_ts:
            events.append({
                "id": "official_account_2027",
                "label": "Mở lập tài khoản HSA 2027 (QĐ 6886)",
                "open_ts": acct_ts,
                "open_iso": HSA_2027_SCHEDULE["account_open_at"],
                "turbo": False,
            })
        if slot_ts:
            events.append({
                "id": "official_slot_2027",
                "label": "Mở cổng ĐĂNG KÝ CA THI HSA 2027 (QĐ 6886)",
                "open_ts": slot_ts,
                "open_iso": HSA_2027_SCHEDULE["slot_open_at"],
                "turbo": True,
            })
        for b in self._live_batches:
            open_iso = str(b.get("registerOpenAt") or "").strip()
            open_ts = _parse_iso_timestamp(open_iso)
            if open_ts:
                events.append({
                    "id": f"batch_open_{b.get('id', '')}",
                    "label": f"Mở đăng ký đợt {b.get('name', b.get('code', ''))} (Live API)",
                    "open_ts": open_ts,
                    "open_iso": open_iso,
                    "turbo": True,
                })
        events.sort(key=lambda x: x["open_ts"])
        return events

    def _check_turbo_window(self, now: float) -> tuple[bool, dict[str, Any] | None]:
        openings = self._get_upcoming_openings(now)
        next_upcoming: dict[str, Any] | None = None
        turbo = False
        for ev in openings:
            delta = ev["open_ts"] - now
            if ev.get("turbo") and -1800 <= delta <= 600:
                turbo = True
            if delta > 0 and next_upcoming is None:
                next_upcoming = ev
        self._turbo_active = turbo
        return turbo, next_upcoming

    def get_today_status(self, now: float | None = None) -> dict[str, Any]:
        """Auto-detect today's VN date & cross-check QĐ 6886 schedule + live HSA API flags."""
        raw_now = time.time() if now is None else float(now)
        effective_now = raw_now + ((self._clock_skew_ms or 0.0) / 1000.0)
        dt_vn = datetime.fromtimestamp(effective_now, tz=VN_TZ)
        weekdays = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
        date_str = f"{weekdays[dt_vn.weekday()]}, {dt_vn.strftime('%d/%m/%Y')}"
        time_str = dt_vn.strftime("%H:%M:%S")
        iso_date = dt_vn.strftime("%Y-%m-%d")

        acct_open_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["account_open_at"]) or 0.0
        acct_close_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["account_close_at"]) or 0.0
        slot_open_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["slot_open_at"]) or 0.0
        slot_close_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["slot_close_at"]) or 0.0
        last_exam_ts = _parse_iso_timestamp("2027-05-09T23:59:59+07:00") or 0.0

        # Live server cross-check (catches early openings or extra rounds!)
        live_signup_open = bool((self._remote_config.get("signUp") or {}).get("enabled", False))
        live_signin_open = bool((self._remote_config.get("signIn") or {}).get("enabled", True))
        live_test_batches: list[str] = []
        live_official_batches: list[str] = []
        live_official_slot_open = False
        for b in self._live_batches:
            p_code = str(b.get("period_code") or b.get("periodCode") or "")
            p_name = str(b.get("period_name") or b.get("periodName") or "")
            b_code = str(b.get("code") or "")
            b_name = str(b.get("batch_name") or b.get("name") or b_code)
            b_status = str(b.get("status") or "").upper()
            b_label = f"{p_name} · {b_name}".strip(" ·")
            blob = f"{p_code} {p_name} {b_code} {b_name}".lower()
            is_test = ("test" in blob) or ("tes202" in blob) or ("không thanh toán" in blob) or ("khong thanh toan" in blob)
            if is_test:
                live_test_batches.append(b_label)
                continue
            live_official_batches.append(b_label)
            o_ts = _parse_iso_timestamp(str(b.get("registerOpenAt") or ""))
            c_ts = _parse_iso_timestamp(str(b.get("registerCloseAt") or ""))
            status_ok = (not b_status) or (b_status in ("OPEN", "ACTIVE", "REGISTERING", "REGISTRATION_OPEN"))
            if status_ok and (o_ts is None or effective_now >= o_ts) and (c_ts is None or effective_now <= c_ts):
                live_official_slot_open = True

        # Check if today is an exam day of any batch
        exam_today_batch = ""
        for b in HSA_2027_SCHEDULE["batches"]:
            start_d = _parse_vn_date(b["start"])
            if start_d and start_d.date() <= dt_vn.date() <= (start_d + timedelta(days=1)).date():
                exam_today_batch = f"{b['code']} ({b['dates']})"
                break

        account_open_sched = acct_open_ts <= effective_now <= acct_close_ts
        slot_open_sched = slot_open_ts <= effective_now <= slot_close_ts
        account_open_today = account_open_sched or live_signup_open
        slot_open_today = slot_open_sched or live_official_slot_open

        if slot_open_today:
            phase = "SLOT_REGISTRATION_OPEN"
            headline = "🔥 Hôm nay ĐANG MỞ CỔNG ĐĂNG KÝ CA THI CHÍNH THỨC!"
            color = 0x10B981
            advice = "Bật PC + Chrome Profile đăng nhập sẵn `/dang-ky-thi` và để Userscript tự dẫn đến nút Xác nhận."
        elif effective_now < acct_open_ts and not live_signup_open:
            phase = "BEFORE_ACCOUNT_OPEN"
            headline = "🔴 Hôm nay CHƯA mở lập tài khoản & CHƯA mở ĐK ca thi chính thức"
            color = 0x64748B
            advice = "Chuẩn bị sẵn ảnh chân dung 3:4 (<1MB) + 2 mặt CCCD (<3MB) bằng tool trên Dashboard trước ngày 08/01."
        elif account_open_today and effective_now < slot_open_ts:
            phase = "ACCOUNT_REGISTRATION_OPEN"
            headline = "🟡 Hôm nay ĐANG MỞ LẬP TÀI KHOẢN (chưa mở chọn ca thi)"
            color = 0xF59E0B
            advice = "Tạo tài khoản bằng Email cá nhân (gmail/outlook...), up ảnh hồ sơ & xác thực SĐT trước 17:00 ngày 23/01."
        elif acct_close_ts < effective_now < slot_open_ts:
            phase = "PRE_SLOT_OPEN"
            headline = "🟠 SẮP MỞ CỔNG ĐĂNG KÝ CA THI (đã đóng lập tài khoản)"
            color = 0xF59E0B
            advice = "Kiểm tra lại đăng nhập từng Chrome Profile, gõ `/test` kiểm tra Discord & sẵn sàng trước 07:45 sáng 24/01!"
        elif effective_now <= last_exam_ts:
            phase = "EXAM_SEASON"
            headline = (
                f"📝 Hôm nay là NGÀY THI {exam_today_batch}!"
                if exam_today_batch
                else "🔵 Đã qua đợt mở ĐK đầu tiên — đang canh slot hủy / đợt mở bổ sung"
            )
            color = 0x3B82F6
            advice = "Giữ bot chạy nền để săn ca thí sinh hủy/chuyển ca hoặc đợt bổ sung nếu server mở lại."
        else:
            phase = "POST_SEASON"
            headline = "⚪ Đã kết thúc lịch 5 đợt thi HSA 2027 chính thức"
            color = 0x64748B
            advice = "Bot vẫn theo dõi API live nếu ĐHQGHN mở thêm đợt mới."

        _, next_open = self._check_turbo_window(effective_now)
        next_label = next_open["label"] if next_open else ""
        next_seconds = max(0, int(next_open["open_ts"] - effective_now)) if next_open else None
        next_in = _format_duration(next_seconds) if next_seconds is not None else ""

        # Smart idle: gentle 5-8 min polling only when slot registration isn't open AND >24h before next opening
        should_idle = (
            self.config.smart_idle
            and (not slot_open_today)
            and (next_seconds is None or next_seconds > 86400)
        )

        return {
            "iso_date": iso_date,
            "date_str": date_str,
            "time_str": time_str,
            "phase": phase,
            "headline": headline,
            "color": color,
            "account_open_today": account_open_today,
            "slot_open_today": slot_open_today,
            "live_signup_open": live_signup_open,
            "live_signin_open": live_signin_open,
            "live_official_slot_open": live_official_slot_open,
            "live_test_batches": live_test_batches,
            "live_official_batches": live_official_batches,
            "exam_today_batch": exam_today_batch,
            "next_event_label": next_label,
            "next_event_seconds": next_seconds,
            "next_event_in": next_in,
            "advice": advice,
            "should_idle": should_idle,
        }

    def _format_today_message(self, today: dict[str, Any] | None = None) -> str:
        t = today or self.get_today_status()
        acct_txt = "🟢 **ĐANG MỞ**" if t["account_open_today"] else "🔴 **Chưa mở**"
        slot_txt = "🟢 **ĐANG MỞ**" if t["slot_open_today"] else "🔴 **Chưa mở**"
        live_sign = f"Live `/v1/config`: signUp={'BẬT' if t['live_signup_open'] else 'TẮT'} · signIn={'BẬT' if t['live_signin_open'] else 'TẮT'}"
        extra_batches: list[str] = []
        if t["live_official_batches"]:
            extra_batches.append(f"• **Đợt chính thức trên API:** {', '.join(t['live_official_batches'])}")
        if t["live_test_batches"]:
            extra_batches.append(f"• **Đợt test trên API:** {', '.join(t['live_test_batches'])} *(không phải thi thật)*")
        batches_block = ("\n" + "\n".join(extra_batches)) if extra_batches else ""
        next_block = (
            f"\n⏳ **Mốc tiếp theo:** {t['next_event_label']} — còn **{t['next_event_in']}**"
            if t["next_event_label"]
            else ""
        )
        pace_txt = "🐢 Tiết kiệm pin (5–8 phút/lượt)" if t["should_idle"] else (
            "⚡ TURBO" if self._turbo_active else f"🟢 Bình thường ({self.config.scan_min_interval}–{self.config.scan_max_interval}s)"
        )
        return (
            f"📆 **Hôm nay:** `{t['date_str']}` · `{t['time_str']} (UTC+7)`\n"
            f"🧭 **Kết luận:** {t['headline']}\n\n"
            f"• **Lập tài khoản (08/01 – 23/01):** {acct_txt}\n"
            f"• **Đăng ký ca thi (24/01 – 30/01):** {slot_txt}\n"
            f"• **Trạng thái server:** `{live_sign}`"
            f"{batches_block}"
            f"{next_block}\n"
            f"• **Nhịp quét hiện tại:** {pace_txt}\n\n"
            f"💡 **Gợi ý hôm nay:** {t['advice']}"
        )

    async def _maybe_send_daily_briefing(self) -> None:
        """Send 1 automatic daily status briefing per VN day + instant alert on phase change."""
        now = time.time()
        t = self.get_today_status(now)
        dt_vn = datetime.fromtimestamp(now + ((self._clock_skew_ms or 0.0) / 1000.0), tz=VN_TZ)

        # 1. Instant alert if calendar/live phase just flipped to an opening phase!
        prev_phase = self.db.get_meta("last_detected_phase", "")
        if prev_phase and prev_phase != t["phase"]:
            self.db.set_meta("last_detected_phase", t["phase"])
            urgent = t["phase"] in ("ACCOUNT_REGISTRATION_OPEN", "SLOT_REGISTRATION_OPEN")
            phase_btns = (
                self._hsa_action_buttons("signup")
                if t["phase"] == "ACCOUNT_REGISTRATION_OPEN"
                else (self._hsa_action_buttons("slot") if t["phase"] in ("PRE_SLOT_OPEN", "SLOT_REGISTRATION_OPEN") else self._hsa_action_buttons("all"))
            )
            self.db.add_event("WARNING" if urgent else "INFO", "phase_changed", f"{prev_phase} -> {t['phase']}: {t['headline']}")
            await asyncio.gather(
                self.send_discord(
                    title="🚨 CHUYỂN GIAI ĐOẠN HSA 2027!",
                    description=self._format_today_message(t),
                    color=t["color"],
                    mention=urgent,
                    buttons=phase_btns,
                ),
                self._notify_termux_local("HSA chuyển giai đoạn!", t["headline"]) if urgent else asyncio.sleep(0),
            )
            self.db.set_meta("last_daily_briefing_date", t["iso_date"])
            return
        if not prev_phase:
            self.db.set_meta("last_detected_phase", t["phase"])

        # 2. Daily morning briefing once per calendar day (after 07:00 VN time)
        last_brief_date = self.db.get_meta("last_daily_briefing_date", "")
        if last_brief_date != t["iso_date"] and dt_vn.hour >= 7:
            self.db.set_meta("last_daily_briefing_date", t["iso_date"])
            urgent = t["slot_open_today"] or t["phase"] == "PRE_SLOT_OPEN"
            daily_btns = (
                self._hsa_action_buttons("slot")
                if t["slot_open_today"] or t["phase"] == "PRE_SLOT_OPEN"
                else (self._hsa_action_buttons("signup") if t["account_open_today"] else self._hsa_action_buttons("all"))
            )
            await self.send_discord(
                title=f"☀️ Điểm tin HSA — {t['date_str']}",
                description=self._format_today_message(t),
                color=t["color"],
                channel_id=(self.config.schedule_channel_id or self.config.discord_channel_id),
                mention=urgent,
                buttons=daily_btns,
            )
            self.db.add_event("INFO", "daily_briefing", f"Đã gửi điểm tin ngày {t['iso_date']}: {t['phase']}")

    async def _check_countdown_reminders(self) -> None:
        now = time.time()
        sent_markers: dict[str, float] = self.db.get_meta_json("sent_reminders", {}) or {}
        changed = False
        for ev in self._get_upcoming_openings(now):
            delta = ev["open_ts"] - now
            if delta <= 0 or delta > 1000:
                continue
            for mins in (15, 5, 1):
                marker = f"{ev['id']}_T{mins}"
                if marker in sent_markers:
                    continue
                if delta <= mins * 60:
                    sent_markers[marker] = now
                    changed = True
                    skew_txt = f"\n⏱ **Lệch giờ server:** `{self._clock_skew_ms:+.0f} ms`" if self._clock_skew_ms is not None else ""
                    ev_btns = self._hsa_action_buttons("signup") if ev["id"] == "official_account_2027" else self._hsa_action_buttons("slot")
                    await asyncio.gather(
                        self.send_discord(
                            title=f"⏰ ĐẾM NGƯỢC GIỜ G — CÒN ~{mins} PHÚT!",
                            description=(
                                f"📌 **Sự kiện:** {ev['label']}\n"
                                f"🕒 **Giờ mở:** {_format_ts(ev['open_ts'])} (UTC+7)"
                                f"{skew_txt}\n"
                                f"⚡ **Chế độ Turbo:** Tự động quét {self.config.turbo_min_interval}–{self.config.turbo_max_interval}s!"
                            ),
                            color=0xF59E0B,
                            mention=True,
                            buttons=ev_btns,
                        ),
                        self._notify_termux_local(f"Còn {mins} phút mở cổng HSA!", ev["label"]),
                    )
                    self.db.add_event("WARNING", "countdown_reminder", f"Nhắc T-{mins}p: {ev['label']}")
                    break
        if changed:
            self.db.set_meta_json("sent_reminders", sent_markers)

    async def _detect_period_batch_changes(self, periods: list[dict[str, Any]]) -> None:
        current_map: dict[str, dict[str, str]] = {}
        live_batches: list[dict[str, Any]] = []
        for p in periods:
            p_id = _first_non_empty(p, ("id",))
            p_code = _first_non_empty(p, ("code",))
            p_name = _first_non_empty(p, ("name", "code"), default=p_id)
            for b in (p.get("batches") if isinstance(p.get("batches"), list) else []):
                if not isinstance(b, dict):
                    continue
                b_id = _first_non_empty(b, ("id",))
                b_name = _first_non_empty(b, ("name", "code"), default=b_id)
                b_status = _first_non_empty(b, ("status",), default="UNKNOWN").upper()
                if not b_id:
                    continue
                info = {
                    "period_code": p_code,
                    "period_name": p_name,
                    "batch_name": b_name,
                    "status": b_status,
                    "startDate": _first_non_empty(b, ("startDate",)),
                    "endDate": _first_non_empty(b, ("endDate",)),
                    "registerOpenAt": _first_non_empty(b, ("registerOpenAt",)),
                    "registerCloseAt": _first_non_empty(b, ("registerCloseAt",)),
                }
                current_map[b_id] = info
                live_batches.append({"id": b_id, "name": b_name, "code": _first_non_empty(b, ("code",)), **info})

        self._live_batches = live_batches
        prev_map = self.db.get_meta_json("known_batches")
        if isinstance(prev_map, dict):
            alerts: list[str] = []
            for b_id, info in current_map.items():
                if b_id not in prev_map:
                    alerts.append(
                        f"🆕 **Đợt mới:** {info['period_name']} › **{info['batch_name']}** "
                        f"[`{info['status']}`] ({info['startDate']} → {info['endDate']})"
                    )
                elif prev_map[b_id].get("status") != info["status"]:
                    alerts.append(
                        f"🔄 **Đổi trạng thái đợt:** **{info['batch_name']}**: "
                        f"`{prev_map[b_id].get('status', '?')}` → **{info['status']}**"
                    )
            if alerts:
                self.db.add_event("WARNING", "batch_change", f"{len(alerts)} thay đổi đợt thi mới")
                await asyncio.gather(
                    self.send_discord(
                        title="📣 CẬP NHẬT ĐỢT THI MỚI TỪ HSA!",
                        description="\n".join(alerts),
                        color=0x3B82F6,
                        mention=True,
                        include_register_button=True,
                    ),
                    self._notify_termux_local("HSA có đợt thi mới!", f"Phát hiện {len(alerts)} cập nhật đợt thi"),
                )
        self.db.set_meta_json("known_batches", current_map)

    # --- Optional Termux:API Local Alarm ---

    async def _notify_termux_local(
        self, title: str, content: str, *, auto_open_url: bool = False
    ) -> bool:
        if not self.config.termux_alert_enabled:
            return False

        async def _run(cmd: list[str], timeout_s: float) -> bool:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
                )
                await asyncio.wait_for(proc.wait(), timeout=timeout_s)
                return True
            except Exception:
                return False

        jobs = []
        if self._termux_notif_bin:
            jobs.append(
                _run(
                    [
                        self._termux_notif_bin, "--id", "hsa-slot-alert",
                        "--title", title, "--content", content[:300],
                        "--priority", "max", "--sound", "--vibrate", "500,200,500",
                    ],
                    5.0,
                )
            )
        if self._termux_vibrate_bin:
            jobs.append(_run([self._termux_vibrate_bin, "-d", "600", "-f"], 3.0))
        if self.config.termux_tts_enabled and self._termux_tts_bin:
            jobs.append(_run([self._termux_tts_bin, "-l", "vi", title], 6.0))
        if auto_open_url and self.config.termux_auto_open_url and self._termux_open_url_bin:
            jobs.append(_run([self._termux_open_url_bin, self.config.hsa_register_url], 5.0))
        if not jobs:
            return False
        results = await asyncio.gather(*jobs, return_exceptions=True)
        return any(r is True for r in results)

    # --- Heartbeat ---

    async def _maybe_send_heartbeat(self) -> None:
        if self.config.heartbeat_hours <= 0:
            return
        now = time.time()
        if (now - self._last_heartbeat_at) < (self.config.heartbeat_hours * 3600.0):
            return
        self._last_heartbeat_at = now
        self.db.set_meta("last_heartbeat_at", str(now))

        _, next_open = self._check_turbo_window(now)
        cd_line = (
            f"\n⏳ **Đếm ngược:** còn **{_format_duration(next_open['open_ts'] - now)}** tới {next_open['label']}"
            if next_open
            else ""
        )
        prof_lines = ", ".join(
            f"`{p['id']}` ({len(p['registered_attempts'])}/{p['max_attempts']})"
            for p in self._profiles.values()
        )
        counts = self.db.get_slot_counts()
        await self.send_discord(
            title="💓 HSA Monitor Heartbeat — Bot vẫn hoạt động tốt",
            description=(
                f"• **Uptime:** {_format_duration(now - self._started_at)}\n"
                f"• **Tổng lượt quét:** {self._total_scans}\n"
                f"• **Tài khoản ({len(self._profiles)}):** {prof_lines}\n"
                f"• **Slot còn chỗ:** {counts['available']} / {counts['total']}\n"
                f"• **Lỗi gần nhất:** {self._last_error[:100] if self._last_error else 'Không có'}"
                f"{cd_line}"
            ),
            color=0x10B981,
        )
        self.db.add_event("INFO", "heartbeat", "Đã gửi Discord Heartbeat định kỳ")

    # --- Controls ---

    def pause(self, source: str = "system") -> dict[str, Any]:
        self._paused = True
        self.db.set_meta("paused", "1")
        self._next_scan_at = None
        self.db.add_event("INFO", "pause", f"Đã tạm dừng quét (nguồn: {source})")
        return {"paused": True, "message": "Đã tạm dừng quét slot."}

    def resume(self, source: str = "system") -> dict[str, Any]:
        self._paused = False
        self.db.set_meta("paused", "0")
        self._wake_event.set()
        self.db.add_event("INFO", "resume", f"Đã tiếp tục quét (nguồn: {source})")
        return {"paused": False, "message": "Đã tiếp tục quét slot."}

    def trigger_scan(self, source: str = "system") -> dict[str, Any]:
        self.db.add_event("INFO", "manual_scan", f"Yêu cầu quét ngay (nguồn: {source})")
        if self._paused:
            asyncio.create_task(self.run_scan_once(triggered_by=source))
            return {"triggered": True, "message": "Bot đang tạm dừng — đã kích hoạt 1 lượt quét thủ công."}
        self._wake_event.set()
        return {"triggered": True, "message": "Đã kích hoạt quét ngay."}

    def request_relogin(self, source: str = "system") -> dict[str, Any]:
        self._invalidate_session(reason=f"Yêu cầu đăng nhập lại từ {source}")
        self._v1_auth_required = True
        self._relogin_requested = True
        self._wake_event.set()
        return {"relogin": True, "message": "Đã xóa phiên cũ và kích hoạt quy trình đăng nhập lại."}

    async def send_test_alert(self, source: str = "dashboard") -> dict[str, Any]:
        dc_ok, local_ok = await asyncio.gather(
            self.send_discord(
                title="🔔 TEST THÔNG BÁO HSA MONITOR",
                description=(
                    f"• **Nguồn kích hoạt:** `{source}`\n"
                    f"• **Thời gian:** {_format_ts(time.time())}\n"
                    f"• **Số tài khoản đang quản lý:** {len(self._profiles)}\n"
                    "• Kết nối Discord hoạt động bình thường!"
                ),
                color=0x3B82F6,
                mention=True,
                include_register_button=True,
            ),
            self._notify_termux_local("Test thông báo HSA Monitor", "Rung & âm thanh hoạt động bình thường!"),
        )
        self.db.add_event(
            "INFO",
            "test_alert",
            f"Test thông báo ({source}): Discord={'OK' if dc_ok else 'FAIL'}, Termux={'OK' if local_ok else 'N/A'}",
        )
        return {
            "ok": dc_ok or local_ok,
            "discord_ok": dc_ok,
            "termux_local_ok": local_ok,
            "message": f"Đã gửi test: Discord={'OK' if dc_ok else 'Lỗi'}, Termux={'OK' if local_ok else 'N/A'}",
        }

    # --- Userscript Two-Way Bridge (Per-Profile) ---

    def _prune_reported_full(self, now: float | None = None) -> None:
        ts = now if now is not None else time.time()
        expired = [k for k, until in self._reported_full.items() if until <= ts]
        for k in expired:
            self._reported_full.pop(k, None)

    def get_userscript_target(self, profile_id: str | None = None) -> dict[str, Any]:
        """Return cached (<0.2ms) target slot for a specific account profile."""
        prof = self.get_profile(profile_id, auto_create=bool(profile_id))
        pid = prof["id"]
        now = time.time()

        before_cd = len(self._reported_full)
        self._prune_reported_full(now)
        if len(self._reported_full) != before_cd:
            self._invalidate_target_cache()

        if pid in self._target_cache:
            cached = dict(self._target_cache[pid])
            cached["server_time"] = now
            cached["clock_skew_ms"] = self._clock_skew_ms
            cached["paused"] = self._paused
            cached["is_scanning"] = self._is_scanning
            cached["turbo_active"] = self._turbo_active
            cached["last_scan_at"] = self._last_scan_at
            return cached

        slots = self.db.get_slots(available_only=True)
        candidates: list[dict[str, Any]] = []

        if prof.get("active", True) and len(prof["registered_attempts"]) < prof["max_attempts"]:
            for s in slots:
                if s["slot_key"] in self._reported_full:
                    continue
                ok, gap_days = self._slot_matches_profile(
                    prof,
                    period_name=str(s.get("period_name") or ""),
                    batch_name=str(s.get("batch_name") or ""),
                    location_name=str(s.get("location_name") or ""),
                    location_address=str(s.get("location_address") or ""),
                    province_name=str(s.get("province_name") or ""),
                    slot_name=str(s.get("slot_name") or ""),
                    slot_code=str(s.get("slot_code") or ""),
                    exam_date=str(s.get("exam_date") or ""),
                    exam_time=str(s.get("exam_time") or ""),
                    available_seats=s.get("available_seats"),
                    is_available=bool(s.get("is_available")),
                )
                if not ok:
                    continue
                enriched = dict(s)
                enriched["days_from_attempt1"] = gap_days
                candidates.append(enriched)

        open_batches = {f"{c.get('batch_name', '')} {c.get('period_name', '')}".lower() for c in candidates}
        pinned = prof.get("pinned_slot_key", "")

        def sort_key(s: dict[str, Any]) -> tuple[int, int, int, int, int, int, str]:
            pin_rank = 0 if (pinned and s["slot_key"] == pinned) else 1
            pair_ready = 1
            if not prof["registered_attempts"] and prof["target_pairs"]:
                b_hay = f"{s.get('batch_name', '')} {s.get('period_name', '')}".lower()
                for pair in prof["target_pairs"]:
                    if len(pair) >= 2 and any(tok in b_hay for tok in pair):
                        if all(any(tok in ob for ob in open_batches) for tok in pair):
                            pair_ready = 0
                            break
            r = self._slot_priority_rank_for_profile(prof, s)
            return (pin_rank, pair_ready, r[0], r[1], r[2], r[3], r[4])

        candidates.sort(key=sort_key)
        target = candidates[0] if candidates else None
        alternatives = candidates[1:8]
        result = {
            "ok": True,
            "profile_id": pid,
            "profile_label": prof["label"],
            "profiles_count": len(self._profiles),
            "server_time": now,
            "clock_skew_ms": self._clock_skew_ms,
            "paused": self._paused,
            "is_scanning": self._is_scanning,
            "turbo_active": self._turbo_active,
            "last_scan_at": self._last_scan_at,
            "attempt_number": min(len(prof["registered_attempts"]) + 1, prof["max_attempts"]),
            "max_attempts": prof["max_attempts"],
            "completed_all_attempts": len(prof["registered_attempts"]) >= prof["max_attempts"],
            "registered_attempts": prof["registered_attempts"],
            "target_pairs": ["+".join(p) for p in prof["target_pairs"]],
            "min_days_between_exams": prof["min_days_between_exams"],
            "total_matching_available": len(candidates),
            "cooldown_count": len(self._reported_full),
            "target": target,
            "alternatives": alternatives,
        }
        self._target_cache[pid] = result
        return dict(result)

    async def report_userscript_feedback(
        self,
        *,
        profile_id: str | None = None,
        slot_key: str = "",
        slot_code: str = "",
        batch_name: str = "",
        exam_date: str = "",
        location_name: str = "",
        slot_name: str = "",
        payment_deadline: str = "",
        status: str = "full",
        reason: str = "",
        cooldown_seconds: int = 90,
    ) -> dict[str, Any]:
        prof = self.get_profile(profile_id, auto_create=bool(profile_id))
        pid = prof["id"]
        now = time.time()
        status_norm = status.strip().lower()

        resolved_key = slot_key.strip()
        resolved_slot: dict[str, Any] | None = None
        all_slots = self.db.get_slots()
        if resolved_key:
            resolved_slot = next((s for s in all_slots if s["slot_key"] == resolved_key), None)
        if resolved_slot is None and slot_code.strip():
            code_l = slot_code.strip().lower()
            resolved_slot = next(
                (s for s in all_slots if (s.get("slot_code") or "").strip().lower() == code_l),
                None,
            )
            if resolved_slot:
                resolved_key = resolved_slot["slot_key"]

        eff_batch = batch_name or (resolved_slot.get("batch_name", "") if resolved_slot else "")
        eff_date = exam_date or (resolved_slot.get("exam_date", "") if resolved_slot else "")
        eff_loc = location_name or (resolved_slot.get("location_name", "") if resolved_slot else "")
        eff_slot_name = slot_name or (resolved_slot.get("slot_name", "") if resolved_slot else "")
        eff_code = slot_code or (resolved_slot.get("slot_code", "") if resolved_slot else "")
        resolved_label = (
            f"{eff_batch} · {eff_loc} · {eff_slot_name} (`{eff_code}`) {eff_date}".strip()
            if (eff_batch or eff_loc or eff_code)
            else (resolved_key or "HSA")
        )

        target_ch = prof.get("discord_channel_id") or None
        target_uid = prof.get("discord_user_id") or None

        if status_norm == "registered":
            rec = self.add_registered_attempt(
                profile_id=pid,
                batch_name=eff_batch,
                exam_date=eff_date,
                location_name=eff_loc,
                slot_name=eff_slot_name,
                slot_code=eff_code,
                slot_key=resolved_key,
                payment_deadline=payment_deadline,
                source="userscript",
            )
            next_data = self.get_userscript_target(pid)
            dl_line = f"\n💳 **Hạn nộp lệ phí:** `{payment_deadline}`" if payment_deadline else "\n💳 **Hạn nộp lệ phí:** trong vòng 96 giờ"

            if rec.get("completed"):
                extra_note = ""
                if rec.get("all_profiles_completed"):
                    self.pause(source="all_profiles_completed")
                    extra_note = "\n• Tất cả tài khoản đã chốt đủ 2/2 — bot đã tự tạm dừng."
                await self.send_discord(
                    title=f"🎉 [{prof['label']}] HOÀN TẤT ĐỦ {prof['max_attempts']}/{prof['max_attempts']} CA THI HSA!",
                    description=f"• **Ca vừa chốt:** {resolved_label}{dl_line}{extra_note}",
                    color=0x10B981,
                    channel_id=target_ch,
                    mention_uid=target_uid,
                    mention=True,
                )
            else:
                nxt = next_data.get("target")
                nxt_txt = (
                    f"{nxt['batch_name']} · {nxt['location_name']} · {nxt['slot_name']} ({nxt['exam_date']}, cách {nxt.get('days_from_attempt1', '>=28')} ngày)"
                    if nxt
                    else "Đang tìm ca 2 cách ≥28 ngày..."
                )
                await self.send_discord(
                    title=f"🎉 [{prof['label']}] ĐĂNG KÝ THÀNH CÔNG CA 1/{prof['max_attempts']}!",
                    description=(
                        f"• **Ca 1 đã chốt:** {resolved_label}{dl_line}\n"
                        f"• **Mục tiêu Ca 2 (≥{prof['min_days_between_exams']} ngày):** {nxt_txt}"
                    ),
                    color=0x10B981,
                    channel_id=target_ch,
                    mention_uid=target_uid,
                    mention=True,
                )
            return {"ok": True, "message": rec["message"], **next_data}

        # Shared full-slot cooldown across ALL profiles!
        if resolved_key:
            cd = max(30, min(600, int(cooldown_seconds)))
            self._reported_full[resolved_key] = now + cd
            for p in self._profiles.values():
                if p.get("pinned_slot_key") == resolved_key:
                    p["pinned_slot_key"] = ""
            self._invalidate_target_cache()
            self.db.clear_slot_notifications(resolved_key)
            with self.db._lock:
                self.db._conn.execute(
                    "UPDATE slots SET is_available = 0, available_seats = 0, display_status = 'FULL', updated_at = ? WHERE slot_key = ?",
                    (now, resolved_key),
                )
                self.db._conn.commit()

        next_data = self.get_userscript_target(pid)
        nxt = next_data.get("target")
        nxt_desc = (
            f"{nxt['batch_name']} · {nxt['location_name']} — {nxt['slot_name']} ({nxt['slot_code']})"
            if nxt
            else "chưa có ca khác khớp lọc (đang quét lại...)"
        )
        event_msg = f"[{prof['label']}] Web báo hết chỗ [{resolved_label}] → {nxt_desc}"
        self.db.add_event("WARNING", "userscript_slot_full", event_msg, {"profile_id": pid, "slot_key": resolved_key})
        self.trigger_scan(source=f"userscript:{pid}")

        await self.send_discord(
            title=f"⚠️ [{prof['label']}] Ca vừa hết chỗ trên web!",
            description=(
                f"• **Ca vừa hụt:** {resolved_label}\n"
                f"• **Mục tiêu kế tiếp:** {nxt_desc}\n"
                "• Đã tạm ẩn ca cũ 90s cho mọi tài khoản và đang quét lại ngay."
            ),
            color=0xF59E0B,
            channel_id=target_ch,
            mention_uid=target_uid,
        )
        return {"ok": True, "reported_key": resolved_key, "message": event_msg, **next_data}

    # --- Session persistence & cookies ---

    def _get_csrf_token(self) -> str:
        if self._session is None or self._session.closed:
            return ""
        for cookie in self._session.cookie_jar:
            if cookie.key == CSRF_COOKIE_NAME and cookie.value:
                return cookie.value
        return ""

    def _serialize_cookies(self) -> list[dict[str, Any]]:
        return [
            {
                "name": c.key,
                "value": c.value,
                "domain": c["domain"] or "api.hsa.edu.vn",
                "path": c["path"] or "/",
            }
            for c in self.session.cookie_jar
        ]

    def _restore_cookies(self, cookies: list[dict[str, Any]]) -> None:
        if not cookies:
            return
        by_domain: dict[str, SimpleCookie] = {}
        for item in cookies:
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            domain = str(item.get("domain", "") or "api.hsa.edu.vn").lstrip(".")
            jar_cookie = by_domain.setdefault(domain, SimpleCookie())
            jar_cookie[name] = str(item.get("value", ""))
            jar_cookie[name]["domain"] = domain
            jar_cookie[name]["path"] = str(item.get("path", "/") or "/")
        for domain, sc in by_domain.items():
            try:
                self.session.cookie_jar.update_cookies(sc, response_url=URL(f"https://{domain}/"))
            except Exception:
                pass

    def _invalidate_session(self, reason: str = "") -> None:
        self._token = None
        self._session_valid = False
        self._session_updated_at = None
        self.db.clear_session()
        if self._session is not None and not self._session.closed:
            self._session.cookie_jar.clear()
        if reason:
            self.db.add_event("WARNING", "session_invalidated", reason)

    def _is_session_age_valid(self, updated_at: float | None) -> bool:
        return bool(updated_at) and (time.time() - float(updated_at)) < (self.config.session_max_age_hours * 3600.0)

    async def try_restore_session(self) -> bool:
        saved = self.db.load_session()
        if not saved:
            return False
        if self.config.hsa_sdt and saved.get("account_id") and saved["account_id"] != self.config.hsa_sdt:
            self._invalidate_session("Tài khoản HSA_SDT đã thay đổi")
            return False
        if not self._is_session_age_valid(saved["updated_at"]):
            self._invalidate_session(f"Phiên đăng nhập đã quá {self.config.session_max_age_hours:.0f} giờ")
            return False

        self._token = saved["token"] or None
        self._session_updated_at = saved["updated_at"]
        self._restore_cookies(saved.get("cookies", []))

        verify_path = "/v1/me/bootstrap" if self.config.api_mode == "v1" else "/exam/views/registration/available-period"
        try:
            await self._hsa_get(verify_path, authenticated=True)
            self._session_valid = True
            return True
        except AuthExpiredError:
            if self.config.api_mode == "v1" and await self._try_v1_refresh():
                self._session_valid = True
                return True
            self._invalidate_session("Phiên lưu trong SQLite đã hết hạn trên máy chủ HSA")
            return False
        except APIRequestError:
            self._session_valid = True
            return True

    async def _try_v1_refresh(self) -> bool:
        try:
            await self._hsa_request("POST", "/v1/auth/refresh", authenticated=True)
            self._session_updated_at = time.time()
            self.db.save_session(
                account_id=self.config.hsa_sdt,
                token=self._token or "",
                cookies=self._serialize_cookies(),
                max_age_seconds=self.config.session_max_age_hours * 3600.0,
            )
            return True
        except (AuthExpiredError, APIRequestError):
            return False

    # --- HSA HTTP Layer ---

    def _hsa_headers(
        self, *, method: str = "GET", authenticated: bool = True, extra: dict[str, str] | None = None
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json, application/problem+json, text/plain, */*",
            "Origin": self.config.hsa_origin,
            "Referer": self.config.hsa_referer,
            "User-Agent": DEFAULT_USER_AGENT,
        }
        if authenticated:
            if self.config.api_mode == "legacy":
                if not self._token:
                    raise AuthExpiredError("No Bearer token available")
                headers["Authorization"] = f"Bearer {self._token}"
            elif self._token:
                headers["Authorization"] = f"Bearer {self._token}"
        if method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
            csrf = self._get_csrf_token()
            if csrf:
                headers["X-CSRF-Token"] = csrf
        if extra:
            headers.update(extra)
        return headers

    async def _hsa_request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        authenticated: bool = True,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        url = f"{self.config.hsa_api_base}{path}"
        max_retries = self.config.max_retries
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            headers = self._hsa_headers(method=method, authenticated=authenticated, extra=extra_headers)
            try:
                async with self._semaphore:
                    async with self.session.request(
                        method, url, params=params, json=json_body, headers=headers
                    ) as resp:
                        status = resp.status
                        text_body = await resp.text()

                        if status in (401, 403):
                            if authenticated:
                                raise AuthExpiredError(f"HTTP {status} on {path}: {text_body[:200]}")
                            raise APIRequestError(f"Login rejected HTTP {status}: {text_body[:200]}")

                        if status == 429 or status >= 500:
                            if attempt < max_retries:
                                delay = self._compute_backoff(attempt, resp.headers.get("Retry-After"))
                                logger.warning("HSA %s %s HTTP %s; retry in %.2fs", method, path, status, delay)
                                await asyncio.sleep(delay)
                                continue
                            raise APIRequestError(f"HTTP {status} on {path} after {max_retries} retries")

                        if status < 200 or status >= 300:
                            raise APIRequestError(f"Unexpected HTTP {status} on {path}: {text_body[:200]}")

                        if "/availability" in path:
                            age_hdr = resp.headers.get("Age")
                            if age_hdr is not None:
                                self._last_cdn_age = max(0.0, _safe_float(age_hdr, 0.0))
                            cc_hdr = resp.headers.get("Cache-Control", "")
                            if "s-maxage=" in cc_hdr:
                                try:
                                    self._last_cdn_s_maxage = max(
                                        5.0, float(cc_hdr.split("s-maxage=", 1)[1].split(",", 1)[0].strip())
                                    )
                                except ValueError:
                                    pass

                        if not text_body.strip():
                            return {}
                        return json.loads(text_body)

            except AuthExpiredError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    delay = self._compute_backoff(attempt, None)
                    await asyncio.sleep(delay)
                    continue
                raise APIRequestError(f"Network error on {path}: {exc}") from exc

        raise APIRequestError(f"Request failed on {path}: {last_exc}")

    def _compute_backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                parsed = float(retry_after)
                if parsed > 0:
                    return min(parsed, 60.0)
            except ValueError:
                pass
        base = self.config.retry_base_delay * (2**attempt)
        return min(base + random.uniform(0.0, 0.5 * base), 60.0)

    async def _hsa_get(self, path: str, params: dict[str, Any] | None = None, *, authenticated: bool = True) -> Any:
        return await self._hsa_request("GET", path, params=params, authenticated=authenticated)

    # --- Login & reCAPTCHA flow ---

    @staticmethod
    def _extract_token(payload: Any) -> str:
        if not isinstance(payload, dict):
            return ""
        for container in (payload, payload.get("data")):
            if isinstance(container, dict):
                for k in ("token", "accessToken", "access_token", "jwt"):
                    val = container.get(k)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        return ""

    async def login_with_recaptcha_token(self, recaptcha_token: str = "") -> tuple[bool, str]:
        if not self.config.hsa_sdt or not self.config.hsa_pw:
            return False, "Thiếu HSA_SDT hoặc HSA_PW trong .env để đăng nhập."
        cleaned = recaptcha_token.strip()
        if self.config.api_mode == "legacy" and not cleaned:
            return False, "Token reCAPTCHA trống."

        async with self._auth_lock:
            if self.config.api_mode == "v1":
                path = "/v1/auth/login"
                body = {"identifier": self.config.hsa_sdt, "password": self.config.hsa_pw}
                extra = {"Content-Type": "application/json"}
                if cleaned:
                    extra["X-Recaptcha-Token"] = cleaned
                    extra["X-Recaptcha-Version"] = self.config.recaptcha_version
            else:
                path = "/accounts/sign-in"
                body = {"id": self.config.hsa_sdt, "password": self.config.hsa_pw}
                extra = {"Content-Type": "application/json", "X-Recaptcha-Token": cleaned}

            try:
                payload = await self._hsa_request("POST", path, json_body=body, authenticated=False, extra_headers=extra)
            except APIRequestError as exc:
                msg = f"Đăng nhập HSA thất bại: {exc}"
                self._last_error = msg
                self.db.set_meta("last_error", msg)
                self.db.add_event("ERROR", "login_failed", msg)
                return False, msg

            token = self._extract_token(payload)
            cookies = self._serialize_cookies()
            if self.config.api_mode == "legacy" and not token:
                return False, "API sign-in không trả về token."
            if self.config.api_mode == "v1" and not token and not cookies:
                return False, "API /v1/auth/login không trả về cookie/token phiên."

            self._token = token or None
            self._session_updated_at = time.time()
            self._session_valid = True
            self._relogin_requested = False
            self._last_error = ""
            self.db.set_meta("last_error", "")
            self.db.save_session(self.config.hsa_sdt, token, cookies, self.config.session_max_age_hours * 3600.0)
            self.db.add_event("INFO", "login_success", f"Đăng nhập HSA thành công ({len(cookies)} cookies)")
            return True, "Đăng nhập HSA thành công! Đã lưu phiên vào SQLite."

    async def ensure_authenticated(self, reason: str = "Cần đăng nhập HSA") -> bool:
        if not self._needs_auth():
            return True
        has_material = bool(self._token) or (self.config.api_mode == "v1" and len(self._serialize_cookies()) > 0)
        if self._session_valid and has_material and not self._relogin_requested and self._is_session_age_valid(self._session_updated_at):
            return True
        if self._session_updated_at and not self._is_session_age_valid(self._session_updated_at):
            self._invalidate_session(f"Phiên đăng nhập đã quá {self.config.session_max_age_hours:.0f} giờ")

        if self.config.api_mode == "v1":
            cfg = await self.refresh_remote_config(notify_changes=False)
            if not bool((cfg.get("recaptcha") or {}).get("enabled", False)) and self.config.hsa_sdt and self.config.hsa_pw:
                ok, _ = await self.login_with_recaptcha_token("")
                if ok:
                    return True

        while not self._stop_event.is_set():
            candidate = self.recaptcha.pop_queued_token() or self.recaptcha.consume_env_token()
            if candidate:
                ok, msg = await self.login_with_recaptcha_token(candidate)
                if ok:
                    await self.send_discord(title="✅ Đăng nhập HSA thành công!", description="Bot sẽ tiếp tục quét slot.", color=0x10B981)
                    return True
                await self.send_discord(
                    title="❌ Đăng nhập thất bại",
                    description=f"`{msg[:300]}`\n\n" + build_manual_instructions("Token không hợp lệ/hết hạn"),
                    color=0xEF4444,
                    mention=True,
                )

            now = time.time()
            if now - self._last_recaptcha_alert_at > 60.0:
                self._last_recaptcha_alert_at = now
                self.db.add_event("WARNING", "recaptcha_required", f"Chờ /recaptcha <token> qua Discord ({reason})")
                await self.send_discord(
                    title="🔐 Cần X-Recaptcha-Token để đăng nhập HSA",
                    description=build_manual_instructions(reason),
                    color=0xF59E0B,
                    mention=True,
                )

            token = await self.recaptcha.wait_for_token(reason=reason, stop_event=self._stop_event)
            if token is None:
                return False
            ok, msg = await self.login_with_recaptcha_token(token)
            if ok:
                await self.send_discord(title="✅ Đăng nhập HSA thành công!", description="Đã lưu phiên vào SQLite.", color=0x10B981)
                return True
            await self.send_discord(title="❌ Đăng nhập thất bại", description=f"`{msg[:300]}`", color=0xEF4444)
        return False

    # --- Parallel Scanner + Per-Profile Alert Dispatch ---

    async def run_scan_once(self, triggered_by: str = "scheduler") -> dict[str, Any]:
        if self._scan_lock.locked():
            return {"status": "busy"}

        async with self._scan_lock:
            authed = await self.ensure_authenticated("Phiên đăng nhập chưa sẵn sàng")
            if not authed:
                return {"status": "unauthenticated"}

            self._is_scanning = True
            start_ts = time.monotonic()
            now = time.time()

            try:
                if self.config.api_mode == "v1":
                    cfg_interval = 60.0 if self._turbo_active else 300.0
                    if (now - self._last_config_poll_at) >= cfg_interval:
                        await self.refresh_remote_config(notify_changes=True)
                    if not self._province_map:
                        await self.load_provinces()
                    collected_slots, partial_errors = await self._scan_v1()
                else:
                    collected_slots, partial_errors = await self._scan_legacy()

                seen_keys: set[str] = set()
                available_count = 0
                pending_by_profile: dict[str, list[SlotRecord]] = defaultdict(list)

                for record in collected_slots:
                    seen_keys.add(record.slot_key)
                    cooldown_until = self._reported_full.get(record.slot_key, 0.0)
                    if cooldown_until > now:
                        record.is_available = False
                        record.display_status = "FULL"
                    elif record.slot_key in self._reported_full:
                        self._reported_full.pop(record.slot_key, None)

                    if record.is_available:
                        available_count += 1

                    # Evaluate against EVERY active profile
                    any_profile_matched = False
                    for pid, prof in self._profiles.items():
                        matched, _ = self._slot_matches_profile(
                            prof,
                            period_name=record.period_name,
                            batch_name=record.batch_name,
                            location_name=record.location_name,
                            location_address=record.location_address,
                            province_name=record.province_name,
                            slot_name=record.slot_name,
                            slot_code=record.slot_code,
                            exam_date=record.exam_date,
                            exam_time=record.exam_time,
                            available_seats=record.available_seats,
                            is_available=record.is_available,
                        )
                        if matched:
                            any_profile_matched = True
                            if not self.db.is_profile_notified(pid, record.slot_key):
                                pending_by_profile[pid].append(record)

                    record.matches_filter = any_profile_matched
                    self.db.upsert_slot(record, now)

                cleared = 0
                if partial_errors == 0:
                    cleared = self.db.mark_unseen_slots_unavailable(seen_keys, now)
                self._invalidate_target_cache()

                notified_total = 0
                if pending_by_profile:
                    notified_total = await self._dispatch_multi_profile_alerts(pending_by_profile)

                duration = round(time.monotonic() - start_ts, 2)
                self._total_scans += 1
                self._last_scan_at = time.time()
                self._last_scan_duration = duration
                self._last_error = ""
                self.db.set_meta("total_scans", str(self._total_scans))
                self.db.set_meta("last_scan_at", str(self._last_scan_at))
                self.db.set_meta("last_scan_duration", str(duration))
                self.db.set_meta("last_error", "")

                logger.info(
                    "Scan #%d (%s, turbo=%s) in %.2fs: slots=%d avail=%d alerts=%d cleared=%d errs=%d",
                    self._total_scans, triggered_by, self._turbo_active, duration,
                    len(collected_slots), available_count, notified_total, cleared, partial_errors,
                )
                if notified_total > 0 or partial_errors > 0 or triggered_by != "scheduler":
                    self.db.add_event(
                        "WARNING" if partial_errors else "INFO",
                        "scan_complete",
                        f"Quét #{self._total_scans} ({triggered_by}): {len(collected_slots)} slot, {available_count} còn chỗ, {notified_total} báo mới ({duration:.1f}s)",
                        {"partial_errors": partial_errors},
                    )

                await self._check_countdown_reminders()
                await self._maybe_send_daily_briefing()
                await self._maybe_send_heartbeat()

                return {
                    "status": "ok",
                    "scan_number": self._total_scans,
                    "slots": len(collected_slots),
                    "available": available_count,
                    "new_alerts": notified_total,
                    "partial_errors": partial_errors,
                    "duration": duration,
                }

            except AuthExpiredError as exc:
                self._v1_auth_required = True
                self._invalidate_session(f"Phiên hết hạn (401/403): {exc}")
                self._last_error = str(exc)
                self.db.set_meta("last_error", self._last_error)
                self._wake_event.set()
                return {"status": "auth_expired", "error": str(exc)}
            except Exception as exc:
                logger.error("Scan error: %s", exc)
                self._last_error = str(exc)
                self.db.set_meta("last_error", self._last_error)
                self.db.add_event("ERROR", "scan_error", f"Lỗi quét HSA: {exc}")
                return {"status": "error", "error": str(exc)}
            finally:
                self._is_scanning = False

    async def _scan_v1(self) -> tuple[list[SlotRecord], int]:
        auth_flag = self._v1_auth_required
        periods_raw = await self._hsa_get("/v1/exam/periods", authenticated=auth_flag)
        if isinstance(periods_raw, dict):
            self._update_clock_skew(periods_raw.get("serverTime"))
        periods = _extract_list(periods_raw)
        await self._detect_period_batch_changes(periods)

        union_tokens = self._union_eligible_batch_tokens()
        any_live_match = False
        if union_tokens:
            any_live_match = any(
                any(
                    _batch_matches_token(_first_non_empty(bb, ("name", "code", "title")), _first_non_empty(pp, ("name", "code")), tok)
                    for tok in union_tokens
                )
                for pp in periods
                for bb in (pp.get("batches") if isinstance(pp.get("batches"), list) else [])
                if isinstance(bb, dict)
            )

        batch_tasks = []
        batch_meta: list[tuple[str, str, str, str]] = []
        for p in periods:
            p_id = _first_non_empty(p, ("id",))
            p_code = _first_non_empty(p, ("code",))
            p_name = _first_non_empty(p, ("name", "title", "code"), default=f"Đợt {p_id}")
            p_label = f"{p_name} ({p_code})" if (p_code and p_code.lower() not in p_name.lower()) else p_name
            for b in (p.get("batches") if isinstance(p.get("batches"), list) else []):
                if not isinstance(b, dict):
                    continue
                b_id = _first_non_empty(b, ("id",))
                b_name = _first_non_empty(b, ("name", "code", "title"), default=f"Đợt {b_id}")
                if not b_id:
                    continue
                if union_tokens and any_live_match and not any(
                    _batch_matches_token(b_name, p_label, tok) for tok in union_tokens
                ):
                    continue
                batch_meta.append((p_id, p_label, b_id, b_name))
                batch_tasks.append(self._hsa_get(f"/v1/exam/batches/{b_id}/availability", authenticated=auth_flag))

        avail_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
        collected: list[SlotRecord] = []
        partial_errors = 0

        for (p_id, p_label, b_id, b_name), res in zip(batch_meta, avail_results):
            if isinstance(res, AuthExpiredError):
                raise res
            if isinstance(res, Exception):
                partial_errors += 1
                continue
            if not isinstance(res, dict):
                continue
            self._update_clock_skew(res.get("serverTime"))
            show_seat_counts = bool(res.get("showSeatCounts", False))
            for loc in (res.get("locations") if isinstance(res.get("locations"), list) else []):
                if not isinstance(loc, dict):
                    continue
                loc_id = _first_non_empty(loc, ("id",))
                loc_name = _first_non_empty(loc, ("name", "title"), default=f"Điểm thi {loc_id}")
                loc_addr = _first_non_empty(loc, ("addressLine", "address"))
                prov_code = _first_non_empty(loc, ("provinceCode",))
                prov_name = self._province_map.get(prov_code, prov_code)
                for s in (loc.get("slots") if isinstance(loc.get("slots"), list) else []):
                    if isinstance(s, dict):
                        collected.append(
                            self._build_v1_slot_record(
                                p_id, p_label, b_id, b_name, loc_id, loc_name, loc_addr, prov_code, prov_name, show_seat_counts, s
                            )
                        )
        return collected, partial_errors

    def _build_v1_slot_record(
        self,
        period_id: str, period_name: str, batch_id: str, batch_name: str,
        location_id: str, location_name: str, location_address: str,
        province_code: str, province_name: str, show_seat_counts: bool, raw: dict[str, Any],
    ) -> SlotRecord:
        slot_id = _first_non_empty(raw, ("id", "code"), default="0")
        slot_code = _first_non_empty(raw, ("code",))
        slot_name = _first_non_empty(raw, ("name", "title", "code"), default=f"Ca {slot_id}")
        exam_date, exam_time = _parse_iso_to_vn(_first_non_empty(raw, ("eventAt", "startAt", "examDate")))
        raw_status = _first_non_empty(raw, ("displayStatus", "status"), default="CLOSED").upper()
        display_status = raw_status if raw_status in ("OPEN", "FULL") else "CLOSED"
        has_seats_field = raw.get("hasSeats")
        seats_avail_raw = raw.get("seatsAvailable")
        registered = _safe_int(raw.get("registeredSlots", raw.get("seatsBooked", 0)), 0)
        total_seats = _safe_int(raw.get("numberOfSeats", raw.get("capacity", 0)), 0)

        if seats_avail_raw is not None:
            available_seats: int | None = max(0, _safe_int(seats_avail_raw, 0))
        elif total_seats > 0:
            available_seats = max(0, total_seats - registered)
        elif show_seat_counts:
            available_seats = 0
        else:
            available_seats = None

        if display_status != "OPEN":
            is_available = False
        elif isinstance(has_seats_field, bool):
            is_available = has_seats_field
        elif available_seats is not None:
            is_available = available_seats > 0
        else:
            is_available = False

        return SlotRecord(
            slot_key=f"{period_id}:{batch_id}:{location_id}:{slot_id}",
            period_id=period_id, period_name=period_name,
            batch_id=batch_id, batch_name=batch_name,
            location_id=location_id, location_name=location_name, location_address=location_address,
            province_code=province_code, province_name=province_name,
            slot_id=slot_id, slot_code=slot_code, slot_name=slot_name,
            exam_date=exam_date, exam_time=exam_time,
            registered_slots=registered, number_of_seats=total_seats,
            available_seats=available_seats, display_status=display_status,
            is_available=is_available, matches_filter=is_available, raw=raw,
        )

    async def _scan_legacy(self) -> tuple[list[SlotRecord], int]:
        partial_errors = 0
        collected: list[SlotRecord] = []
        periods = _extract_list(await self._hsa_get("/exam/views/registration/available-period"))
        b_tasks, p_meta = [], []
        for p in periods:
            p_id = _first_non_empty(p, ("id", "periodId"))
            p_name = _first_non_empty(p, ("name", "title", "code"), default=f"Đợt {p_id}")
            if p_id:
                p_meta.append((p_id, p_name))
                b_tasks.append(self._hsa_get("/exam/views/registration/available-batch", params={"periodId": p_id}))
        b_res_list = await asyncio.gather(*b_tasks, return_exceptions=True)

        l_tasks, b_meta = [], []
        for (p_id, p_name), b_res in zip(p_meta, b_res_list):
            if isinstance(b_res, AuthExpiredError):
                raise b_res
            if isinstance(b_res, Exception):
                partial_errors += 1
                continue
            for b in _extract_list(b_res):
                b_id = _first_non_empty(b, ("id", "batchId"))
                b_name = _first_non_empty(b, ("name", "title", "code"), default=f"Đợt {b_id}")
                if b_id:
                    b_meta.append((p_id, p_name, b_id, b_name))
                    l_tasks.append(self._hsa_get("/exam/views/registration/available-location", params={"batchId": b_id}))
        l_res_list = await asyncio.gather(*l_tasks, return_exceptions=True)

        s_tasks, l_meta = [], []
        for (p_id, p_name, b_id, b_name), l_res in zip(b_meta, l_res_list):
            if isinstance(l_res, AuthExpiredError):
                raise l_res
            if isinstance(l_res, Exception):
                partial_errors += 1
                continue
            for loc in _extract_list(l_res):
                loc_id = _first_non_empty(loc, ("id", "locationId"))
                loc_name = _first_non_empty(loc, ("name", "locationName", "title"), default=f"Điểm {loc_id}")
                loc_addr = _first_non_empty(loc, ("address", "addressLine"))
                if loc_id:
                    l_meta.append((p_id, p_name, b_id, b_name, loc_id, loc_name, loc_addr))
                    s_tasks.append(self._hsa_get("/exam/views/registration/available-slot", params={"locationId": loc_id}))
        s_res_list = await asyncio.gather(*s_tasks, return_exceptions=True)

        for (p_id, p_name, b_id, b_name, loc_id, loc_name, loc_addr), s_res in zip(l_meta, s_res_list):
            if isinstance(s_res, AuthExpiredError):
                raise s_res
            if isinstance(s_res, Exception):
                partial_errors += 1
                continue
            for raw in _extract_list(s_res):
                slot_id = _first_non_empty(raw, ("id", "slotId", "code"), default="0")
                reg = _safe_int(raw.get("registeredSlots", 0))
                seats = _safe_int(raw.get("numberOfSeats", 0))
                avail = max(0, seats - reg)
                is_av = int(reg) < int(seats)
                collected.append(SlotRecord(
                    slot_key=f"{p_id}:{b_id}:{loc_id}:{slot_id}",
                    period_id=p_id, period_name=p_name, batch_id=b_id, batch_name=b_name,
                    location_id=loc_id, location_name=loc_name, location_address=loc_addr,
                    province_code="", province_name="",
                    slot_id=slot_id, slot_code=_first_non_empty(raw, ("code",)),
                    slot_name=_first_non_empty(raw, ("name", "slotName", "title"), default=f"Slot {slot_id}"),
                    exam_date=_first_non_empty(raw, ("examDate", "date")),
                    exam_time=_first_non_empty(raw, ("examTime", "time")),
                    registered_slots=reg, number_of_seats=seats, available_seats=avail,
                    display_status="OPEN" if is_av else "FULL", is_available=is_av, matches_filter=is_av, raw=raw,
                ))
        return collected, partial_errors

    # --- Grouped Anti-Flood Discord Alerts (Multi-Profile) ---

    async def _dispatch_multi_profile_alerts(
        self, pending_by_profile: dict[str, list[SlotRecord]]
    ) -> int:
        all_slots_flat = [s for sl in pending_by_profile.values() for s in sl]
        top_locs = list(dict.fromkeys(s.location_name for s in all_slots_flat))[:3]
        local_task = asyncio.create_task(
            self._notify_termux_local(
                "🚨 CÓ SLOT THI HSA CÒN CHỖ!",
                f"{len(all_slots_flat)} ca mở tại: {', '.join(top_locs)}",
                auto_open_url=True,
            )
        )

        notified_total = 0
        for pid, slots in pending_by_profile.items():
            prof = self._profiles.get(pid)
            if not prof:
                continue
            grouped: dict[tuple[str, str, str, str], list[SlotRecord]] = defaultdict(list)
            for s in slots:
                grouped[(s.period_name, s.batch_name, s.location_name, s.province_name)].append(s)

            blocks: list[tuple[str, list[SlotRecord]]] = []
            for (p_name, b_name, loc_name, prov_name), loc_slots in grouped.items():
                prov_tag = f" ({prov_name})" if prov_name else ""
                lines = [f"📍 **{loc_name}**{prov_tag} — *{b_name}*"]
                for s in loc_slots:
                    code_str = f" `{s.slot_code}`" if s.slot_code else ""
                    dt_str = f" ({' '.join(x for x in (s.exam_date, s.exam_time) if x)})" if (s.exam_date or s.exam_time) else ""
                    if s.available_seats is not None and s.number_of_seats > 0:
                        seat_str = f"— còn **{s.available_seats}/{s.number_of_seats}** chỗ"
                    elif s.available_seats is not None:
                        seat_str = f"— còn **{s.available_seats}** chỗ"
                    else:
                        seat_str = "— **CÒN CHỖ**"
                    lines.append(f"• {s.slot_name}{code_str}{dt_str} {seat_str}")
                blocks.append(("\n".join(lines), loc_slots))

            # Pack into Discord Embed descriptions (<= 3500 chars each)
            chunks: list[tuple[str, list[SlotRecord]]] = []
            cur_parts: list[str] = []
            cur_recs: list[SlotRecord] = []
            cur_len = 0
            for blk, bslots in blocks:
                if cur_parts and (cur_len + len(blk) + 2 > 3400):
                    chunks.append(("\n\n".join(cur_parts), cur_recs))
                    cur_parts, cur_recs, cur_len = [], [], 0
                cur_parts.append(blk)
                cur_recs.extend(bslots)
                cur_len += len(blk) + 2
            if cur_parts:
                chunks.append(("\n\n".join(cur_parts), cur_recs))

            att_num = min(len(prof["registered_attempts"]) + 1, prof["max_attempts"])
            ch_id = prof.get("discord_channel_id") or None
            uid = prof.get("discord_user_id") or None

            for idx, (body, cslots) in enumerate(chunks, 1):
                part = f" ({idx}/{len(chunks)})" if len(chunks) > 1 else ""
                sent = await self.send_discord(
                    title=f"🚨 [{prof['label']} · Ca {att_num}/{prof['max_attempts']}] CÓ {len(cslots)} CA THI HSA CÒN CHỖ!{part}",
                    description=body + f"\n\n🕒 *Phát hiện lúc {_format_ts(time.time())}*",
                    color=0x10B981,
                    channel_id=ch_id,
                    mention_uid=uid,
                    mention=(idx == 1),
                    include_register_button=True,
                )
                if sent:
                    keys = [s.slot_key for s in cslots]
                    self.db.mark_profile_slots_notified(pid, keys, time.time())
                    notified_total += len(keys)

            self.db.add_event(
                "INFO",
                "slot_alert",
                f"[{prof['label']}] Đã gửi {len(chunks)} tin Discord (gom {len(slots)} ca tại {len(grouped)} điểm)",
            )

        await local_task
        return notified_total

    # --- Scan Loop ---

    async def scan_loop(self) -> None:
        logger.info("HSA scan loop started")
        while not self._stop_event.is_set():
            if self._paused:
                self._next_scan_at = None
                await self._wait_interruptible(timeout=5.0)
                continue

            authed = await self.ensure_authenticated("Phiên đăng nhập chưa sẵn sàng")
            if not authed:
                break
            if self._paused:
                continue

            result = await self.run_scan_once(triggered_by="scheduler")
            if result.get("status") == "auth_expired":
                continue

            now_ts = time.time()
            turbo, _ = self._check_turbo_window(now_ts)
            today_info = self.get_today_status(now_ts)
            if turbo:
                if self._last_cdn_s_maxage and self._last_cdn_age is not None:
                    ttl_rem = (self._last_cdn_s_maxage - self._last_cdn_age) + 1.2
                    sleep_sec = max(15.0, min(float(self.config.turbo_max_interval), ttl_rem))
                else:
                    sleep_sec = random.uniform(self.config.turbo_min_interval, self.config.turbo_max_interval)
            elif today_info["should_idle"]:
                sleep_sec = random.uniform(300.0, 480.0)
            else:
                sleep_sec = random.uniform(self.config.scan_min_interval, self.config.scan_max_interval)
            self._next_scan_at = time.time() + sleep_sec
            await self._wait_interruptible(timeout=sleep_sec)
        logger.info("HSA scan loop stopped")

    async def _wait_interruptible(self, timeout: float) -> None:
        self._wake_event.clear()
        wake_task = asyncio.create_task(self._wake_event.wait())
        stop_task = asyncio.create_task(self._stop_event.wait())
        try:
            await asyncio.wait([wake_task, stop_task], timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (wake_task, stop_task):
                if not t.done():
                    t.cancel()
                    try:
                        await t
                    except asyncio.CancelledError:
                        pass

    # --- Discord REST v10 Messaging (Single Shared ClientSession) ---

    def _discord_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bot {self.config.discord_token}",
            "Content-Type": "application/json",
            "User-Agent": "HSASlotMonitor/2.0 (aiohttp)",
        }

    def _hsa_action_buttons(self, kind: str = "slot") -> list[tuple[str, str]]:
        if kind == "signup":
            return [
                ("👤 Tạo tài khoản HSA", HSA_SIGNUP_PAGE),
                ("📝 Hồ sơ & Up ảnh", HSA_PROFILE_PAGE),
                ("🔑 Đăng nhập", HSA_LOGIN_PAGE),
            ]
        if kind == "all":
            return [
                ("🎯 Đăng ký ca thi", self.config.hsa_register_url),
                ("👤 Tạo tài khoản", HSA_SIGNUP_PAGE),
                ("📝 Hồ sơ & Ảnh", HSA_PROFILE_PAGE),
                ("📋 Ca đã ĐK / Nộp phí", HSA_MY_REGS_PAGE),
                ("🔑 Đăng nhập", HSA_LOGIN_PAGE),
            ]
        return [
            ("🎯 Mở trang đăng ký ca thi", self.config.hsa_register_url),
            ("📋 Ca đã ĐK / Nộp phí", HSA_MY_REGS_PAGE),
            ("🔑 Đăng nhập", HSA_LOGIN_PAGE),
        ]

    @staticmethod
    def _build_button_components(buttons: list[tuple[str, str]] | None) -> list[dict[str, Any]]:
        if not buttons:
            return []
        row = [
            {"type": 2, "style": 5, "label": label[:80], "url": url}
            for label, url in buttons[:5]
            if label and url
        ]
        return [{"type": 1, "components": row}] if row else []

    async def send_discord(
        self,
        *,
        title: str = "",
        description: str = "",
        content: str = "",
        color: int = 0x3B82F6,
        channel_id: str | None = None,
        mention_uid: str | None = None,
        mention: bool = False,
        include_register_button: bool = False,
        buttons: list[tuple[str, str]] | None = None,
    ) -> bool:
        """Send a Discord Embed (+ optional 1-tap Link Buttons) via Bot REST API or Webhook."""
        target_ch = (channel_id or self.config.discord_channel_id).strip()
        target_uid = (mention_uid or self.config.discord_uid).strip()

        msg_content = content
        if mention and target_uid:
            prefix = f"<@{target_uid}>"
            msg_content = f"{prefix} {msg_content}".strip()

        payload: dict[str, Any] = {}
        if msg_content:
            payload["content"] = msg_content[:2000]
        if title or description:
            payload["embeds"] = [{
                "title": title[:256],
                "description": description[:4096],
                "color": color,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }]
        resolved_buttons = buttons if buttons is not None else (self._hsa_action_buttons("slot") if include_register_button else None)
        if resolved_buttons and self.config.discord_token:
            comps = self._build_button_components(resolved_buttons)
            if comps:
                payload["components"] = comps

        if self.config.discord_token and target_ch:
            url = f"{self.config.discord_api_base}/channels/{target_ch}/messages"
            headers = self._discord_headers()
        elif self.config.discord_webhook_url:
            url = self.config.discord_webhook_url
            headers = {"Content-Type": "application/json"}
            payload.pop("components", None)
        else:
            logger.warning("No Discord channel or webhook configured; message dropped")
            return False

        for attempt in range(3):
            try:
                async with self.session.post(
                    url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    if resp.status in (200, 201, 204):
                        return True
                    body = await resp.text()
                    if resp.status == 429:
                        try:
                            retry_after = float(json.loads(body).get("retry_after", 1.5))
                        except Exception:
                            retry_after = 1.5
                        await asyncio.sleep(min(retry_after, 30.0))
                        continue
                    if resp.status >= 500:
                        await asyncio.sleep(1.0 * (2**attempt))
                        continue
                    logger.error("Discord send failed (%s): %s", resp.status, body[:200])
                    return False
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.warning("Discord send error (%d/3): %s", attempt + 1, exc)
                if attempt < 2:
                    await asyncio.sleep(1.0 * (2**attempt))
        return False

    async def _discord_api(
        self,
        method: str,
        path: str,
        json_body: dict[str, Any] | list[Any] | None = None,
    ) -> tuple[int, Any]:
        """Perform an authenticated Discord REST v10 request with 429 retry handling."""
        if not self.config.discord_token:
            return 0, None
        url = f"{self.config.discord_api_base}{path}"
        for attempt in range(4):
            try:
                async with self.session.request(
                    method,
                    url,
                    json=json_body,
                    headers=self._discord_headers(),
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    text = await resp.text()
                    data: Any = None
                    if text:
                        try:
                            data = json.loads(text)
                        except json.JSONDecodeError:
                            data = text
                    if resp.status == 429:
                        retry_after = float(data.get("retry_after", 1.5)) if isinstance(data, dict) else 1.5
                        await asyncio.sleep(min(retry_after + 0.2, 20.0))
                        continue
                    if resp.status >= 500 and attempt < 3:
                        await asyncio.sleep(1.0 * (2**attempt))
                        continue
                    return resp.status, data
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if attempt < 3:
                    await asyncio.sleep(1.0 * (2**attempt))
                    continue
                logger.warning("Discord REST %s %s error: %s", method, path, exc)
                return 0, str(exc)
        return 0, None

    async def _register_slash_commands(self, app_id: str, guild_id: str = "") -> None:
        if not app_id or not self.config.discord_token:
            return
        path = (
            f"/applications/{app_id}/guilds/{guild_id}/commands"
            if guild_id
            else f"/applications/{app_id}/commands"
        )
        status, data = await self._discord_api("PUT", path, DISCORD_SLASH_COMMANDS)
        if status in (200, 201):
            scope = f"guild {guild_id}" if guild_id else "global"
            logger.info("Registered %d Discord slash commands (%s)", len(DISCORD_SLASH_COMMANDS), scope)
        else:
            logger.warning("Discord slash command sync (%s) HTTP %s: %s", path, status, str(data)[:200])

    async def provision_guild(
        self,
        guild_id: str,
        *,
        owner_id: str = "",
        force: bool = False,
    ) -> dict[str, Any]:
        """Auto-inspect a Discord server, clean up unnecessary channels, create Owner role
        & structured HSA channels, persist IDs to SQLite, and send welcome notification."""
        gid = str(guild_id).strip()
        if not gid or not self.config.discord_token:
            return {"ok": False, "message": "Thiếu guild_id hoặc DISCORD_TOKEN."}

        async with self._provision_lock:
            provisioned: dict[str, Any] = self.db.get_meta_json("provisioned_guilds", {}) or {}
            if not force and gid in provisioned:
                return {"ok": True, "skipped": True, "message": f"Server {gid} đã được setup trước đó."}

            st_g, gdata = await self._discord_api("GET", f"/guilds/{gid}")
            if st_g != 200 or not isinstance(gdata, dict):
                return {"ok": False, "message": f"Không đọc được thông tin server {gid} (HTTP {st_g})."}

            guild_name = str(gdata.get("name") or gid)
            resolved_owner = str(owner_id or gdata.get("owner_id") or "").strip()
            logger.info("Auto-provisioning Discord server '%s' (%s), owner=%s...", guild_name, gid, resolved_owner)

            # 1. Auto-authorize Server Owner so they never have to set DISCORD_UID manually
            if resolved_owner:
                self.config.discord_uid = resolved_owner
                self.config.allowed_discord_uids.add(resolved_owner)

            # 2. Fetch existing roles & create/assign "👑 HSA Owner" role
            role_id = ""
            role_status = "Chưa gán"
            st_r, roles = await self._discord_api("GET", f"/guilds/{gid}/roles")
            if st_r == 200 and isinstance(roles, list):
                existing_role = next(
                    (r for r in roles if isinstance(r, dict) and str(r.get("name", "")).strip() == "👑 HSA Owner"),
                    None,
                )
                if existing_role:
                    role_id = str(existing_role["id"])
                else:
                    st_cr, created_role = await self._discord_api(
                        "POST",
                        f"/guilds/{gid}/roles",
                        {
                            "name": "👑 HSA Owner",
                            "color": 0xF59E0B,
                            "hoist": True,
                            "mentionable": True,
                            "permissions": "8",
                        },
                    )
                    if st_cr in (200, 201) and isinstance(created_role, dict):
                        role_id = str(created_role["id"])
                    else:
                        role_status = f"Thiếu quyền Manage Roles (HTTP {st_cr})"

            if role_id and resolved_owner:
                st_ar, _ = await self._discord_api(
                    "PUT", f"/guilds/{gid}/members/{resolved_owner}/roles/{role_id}"
                )
                if st_ar in (200, 204):
                    role_status = f"Đã gán <@&{role_id}> cho <@{resolved_owner}>"
                else:
                    role_status = f"Đã tạo <@&{role_id}> (gán HTTP {st_ar})"

            # 3. Fetch existing channels & create structured HSA categories + channels FIRST
            st_c, existing_channels = await self._discord_api("GET", f"/guilds/{gid}/channels")
            if st_c != 200 or not isinstance(existing_channels, list):
                return {"ok": False, "message": f"Không đọc được danh sách kênh (HTTP {st_c})."}

            by_type_name: dict[tuple[int, str], dict[str, Any]] = {}
            for ch in existing_channels:
                if isinstance(ch, dict):
                    key = (int(ch.get("type", -1)), str(ch.get("name", "")).strip().lower())
                    by_type_name[key] = ch

            async def _ensure_channel(
                ch_type: int,
                name: str,
                *,
                parent_id: str = "",
                topic: str = "",
            ) -> str:
                found = by_type_name.get((ch_type, name.strip().lower()))
                if found and (not parent_id or str(found.get("parent_id") or "") == parent_id):
                    return str(found["id"])
                body: dict[str, Any] = {"name": name, "type": ch_type}
                if parent_id:
                    body["parent_id"] = parent_id
                if topic and ch_type == 0:
                    body["topic"] = topic
                st_n, created = await self._discord_api("POST", f"/guilds/{gid}/channels", body)
                if st_n in (200, 201) and isinstance(created, dict):
                    await asyncio.sleep(0.35)
                    return str(created["id"])
                logger.warning("Failed to create channel '%s' (HTTP %s): %s", name, st_n, str(created)[:160])
                return ""

            cat_main = await _ensure_channel(4, "🎯 HSA SLOT MONITOR")
            if not cat_main:
                return {
                    "ok": False,
                    "message": "Bot thiếu quyền `Manage Channels` (hoặc `Administrator`) để tự dựng kênh!",
                }
            ch_alert = await _ensure_channel(
                0,
                "🔔-san-ca-thi",
                parent_id=cat_main,
                topic="Cảnh báo ca thi HSA còn chỗ, chuyển giai đoạn & thông báo quan trọng",
            )
            ch_cmd = await _ensure_channel(
                0,
                "🎮-dieu-khien",
                parent_id=cat_main,
                topic="Gõ lệnh bot tại đây: /today /status /filter /pair /profiles /config /logs",
            )
            ch_sched = await _ensure_channel(
                0,
                "📅-lich-va-diem-tin",
                parent_id=cat_main,
                topic="Lịch thi HSA 2027 (QĐ 6886/QĐ-ĐHQGHN) & điểm tin tự động mỗi sáng",
            )

            cat_sys = await _ensure_channel(4, "🧾 HỆ THỐNG & LOG")
            ch_logs = await _ensure_channel(
                0,
                "🧾-live-logs",
                parent_id=cat_sys,
                topic="Log hoạt động trực tiếp của bot HSA (tự động đẩy theo batch)",
            )

            keep_ids = {cid for cid in (cat_main, ch_alert, ch_cmd, ch_sched, cat_sys, ch_logs) if cid}

            # 4. Delete all unnecessary existing channels (children first, then categories)
            deleted_count = 0
            to_delete = [
                ch for ch in existing_channels
                if isinstance(ch, dict) and str(ch.get("id", "")) not in keep_ids
            ]
            to_delete.sort(key=lambda c: 1 if int(c.get("type", 0)) == 4 else 0)
            for ch in to_delete:
                cid = str(ch["id"])
                st_del, _ = await self._discord_api("DELETE", f"/channels/{cid}")
                if st_del in (200, 204):
                    deleted_count += 1
                    await asyncio.sleep(0.35)

            # 5. Save auto-discovered IDs into runtime config (SQLite) — zero .env editing!
            if ch_alert:
                self.config.discord_channel_id = ch_alert
            if ch_sched:
                self.config.schedule_channel_id = ch_sched
            if ch_logs:
                self.config.log_channel_id = ch_logs
                self.config.log_stream_level = "info"
            self._save_runtime_config()

            provisioned[gid] = {
                "guild_name": guild_name,
                "owner_id": resolved_owner,
                "role_id": role_id,
                "channels": {
                    "alert": ch_alert,
                    "cmd": ch_cmd,
                    "schedule": ch_sched,
                    "logs": ch_logs,
                },
                "provisioned_at": time.time(),
            }
            self.db.set_meta_json("provisioned_guilds", provisioned)

            # 6. Register instant guild-scoped Slash Commands (0-second propagation!)
            if self._discord_app_id:
                await self._register_slash_commands(self._discord_app_id, guild_id=gid)

            # 7. Post & pin structured starter guides + send main welcome notification!
            async def _send_and_pin(cid: str, title: str, desc: str, color: int) -> None:
                if not cid:
                    return
                st_m, mdata = await self._discord_api(
                    "POST",
                    f"/channels/{cid}/messages",
                    {"embeds": [{"title": title[:256], "description": desc[:4096], "color": color}]},
                )
                if st_m in (200, 201) and isinstance(mdata, dict) and mdata.get("id"):
                    await self._discord_api("PUT", f"/channels/{cid}/pins/{mdata['id']}")

            await _send_and_pin(
                ch_sched,
                f"📅 Lịch thi HSA 2027 chính thức — {HSA_2027_SCHEDULE['decision']}",
                self._format_schedule_message(),
                0x3B82F6,
            )
            await _send_and_pin(
                ch_cmd,
                "🎮 Bảng điều khiển lệnh Discord (100% không cần sửa file)",
                self._format_help_message(),
                0x10B981,
            )

            today = self.get_today_status()
            self._startup_notified = True
            await self.send_discord(
                title=f"🚀 ĐÃ TỰ ĐỘNG SETUP XONG SERVER `{guild_name}`!",
                description=(
                    f"✅ **Đã dọn sạch `{deleted_count}` kênh thừa & dựng xong hệ thống kênh HSA:**\n"
                    f"• 👑 **Role Owner:** {role_status}\n"
                    f"• 🔔 **Cảnh báo săn ca:** <#{ch_alert}>\n"
                    f"• 🎮 **Gõ lệnh điều khiển:** <#{ch_cmd}>\n"
                    f"• 📅 **Lịch thi & điểm tin sáng:** <#{ch_sched}>\n"
                    f"• 🧾 **Log live tự động:** <#{ch_logs}> (`stream=info`)\n\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"{self._format_today_message(today)}"
                ),
                color=0x10B981,
                channel_id=ch_alert,
                mention_uid=resolved_owner,
                mention=True,
                include_register_button=True,
            )

            self.db.add_event(
                "INFO",
                "guild_provisioned",
                f"Tự setup server {guild_name}: xóa {deleted_count} kênh thừa, tạo 4 kênh + role Owner",
            )
            logger.info(
                "Provisioned server '%s' (%s): deleted=%d alert=%s logs=%s owner=%s",
                guild_name, gid, deleted_count, ch_alert, ch_logs, resolved_owner,
            )
            return {
                "ok": True,
                "guild_id": gid,
                "deleted_count": deleted_count,
                "channels": provisioned[gid]["channels"],
                "message": f"Đã tự động dọn {deleted_count} kênh thừa, gán role Owner & dựng xong 4 kênh chuẩn!",
            }

    # --- Discord Gateway WebSocket Loop (Slash Commands + !prefix Commands + Auto-Provision) ---

    async def discord_gateway_loop(self) -> None:
        """Connect to Discord Gateway v10 over the shared ClientSession."""
        if not self.config.discord_token:
            logger.info("DISCORD_TOKEN not set — running in webhook/dashboard-only mode (no Gateway)")
            await self._stop_event.wait()
            return

        # GUILDS (1<<0) enables GUILD_CREATE auto-provisioning!
        # Try with MESSAGE_CONTENT (37377); auto-fallback to non-privileged (4609) on close 4014!
        intents = (1 << 0) | (1 << 9) | (1 << 12) | (1 << 15)
        seq: int | None = None
        slash_registered = False

        while not self._stop_event.is_set():
            heartbeat_task: asyncio.Task[Any] | None = None
            try:
                async with self.session.ws_connect(
                    self.config.discord_gateway_url,
                    heartbeat=None,
                    timeout=30.0,
                ) as ws:
                    logger.info("Connected to Discord Gateway (intents=%d)", intents)
                    async for ws_msg in ws:
                        if self._stop_event.is_set():
                            break
                        if ws_msg.type != aiohttp.WSMsgType.TEXT:
                            continue
                        payload = json.loads(ws_msg.data)
                        op = payload.get("op")
                        t = payload.get("t")
                        d = payload.get("d")
                        if payload.get("s") is not None:
                            seq = payload["s"]

                        if op == 10:  # HELLO
                            hb_sec = max(5.0, float(d.get("heartbeat_interval", 41250)) / 1000.0)
                            if heartbeat_task and not heartbeat_task.done():
                                heartbeat_task.cancel()

                            async def _hb_loop(interval: float) -> None:
                                await asyncio.sleep(random.uniform(0.5, min(5.0, interval * 0.5)))
                                while not ws.closed and not self._stop_event.is_set():
                                    await ws.send_json({"op": 1, "d": seq})
                                    await asyncio.sleep(interval)

                            heartbeat_task = asyncio.create_task(_hb_loop(hb_sec))
                            await ws.send_json({
                                "op": 2,
                                "d": {
                                    "token": self.config.discord_token,
                                    "intents": intents,
                                    "properties": {
                                        "os": "linux",
                                        "browser": "hsa-slot-monitor",
                                        "device": "hsa-slot-monitor",
                                    },
                                },
                            })
                        elif op == 1:  # Immediate heartbeat request
                            await ws.send_json({"op": 1, "d": seq})
                        elif op == 7:  # RECONNECT
                            break
                        elif op == 9:  # INVALID SESSION
                            await asyncio.sleep(2.0)
                            break
                        elif op == 0:  # DISPATCH
                            if t == "READY" and isinstance(d, dict):
                                self._discord_connected = True
                                self._discord_bot_user_id = str((d.get("user") or {}).get("id", ""))
                                self._discord_app_id = str((d.get("application") or {}).get("id", ""))
                                logger.info("Discord Bot READY (user_id=%s, app_id=%s)", self._discord_bot_user_id, self._discord_app_id)
                                if not slash_registered and self._discord_app_id:
                                    slash_registered = True
                                    asyncio.create_task(self._register_slash_commands(self._discord_app_id))
                                if not self._startup_notified and (self.config.discord_channel_id or self.config.discord_webhook_url):
                                    self._startup_notified = True
                                    t_now = self.get_today_status()
                                    asyncio.create_task(
                                        self.send_discord(
                                            title="🟢 HSA Exam Slot Monitor đã ONLINE",
                                            description=(
                                                f"📆 **{t_now['date_str']}** — {t_now['headline']}\n"
                                                + (f"⏳ Mốc tiếp theo: {t_now['next_event_label']} (còn **{t_now['next_event_in']}**)\n" if t_now["next_event_label"] else "")
                                                + f"👥 **{len(self._profiles)}** tài khoản · Đẩy log: **`{self.config.log_stream_level}`**\n\n"
                                                "Chỉnh mọi thứ ngay trên Discord (không cần sửa file):\n"
                                                "• `/today` — xem hôm nay đã mở lập tài khoản / ĐK ca thi chưa\n"
                                                "• `/config` · `/logs` — đổi cấu hình & xem/đẩy log live\n"
                                                "• `/profiles` · `/filter` · `/pair` — thêm acc & lọc ca đẹp\n"
                                                "• `/help` — xem tất cả lệnh"
                                            ),
                                            color=0x10B981,
                                        )
                                    )
                            elif t == "GUILD_CREATE" and isinstance(d, dict):
                                gid = str(d.get("id") or "").strip()
                                g_owner = str(d.get("owner_id") or "").strip()
                                if gid:
                                    if self._discord_app_id:
                                        asyncio.create_task(self._register_slash_commands(self._discord_app_id, guild_id=gid))
                                    if self.config.auto_setup_server:
                                        asyncio.create_task(self.provision_guild(gid, owner_id=g_owner, force=False))
                            elif t == "INTERACTION_CREATE" and isinstance(d, dict):
                                asyncio.create_task(self._handle_discord_interaction(d))
                            elif t == "MESSAGE_CREATE" and isinstance(d, dict):
                                asyncio.create_task(self._handle_discord_message(d))

                    close_code = ws.close_code
                    if close_code == 4014 and intents != ((1 << 0) | (1 << 9) | (1 << 12)):
                        logger.warning(
                            "Discord Gateway closed 4014 (Message Content Intent disabled in Developer Portal). "
                            "Switching to Slash Commands + GUILDS + DM mode (intents=4609)."
                        )
                        intents = (1 << 0) | (1 << 9) | (1 << 12)
                    elif close_code in (4004, 4010, 4011, 4012, 4013):
                        logger.error("Fatal Discord Gateway close code %s; stopping Gateway loop", close_code)
                        break

            except asyncio.CancelledError:
                break
            except Exception as exc:
                if not self._stop_event.is_set():
                    logger.warning("Discord Gateway disconnected (%s); reconnecting in 5s...", exc)
            finally:
                self._discord_connected = False
                if heartbeat_task and not heartbeat_task.done():
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass

            if not self._stop_event.is_set():
                await asyncio.sleep(5.0)

        logger.info("Discord Gateway loop stopped")

    def _is_authorized_discord_user(self, user_id: str) -> bool:
        if not self.config.allowed_discord_uids:
            return True
        return str(user_id) in self.config.allowed_discord_uids

    async def _respond_interaction(
        self,
        interaction_id: str,
        interaction_token: str,
        title: str,
        description: str,
        color: int = 0x3B82F6,
        buttons: list[tuple[str, str]] | None = None,
    ) -> None:
        url = f"{self.config.discord_api_base}/interactions/{interaction_id}/{interaction_token}/callback"
        data_obj: dict[str, Any] = {
            "embeds": [{
                "title": title[:256],
                "description": description[:4096],
                "color": color,
            }]
        }
        comps = self._build_button_components(buttons)
        if comps:
            data_obj["components"] = comps
        payload = {
            "type": 4,  # CHANNEL_MESSAGE_WITH_SOURCE
            "data": data_obj,
        }
        try:
            async with self.session.post(
                url, json=payload, headers=self._discord_headers(), timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status not in (200, 204):
                    logger.warning("Interaction callback HTTP %s: %s", resp.status, (await resp.text())[:200])
        except Exception as exc:
            logger.warning("Interaction callback error: %s", exc)

    def _buttons_for_command(self, cmd: str) -> list[tuple[str, str]] | None:
        if cmd == "links":
            return self._hsa_action_buttons("all")
        if cmd == "today":
            t = self.get_today_status()
            if t["slot_open_today"] or t["phase"] == "PRE_SLOT_OPEN":
                return self._hsa_action_buttons("slot")
            if t["account_open_today"]:
                return self._hsa_action_buttons("signup")
            return self._hsa_action_buttons("all")
        return None

    async def _send_photo_result(
        self,
        *,
        image_url: str,
        orig_filename: str,
        mode: str,
        interaction_id: str = "",
        interaction_token: str = "",
        channel_id: str = "",
    ) -> None:
        """Download an attached Discord image, format to HSA spec in a worker thread, and upload back."""
        mode_norm = "cccd" if str(mode).strip().lower() == "cccd" else "portrait"
        is_interaction = bool(interaction_id and interaction_token and self._discord_app_id)

        if is_interaction:
            # Defer immediately (type 5) so image download/processing never hits Discord's 3s limit
            defer_url = f"{self.config.discord_api_base}/interactions/{interaction_id}/{interaction_token}/callback"
            try:
                async with self.session.post(
                    defer_url,
                    json={"type": 5},
                    headers=self._discord_headers(),
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status not in (200, 204):
                        logger.warning("Photo defer HTTP %s: %s", resp.status, (await resp.text())[:160])
            except Exception as exc:
                logger.warning("Photo defer error: %s", exc)

        async def _reply_error(msg: str) -> None:
            err_embed = {"title": "❌ Lỗi chuẩn hóa ảnh HSA", "description": msg[:4000], "color": 0xEF4444}
            if is_interaction:
                edit_url = f"{self.config.discord_api_base}/webhooks/{self._discord_app_id}/{interaction_token}/messages/@original"
                async with self.session.patch(
                    edit_url, json={"embeds": [err_embed]}, headers=self._discord_headers(), timeout=aiohttp.ClientTimeout(total=15)
                ) as r:
                    await r.text()
            elif channel_id:
                await self.send_discord(title=err_embed["title"], description=err_embed["description"], color=0xEF4444, channel_id=channel_id)

        try:
            async with self.session.get(image_url, timeout=aiohttp.ClientTimeout(total=25)) as img_resp:
                if img_resp.status != 200:
                    await _reply_error(f"Không tải được ảnh từ Discord (HTTP {img_resp.status}).")
                    return
                raw_bytes = await img_resp.read()
            if not raw_bytes:
                await _reply_error("File ảnh rỗng.")
                return
            if len(raw_bytes) > 20 * 1024 * 1024:
                await _reply_error("Ảnh gốc quá lớn (>20MB).")
                return

            out_bytes, meta = await asyncio.to_thread(format_hsa_photo, raw_bytes, mode_norm)
            stem = Path(orig_filename or "photo").stem
            safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem)[:32] or "hsa"
            out_name = f"{safe_stem}_hsa_{mode_norm}.jpg"
            mode_label = "Ảnh chân dung 3:4 (<1MB)" if mode_norm == "portrait" else "Ảnh CCCD (<3MB)"

            payload_obj: dict[str, Any] = {
                "embeds": [{
                    "title": f"📸 Đã chuẩn hóa xong — {mode_label}",
                    "description": (
                        f"• **Kích thước:** `{meta['original_size']}` → **`{meta['final_size']} px`**\n"
                        f"• **Dung lượng:** **`{meta['kb']} KB`** (chất lượng JPEG `{meta['quality']}`)\n"
                        f"• **Đạt chuẩn HSA:** {'✅ ĐẠT CHUẨN — Tải ảnh bên dưới về up thẳng lên cổng HSA!' if meta['within_hsa_limit'] else '⚠️ Vượt nhẹ giới hạn'}"
                    ),
                    "color": 0x10B981,
                    "image": {"url": f"attachment://{out_name}"},
                }],
                "components": self._build_button_components(self._hsa_action_buttons("signup")),
                "attachments": [{"id": 0, "filename": out_name}],
            }

            form = aiohttp.FormData()
            form.add_field("payload_json", json.dumps(payload_obj, ensure_ascii=False), content_type="application/json")
            form.add_field("files[0]", out_bytes, filename=out_name, content_type="image/jpeg")

            headers = {
                "Authorization": f"Bot {self.config.discord_token}",
                "User-Agent": "HSASlotMonitor/2.0 (aiohttp)",
            }
            if is_interaction:
                upload_url = f"{self.config.discord_api_base}/webhooks/{self._discord_app_id}/{interaction_token}/messages/@original"
                async with self.session.patch(upload_url, data=form, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as up_resp:
                    if up_resp.status not in (200, 201):
                        logger.warning("Photo interaction upload HTTP %s: %s", up_resp.status, (await up_resp.text())[:200])
            elif channel_id:
                upload_url = f"{self.config.discord_api_base}/channels/{channel_id}/messages"
                async with self.session.post(upload_url, data=form, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as up_resp:
                    if up_resp.status not in (200, 201):
                        logger.warning("Photo message upload HTTP %s: %s", up_resp.status, (await up_resp.text())[:200])

            self.db.add_event("INFO", "photo_formatted", f"Chuẩn hóa ảnh {mode_norm} qua Discord: {meta['final_size']} ({meta['kb']} KB)")
        except Exception as exc:
            logger.warning("Discord photo format error: %s", exc)
            await _reply_error(f"Không xử lý được ảnh: {exc}")

    async def _handle_discord_interaction(self, interaction: dict[str, Any]) -> None:
        if interaction.get("type") != 2:  # APPLICATION_COMMAND
            return
        iid = str(interaction.get("id", ""))
        itoken = str(interaction.get("token", ""))
        user = (interaction.get("member") or {}).get("user") or interaction.get("user") or {}
        uid = str(user.get("id", ""))
        if not self._is_authorized_discord_user(uid):
            await self._respond_interaction(iid, itoken, "⛔ Không có quyền", "Discord User ID của bạn không nằm trong `DISCORD_UID`.", 0xEF4444)
            return

        data = interaction.get("data") or {}
        cmd = str(data.get("name", "")).lower()
        opts = {opt["name"]: opt.get("value") for opt in (data.get("options") or []) if isinstance(opt, dict)}
        if cmd == "photo":
            att_id = str(opts.get("image") or "")
            resolved_atts = ((data.get("resolved") or {}).get("attachments") or {})
            att = resolved_atts.get(att_id) if isinstance(resolved_atts, dict) else None
            if not isinstance(att, dict) or not att.get("url"):
                await self._respond_interaction(iid, itoken, "⚠️ Thiếu ảnh", "Hãy đính kèm 1 file ảnh trong ô `image` của lệnh `/photo`.", 0xF59E0B)
                return
            await self._send_photo_result(
                image_url=str(att["url"]),
                orig_filename=str(att.get("filename") or "photo.jpg"),
                mode=str(opts.get("mode") or "portrait"),
                interaction_id=iid,
                interaction_token=itoken,
            )
            return
        if interaction.get("guild_id"):
            opts["_guild_id"] = str(interaction["guild_id"])
        title, desc, color = await self._dispatch_command(cmd, opts)
        await self._respond_interaction(iid, itoken, title, desc, color, buttons=self._buttons_for_command(cmd))

    async def _handle_discord_message(self, message: dict[str, Any]) -> None:
        author = message.get("author") or {}
        if author.get("bot"):
            return
        uid = str(author.get("id", ""))
        if not self._is_authorized_discord_user(uid):
            return
        content = str(message.get("content") or "").strip()
        if not content or not content.startswith(("!", "/")):
            return
        channel_id = str(message.get("channel_id") or "")
        parts = content[1:].split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "photo":
            atts = message.get("attachments") or []
            if not atts or not isinstance(atts[0], dict) or not atts[0].get("url"):
                await self.send_discord(
                    title="📸 Cách cắt ảnh trên Discord",
                    description="Dùng lệnh **`/photo`** rồi chọn ảnh từ điện thoại — hoặc gửi ảnh kèm dòng `!photo` (chân dung 3:4) / `!photo cccd`.",
                    color=0x3B82F6,
                    channel_id=channel_id,
                )
                return
            mode = "cccd" if "cccd" in arg.lower() else "portrait"
            await self._send_photo_result(
                image_url=str(atts[0]["url"]),
                orig_filename=str(atts[0].get("filename") or "photo.jpg"),
                mode=mode,
                channel_id=channel_id,
            )
            return

        opts = self._parse_text_command_args(cmd, arg)
        if message.get("guild_id"):
            opts["_guild_id"] = str(message["guild_id"])
        title, desc, color = await self._dispatch_command(cmd, opts)
        await self.send_discord(
            title=title,
            description=desc,
            color=color,
            channel_id=channel_id,
            buttons=self._buttons_for_command(cmd),
        )

    @staticmethod
    def _parse_text_command_args(cmd: str, arg: str) -> dict[str, Any]:
        if cmd == "recaptcha":
            return {"token": arg}
        if cmd == "pair":
            parts = arg.split()
            if len(parts) >= 2 and "+" in parts[1]:
                return {"profile": parts[0], "pairs": parts[1]}
            return {"pairs": arg}
        if cmd == "setup_server":
            return {"confirm": arg.strip().lower() in ("true", "yes", "confirm", "1", "ok")}
        if cmd == "logs":
            parts = arg.split()
            opts: dict[str, Any] = {}
            for p in parts:
                pl = p.lower()
                if pl in ("info", "warning", "error", "off"):
                    opts["stream"] = pl
                elif p.isdigit() and len(p) <= 3:
                    opts["lines"] = int(p)
                elif p.isdigit() and len(p) >= 15:
                    opts["channel"] = p
                elif pl == "default":
                    opts["channel"] = "default"
            return opts
        if cmd == "config":
            opts = {}
            for tok in arg.split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    k = k.strip().lower()
                    v = v.strip()
                    if k in ("scan_min", "scan_max", "turbo_min", "turbo_max", "heartbeat_hours"):
                        opts[k] = _safe_int(v, 0)
                    elif k in ("alarm", "auto_open_url", "smart_idle"):
                        opts[k] = v.lower() in ("1", "true", "on", "yes")
                    elif k in ("log_stream", "log_channel"):
                        opts[k] = v
            return opts
        if cmd == "profiles":
            parts = arg.split(maxsplit=2)
            return {
                "action": parts[0].lower() if len(parts) >= 1 else "list",
                "id": parts[1] if len(parts) >= 2 else "",
                "label": parts[2] if len(parts) >= 3 else "",
            }
        if cmd == "booked":
            parts = arg.split()
            if not parts:
                return {}
            if parts[0].lower() in ("reset", "clear"):
                return {"batch": "reset"}
            if len(parts) == 1:
                return {"profile": parts[0]}
            if len(parts) == 2 and parts[1].lower() in ("reset", "clear"):
                return {"profile": parts[0], "batch": "reset"}
            if len(parts) == 2:
                return {"batch": parts[0], "exam_date": parts[1]}
            return {"profile": parts[0], "batch": parts[1], "exam_date": parts[2]}
        if cmd == "filter":
            parts = arg.split(maxsplit=1)
            if not parts:
                return {}
            sub = parts[0].lower()
            val = parts[1].strip() if len(parts) > 1 else ""
            if sub == "clear":
                return {"clear": True}
            if sub in ("loc", "locations"):
                return {"locations": val}
            if sub in ("shift", "shifts", "ca"):
                return {"shifts": val}
            if sub in ("period", "periods", "dot"):
                return {"periods": val}
            if sub in ("min", "min_seats"):
                return {"min_seats": _safe_int(val, 1)}
        return {}

    async def _dispatch_command(self, cmd: str, opts: dict[str, Any]) -> tuple[str, str, int]:
        if cmd in ("help", "start"):
            return ("🤖 HSA Exam Slot Monitor — Lệnh Discord", self._format_help_message(), 0x3B82F6)
        if cmd == "today":
            t = self.get_today_status()
            return (f"📆 Tình hình HSA hôm nay — {t['date_str']}", self._format_today_message(t), t["color"])
        if cmd == "links":
            return (
                "🔗 Link nhanh HSA 2027 (Bấm nút bên dưới vào thẳng!)",
                (
                    f"• 🎯 **Đăng ký ca thi:** {self.config.hsa_register_url}\n"
                    f"• 👤 **Tạo tài khoản mới (08/01–23/01):** {HSA_SIGNUP_PAGE}\n"
                    f"• 📝 **Hồ sơ & Up ảnh 3:4 / CCCD:** {HSA_PROFILE_PAGE}\n"
                    f"• 📋 **Ca đã đăng ký & Nộp lệ phí 96h:** {HSA_MY_REGS_PAGE}\n"
                    f"• 🔑 **Đăng nhập:** {HSA_LOGIN_PAGE}\n"
                    f"• 📊 **Dashboard & Cắt ảnh trên máy:** `http://{self.config.dashboard_host}:{self.config.dashboard_port}`"
                ),
                0x3B82F6,
            )
        if cmd == "status":
            return ("📊 Trạng thái HSA Exam Slot Monitor", self._format_status_message(), 0x10B981)
        if cmd == "schedule":
            return (f"📅 Lịch thi HSA 2027 — {HSA_2027_SCHEDULE['decision']}", self._format_schedule_message(), 0x3B82F6)
        if cmd == "locations":
            return ("📍 Danh sách điểm thi HSA hiện có", self._format_locations_message(), 0x3B82F6)
        if cmd == "pause":
            res = self.pause(source="discord")
            return ("⏸ Tạm dừng", res["message"], 0xF59E0B)
        if cmd == "resume":
            res = self.resume(source="discord")
            return ("▶️ Tiếp tục", res["message"], 0x10B981)
        if cmd == "scan":
            res = self.trigger_scan(source="discord")
            return ("🔍 Quét ngay", res["message"], 0x3B82F6)
        if cmd == "test":
            res = await self.send_test_alert(source="discord")
            return ("🔔 Test thông báo", res["message"], 0x10B981 if res["ok"] else 0xEF4444)
        if cmd == "relogin":
            self.request_relogin(source="discord")
            return ("🔄 Yêu cầu đăng nhập lại", build_manual_instructions("Yêu cầu /relogin từ Discord"), 0xF59E0B)
        if cmd == "recaptcha":
            token = str(opts.get("token") or "").strip()
            if not token:
                return ("🔐 Hướng dẫn /recaptcha", build_manual_instructions("Chưa kèm token"), 0xF59E0B)
            if self.recaptcha.is_awaiting:
                ok, msg = self.recaptcha.submit_token(token)
                return ("⏳ Đã nhận token" if ok else "⚠️ Lỗi token", msg, 0x10B981 if ok else 0xF59E0B)
            ok, msg = await self.login_with_recaptcha_token(token)
            if ok:
                self._wake_event.set()
            return ("✅ Đăng nhập thành công" if ok else "❌ Đăng nhập thất bại", msg, 0x10B981 if ok else 0xEF4444)
        if cmd == "setup_server":
            gid = str(opts.get("_guild_id") or "").strip()
            if not gid:
                return ("⚠️ Chỉ dùng trong Server", "Hãy gọi `/setup_server` bên trong Server Discord cần dựng kênh.", 0xF59E0B)
            if not opts.get("confirm"):
                return ("⚠️ Chưa xác nhận", "Chọn `confirm:True` để xác nhận dọn kênh thừa và dựng bộ kênh HSA chuẩn.", 0xF59E0B)
            asyncio.create_task(self.provision_guild(gid, force=True))
            return ("🛠 Đang tự động setup Server...", "Bot đang tạo role `👑 HSA Owner`, dựng 4 kênh chuẩn, xóa các kênh thừa và sẽ gửi báo cáo vào `#🔔-san-ca-thi` ngay!", 0x10B981)
        if cmd == "logs":
            changed_msgs: list[str] = []
            cfg_kwargs: dict[str, Any] = {}
            if opts.get("stream"):
                cfg_kwargs["log_stream"] = str(opts["stream"]).lower()
            if opts.get("channel"):
                cfg_kwargs["log_channel"] = str(opts["channel"]).strip()
            if cfg_kwargs:
                res = self.update_runtime_config(source="discord", **cfg_kwargs)
                changed_msgs.append(f"⚙️ {res['message']}")
            lines_n = _safe_int(opts.get("lines"), 20)
            log_block = self._read_recent_log_lines(lines_n)
            header = (
                f"Chế độ tự đẩy log: **`{self.config.log_stream_level}`** | "
                f"Kênh log: **`{self.config.log_channel_id or 'Kênh chính'}`**\n"
            )
            if changed_msgs:
                header += "\n".join(changed_msgs) + "\n"
            return (f"🧾 Log gần nhất ({min(60, max(1, lines_n))} dòng)", header + log_block, 0x3B82F6)
        if cmd == "config":
            cfg_keys = (
                "scan_min", "scan_max", "turbo_min", "turbo_max",
                "heartbeat_hours", "alarm", "auto_open_url", "smart_idle", "log_stream", "log_channel",
            )
            updates = {k: opts[k] for k in cfg_keys if k in opts and opts[k] is not None}
            if updates:
                res = self.update_runtime_config(source="discord", **updates)
                return ("✅ Đã cập nhật cấu hình", res["message"] + "\n\n" + self._format_config_message(), 0x10B981)
            return ("⚙️ Cấu hình hiện tại (lưu SQLite)", self._format_config_message(), 0x3B82F6)
        if cmd == "profiles":
            action = str(opts.get("action") or "list").lower()
            pid = str(opts.get("id") or "").strip()
            label = str(opts.get("label") or "").strip()
            ch_raw = opts.get("channel")
            uid_raw = opts.get("user_id")
            active_raw = opts.get("active")
            if action in ("add", "edit") and pid:
                pkwargs: dict[str, Any] = {}
                if label:
                    pkwargs["label"] = label
                elif action == "add":
                    pkwargs["label"] = pid.upper()
                if ch_raw is not None:
                    cval = str(ch_raw).strip()
                    pkwargs["discord_channel_id"] = "" if cval.lower() in ("default", "clear", "none") else cval
                if uid_raw is not None:
                    uval = str(uid_raw).strip()
                    pkwargs["discord_user_id"] = "" if uval.lower() in ("default", "clear", "none") else uval
                if active_raw is not None:
                    pkwargs["active"] = bool(active_raw)
                res = self.upsert_profile(pid, source="discord", **pkwargs)
                return ("👤 Cập nhật tài khoản" if action == "edit" else "👤 Thêm tài khoản", res["message"] + "\n" + self._format_profile_summary(self.get_profile(pid)), 0x10B981)
            if action == "delete" and pid:
                res = self.delete_profile(pid, source="discord")
                return ("🗑 Xóa tài khoản", res["message"], 0x10B981 if res["ok"] else 0xEF4444)
            lines = []
            for p in self.list_profiles():
                pairs = ", ".join(p["target_pairs"]) or "Tất cả"
                locs = ", ".join(p["locations"]) or "Tất cả"
                shf = ", ".join(p["shifts"]) or "Tất cả"
                st_icon = "🟢" if p["active"] else "⏸"
                extra = ""
                if p.get("discord_channel_id"):
                    extra += f" | Kênh: `<#{p['discord_channel_id']}>`"
                if p.get("discord_user_id"):
                    extra += f" | Tag: `<@{p['discord_user_id']}>`"
                lines.append(
                    f"{st_icon} **`{p['id']}` ({p['label']})** — Đã ĐK: **{p['attempts_count']}/{p['max_attempts']}** | "
                    f"Cặp: `{pairs}` | Địa điểm: `{locs}` | Ca: `{shf}`{extra}"
                )
            lines.append("\nThêm: `/profiles action:add id:acc3 label:Acc 3` · Sửa kênh/tag: `/profiles action:edit id:acc2 channel:... user_id:...`")
            return (f"👥 Danh sách {len(lines)-1} tài khoản", "\n".join(lines), 0x3B82F6)
        if cmd == "pair":
            pid = str(opts.get("profile") or "").strip() or self.default_profile_id()
            pairs_raw = str(opts.get("pairs") or "").strip()
            if not pairs_raw:
                prof = self.get_profile(pid)
                cur = ", ".join("+".join(p) for p in prof["target_pairs"]) or "Tất cả"
                return (f"🎯 Cặp đợt [{pid}]", f"Hiện tại: `{cur}`\nĐổi: `/pair pairs:702+704,703+705 profile:{pid}`", 0x3B82F6)
            parsed = [] if pairs_raw.lower() == "clear" else _parse_target_pairs(pairs_raw)
            res = self.upsert_profile(pid, target_pairs=parsed, source="discord")
            return (f"✅ Cập nhật cặp đợt [{pid}]", res["message"], 0x10B981)
        if cmd == "filter":
            pid = str(opts.get("profile") or "").strip() or self.default_profile_id()
            if opts.get("clear"):
                res = self.upsert_profile(pid, locations=[], periods=[], shifts=[], min_seats=1, source="discord")
                return (f"🧹 Đã xóa bộ lọc [{pid}]", res["message"], 0x10B981)
            kwargs: dict[str, Any] = {}
            if "locations" in opts and opts["locations"] is not None:
                kwargs["locations"] = _parse_csv(str(opts["locations"]))
            if "periods" in opts and opts["periods"] is not None:
                kwargs["periods"] = _parse_csv(str(opts["periods"]))
            if "shifts" in opts and opts["shifts"] is not None:
                kwargs["shifts"] = _parse_csv(str(opts["shifts"]))
            if "min_seats" in opts and opts["min_seats"] is not None:
                kwargs["min_seats"] = max(1, _safe_int(opts["min_seats"], 1))
            if not kwargs:
                prof = self.get_profile(pid)
                return (f"🎛 Bộ lọc hiện tại [{prof['id']}]", self._format_profile_summary(prof), 0x3B82F6)
            self.upsert_profile(pid, source="discord", **kwargs)
            return (f"✅ Đã cập nhật bộ lọc [{pid}]", self._format_profile_summary(self.get_profile(pid)), 0x10B981)
        if cmd == "booked":
            pid = str(opts.get("profile") or "").strip() or self.default_profile_id()
            batch = str(opts.get("batch") or "").strip()
            exam_date = str(opts.get("exam_date") or "").strip()
            if batch.lower() in ("reset", "clear"):
                res = self.clear_registered_attempts(pid, source="discord")
                return (f"↺ Reset [{pid}]", res["message"], 0x10B981)
            if batch:
                res = self.add_registered_attempt(profile_id=pid, batch_name=batch, exam_date=exam_date, source="discord")
                nxt = self.get_userscript_target(pid).get("target")
                nxt_txt = f"\n🎯 **Ca 2 gợi ý (≥28 ngày):** {nxt['batch_name']} · {nxt['location_name']} ({nxt['exam_date']})" if nxt else ""
                return (f"✅ Ghi nhận ca [{pid}]", res["message"] + nxt_txt, 0x10B981)
            prof = self.get_profile(pid)
            if not prof["registered_attempts"]:
                return (f"📌 Tiến độ [{pid}] (0/{prof['max_attempts']})", "Chưa ghi nhận ca nào. Ghi tay: `/booked batch:HSA702 exam_date:27/03/2027`", 0x3B82F6)
            lines = [f"• Ca {a['attempt']}: **{a.get('batch_name', '')}** ({a.get('exam_date', '')}) {a.get('location_name', '')} `{a.get('slot_code', '')}`" for a in prof["registered_attempts"]]
            return (f"📌 Các ca đã ĐK [{pid}] ({len(lines)}/{prof['max_attempts']})", "\n".join(lines), 0x10B981)
        return ("❓ Lệnh không hợp lệ", "Dùng `/help` hoặc `!help` để xem danh sách lệnh.", 0xF59E0B)

    def _format_profile_summary(self, prof: dict[str, Any]) -> str:
        pairs = ", ".join("+".join(p) for p in prof["target_pairs"]) or "Tất cả"
        locs = ", ".join(prof["locations"]) or "Tất cả"
        pers = ", ".join(prof["periods"]) or "Tất cả"
        shf = ", ".join(prof["shifts"]) or "Tất cả"
        return (
            f"• **Tài khoản:** `{prof['id']}` ({prof['label']}) — Đã ĐK **{len(prof['registered_attempts'])}/{prof['max_attempts']}**\n"
            f"• **Cặp đợt săn 2 ca:** `{pairs}` (cách ≥{prof['min_days_between_exams']} ngày)\n"
            f"• **Địa điểm:** `{locs}`\n"
            f"• **Đợt thi:** `{pers}`\n"
            f"• **Ca / Ngày đẹp:** `{shf}`\n"
            f"• **Chỗ tối thiểu:** `{prof['min_seats']}`"
        )

    def _format_locations_message(self) -> str:
        locs = self.db.get_locations_summary()
        if not locs:
            return "Chưa có dữ liệu điểm thi. Gửi `/scan` để quét ngay."
        lines = [
            f"{i}. **{loc['location_name']}**"
            + (f" `[{loc['province_name']}]`" if loc.get("province_name") else "")
            + f" — còn **{loc['available_slots']}/{loc['total_slots']}** ca"
            for i, loc in enumerate(locs, 1)
        ]
        return "\n".join(lines)

    def _format_schedule_message(self) -> str:
        now = time.time()
        acct_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["account_open_at"]) or 0
        slot_ts = _parse_iso_timestamp(HSA_2027_SCHEDULE["slot_open_at"]) or 0
        acct_cd = f"còn **{_format_duration(acct_ts - now)}**" if acct_ts > now else "đã qua mốc mở"
        slot_cd = f"còn **{_format_duration(slot_ts - now)}**" if slot_ts > now else "đã qua mốc mở"
        skew = f"\n⏱ **Lệch đồng hồ vs server HSA:** `{self._clock_skew_ms:+.0f} ms`" if self._clock_skew_ms is not None else ""
        batches = "\n".join(f"• **{b['code']}:** {b['dates']}" for b in HSA_2027_SCHEDULE["batches"])
        return (
            f"👤 **Lập tài khoản:** 09:00 08/01/2027 – 17:00 23/01/2027 ({acct_cd})\n"
            f"🚀 **Mở ĐĂNG KÝ CA THI:** **08:00 24/01/2027** – 17:00 30/01/2027 ({slot_cd}){skew}\n\n"
            f"🗓 **5 Đợt thi chính thức:**\n{batches}\n\n"
            "📌 Tối đa **2 lượt/năm**, cách nhau ≥ **28 ngày** (cặp gợi ý: `702+704`, `703+705`). Lệ phí **520.000đ** (nộp trong 96h)."
        )

    def _format_config_message(self) -> str:
        return (
            f"• **Nhịp quét thường:** `{self.config.scan_min_interval}s – {self.config.scan_max_interval}s`\n"
            f"• **Nhịp Turbo giờ G:** `{self.config.turbo_min_interval}s – {self.config.turbo_max_interval}s`\n"
            f"• **Nhịp tim (Heartbeat):** `{self.config.heartbeat_hours:g} giờ` (`0` = tắt)\n"
            f"• **Rung / Báo Android (Termux:API):** `{'BẬT' if self.config.termux_alert_enabled else 'TẮT'}`\n"
            f"• **Tự mở link trên ĐT:** `{'BẬT' if self.config.termux_auto_open_url else 'TẮT'}`\n"
            f"• **Tiết kiệm pin ngày chưa mở cổng (`smart_idle`):** `{'BẬT (5–8p/lượt)' if self.config.smart_idle else 'TẮT'}`\n"
            f"• **Tự đẩy log về Discord:** **`{self.config.log_stream_level}`** (`info` / `warning` / `error` / `off`)\n"
            f"• **Kênh nhận log:** `{self.config.log_channel_id or 'Kênh chính (DISCORD_CHANNEL_ID)'}`\n\n"
            "Đổi nhanh: `/config scan_min:30 scan_max:60 log_stream:info`"
        )

    def _format_help_message(self) -> str:
        return (
            "Chỉnh **mọi thứ 100% trong Discord** (không cần sửa file `.env`/code):\n\n"
            "• `/today` — Tự đọc ngày hôm nay: kiểm tra đã mở lập tài khoản / ĐK ca thi chưa\n"
            "• `/links` — Dàn nút bấm 1 chạm mở thẳng Tạo TK / Hồ sơ / Đăng ký ca thi / Nộp lệ phí\n"
            "• `/photo` — Gửi ảnh từ ĐT để cắt chân dung 3:4 (<1MB) hoặc nén CCCD (<3MB) chuẩn HSA\n"
            "• `/config` — Xem & đổi tốc độ quét, Turbo, rung ĐT, tiết kiệm pin, kênh đẩy log\n"
            "• `/logs` — Xem log gần nhất hoặc bật đẩy log live về Discord (`stream:info|warning|error|off`)\n"
            "• `/profiles` — Xem / thêm / sửa kênh & tag riêng / xóa không giới hạn tài khoản\n"
            "• `/filter` — Chỉnh nóng địa điểm, ca đẹp, đợt thi cho từng tài khoản\n"
            "• `/pair` — Chỉnh cặp đợt săn 2 ca cách ≥28 ngày (`702+704,703+705`)\n"
            "• `/booked` — Xem / ghi nhận / reset ca đã ĐK của từng tài khoản\n"
            "• `/status` · `/schedule` · `/locations` · `/scan` · `/pause` · `/resume` · `/test`\n\n"
            f"📊 Dashboard local: `http://{self.config.dashboard_host}:{self.config.dashboard_port}`"
        )

    def _format_status_message(self) -> str:
        st = self.get_status()
        today = st["today_status"]
        state = "⏸ Tạm dừng" if st["paused"] else (
            "⚡ TURBO Mode" if st["turbo_active"] else (
                "🐢 Tiết kiệm pin (chưa đến ngày mở)" if today["should_idle"] else "🟢 Đang hoạt động"
            )
        )
        counts = st["slot_counts"]
        skew = f"`{self._clock_skew_ms:+.0f} ms`" if self._clock_skew_ms is not None else "Chưa đo"
        prof_lines = "\n".join(
            f"• **`{p['id']}` ({p['label']})**: {p['attempts_count']}/{p['max_attempts']} ca · cặp `{', '.join(p['target_pairs']) or 'Tất cả'}`"
            for p in st["profiles"]
        )
        return (
            f"• **Hôm nay ({today['date_str']}):** {today['headline']}\n"
            f"• **Trạng thái:** {state} | **API:** `{self.config.api_mode}`\n"
            f"• **Đồng hồ server:** {skew} | **Uptime:** {_format_duration(st['uptime_seconds'])}\n"
            f"• **Tổng lượt quét:** {st['total_scans']} (gần nhất: {_format_ts(st['last_scan_at'])})\n"
            f"• **Slot còn chỗ:** **{counts['available']}** / {counts['total']}\n\n"
            f"👥 **Tài khoản ({len(st['profiles'])}):**\n{prof_lines}"
        )

    # --- Dashboard Snapshot ---

    def get_status(self) -> dict[str, Any]:
        now = time.time()
        session_age = max(0.0, now - self._session_updated_at) if self._session_updated_at else None
        turbo, next_open = self._check_turbo_window(now)
        next_open_payload = (
            {
                "id": next_open["id"],
                "label": next_open["label"],
                "open_ts": next_open["open_ts"],
                "open_iso": next_open["open_iso"],
                "seconds_left": max(0, int(next_open["open_ts"] - now)),
            }
            if next_open
            else None
        )
        default_prof = self.get_profile()
        return {
            "app_name": "HSA Exam Slot Monitor",
            "api_mode": self.config.api_mode,
            "auth_required": self._needs_auth(),
            "discord_connected": self._discord_connected,
            "paused": self._paused,
            "is_scanning": self._is_scanning,
            "turbo_active": turbo,
            "clock_skew_ms": self._clock_skew_ms,
            "session_valid": (not self._needs_auth())
            or (self._session_valid and (bool(self._token) or self._session_updated_at is not None)),
            "session_updated_at": self._session_updated_at,
            "session_age_seconds": round(session_age, 1) if session_age is not None else None,
            "session_max_age_hours": self.config.session_max_age_hours,
            "total_scans": self._total_scans,
            "last_scan_at": self._last_scan_at,
            "last_scan_duration": self._last_scan_duration,
            "next_scan_at": self._next_scan_at,
            "last_error": self._last_error,
            "uptime_seconds": round(now - self._started_at, 1),
            "server_time": now,
            "server_time_iso": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
            "slot_counts": self.db.get_slot_counts(),
            "profiles": self.list_profiles(),
            "default_profile_id": default_prof["id"],
            "scan_interval": {
                "min": self.config.turbo_min_interval if turbo else self.config.scan_min_interval,
                "max": self.config.turbo_max_interval if turbo else self.config.scan_max_interval,
                "concurrency": self.config.scan_concurrency,
            },
            "remote_config": {
                "sign_in_enabled": bool((self._remote_config.get("signIn") or {}).get("enabled", True)),
                "sign_up_enabled": bool((self._remote_config.get("signUp") or {}).get("enabled", False)),
                "recaptcha_enabled": bool((self._remote_config.get("recaptcha") or {}).get("enabled", False)),
                "waiting_room_login_enabled": bool(
                    (((self._remote_config.get("waitingRoom") or {}).get("gates") or {}).get("auth.login") or {}).get("enabled", False)
                ),
            },
            "termux_api": {
                "enabled": self.config.termux_alert_enabled,
                "notification_available": bool(self._termux_notif_bin),
                "vibrate_available": bool(self._termux_vibrate_bin),
            },
            "heartbeat_hours": self.config.heartbeat_hours,
            "today_status": self.get_today_status(now),
            "next_opening": next_open_payload,
            "schedule_2027": HSA_2027_SCHEDULE,
            "live_batches": self._live_batches,
            "recaptcha": self.recaptcha.status_dict(),
        }
