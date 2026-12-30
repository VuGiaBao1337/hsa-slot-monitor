"""FastAPI web dashboard for HSA Exam Slot Monitor (Multi-Account + Discord Edition).

Serves an inline, dark-theme, mobile-first Vietnamese UI bound to 127.0.0.1:8000,
plus JSON REST endpoints for multi-profile management, status, slots, events,
Userscript two-way sync, and live controls.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from src.bot import HSAMonitorBot
from src.config import _parse_csv, _parse_target_pairs
from src.photo_prep import format_hsa_photo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_STATIC_CACHE: dict[str, tuple[int, bytes]] = {}


def _read_cached_asset(path: Path) -> bytes:
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Asset not found: {path.name}")
    mtime = path.stat().st_mtime_ns
    key = str(path)
    cached = _STATIC_CACHE.get(key)
    if cached is not None and cached[0] == mtime:
        return cached[1]
    data = path.read_bytes()
    _STATIC_CACHE[key] = (mtime, data)
    return data

logger = logging.getLogger("hsa_monitor.dashboard")


class ProfileUpsertRequest(BaseModel):
    id: str = Field(default="acc1")
    label: str | None = Field(default=None)
    active: bool | None = Field(default=None)
    locations: str = Field(default="")
    periods: str = Field(default="")
    shifts: str = Field(default="")
    target_pairs: str = Field(default="")
    min_seats: int = Field(default=1, ge=1, le=500)
    hsa_email: str | None = Field(default=None)
    discord_channel_id: str | None = Field(default=None)
    discord_user_id: str | None = Field(default=None)


class UserscriptReportRequest(BaseModel):
    profile_id: str = Field(default="")
    slot_key: str = Field(default="")
    slot_code: str = Field(default="")
    batch_name: str = Field(default="")
    exam_date: str = Field(default="")
    location_name: str = Field(default="")
    slot_name: str = Field(default="")
    payment_deadline: str = Field(default="")
    status: str = Field(default="full")
    reason: str = Field(default="")
    cooldown_seconds: int = Field(default=90, ge=30, le=600)


class UserscriptPinRequest(BaseModel):
    profile_id: str = Field(default="")
    slot_key: str = Field(default="")


class UserscriptSyncAttemptsRequest(BaseModel):
    profile_id: str = Field(default="")
    items: list[dict[str, Any]] = Field(default_factory=list)


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <link rel="icon" type="image/png" href="/logo.png" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <meta name="theme-color" content="#0b0f17" />
  <title>HSA Exam Slot Monitor — Multi-Account Discord</title>
  <style>
    :root {
      --bg: #0b0f17;
      --surface: #121826;
      --surface-2: #192234;
      --border: #253147;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --green: #10b981;
      --green-bg: rgba(16, 185, 129, 0.14);
      --amber: #f59e0b;
      --amber-bg: rgba(245, 158, 11, 0.15);
      --red: #ef4444;
      --red-bg: rgba(239, 68, 68, 0.15);
      --blue: #5865f2;
      --blue-bg: rgba(88, 101, 242, 0.18);
      --purple: #a855f7;
      --purple-bg: rgba(168, 85, 247, 0.16);
      --radius: 14px;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 14px;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 14px;
      line-height: 1.45;
    }
    .container { max-width: 840px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; padding-bottom: 28px; }
    header { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
    .brand h1 { margin: 0; font-size: 19px; font-weight: 700; }
    .brand .sub { color: var(--muted); font-size: 12px; margin-top: 2px; }
    .badge {
      display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px;
      font-size: 12px; font-weight: 600; border: 1px solid var(--border); background: var(--surface); white-space: nowrap;
    }
    .badge.green  { color: var(--green);  background: var(--green-bg);  border-color: rgba(16,185,129,.35); }
    .badge.amber  { color: var(--amber);  background: var(--amber-bg);  border-color: rgba(245,158,11,.35); }
    .badge.red    { color: var(--red);    background: var(--red-bg);    border-color: rgba(239,68,68,.35); }
    .badge.blue   { color: #a5b4fc;       background: var(--blue-bg);   border-color: rgba(88,101,242,.45); }
    .badge.purple { color: #d8b4fe;       background: var(--purple-bg); border-color: rgba(168,85,247,.4); }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; display: inline-block; }

    .countdown-card {
      background: linear-gradient(135deg, rgba(88,101,242,.18) 0%, rgba(16,185,129,.12) 100%);
      border: 1px solid rgba(88,101,242,.42); border-radius: var(--radius); padding: 12px 14px;
      display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
    }
    .cd-title { font-weight: 700; font-size: 13.5px; color: #e0e7ff; }
    .cd-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
    .cd-timer {
      font-family: ui-monospace, Menlo, monospace; font-size: 16px; font-weight: 700; color: #6ee7b7;
      background: rgba(11,15,23,.65); padding: 6px 11px; border-radius: 10px; border: 1px solid rgba(16,185,129,.35);
    }

    .banner { display: none; padding: 12px 14px; border-radius: var(--radius); border: 1px solid rgba(245,158,11,.45); background: var(--amber-bg); color: #fde68a; font-size: 13px; }
    .banner.error { border-color: rgba(239,68,68,.45); background: var(--red-bg); color: #fecaca; }
    .banner strong { display: block; margin-bottom: 4px; font-size: 14px; }
    .banner code { background: rgba(0,0,0,.35); padding: 2px 6px; border-radius: 6px; font-family: ui-monospace, monospace; }

    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    @media (min-width: 620px) { .grid { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
    .card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px 14px; }
    .kpi-label { color: var(--muted); font-size: 12px; margin-bottom: 6px; }
    .kpi-val { font-size: 20px; font-weight: 700; }
    .kpi-sub { color: var(--muted); font-size: 11px; margin-top: 4px; }

    .controls { display: flex; gap: 8px; flex-wrap: wrap; }
    button, .btn-link {
      flex: 1 1 auto; min-height: 42px; border: 1px solid var(--border); border-radius: 12px;
      background: var(--surface-2); color: var(--text); font-size: 13px; font-weight: 600;
      padding: 8px 12px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
      gap: 6px; text-decoration: none;
    }
    button:active, .btn-link:active { transform: scale(0.98); }
    .btn-primary { background: var(--blue); border-color: var(--blue); color: #fff; }
    .btn-warn { background: rgba(245,158,11,.18); border-color: rgba(245,158,11,.45); color: #fcd34d; }
    .btn-ok { background: rgba(16,185,129,.18); border-color: rgba(16,185,129,.45); color: #6ee7b7; }
    .btn-danger { background: rgba(239,68,68,.16); border-color: rgba(239,68,68,.45); color: #fca5a5; }
    .btn-sm { min-height: 34px; padding: 5px 10px; font-size: 12px; flex: 0 0 auto; }

    .profile-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
    .ptab {
      min-height: 34px; padding: 5px 11px; border-radius: 10px; font-size: 12.5px; font-weight: 700;
      background: var(--bg); border: 1px solid var(--border); color: var(--muted); flex: 0 0 auto;
    }
    .ptab.active { background: var(--blue-bg); border-color: var(--blue); color: #fff; }
    .ptab.done { border-color: rgba(16,185,129,.55); color: #6ee7b7; }

    .section-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
    .section-title { margin: 0; font-size: 15px; font-weight: 700; }
    .tabs { display: inline-flex; background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 3px; gap: 3px; }
    .tab { min-height: 30px; padding: 4px 10px; border: none; border-radius: 7px; background: transparent; color: var(--muted); font-size: 12px; font-weight: 600; flex: 0 0 auto; }
    .tab.active { background: var(--surface-2); color: var(--text); }

    .filter-form { display: grid; grid-template-columns: 1fr; gap: 8px; }
    @media (min-width: 600px) { .filter-form { grid-template-columns: 1fr 1fr; } }
    .field label { display: block; font-size: 11.5px; color: var(--muted); margin-bottom: 4px; }
    input[type="text"], input[type="number"] {
      width: 100%; background: var(--bg); border: 1px solid var(--border); border-radius: 10px;
      color: var(--text); padding: 8px 10px; font-size: 13px; outline: none;
    }
    input:focus { border-color: var(--blue); }

    .flags-row { display: flex; flex-wrap: wrap; gap: 6px; font-size: 12px; color: var(--muted); }
    .pill { background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 3px 8px; }
    .pill.on { color: #fcd34d; border-color: rgba(245,158,11,.45); background: var(--amber-bg); }
    .pill.ok { color: #6ee7b7; border-color: rgba(16,185,129,.4); background: var(--green-bg); }

    .slot-list, .event-list { display: flex; flex-direction: column; gap: 10px; }
    .slot-item { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 12px; }
    .slot-item.available { border-color: rgba(16,185,129,.5); box-shadow: inset 3px 0 0 var(--green); }
    .slot-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
    .slot-loc { font-weight: 700; font-size: 14px; }
    .slot-meta { color: var(--muted); font-size: 12px; margin-top: 3px; }
    .seat-bar { height: 6px; border-radius: 999px; background: #0b0f17; margin-top: 9px; overflow: hidden; }
    .seat-fill { height: 100%; background: var(--blue); border-radius: 999px; }
    .slot-item.available .seat-fill { background: var(--green); }
    .slot-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 7px; font-size: 12px; color: var(--muted); gap: 8px; flex-wrap: wrap; }

    .sched-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 8px; margin-top: 8px; }
    .sched-box { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 8px 10px; font-size: 12px; }
    .sched-box strong { display: block; color: #a5b4fc; font-size: 13px; }

    .event-item { display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--border); font-size: 12.5px; }
    .ev-lvl { font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 6px; flex-shrink: 0; margin-top: 2px; }
    .ev-INFO { background: var(--blue-bg); color: #a5b4fc; }
    .ev-WARNING { background: var(--amber-bg); color: #fcd34d; }
    .ev-ERROR { background: var(--red-bg); color: #fca5a5; }
    .ev-time { color: var(--muted); font-size: 11px; margin-top: 2px; }
    .empty { text-align: center; color: var(--muted); padding: 20px 10px; font-size: 13px; }
    .toast {
      position: fixed; bottom: 18px; left: 50%; transform: translateX(-50%); background: #1e293b; color: #f8fafc;
      border: 1px solid #334155; padding: 10px 16px; border-radius: 12px; font-size: 13px; font-weight: 600;
      opacity: 0; pointer-events: none; transition: opacity .2s ease; z-index: 50; max-width: 92vw;
    }
    .toast.show { opacity: 1; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>🎯 Giám sát Slot Thi HSA (Multi-Account · Discord)</h1>
        <div class="sub" id="subtitle">Tự động làm mới mỗi 5 giây · PC / Termux Local</div>
      </div>
      <div id="runBadge" class="badge blue"><span class="dot"></span> Đang tải...</div>
    </header>

    <div id="countdownCard" class="countdown-card" style="display:none;">
      <div>
        <div class="cd-title" id="cdTitle">⏳ Đếm ngược giờ G HSA 2027</div>
        <div class="cd-sub" id="cdSub">Đang đồng bộ đồng hồ server...</div>
      </div>
      <div class="cd-timer" id="cdTimer">--:--:--</div>
    </div>

    <div id="recaptchaBanner" class="banner">
      <strong>🔐 Bot đang chờ X-Recaptcha-Token</strong>
      Gửi lệnh <code>/recaptcha token:&lt;token&gt;</code> hoặc <code>!recaptcha &lt;token&gt;</code> trên Discord.
    </div>

    <div id="errorBanner" class="banner error">
      <strong>⚠️ Lỗi gần nhất</strong>
      <span id="errorText"></span>
    </div>

    <section class="grid">
      <div class="card">
        <div class="kpi-label">Discord / API</div>
        <div class="kpi-val" id="kpiSession">--</div>
        <div class="kpi-sub" id="kpiSessionSub">Đang kiểm tra...</div>
      </div>
      <div class="card">
        <div class="kpi-label">Slot còn chỗ</div>
        <div class="kpi-val" id="kpiAvailable">0</div>
        <div class="kpi-sub" id="kpiSlotsTotal">Tổng 0 slot đã quét</div>
      </div>
      <div class="card">
        <div class="kpi-label">Tổng lượt quét</div>
        <div class="kpi-val" id="kpiScans">0</div>
        <div class="kpi-sub" id="kpiLastScan">Chưa quét</div>
      </div>
      <div class="card">
        <div class="kpi-label">Đồng hồ Server</div>
        <div class="kpi-val" id="kpiSkew">--</div>
        <div class="kpi-sub" id="kpiNextScan">Chu kỳ 45–90s</div>
      </div>
    </section>

    <section class="controls">
      <button class="btn-primary" onclick="callAction('/api/scan')">🔍 Quét ngay</button>
      <button id="btnPause" class="btn-warn" onclick="togglePause()">⏸ Tạm dừng</button>
      <button onclick="callAction('/api/test-alert')">🔔 Test Discord</button>
      <a class="btn-link" href="https://id.hsa.edu.vn/dang-ky-thi" target="_blank" rel="noopener">🔗 Mở HSA</a>
      <a class="btn-link" href="/userscript/hsa-monitor-helper.user.js" target="_blank" rel="noopener">🧩 Userscript</a>
    </section>

    <section class="card">
      <div class="section-head">
        <h2 class="section-title">👥 Quản lý Nhiều Tài Khoản (Không giới hạn)</h2>
        <div style="display:flex;gap:6px;">
          <button class="btn-sm btn-ok" onclick="addNewProfile()">➕ Thêm Acc</button>
          <button class="btn-sm btn-primary" onclick="saveCurrentProfile()">💾 Lưu Acc này</button>
          <button class="btn-sm btn-danger" onclick="deleteCurrentProfile()">🗑 Xóa</button>
        </div>
      </div>
      <div class="profile-tabs" id="profileTabs"></div>

      <div class="filter-form">
        <div class="field">
          <label>🏷 Tên hiển thị (ID: <code id="curProfId">acc1</code>)</label>
          <input id="fLabel" type="text" placeholder="VD: Acc 1 (Chính)" />
        </div>
        <div class="field">
          <label>🎯 Cặp đợt săn 2 ca (cách ≥28 ngày)</label>
          <input id="fPairs" type="text" placeholder="VD: 702+704, 703+705" />
        </div>
        <div class="field">
          <label>📍 Địa điểm / Tỉnh (ưu tiên trái → phải)</label>
          <input id="fLoc" type="text" placeholder="VD: cầu giấy, thăng long, hà nội" />
        </div>
        <div class="field">
          <label>⏰ Ca / Ngày đẹp (sáng, chiều, thứ bảy...)</label>
          <input id="fShift" type="text" placeholder="VD: sáng, thứ bảy" />
        </div>
        <div class="field">
          <label>🗓 Lọc đợt bổ sung (để trống nếu dùng Cặp đợt)</label>
          <input id="fPer" type="text" placeholder="VD: 702, 704" />
        </div>
        <div class="field">
          <label>🪑 Số chỗ tối thiểu</label>
          <input id="fMin" type="number" min="1" max="500" value="1" />
        </div>
        <div class="field">
          <label>💬 Discord Channel ID riêng (tùy chọn)</label>
          <input id="fChId" type="text" placeholder="Để trống = dùng kênh mặc định trong .env" />
        </div>
        <div class="field">
          <label>🔔 Discord User ID tag riêng (tùy chọn)</label>
          <input id="fUid" type="text" placeholder="Để trống = tag DISCORD_UID mặc định" />
        </div>
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px;padding:8px 10px;border-radius:10px;background:var(--surface-2);border:1px solid var(--border);">
        <div id="attemptsInfo" style="font-size:12.5px;">📌 Tiến độ: <b>0/2</b></div>
        <button class="btn-sm" onclick="resetCurrentAttempts()">↺ Reset 0/2 Acc này</button>
      </div>
      <div class="flags-row" id="serverFlags" style="margin-top:10px;"></div>
    </section>

    <section class="card">
      <div class="section-head">
        <h2 class="section-title">📋 Danh sách Slot thi</h2>
        <div class="tabs">
          <button id="tabAll" class="tab active" onclick="setFilter(false)">Tất cả</button>
          <button id="tabAvail" class="tab" onclick="setFilter(true)">Chỉ còn chỗ</button>
        </div>
      </div>
      <input id="slotSearch" type="text" placeholder="🔎 Tìm nhanh điểm thi, tỉnh, mã ca..." oninput="renderSlots(cachedSlots)" style="margin-bottom:10px;" />
      <div id="slotList" class="slot-list"><div class="empty">Đang tải danh sách slot...</div></div>
    </section>

    <section class="card">
      <div class="section-head">
        <h2 class="section-title">📅 Lịch thi HSA 2027 (QĐ 6886/QĐ-ĐHQGHN)</h2>
        <span class="badge blue">Mở ca: 08:00 24/01/2027</span>
      </div>
      <div style="font-size:12.5px;color:var(--muted);">
        Lập tài khoản: <b style="color:var(--text);">09:00 08/01 – 17:00 23/01/2027</b> ·
        Đăng ký ca thi: <b style="color:#6ee7b7;">08:00 24/01 – 17:00 30/01/2027</b> ·
        Tối đa <b>2 lượt/năm</b> (cách nhau ≥ <b>28 ngày</b>) · Lệ phí <b>520.000đ</b> (nộp trong 96h).
      </div>
      <div class="sched-grid" id="schedGrid"></div>
    </section>

    <section class="card">
      <div class="section-head">
        <h2 class="section-title">📸 Chuẩn hóa ảnh hồ sơ HSA (Chân dung 3:4 &lt;1MB · CCCD &lt;3MB)</h2>
        <span class="badge green">Đúng chuẩn /v1/config</span>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
        <select id="photoMode" style="background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:8px 10px;font-size:13px;">
          <option value="portrait">Ảnh chân dung (cắt 3:4, ≥600×800, &lt;1MB)</option>
          <option value="cccd">Ảnh CCCD mặt trước/sau (rõ chữ, &lt;3MB)</option>
        </select>
        <input id="photoFile" type="file" accept="image/*" style="flex:1 1 200px;color:var(--muted);font-size:12.5px;" />
        <button class="btn-sm btn-primary" onclick="processHsaPhoto()">✨ Xử lý &amp; Tải ảnh</button>
      </div>
      <div id="photoResult" style="margin-top:8px;font-size:12px;color:var(--muted);display:none;"></div>
    </section>

    <section class="card">
      <div class="section-head">
        <h2 class="section-title">📜 Nhật ký sự kiện gần đây</h2>
        <span class="badge" id="eventCount">0 sự kiện</span>
      </div>
      <div id="eventList" class="event-list"><div class="empty">Chưa có sự kiện nào.</div></div>
    </section>
  </div>

  <div id="toast" class="toast"></div>

  <script>
    let onlyAvailable = false;
    let currentPaused = false;
    let cachedSlots = [];
    let cachedProfiles = [];
    let selectedProfileId = "";
    let formLoadedForId = "";

    function esc(str) {
      return String(str ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    }
    function fmtTime(ts) {
      if (!ts) return "Chưa có";
      const d = new Date(ts * 1000);
      return d.toLocaleTimeString("vi-VN") + " " + d.toLocaleDateString("vi-VN");
    }
    function fmtDuration(sec) {
      if (sec == null || isNaN(sec)) return "--";
      const s = Math.max(0, Math.floor(sec));
      const d = Math.floor(s / 86400);
      const h = Math.floor((s % 86400) / 3600);
      const m = Math.floor((s % 3600) / 60);
      const r = s % 60;
      if (d > 0) return `${d} ngày ${h}g ${m}p`;
      if (h > 0) return `${h}g ${m}p ${r}s`;
      if (m > 0) return `${m}p ${r}s`;
      return `${r}s`;
    }
    function showToast(msg) {
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2800);
    }
    function setFilter(availOnly) {
      onlyAvailable = availOnly;
      document.getElementById("tabAll").classList.toggle("active", !availOnly);
      document.getElementById("tabAvail").classList.toggle("active", availOnly);
      refreshAll();
    }
    async function callAction(endpoint, body = null, method = "POST") {
      try {
        const opts = { method };
        if (body !== null) {
          opts.headers = { "Content-Type": "application/json" };
          opts.body = JSON.stringify(body);
        }
        const res = await fetch(endpoint, opts);
        const data = await res.json();
        showToast(data.message || "Đã thực hiện.");
        await refreshAll();
      } catch (err) {
        showToast("Lỗi kết nối: " + err);
      }
    }
    function togglePause() {
      callAction(currentPaused ? "/api/resume" : "/api/pause");
    }
    function selectProfile(pid) {
      selectedProfileId = pid;
      formLoadedForId = "";
      populateProfileForm();
      renderProfileTabs();
    }
    function populateProfileForm() {
      const prof = cachedProfiles.find(p => p.id === selectedProfileId) || cachedProfiles[0];
      if (!prof) return;
      selectedProfileId = prof.id;
      document.getElementById("curProfId").textContent = prof.id;

      if (formLoadedForId !== prof.id) {
        document.getElementById("fLabel").value = prof.label || "";
        document.getElementById("fPairs").value = (prof.target_pairs || []).join(", ");
        document.getElementById("fLoc").value = (prof.locations || []).join(", ");
        document.getElementById("fShift").value = (prof.shifts || []).join(", ");
        document.getElementById("fPer").value = (prof.periods || []).join(", ");
        document.getElementById("fMin").value = prof.min_seats || 1;
        document.getElementById("fChId").value = prof.discord_channel_id || "";
        document.getElementById("fUid").value = prof.discord_user_id || "";
        formLoadedForId = prof.id;
      }

      const attEl = document.getElementById("attemptsInfo");
      if (prof.registered_attempts && prof.registered_attempts.length) {
        const listTxt = prof.registered_attempts.map(a => `Ca ${a.attempt}: <b>${esc(a.batch_name)}</b> (${esc(a.exam_date)})`).join(" · ");
        attEl.innerHTML = `📌 [${esc(prof.label)}] Tiến độ: <b style="color:var(--green);">${prof.attempts_count}/${prof.max_attempts}</b> — ${listTxt}`;
      } else {
        attEl.innerHTML = `📌 [${esc(prof.label)}] Tiến độ (cách ≥${prof.min_days_between_exams} ngày): <b>0/${prof.max_attempts}</b>`;
      }
    }
    function renderProfileTabs() {
      const wrap = document.getElementById("profileTabs");
      wrap.innerHTML = cachedProfiles.map(p => {
        const cls = `ptab ${p.id === selectedProfileId ? "active" : ""} ${p.completed ? "done" : ""}`;
        return `<button class="${cls}" onclick="selectProfile('${esc(p.id)}')">${esc(p.label)} (${p.attempts_count}/${p.max_attempts})</button>`;
      }).join("");
    }
    async function addNewProfile() {
      const nextNum = cachedProfiles.length + 1;
      const rawId = window.prompt("Nhập mã tài khoản mới (VD: acc2, acc3, minh):", `acc${nextNum}`);
      if (!rawId || !rawId.trim()) return;
      const label = window.prompt("Tên hiển thị cho tài khoản này:", `Acc ${nextNum}`) || rawId;
      await callAction("/api/profiles", {
        id: rawId.trim(),
        label: label.trim(),
        target_pairs: "702+704, 703+705",
        min_seats: 1,
      });
      selectedProfileId = rawId.trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "");
      formLoadedForId = "";
      await refreshAll();
    }
    async function saveCurrentProfile() {
      if (!selectedProfileId) return;
      await callAction("/api/profiles", {
        id: selectedProfileId,
        label: document.getElementById("fLabel").value.trim(),
        target_pairs: document.getElementById("fPairs").value.trim(),
        locations: document.getElementById("fLoc").value.trim(),
        shifts: document.getElementById("fShift").value.trim(),
        periods: document.getElementById("fPer").value.trim(),
        min_seats: parseInt(document.getElementById("fMin").value || "1", 10) || 1,
        discord_channel_id: document.getElementById("fChId").value.trim(),
        discord_user_id: document.getElementById("fUid").value.trim(),
      });
      formLoadedForId = "";
    }
    async function deleteCurrentProfile() {
      if (!selectedProfileId) return;
      if (!window.confirm(`Xóa tài khoản '${selectedProfileId}'?`)) return;
      await callAction(`/api/profiles/${encodeURIComponent(selectedProfileId)}`, null, "DELETE");
      selectedProfileId = "";
      formLoadedForId = "";
      await refreshAll();
    }
    async function resetCurrentAttempts() {
      if (!selectedProfileId) return;
      await callAction(`/api/attempts/reset?profile=${encodeURIComponent(selectedProfileId)}`);
    }

    async function processHsaPhoto() {
      const inp = document.getElementById("photoFile");
      const mode = document.getElementById("photoMode").value;
      const out = document.getElementById("photoResult");
      if (!inp.files || !inp.files[0]) {
        showToast("Hãy chọn 1 file ảnh trước.");
        return;
      }
      const file = inp.files[0];
      out.style.display = "block";
      out.textContent = "⏳ Đang xử lý ảnh chuẩn HSA...";
      try {
        const res = await fetch(`/api/tools/format-photo?mode=${encodeURIComponent(mode)}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
        });
        if (!res.ok) {
          const errTxt = await res.text();
          out.innerHTML = `<span style="color:#fca5a5;">❌ Lỗi: ${esc(errTxt)}</span>`;
          return;
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const orig = res.headers.get("X-HSA-Original-Size") || "?";
        const fin = res.headers.get("X-HSA-Final-Size") || "?";
        const kb = res.headers.get("X-HSA-KB") || "?";
        const fname = `hsa_${mode}_${Date.now()}.jpg`;
        const a = document.createElement("a");
        a.href = url;
        a.download = fname;
        a.click();
        out.innerHTML =
          `<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">` +
          `<img src="${url}" style="height:72px;border-radius:8px;border:1px solid var(--border);" />` +
          `<div><b style="color:var(--green);">✅ Đạt chuẩn HSA!</b><br/>` +
          `Kích thước: <code>${esc(orig)}</code> → <b><code>${esc(fin)}</code></b> · Dung lượng: <b>${esc(kb)} KB</b><br/>` +
          `<a href="${url}" download="${esc(fname)}" style="color:#93c5fd;">⬇️ Tải lại ${esc(fname)}</a></div></div>`;
        showToast(`Đã xuất ảnh chuẩn HSA (${fin}, ${kb} KB)`);
      } catch (err) {
        out.innerHTML = `<span style="color:#fca5a5;">❌ Lỗi xử lý ảnh: ${esc(err)}</span>`;
      }
    }

    function renderStatus(st) {
      currentPaused = Boolean(st.paused);
      cachedProfiles = st.profiles || [];
      if (!selectedProfileId && cachedProfiles.length) selectedProfileId = cachedProfiles[0].id;
      renderProfileTabs();
      populateProfileForm();

      const badge = document.getElementById("runBadge");
      if (st.recaptcha && st.recaptcha.awaiting_token) {
        badge.className = "badge amber"; badge.innerHTML = '<span class="dot"></span> Chờ /recaptcha';
      } else if (st.paused) {
        badge.className = "badge amber"; badge.innerHTML = '<span class="dot"></span> Đang tạm dừng';
      } else if (st.turbo_active) {
        badge.className = "badge purple"; badge.innerHTML = '<span class="dot"></span> ⚡ TURBO Mode';
      } else if (st.is_scanning) {
        badge.className = "badge blue"; badge.innerHTML = '<span class="dot"></span> Đang quét...';
      } else {
        badge.className = "badge green"; badge.innerHTML = '<span class="dot"></span> Đang chạy';
      }

      const cdCard = document.getElementById("countdownCard");
      if (st.next_opening) {
        cdCard.style.display = "flex";
        document.getElementById("cdTitle").textContent = "⏳ " + st.next_opening.label;
        document.getElementById("cdSub").textContent = `Mở lúc ${fmtTime(st.next_opening.open_ts)} · Turbo ${st.scan_interval.min}–${st.scan_interval.max}s`;
        document.getElementById("cdTimer").textContent = fmtDuration(st.next_opening.seconds_left);
      } else {
        cdCard.style.display = "none";
      }

      document.getElementById("recaptchaBanner").style.display = (st.recaptcha && st.recaptcha.awaiting_token) ? "block" : "none";
      const errBanner = document.getElementById("errorBanner");
      if (st.last_error) {
        errBanner.style.display = "block";
        document.getElementById("errorText").textContent = st.last_error;
      } else {
        errBanner.style.display = "none";
      }

      const kpiSession = document.getElementById("kpiSession");
      kpiSession.textContent = st.discord_connected ? "Online" : "Webhook/Local";
      kpiSession.style.color = st.discord_connected ? "var(--green)" : "var(--amber)";
      document.getElementById("kpiSessionSub").textContent = `API ${st.api_mode} · ${cachedProfiles.length} tài khoản`;

      const counts = st.slot_counts || { total: 0, available: 0, matching_available: 0 };
      const kpiAvail = document.getElementById("kpiAvailable");
      kpiAvail.textContent = counts.available;
      kpiAvail.style.color = counts.available > 0 ? "var(--green)" : "var(--text)";
      document.getElementById("kpiSlotsTotal").textContent = `Tổng ${counts.total} slot · Khớp lọc: ${counts.matching_available}`;

      document.getElementById("kpiScans").textContent = st.total_scans ?? 0;
      document.getElementById("kpiLastScan").textContent = st.last_scan_at ? `Lúc ${fmtTime(st.last_scan_at)}` : "Chưa quét";

      const kpiSkew = document.getElementById("kpiSkew");
      kpiSkew.textContent = (st.clock_skew_ms !== null && st.clock_skew_ms !== undefined)
        ? `${st.clock_skew_ms >= 0 ? "+" : ""}${Math.round(st.clock_skew_ms)} ms`
        : fmtDuration(st.uptime_seconds);
      document.getElementById("kpiNextScan").textContent = st.paused
        ? "Đã tạm dừng"
        : (st.next_scan_at ? `Quét tiếp ~${Math.max(0, Math.round(st.next_scan_at - st.server_time))}s` : `Uptime ${fmtDuration(st.uptime_seconds)}`);

      const btnPause = document.getElementById("btnPause");
      btnPause.textContent = currentPaused ? "▶️ Tiếp tục" : "⏸ Tạm dừng";
      btnPause.className = currentPaused ? "btn-ok" : "btn-warn";

      const rc = st.remote_config || {};
      const tm = st.termux_api || {};
      document.getElementById("serverFlags").innerHTML =
        `<span class="pill ${st.discord_connected ? "ok" : ""}">Discord Gateway: ${st.discord_connected ? "Online" : "Chưa nối"}</span>` +
        `<span class="pill ${rc.recaptcha_enabled ? "on" : ""}">reCAPTCHA: ${rc.recaptcha_enabled ? "BẬT" : "Tắt"}</span>` +
        `<span class="pill ${rc.waiting_room_login_enabled ? "on" : ""}">Phòng chờ: ${rc.waiting_room_login_enabled ? "BẬT" : "Tắt"}</span>` +
        `<span class="pill ${tm.notification_available ? "ok" : ""}">Termux:API: ${tm.notification_available ? "Có" : "Không"}</span>`;

      if (st.schedule_2027 && st.schedule_2027.batches) {
        document.getElementById("schedGrid").innerHTML = st.schedule_2027.batches.map(b =>
          `<div class="sched-box"><strong>${esc(b.code)}</strong><span>${esc(b.dates)}</span></div>`
        ).join("");
      }
      document.getElementById("subtitle").textContent = `Cập nhật lúc ${new Date().toLocaleTimeString("vi-VN")} · Tự làm mới 5s`;
    }

    function renderSlots(slots) {
      cachedSlots = slots || [];
      const q = (document.getElementById("slotSearch").value || "").trim().toLowerCase();
      const filtered = q
        ? cachedSlots.filter(s => `${s.location_name} ${s.location_address} ${s.province_name} ${s.slot_name} ${s.slot_code} ${s.period_name} ${s.batch_name}`.toLowerCase().includes(q))
        : cachedSlots;

      const wrap = document.getElementById("slotList");
      if (!filtered.length) {
        wrap.innerHTML = `<div class="empty">${q ? "Không tìm thấy slot khớp từ khóa." : "Chưa có dữ liệu slot."}</div>`;
        return;
      }
      wrap.innerHTML = filtered.map(s => {
        const avail = Boolean(s.is_available);
        const hasCounts = s.available_seats !== null && s.available_seats !== undefined;
        const hasTotal = s.number_of_seats > 0;
        const pct = hasTotal ? Math.min(100, Math.round((s.registered_slots / s.number_of_seats) * 100)) : (avail ? 25 : 100);
        const closed = (s.display_status || "").toUpperCase() === "CLOSED";
        const badge = avail
          ? `<span class="badge green">${hasCounts ? `Còn ${s.available_seats} chỗ` : "Còn chỗ"}</span>`
          : `<span class="badge red">${closed ? "Đóng ĐK" : "Hết chỗ"}</span>`;
        const dcBadge = s.notified_at ? `<span class="badge blue">✓ Đã báo Discord</span>` : "";
        const dt = [s.exam_date, s.exam_time].filter(Boolean).join(" · ");
        const codeTag = s.slot_code ? ` [${esc(s.slot_code)}]` : "";
        const provTag = s.province_name ? ` <span class="badge" style="padding:1px 6px;font-size:11px;">${esc(s.province_name)}</span>` : "";
        return `
          <div class="slot-item ${avail ? "available" : ""}">
            <div class="slot-top">
              <div>
                <div class="slot-loc">${esc(s.location_name)}${provTag}</div>
                <div class="slot-meta">${esc(s.period_name)} › ${esc(s.batch_name)}</div>
                <div class="slot-meta">🎫 ${esc(s.slot_name)}${codeTag}${dt ? " · " + esc(dt) : ""}</div>
              </div>
              <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;">${badge}${dcBadge}</div>
            </div>
            <div class="seat-bar"><div class="seat-fill" style="width:${pct}%"></div></div>
            <div class="slot-foot">
              <span>${hasTotal ? `Đã ĐK: <b>${s.registered_slots}</b>/${s.number_of_seats}` : (hasCounts ? `Còn <b>${s.available_seats}</b> chỗ` : (avail ? "Trạng thái: <b>Còn chỗ</b>" : "Trạng thái: <b>Hết/Đóng</b>"))}</span>
              <span>Cập nhật: ${fmtTime(s.updated_at)}</span>
            </div>
          </div>
        `;
      }).join("");
    }

    function renderEvents(events) {
      document.getElementById("eventCount").textContent = `${events.length} sự kiện`;
      const wrap = document.getElementById("eventList");
      if (!events || !events.length) {
        wrap.innerHTML = '<div class="empty">Chưa có sự kiện nào.</div>';
        return;
      }
      wrap.innerHTML = events.map(ev => `
        <div class="event-item">
          <span class="ev-lvl ev-${esc(ev.level)}">${esc(ev.level)}</span>
          <div style="min-width:0;flex:1;">
            <div style="word-break:break-word;">${esc(ev.message)}</div>
            <div class="ev-time">${fmtTime(ev.created_at)} · ${esc(ev.event_type)}</div>
          </div>
        </div>
      `).join("");
    }

    async function refreshAll() {
      try {
        const [stRes, slRes, evRes] = await Promise.all([
          fetch("/api/status"),
          fetch(`/api/slots?available_only=${onlyAvailable}`),
          fetch("/api/events?limit=40"),
        ]);
        const [st, sl, ev] = await Promise.all([stRes.json(), slRes.json(), evRes.json()]);
        renderStatus(st);
        renderSlots(sl.slots || []);
        renderEvents(ev.events || []);
      } catch (_) {
        document.getElementById("subtitle").textContent = "Mất kết nối tới dashboard local...";
      }
    }

    refreshAll();
    setInterval(refreshAll, 5000);
  </script>
</body>
</html>
"""


