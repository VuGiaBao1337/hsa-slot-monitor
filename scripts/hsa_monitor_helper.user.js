// ==UserScript==
// @name         HSA Exam Slot Monitor Helper
// @namespace    https://id.hsa.edu.vn/
// @version      2.2.1
// @description  Trợ lý Multi-Account (không giới hạn số tài khoản) cho id.hsa.edu.vn + HSA Slot Monitor (Discord Edition): mỗi Chrome Profile chạy độc lập 1 mã tài khoản (acc1, acc2, acc3...), đối chiếu ngược Email đang đăng nhập (/v1/me/bootstrap) khóa chống nhầm acc, tự chọn Kỳ → Đợt → Điểm → Ca (data-slot-code) + bấm 'Tiếp theo', tự lùi bước khi đổi ca, tự bấm 'Thử lại' khi nghẽn 503/429, và dừng tại nút 'Xác nhận và đăng ký' để bạn tự bấm xác nhận.
// @match        https://id.hsa.edu.vn/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      127.0.0.1
// @connect      localhost
// @run-at       document-idle
// ==/UserScript==

(function () {
  "use strict";

  const DEFAULT_API_BASE = "http://127.0.0.1:8000";
  const POLL_MS = 1500;
  const DOM_FALLBACK_MS = 450;
  const CLICK_COOLDOWN_MS = 75;

  let apiBase = (GM_getValue("hsa_bot_api_base", DEFAULT_API_BASE) || DEFAULT_API_BASE).replace(/\/+$/, "");
  let profileId = (GM_getValue("hsa_bot_profile_id", "acc1") || "acc1").trim().toLowerCase();
  let paused = false;

  let botConnected = false;
  let botData = null;
  let currentTarget = null;
  let lastActionAt = 0;
  let lastRetryBtnAt = 0;
  let lastReportedFullKey = "";
  let lastRegisteredKey = "";
  let lastSyncedSig = "";
  let domDebounceTimer = null;
  let lastHighlightedConfirm = false;
  let lastZeroHourRefreshed = false;
  let wasLoggedIn = false;
  let lastDropBeepAt = 0;
  let webIdentity = { email: "", candidateCode: "", isReadyToRegister: null, checkedAt: 0 };
  let accountMismatch = false;
  let lastMismatchBeepAt = 0;

  function apiRequest(method, path, body = null) {
    return new Promise((resolve, reject) => {
      const opts = {
        method,
        url: `${apiBase}${path}`,
        headers: {
          Accept: "application/json",
          ...(body ? { "Content-Type": "application/json" } : {}),
        },
        timeout: 4500,
        onload: (resp) => {
          if (resp.status >= 200 && resp.status < 300) {
            try {
              resolve(JSON.parse(resp.responseText || "{}"));
            } catch (_) {
              reject(new Error("Invalid JSON"));
            }
          } else {
            reject(new Error(`HTTP ${resp.status}`));
          }
        },
        onerror: () => reject(new Error("Offline")),
        ontimeout: () => reject(new Error("Timeout")),
      };
      if (body) opts.data = JSON.stringify(body);
      GM_xmlhttpRequest(opts);
    });
  }

  function norm(str) {
    return String(str || "")
      .normalize("NFC")
      .replace(/\s+/g, " ")
      .trim()
      .toLowerCase();
  }

  function normLoose(str) {
    return norm(str)
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d");
  }

  function textIncludes(hay, needle) {
    if (!needle) return false;
    return norm(hay).includes(norm(needle)) || normLoose(hay).includes(normLoose(needle));
  }

  function stripParenCode(name) {
    return String(name || "").replace(/\s*\([^)]*\)\s*$/, "").trim();
  }

  function getServerDateVN() {
    const skew = (botData && typeof botData.clock_skew_ms === "number") ? botData.clock_skew_ms : 0;
    return new Date(Date.now() + skew + 7 * 3600 * 1000);
  }

  function fmtServerClock() {
    const vn = getServerDateVN();
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(vn.getUTCHours())}:${pad(vn.getUTCMinutes())}:${pad(vn.getUTCSeconds())}`;
  }

  function playAlertBeep(freq = 760, durationMs = 260) {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.value = freq;
      gain.gain.value = 0.25;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      setTimeout(() => { osc.stop(); ctx.close(); }, durationMs);
    } catch (_) {}
  }

  // --- Styles ---
  const styleEl = document.createElement("style");
  styleEl.textContent = `
    .hsa-bot-highlight {
      outline: 3px solid #10b981 !important;
      outline-offset: 2px !important;
      box-shadow: 0 0 0 5px rgba(16, 185, 129, 0.28) !important;
      position: relative !important;
    }
    .hsa-bot-highlight-full {
      outline: 3px solid #ef4444 !important;
      outline-offset: 2px !important;
      box-shadow: 0 0 0 5px rgba(239, 68, 68, 0.28) !important;
    }
    .hsa-bot-confirm-ring {
      outline: 4px solid #10b981 !important;
      outline-offset: 3px !important;
      box-shadow: 0 0 0 10px rgba(16, 185, 129, 0.38) !important;
    }
    #hsa-mini-bar {
      position: fixed;
      right: 10px;
      bottom: 10px;
      z-index: 99999;
      display: flex;
      align-items: center;
      gap: 6px;
      max-width: calc(100vw - 20px);
      background: rgba(11, 15, 23, 0.95);
      color: #f1f5f9;
      border: 1px solid #253147;
      border-radius: 999px;
      padding: 6px 10px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 12px;
      line-height: 1.2;
    }
    #hsa-mini-bar.session-drop {
      border-color: #ef4444 !important;
      background: rgba(127, 29, 29, 0.95) !important;
    }
    #hsa-mini-bar .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: #ef4444; }
    #hsa-mini-bar .dot.ok { background: #10b981; }
    #hsa-mini-bar .prof {
      background: rgba(88, 101, 242, 0.25);
      border: 1px solid rgba(88, 101, 242, 0.65);
      color: #c7d2fe;
      border-radius: 999px;
      padding: 2px 7px;
      font-size: 11px;
      font-weight: 800;
      cursor: pointer;
      flex-shrink: 0;
    }
    #hsa-mini-bar .info {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 210px;
      font-weight: 600;
    }
    #hsa-mini-bar .clk {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
      color: #6ee7b7;
      flex-shrink: 0;
      cursor: pointer;
    }
    #hsa-mini-bar button {
      border: 1px solid #334155;
      background: #1e293b;
      color: #f8fafc;
      border-radius: 999px;
      padding: 3px 8px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      flex-shrink: 0;
    }
    #hsa-mini-bar button.go { background: #10b981; border-color: #10b981; color: #041f15; }
    #hsa-mini-bar button.skip { background: rgba(239,68,68,.2); border-color: rgba(239,68,68,.5); color: #fca5a5; }
  `;
  document.head.appendChild(styleEl);

  // --- Ultra-Compact 1-Line Multi-Account Bar ---
  const bar = document.createElement("div");
  bar.id = "hsa-mini-bar";
  bar.innerHTML = `
    <span class="dot" id="hsa-dot"></span>
    <span class="prof" id="hsa-prof" title="Bấm để đổi mã tài khoản (acc1, acc2, acc3...)">${profileId}</span>
    <span class="info" id="hsa-info">Đang nối bot...</span>
    <span class="clk" id="hsa-clk" title="Double-click để đổi URL bot">--:--:--</span>
    <button id="hsa-btn-go" class="go" style="display:none;">🚀 Ca 2</button>
    <button id="hsa-btn-skip" class="skip" title="Báo hết & đổi ca khác">❌</button>
    <button id="hsa-btn-pause" title="Tạm dừng / Chạy tiếp">⏸</button>
  `;
  document.body.appendChild(bar);

  function setInfo(txt) {
    const el = document.getElementById("hsa-info");
    if (el) {
      el.textContent = txt;
      el.title = txt;
    }
  }

  document.getElementById("hsa-prof").addEventListener("click", () => {
    const next = window.prompt(
      "Nhập mã tài khoản cho cửa sổ trình duyệt này (VD: acc1, acc2, acc3...):\n(Mỗi Chrome Profile lưu riêng 1 mã!)",
      profileId
    );
    if (next && next.trim()) {
      profileId = next.trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "") || "acc1";
      GM_setValue("hsa_bot_profile_id", profileId);
      document.getElementById("hsa-prof").textContent = profileId;
      lastReportedFullKey = "";
      lastRegisteredKey = "";
      lastSyncedSig = "";
      lastHighlightedConfirm = false;
      pollBotTarget();
    }
  });

  document.getElementById("hsa-btn-pause").addEventListener("click", () => {
    paused = !paused;
    document.getElementById("hsa-btn-pause").textContent = paused ? "▶" : "⏸";
    renderBar();
    if (!paused) scheduleDomAssist();
  });

  document.getElementById("hsa-btn-go").addEventListener("click", () => {
    window.location.href = "https://id.hsa.edu.vn/dang-ky-thi";
  });

  document.getElementById("hsa-btn-skip").addEventListener("click", () => {
    if (currentTarget) {
      reportSlotStatus(currentTarget.slot_key, currentTarget.slot_code, "full", "user_skip");
    }
  });

  document.getElementById("hsa-clk").addEventListener("dblclick", () => {
    const next = window.prompt("URL Dashboard Bot local:", apiBase);
    if (next && next.trim()) {
      apiBase = next.trim().replace(/\/+$/, "");
      GM_setValue("hsa_bot_api_base", apiBase);
      pollBotTarget();
    }
  });

  function checkSessionHealth() {
    const hasCsrf = document.cookie.split(";").some((c) => c.trim().startsWith("hsa_csrf="));
    if (hasCsrf) {
      wasLoggedIn = true;
      if (!accountMismatch) bar.classList.remove("session-drop");
      if (Date.now() - webIdentity.checkedAt > 30000) {
        refreshWebIdentity();
      }
    } else if (wasLoggedIn) {
      webIdentity = { email: "", candidateCode: "", isReadyToRegister: null, checkedAt: 0 };
      accountMismatch = false;
      bar.classList.add("session-drop");
      if (Date.now() - lastDropBeepAt > 12000) {
        lastDropBeepAt = Date.now();
        playAlertBeep(520, 380);
      }
    }
    return hasCsrf;
  }

  let identityFetchInFlight = false;
  async function refreshWebIdentity() {
    if (identityFetchInFlight) return;
    identityFetchInFlight = true;
    try {
      const resp = await fetch("https://api.hsa.edu.vn/v1/me/bootstrap", {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      if (resp.ok) {
        const data = await resp.json();
        const acc = (data && data.account) || {};
        const prof = (data && data.profile) || {};
        webIdentity = {
          email: norm(acc.identity || ""),
          candidateCode: String(acc.candidateCode || "").trim(),
          isReadyToRegister: typeof prof.isReadyToRegister === "boolean" ? prof.isReadyToRegister : null,
          checkedAt: Date.now(),
        };
      } else {
        webIdentity.checkedAt = Date.now();
      }
    } catch (_) {
      webIdentity.checkedAt = Date.now();
    } finally {
      identityFetchInFlight = false;
      evaluateAccountOwnership();
      renderBar();
    }
  }

  function evaluateAccountOwnership() {
    const expected = norm((botData && botData.expected_email) || "");
    if (!expected || !webIdentity.email) {
      accountMismatch = false;
      return true;
    }
    const ok = webIdentity.email === expected;
    accountMismatch = !ok;
    if (accountMismatch) {
      bar.classList.add("session-drop");
      clearHighlights();
      if (Date.now() - lastMismatchBeepAt > 15000) {
        lastMismatchBeepAt = Date.now();
        playAlertBeep(440, 420);
      }
    } else if (wasLoggedIn) {
      bar.classList.remove("session-drop");
    }
    return ok;
  }

  function renderBar() {
    const dot = document.getElementById("hsa-dot");
    const goBtn = document.getElementById("hsa-btn-go");
    const profEl = document.getElementById("hsa-prof");
    const hasCsrf = checkSessionHealth();
    evaluateAccountOwnership();
    dot.classList.toggle("ok", botConnected && hasCsrf && !accountMismatch);
    if (profEl) profEl.textContent = (botData && botData.profile_label) ? botData.profile_label : profileId;

    if (!botConnected) {
      goBtn.style.display = "none";
      setInfo("Bot local offline");
      return;
    }
    if (!hasCsrf) {
      goBtn.style.display = "none";
      setInfo(wasLoggedIn ? "🚨 RỚT PHIÊN! Đăng nhập lại ngay!" : "🔴 Chưa đăng nhập HSA!");
      return;
    }
    if (accountMismatch) {
      goBtn.style.display = "none";
      setInfo(`⛔ NHẦM ACC! Web: ${webIdentity.email} ≠ ${profileId} (${botData.expected_email})`);
      return;
    }
    if (webIdentity.isReadyToRegister === false) {
      goBtn.style.display = "none";
      setInfo("⚠️ Hồ sơ chưa đủ ĐK (cần hoàn thiện hồ sơ / XMSĐT)!");
      return;
    }
    if (paused) {
      setInfo("⏸ Đã tạm dừng tự chọn");
      return;
    }

    const attNum = (botData && botData.attempt_number) || 1;
    const maxAtt = (botData && botData.max_attempts) || 2;
    const doneAll = Boolean(botData && botData.completed_all_attempts);
    const onRegPage = window.location.pathname.startsWith("/dang-ky-thi");

    if (doneAll) {
      goBtn.style.display = "none";
      setInfo(`🎉 Xong đủ ${maxAtt}/${maxAtt} ca!`);
      return;
    }

    goBtn.style.display = (!onRegPage && currentTarget) ? "inline-block" : "none";
    if (currentTarget) {
      goBtn.textContent = `🚀 Ca ${attNum}/${maxAtt}`;
      setInfo(`Ca ${attNum}/${maxAtt}: ${currentTarget.batch_name} · ${currentTarget.location_name} (${currentTarget.slot_name})`);
    } else {
      setInfo(`Ca ${attNum}/${maxAtt}: Đang chờ ca trống...`);
    }
  }

  async function pollBotTarget() {
    try {
      const data = await apiRequest("GET", `/api/userscript/target?profile=${encodeURIComponent(profileId)}`);
      botConnected = true;
      botData = data;
      const prevKey = currentTarget ? currentTarget.slot_key : "";
      currentTarget = data.target || null;
      if (currentTarget && currentTarget.slot_key !== prevKey) {
        lastReportedFullKey = "";
        lastHighlightedConfirm = false;
        if (window.location.pathname.startsWith("/dang-ky-thi")) {
          window.dispatchEvent(new Event("focus"));
        }
        scheduleDomAssist();
      }
      renderBar();
    } catch (_) {
      botConnected = false;
      renderBar();
    }
  }

  async function reportSlotStatus(slotKey, slotCode, status, reason, extra = {}) {
    if (status === "full" && slotKey && slotKey === lastReportedFullKey) return;
    if (status === "full" && slotKey) lastReportedFullKey = slotKey;
    if (status === "registered") {
      const regToken = slotCode || slotKey || String(Date.now());
      if (regToken === lastRegisteredKey) return;
      lastRegisteredKey = regToken;
    }
    try {
      const res = await apiRequest("POST", "/api/userscript/report", {
        profile_id: profileId,
        slot_key: slotKey || "",
        slot_code: slotCode || "",
        batch_name: extra.batch_name || (currentTarget ? currentTarget.batch_name : ""),
        exam_date: extra.exam_date || (currentTarget ? currentTarget.exam_date : ""),
        location_name: extra.location_name || (currentTarget ? currentTarget.location_name : ""),
        slot_name: extra.slot_name || (currentTarget ? currentTarget.slot_name : ""),
        payment_deadline: extra.payment_deadline || "",
        status,
        reason,
        cooldown_seconds: 90,
      });
      botData = res;
      currentTarget = res.target || null;
      lastHighlightedConfirm = false;
      renderBar();
      if (status === "full") scheduleDomAssist(80);
    } catch (_) {}
  }

  async function syncFromRegistrationListPage() {
    if (!window.location.pathname.startsWith("/danh-sach-dang-ky") || !botConnected) return;
    const cards = Array.from(document.querySelectorAll("[data-slot-code]"));
    if (!cards.length) return;

    const activeItems = [];
    for (const card of cards) {
      const code = (card.getAttribute("data-slot-code") || "").trim();
      const txt = norm(card.textContent);
      if (txt.includes("đã hủy") || txt.includes("đã huỷ") || txt.includes("hết hạn")) continue;
      const dm = String(card.textContent || "").match(/\b(\d{2}\/\d{2}\/\d{4})\b/);
      activeItems.push({ slot_code: code, exam_date: dm ? dm[1] : "" });
    }
    const sig = activeItems.map((x) => `${x.slot_code}:${x.exam_date}`).join("|");
    if (sig === lastSyncedSig) return;
    lastSyncedSig = sig;
    try {
      const res = await apiRequest("POST", "/api/userscript/sync-attempts", {
        profile_id: profileId,
        items: activeItems,
      });
      botData = res;
      currentTarget = res.target || null;
      renderBar();
    } catch (_) {}
  }

  function parseMotModal(modalEl) {
    const rows = Array.from(modalEl.querySelectorAll(".ant-descriptions-row"));
    const info = { slot_code: "", location_name: "", exam_date: "", payment_deadline: "" };
    for (const row of rows) {
      const label = norm((row.querySelector(".ant-descriptions-item-label") || {}).textContent);
      const val = String((row.querySelector(".ant-descriptions-item-content") || {}).textContent || "").trim();
      if (label.includes("ca thi")) info.slot_code = val;
      else if (label.includes("điểm thi")) info.location_name = val;
      else if (label.includes("giờ thi")) {
        const dm = val.match(/\b(\d{2}\/\d{2}\/\d{4})\b/);
        if (dm) info.exam_date = dm[1];
      } else if (label.includes("hạn")) {
        info.payment_deadline = val;
      }
    }
    return info;
  }

  function clearHighlights() {
    document.querySelectorAll(".hsa-bot-highlight, .hsa-bot-highlight-full, .hsa-bot-confirm-ring").forEach((el) => {
      el.classList.remove("hsa-bot-highlight", "hsa-bot-highlight-full", "hsa-bot-confirm-ring");
    });
  }

  function findButtonByText(container, exactLower) {
    return Array.from(container.querySelectorAll("button")).find((b) => norm(b.textContent) === exactLower) || null;
  }

  function findChangeButton(labelContains) {
    return Array.from(document.querySelectorAll("button")).find((b) => textIncludes(b.textContent, labelContains)) || null;
  }

  function checkCollapsedMismatchAndBacktrack(target) {
    const panels = Array.from(document.querySelectorAll(".ant-collapse-item"));
    const now = Date.now();
    for (const panel of panels) {
      // Stop at the currently active step: in yot(), U(xs.BATCH) keeps downstream steps
      // (location/slot) collapsed with stale summaries until F() selects the new step.
      // Only backtrack to panels strictly BEFORE the active step (or any panel when at CONFIRM).
      if (panel.classList.contains("ant-collapse-item-active")) break;
      if (panel.classList.contains("hidden")) continue;
      const header = panel.querySelector(".ant-collapse-header");
      if (!header) continue;
      const hTxt = norm(header.textContent);
      // Only check panels that have already been chosen (have a "Thay đổi ..." button)
      const chgBtn = Array.from(panel.querySelectorAll("button")).find((b) => textIncludes(b.textContent, "thay đổi"));
      if (!chgBtn) continue;

      if (hTxt.includes("kỳ thi") && target.period_name && !textIncludes(hTxt, stripParenCode(target.period_name))) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
          lastActionAt = now;
          chgBtn.click();
          scheduleDomAssist(85);
        }
        return true;
      }
      if (hTxt.includes("đợt thi") && target.batch_name && !textIncludes(hTxt, target.batch_name)) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
          lastActionAt = now;
          chgBtn.click();
          scheduleDomAssist(85);
        }
        return true;
      }
      if (hTxt.includes("địa điểm") && target.location_name && !textIncludes(hTxt, target.location_name)) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
          lastActionAt = now;
          chgBtn.click();
          scheduleDomAssist(85);
        }
        return true;
      }
      if (hTxt.includes("ca thi") && target.slot_name) {
        const slotMatches = textIncludes(hTxt, target.slot_name) && (!target.exam_date || textIncludes(hTxt, target.exam_date));
        if (!slotMatches) {
          if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
            lastActionAt = now;
            chgBtn.click();
            scheduleDomAssist(85);
          }
          return true;
        }
      }
    }
    return false;
  }

  function isLoadingIn(container) {
    const txt = norm(container.textContent);
    return txt.includes("đang tải danh sách") || Boolean(container.querySelector(".ant-spin-spinning"));
  }

  function detectActiveStep(panel) {
    const header = panel.querySelector(".ant-collapse-header");
    const hTxt = norm(header ? header.textContent : panel.textContent);
    if (hTxt.includes("kỳ thi")) return "PERIOD";
    if (hTxt.includes("đợt thi")) return "BATCH";
    if (hTxt.includes("địa điểm")) return "LOCATION";
    if (hTxt.includes("ca thi")) return "SLOT";
    return "UNKNOWN";
  }

  function matchCardForStep(step, cards, target) {
    const pName = norm(stripParenCode(target.period_name));
    const bName = norm(target.batch_name);
    const lName = norm(target.location_name);
    const sCode = norm(target.slot_code);
    const sName = norm(target.slot_name);
    const sDate = norm(target.exam_date);

    if (step === "SLOT" && sCode) {
      const byAttr = cards.find((c) => norm(c.getAttribute("data-slot-code")) === sCode);
      if (byAttr) return byAttr;
    }
    for (const card of cards) {
      const titleEl = card.querySelector("strong");
      const titleTxt = norm(titleEl ? titleEl.textContent : "");
      if (step === "PERIOD" && pName && titleTxt === pName) return card;
      if (step === "BATCH" && bName && titleTxt === bName) return card;
      if (step === "LOCATION" && lName && titleTxt === lName) return card;
    }
    for (const card of cards) {
      const txt = norm(card.textContent);
      if (step === "PERIOD" && pName && textIncludes(txt, pName)) return card;
      if (step === "BATCH" && bName && textIncludes(txt, bName)) return card;
      if (step === "LOCATION" && lName && textIncludes(txt, lName)) return card;
      if (step === "SLOT") {
        if (sCode && textIncludes(txt, sCode)) return card;
        if (sName && textIncludes(txt, sName) && (!sDate || textIncludes(txt, sDate))) return card;
      }
    }
    return null;
  }

  function checkGlobalAlerts() {
    const payNowBtn = document.querySelector('[data-testid="pay-now"]');
    if (payNowBtn) {
      const modal = payNowBtn.closest(".ant-modal-content") || payNowBtn.closest('[role="dialog"]');
      if (modal) {
        const parsed = parseMotModal(modal);
        // Highlight "Để sau" on Attempt 1 so user doesn't trigger payThenLogout before booking Attempt 2!
        if (botData && botData.attempt_number === 1) {
          const laterBtn = findButtonByText(modal, "để sau");
          if (laterBtn) laterBtn.classList.add("hsa-bot-confirm-ring");
        }
        // Strictly use parsed.slot_code from modal table — NEVER fall back to currentTarget (prevents 0/2 -> 2/2 double-count!)
        if (parsed.slot_code) {
          reportSlotStatus(
            currentTarget && norm(currentTarget.slot_code) === norm(parsed.slot_code) ? currentTarget.slot_key : "",
            parsed.slot_code,
            "registered",
            "web_mot_modal",
            parsed
          );
        }
        return true;
      }
    }

    // Strictly query error alerts only (NEVER .ant-alert-warning: yot()'s static "Lưu ý"
    // warning banner always contains "cách nhau tối thiểu 28 ngày"!).
    const alerts = document.querySelectorAll(".ant-alert-error, .ant-message-error");
    const now = Date.now();
    for (const el of alerts) {
      const txt = String(el.textContent || "");
      const isFull = txt.includes("Ca thi đã hết chỗ") || txt.includes("Ca thi này đã hết chỗ");
      const isTooClose = txt.includes("Ngày thi này quá gần") || txt.includes("cách nhau tối thiểu 28 ngày");
      const isNotOpen = txt.includes("Ca thi này hiện chưa mở đăng ký");
      if (isFull || isTooClose || isNotOpen) {
        const m = txt.match(/\(([^)]+)\)/);
        const code = m ? m[1].trim() : (currentTarget ? currentTarget.slot_code : "");
        const key = currentTarget && (!code || norm(currentTarget.slot_code) === norm(code))
          ? currentTarget.slot_key
          : "";
        const reason = isTooClose ? "web_date_too_close" : (isNotOpen ? "web_slot_not_open" : "web_slot_full");
        // Report full only for the offending slot (deduped) — DO NOT block DOM navigation while alert stays mounted!
        if (code && (!currentTarget || norm(currentTarget.slot_code) === norm(code))) {
          reportSlotStatus(key, code, "full", reason);
        }
        const pickOther =
          findButtonByText(document, "chọn ca thi khác") ||
          findButtonByText(document, "chọn ngày thi khác") ||
          findButtonByText(document, "chọn ca khác");
        if (pickOther && !pickOther.disabled && now - lastActionAt >= CLICK_COOLDOWN_MS) {
          lastActionAt = now;
          pickOther.click();
          scheduleDomAssist(85);
          return true;
        }
        // Alert M in yot() stays mounted on xs.SLOT until a new slot is chosen -> keep navigating!
      }
    }

    // Auto-click "Thử lại" on transient 503/429 error alerts (rate-limited every 1.8s)
    const retryBtn = findButtonByText(document, "thử lại");
    if (retryBtn && !retryBtn.disabled && now - lastRetryBtnAt >= 1800) {
      lastRetryBtnAt = now;
      retryBtn.click();
      scheduleDomAssist(250);
      return true;
    }
    return false;
  }

  function inspectAndAssistDom() {
    checkSessionHealth();
    if (!evaluateAccountOwnership()) {
      clearHighlights();
      renderBar();
      return;
    }
    if (window.location.pathname.startsWith("/danh-sach-dang-ky")) {
      syncFromRegistrationListPage();
      return;
    }
    if (!window.location.pathname.startsWith("/dang-ky-thi")) return;
    if (checkGlobalAlerts()) return;
    if (paused) return;

    if (!currentTarget) {
      clearHighlights();
      return;
    }

    // Always verify collapsed earlier steps still match currentTarget (even if already at confirm button!)
    if (checkCollapsedMismatchAndBacktrack(currentTarget)) {
      lastHighlightedConfirm = false;
      return;
    }

    // Final step: scroll & focus "Xác nhận và đăng ký" and STOP so the user clicks confirm!
    const confirmBtn = findButtonByText(document, "xác nhận và đăng ký");
    if (confirmBtn) {
      if (!lastHighlightedConfirm) {
        clearHighlights();
        confirmBtn.classList.add("hsa-bot-confirm-ring");
        confirmBtn.scrollIntoView({ behavior: "auto", block: "center" });
        lastHighlightedConfirm = true;
      }
      setInfo("✅ Sẵn sàng — Bấm 'Xác nhận và đăng ký'!");
      return;
    }
    lastHighlightedConfirm = false;

    const activePanel = document.querySelector(".ant-collapse-item-active");
    if (!activePanel || isLoadingIn(activePanel)) return;

    const step = detectActiveStep(activePanel);
    const cards = Array.from(activePanel.querySelectorAll('[role="button"]'));
    if (!cards.length) return;

    const matched = matchCardForStep(step, cards, currentTarget);
    const now = Date.now();

    if (!matched) {
      if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
        if (step === "SLOT") {
          const chgLoc = findChangeButton("thay đổi địa điểm");
          if (chgLoc) { lastActionAt = now; chgLoc.click(); scheduleDomAssist(85); return; }
        } else if (step === "LOCATION") {
          const chgBatch = findChangeButton("thay đổi đợt");
          if (chgBatch) { lastActionAt = now; chgBatch.click(); scheduleDomAssist(85); return; }
        } else if (step === "BATCH") {
          const chgPeriod = findChangeButton("thay đổi kỳ");
          if (chgPeriod) { lastActionAt = now; chgPeriod.click(); scheduleDomAssist(85); return; }
        }
      }
      return;
    }

    const disabled =
      matched.getAttribute("aria-disabled") === "true" ||
      matched.hasAttribute("disabled");
    const cardTxt = norm(matched.textContent);
    const looksFull =
      disabled ||
      ((step === "SLOT" || step === "LOCATION") &&
        (cardTxt.includes("hết chỗ") || cardTxt.includes("đóng đăng ký")));

    clearHighlights();
    matched.classList.add(looksFull ? "hsa-bot-highlight-full" : "hsa-bot-highlight");
    matched.scrollIntoView({ behavior: "auto", block: "center" });

    if (looksFull && (step === "SLOT" || step === "LOCATION")) {
      reportSlotStatus(currentTarget.slot_key, currentTarget.slot_code, "full", `web_${step.toLowerCase()}_full`);
      return;
    }

    if (now - lastActionAt < CLICK_COOLDOWN_MS) return;

    const isPressed = matched.getAttribute("aria-pressed") === "true";
    if (!isPressed && !disabled) {
      lastActionAt = now;
      matched.click();
      scheduleDomAssist(85);
      return;
    }

    const nextBtn = findButtonByText(activePanel, "tiếp theo");
    if (nextBtn && !nextBtn.disabled) {
      lastActionAt = now;
      nextBtn.click();
      scheduleDomAssist(85);
    }
  }

  function scheduleDomAssist(delayMs = 80) {
    if (domDebounceTimer) clearTimeout(domDebounceTimer);
    domDebounceTimer = setTimeout(() => {
      domDebounceTimer = null;
      inspectAndAssistDom();
    }, delayMs);
  }

  const observer = new MutationObserver(() => scheduleDomAssist());
  observer.observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["aria-pressed", "aria-disabled", "class"],
  });

  setInterval(() => {
    const clk = document.getElementById("hsa-clk");
    if (clk) clk.textContent = fmtServerClock();
    if (!lastZeroHourRefreshed && window.location.pathname.startsWith("/dang-ky-thi")) {
      const vn = getServerDateVN();
      if (
        vn.getUTCFullYear() === 2027 &&
        vn.getUTCMonth() === 0 &&
        vn.getUTCDate() === 24 &&
        vn.getUTCHours() === 8 &&
        vn.getUTCMinutes() === 0 &&
        vn.getUTCSeconds() >= 1 &&
        vn.getUTCSeconds() <= 5
      ) {
        lastZeroHourRefreshed = true;
        window.location.reload();
      }
    }
  }, 250);

  pollBotTarget();
  setInterval(pollBotTarget, POLL_MS);
  setInterval(inspectAndAssistDom, DOM_FALLBACK_MS);
})();