def create_dashboard_app(bot: HSAMonitorBot) -> FastAPI:
    app = FastAPI(title="HSA Exam Slot Monitor (Discord + Multi-Account)", docs_url="/docs", redoc_url=None)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://id.hsa.edu.vn", "http://127.0.0.1:8000", "http://localhost:8000"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse(content=DASHBOARD_HTML)

    @app.get("/userscript/hsa-monitor-helper.user.js")
    async def serve_userscript() -> PlainTextResponse:
        raw = _read_cached_asset(PROJECT_ROOT / "scripts" / "hsa_monitor_helper.user.js")
        return PlainTextResponse(
            content=raw.decode("utf-8"),
            media_type="application/javascript; charset=utf-8",
        )

    @app.get("/api/status")
    async def api_status() -> dict[str, Any]:
        return bot.get_status()

    @app.get("/api/profiles")
    async def api_profiles() -> dict[str, Any]:
        profiles = bot.list_profiles()
        return {"count": len(profiles), "profiles": profiles}

    @app.post("/api/profiles")
    async def api_upsert_profile(body: ProfileUpsertRequest) -> dict[str, Any]:
        return bot.upsert_profile(
            body.id,
            label=body.label,
            active=body.active,
            locations=_parse_csv(body.locations),
            periods=_parse_csv(body.periods),
            shifts=_parse_csv(body.shifts),
            target_pairs=_parse_target_pairs(body.target_pairs),
            min_seats=body.min_seats,
            hsa_email=body.hsa_email,
            discord_channel_id=body.discord_channel_id,
            discord_user_id=body.discord_user_id,
            source="dashboard",
        )

    @app.delete("/api/profiles/{profile_id}")
    async def api_delete_profile(profile_id: str) -> dict[str, Any]:
        return bot.delete_profile(profile_id, source="dashboard")

    @app.get("/api/slots")
    async def api_slots(available_only: bool = Query(default=False)) -> dict[str, Any]:
        slots = bot.db.get_slots(available_only=available_only)
        return {"count": len(slots), "slots": slots}

    @app.get("/api/locations")
    async def api_locations() -> dict[str, Any]:
        locs = bot.db.get_locations_summary()
        return {"count": len(locs), "locations": locs}

    @app.get("/api/events")
    async def api_events(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        events = bot.db.get_events(limit=limit)
        return {"count": len(events), "events": events}

    @app.get("/api/userscript/target")
    async def api_userscript_target(profile: str = Query(default="")) -> dict[str, Any]:
        return bot.get_userscript_target(profile or None)

    @app.post("/api/userscript/report")
    async def api_userscript_report(body: UserscriptReportRequest) -> dict[str, Any]:
        return await bot.report_userscript_feedback(
            profile_id=body.profile_id or None,
            slot_key=body.slot_key,
            slot_code=body.slot_code,
            batch_name=body.batch_name,
            exam_date=body.exam_date,
            location_name=body.location_name,
            slot_name=body.slot_name,
            payment_deadline=body.payment_deadline,
            status=body.status,
            reason=body.reason,
            cooldown_seconds=body.cooldown_seconds,
        )

    @app.post("/api/userscript/pin")
    async def api_userscript_pin(body: UserscriptPinRequest) -> dict[str, Any]:
        return bot.pin_userscript_target(body.slot_key, profile_id=body.profile_id or None)

    @app.post("/api/userscript/sync-attempts")
    async def api_userscript_sync_attempts(body: UserscriptSyncAttemptsRequest) -> dict[str, Any]:
        return bot.sync_registered_attempts(body.items, profile_id=body.profile_id or None, source="userscript_list")

    @app.post("/api/attempts/reset")
    async def api_reset_attempts(profile: str = Query(default="")) -> dict[str, Any]:
        return bot.clear_registered_attempts(profile_id=profile or None, source="dashboard")

    @app.post("/api/filters")
    async def api_update_filters(body: ProfileUpsertRequest) -> dict[str, Any]:
        return bot.upsert_profile(
            body.id,
            locations=_parse_csv(body.locations),
            periods=_parse_csv(body.periods),
            shifts=_parse_csv(body.shifts),
            target_pairs=_parse_target_pairs(body.target_pairs),
            min_seats=body.min_seats,
            source="dashboard",
        )

    @app.post("/api/test-alert")
    async def api_test_alert() -> dict[str, Any]:
        return await bot.send_test_alert(source="dashboard")

    @app.post("/api/pause")
    async def api_pause() -> dict[str, Any]:
        return bot.pause(source="dashboard")

    @app.post("/api/resume")
    async def api_resume() -> dict[str, Any]:
        return bot.resume(source="dashboard")

    @app.post("/api/scan")
    async def api_scan() -> dict[str, Any]:
        return bot.trigger_scan(source="dashboard")

    @app.post("/api/tools/format-photo")
    async def api_format_photo(
        request: Request,
        mode: str = Query(default="portrait", pattern="^(portrait|cccd)$"),
    ) -> Response:
        raw_bytes = await request.body()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Empty image body")
        if len(raw_bytes) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Ảnh gốc quá lớn (> 20MB)")
        try:
            out_bytes, meta = format_hsa_photo(raw_bytes, mode=mode)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return Response(
            content=out_bytes,
            media_type="image/jpeg",
            headers={
                "Content-Disposition": f'attachment; filename="hsa_{mode}.jpg"',
                "X-HSA-Original-Size": str(meta["original_size"]),
                "X-HSA-Final-Size": str(meta["final_size"]),
                "X-HSA-KB": str(meta["kb"]),
                "Access-Control-Expose-Headers": "X-HSA-Original-Size, X-HSA-Final-Size, X-HSA-KB",
            },
        )

    @app.get("/logo.png")
    async def serve_logo() -> Response:
        raw = _read_cached_asset(PROJECT_ROOT / "assets" / "hsa_bot_logo.png")
        return Response(content=raw, media_type="image/png")

    return app
