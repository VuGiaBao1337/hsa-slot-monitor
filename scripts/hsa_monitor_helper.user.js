// ==UserScript==
// @name         HSA Exam Slot Monitor Helper
// @namespace    https://id.hsa.edu.vn/
// @version      3.0.0
// @description  Trợ lý Local-First (Tự chủ 0ms, không cần bot Python lúc mở cổng) + Hybrid Bot cho id.hsa.edu.vn (+ mock local 127.0.0.1:8080): đọc trực tiếp JSON /periods & /availability từ trình duyệt, tự xếp hạng cặp đợt 703+705 / 702+704 & 12 điểm Hà Nội trong <1ms, hồi phục 502/504 HTML bằng offline→online reconnect, bắt ERR_NETWORK & tự đồng bộ Ca 1 khi dính 409, phân biệt 401 refresh vs SESSION_REVOKED, 🤖 AUTO nối mạch Ca 1 → Ca 2 → VietQR.
// @match        https://id.hsa.edu.vn/*
// @match        http://127.0.0.1:8080/*
// @match        http://localhost:8080/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        unsafeWindow
// @connect      127.0.0.1
// @connect      localhost
// @run-at       document-start
// ==/UserScript==

(function () {
  "use strict";

  const PAGE_WIN = typeof unsafeWindow !== "undefined" ? unsafeWindow : window;
  if (PAGE_WIN.__hsaHelperMounted) return;
  PAGE_WIN.__hsaHelperMounted = true;
  const IS_LOCAL_MOCK = /^(127\.0\.0\.1|localhost)$/i.test(window.location.hostname);
  const DEFAULT_API_BASE = IS_LOCAL_MOCK ? window.location.origin : "http://127.0.0.1:8000";
  const API_BASE_KEY = IS_LOCAL_MOCK ? "hsa_bot_api_base_local" : "hsa_bot_api_base";

  const POLL_MS = 1500;
  const DOM_FALLBACK_MS = 350;
  const CLICK_COOLDOWN_MS = 20;

  const DEFAULT_LOCAL_CONFIG = {
    targetPairs: ["703+705", "702+704"],
    batches: ["703", "705"],
    locations: [
      "xuân thủy", "giao thông", "lao động", "tự nhiên",
      "kinh tế quốc dân", "thăng long", "tài nguyên", "lĩnh nam",
      "phenikaa", "đại nam", "hòa lạc",
    ],
    shifts: ["chiều - thứ bảy", "chiều", "sáng - chủ nhật", "sáng"],
    maxAttempts: 2,
    minDaysBetween: 28,
    expectedEmail: "",
  };

  function loadLocalConfig() {
    try {
      const raw = GM_getValue("hsa_local_filter_v3", "");
      if (raw) {
        const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
        if (parsed && typeof parsed === "object") {
          return {
            targetPairs: Array.isArray(parsed.targetPairs) ? parsed.targetPairs : [...DEFAULT_LOCAL_CONFIG.targetPairs],
            batches: Array.isArray(parsed.batches) ? parsed.batches : [...DEFAULT_LOCAL_CONFIG.batches],
            locations: Array.isArray(parsed.locations) ? parsed.locations : [...DEFAULT_LOCAL_CONFIG.locations],
            shifts: Array.isArray(parsed.shifts) ? parsed.shifts : [...DEFAULT_LOCAL_CONFIG.shifts],
            maxAttempts: Math.max(1, Number(parsed.maxAttempts) || 2),
            minDaysBetween: Math.max(0, Number(parsed.minDaysBetween ?? 28)),
            expectedEmail: String(parsed.expectedEmail || "").trim(),
          };
        }
      }
    } catch (_) {}
    return {
      targetPairs: [...DEFAULT_LOCAL_CONFIG.targetPairs],
      batches: [...DEFAULT_LOCAL_CONFIG.batches],
      locations: [...DEFAULT_LOCAL_CONFIG.locations],
      shifts: [...DEFAULT_LOCAL_CONFIG.shifts],
      maxAttempts: DEFAULT_LOCAL_CONFIG.maxAttempts,
      minDaysBetween: DEFAULT_LOCAL_CONFIG.minDaysBetween,
      expectedEmail: DEFAULT_LOCAL_CONFIG.expectedEmail,
    };
  }

  function saveLocalConfig(cfg) {
    localConfig = cfg;
    try { GM_setValue("hsa_local_filter_v3", JSON.stringify(cfg)); } catch (_) {}
  }

  let runMode = GM_getValue("hsa_run_mode_v3", "local") === "hybrid" ? "hybrid" : "local";
  let localConfig = loadLocalConfig();
  let uiMounted = false;
  let cfgOpen = false;

  let apiBase = (GM_getValue(API_BASE_KEY, DEFAULT_API_BASE) || DEFAULT_API_BASE).replace(/\/+$/, "");
  let profileId = (GM_getValue("hsa_bot_profile_id", "acc1") || "acc1").trim().toLowerCase();
  let autoConfirm = GM_getValue("hsa_bot_auto_confirm_v2", true) !== false;
  let simStarted = !IS_LOCAL_MOCK; // On local mock, waits until user clicks ▶ Start in ⚙️ Sim settings
  let paused = false;
  let pausedReason = "";

  let botConnected = false;
  let botData = null;
  let localPlan = null;
  let observedPeriods = [];          // raw items[] from GET /v1/exam/periods
  let sawPeriodsRequest = false;
  let observedAvailByBatch = new Map(); // batchId -> { locations: [...], fetchedAt }
  let localClockSkewMs = 0;          // serverTime - Date.now() from GET /v1/exam/periods
  let hasLocalClockSkew = false;
  let lastSeedAvailFetchAt = new Map(); // batchId -> tsMs (fallback hydrate if mounted late)
  let currentTarget = null;
  let lastActionAt = 0;
  let lastAutoConfirmAt = 0;
  let lastAutoConfirmedKey = "";
  let lastAutoNavAt = 0;
  let lastRefreshAttemptAt = 0;
  let lastFocusRefetchAt = 0;
  let staleOpenSince = 0;
  let lastRetryBtnAt = 0;
  let retryBackoffMs = 1800;
  let retryNotBefore = 0;
  let lastReportedFullKey = "";
  let lastRegisteredKey = "";
  let lastSyncedSig = "";
  let domDebounceTimer = null;
  let lastHighlightedConfirm = false;
  let triggeredOpenWindows = new Set();
  let dynamicOpenTimesMs = []; // registerOpenAt timestamps from /v1/exam/periods
  let knownActiveRegs = [];    // from /v1/exam/registrations/me or DOM
  let wasLoggedIn = false;
  let sessionExpired401 = false;
  let lastDropBeepAt = 0;
  let webIdentity = {
    email: "",
    fullName: "",
    candidateCode: "",
    isReadyToRegister: null,
    phoneVerified: null,
    hasAllPhotos: null,
    faceBlocking: null,
    blockingSections: [],
    checkedAt: 0,
  };
  let accountMismatch = false;
  let lastMismatchBeepAt = 0;
  let titleBlinkTimer = null;
  let originalDocTitle = document.title || "HSA";
  let preflightOpen = false;

  function hsaApiUrl(path) {
    return IS_LOCAL_MOCK ? path : `https://api.hsa.edu.vn${path}`;
  }

  function navigateSpa(targetPath) {
    if (window.location.pathname === targetPath) return;
    // Prefer existing React Router <a> link -> <20ms SPA navigation, keeps all React Query caches!
    const links = Array.from(document.querySelectorAll(`a[href="${targetPath}"]`));
    const visibleLink = links.find((a) => a.offsetParent !== null) || links[0];
    if (visibleLink) {
      visibleLink.click();
      scheduleDomAssist(40);
      return;
    }
    window.location.href = targetPath;
  }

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

  let bar = null;
  let preflightPop = null;
  let cfgPop = null;
  let localSkippedUntil = new Map(); // norm(slot_code) -> expireTsMs
  let localFullLocUntil = new Map(); // norm(batch|location) -> expireTsMs (when entire location card is FULL!)
  let reportSeq = 0;

  function locKeyOf(slot) {
    return slot ? `${norm(slot.batch_name)}|${norm(slot.location_name)}` : "";
  }

  function isLocallySkipped(slot) {
    if (!slot) return false;
    const now = Date.now();
    const code = norm(slot.slot_code);
    if (code) {
      const until = localSkippedUntil.get(code) || 0;
      if (until > now) return true;
      if (until) localSkippedUntil.delete(code);
    }
    const lk = locKeyOf(slot);
    if (lk && lk !== "|") {
      const lUntil = localFullLocUntil.get(lk) || 0;
      if (lUntil > now) return true;
      if (lUntil) localFullLocUntil.delete(lk);
    }
    return false;
  }

  function pickNonSkippedTarget(data) {
    if (!data) return null;
    if (data.target && !isLocallySkipped(data.target)) return data.target;
    if (Array.isArray(data.alternatives)) {
      const alt = data.alternatives.find((a) => a && !isLocallySkipped(a));
      if (alt) return alt;
    }
    return null;
  }

  function getServerNowMs() {
    if (hasLocalClockSkew) return Date.now() + localClockSkewMs;
    const skew = (botData && typeof botData.clock_skew_ms === "number") ? botData.clock_skew_ms : 0;
    return Date.now() + skew;
  }

  function isUsingLocalEngine() {
    return runMode === "local" || !botConnected;
  }

  function extractBatchCode(raw) {
    const s = String(raw || "").trim().toUpperCase().replace(/^HSA/, "");
    const m = s.match(/(?:^|\D)(\d{3})(?:\D|$)/);
    return m ? m[1] : s;
  }

  function parsePairsList(pairList) {
    const out = [];
    for (const raw of (pairList || [])) {
      const parts = String(raw || "")
        .split(/[+,/\-\s]+/)
        .map((x) => extractBatchCode(x))
        .filter(Boolean);
      if (parts.length === 2) out.push([parts[0], parts[1]]);
    }
    return out;
  }

  function computeLocalPlan() {
    const cfg = localConfig || DEFAULT_LOCAL_CONFIG;
    const active = (knownActiveRegs || []).filter((r) => r && r.slot_code);
    const firstPeriod = observedPeriods[0] || null;
    const maxAtt = Math.max(1, Number((firstPeriod && firstPeriod.maxRegistrationsPerAccount) || cfg.maxAttempts || 2));
    const minDays = Math.max(0, Number((firstPeriod && firstPeriod.minDaysBetweenExams) ?? cfg.minDaysBetween ?? 28));
    const doneAll = active.length >= maxAtt;
    const attNum = Math.min(active.length + 1, maxAtt);

    const base = {
      source: "local",
      profile_id: profileId,
      profile_label: profileId,
      expected_email: cfg.expectedEmail || "",
      clock_skew_ms: hasLocalClockSkew ? localClockSkewMs : 0,
      attempt_number: attNum,
      max_attempts: maxAtt,
      completed_all_attempts: doneAll,
      target: null,
      alternatives: [],
    };
    if (doneAll || !observedPeriods.length) return base;

    const pairs = parsePairsList(cfg.targetPairs);
    const allowedBatches = (cfg.batches || []).map(extractBatchCode).filter(Boolean);
    const locNeedles = (cfg.locations || []).map((x) => normLoose(x)).filter(Boolean);
    const shiftNeedles = (cfg.shifts || []).map((x) => normLoose(x)).filter(Boolean);

    const activeCodes = new Set(active.map((r) => norm(r.slot_code)));
    const activeBatches = active.map((r) => extractBatchCode(r.batch_code || r.batch_name || r.slot_code)).filter(Boolean);
    const activeDatesMs = active.map((r) => parseDDMMYYYY(r.exam_date || isoToDDMMYYYY(r.eventAt))).filter(Boolean);

    const partnerBatches = [];
    if (activeBatches.length && pairs.length) {
      const b1 = activeBatches[0];
      for (const [a, b] of pairs) {
        if (a === b1 && !partnerBatches.includes(b)) partnerBatches.push(b);
        else if (b === b1 && !partnerBatches.includes(a)) partnerBatches.push(a);
      }
    }

    const pairBatchOrder = [];
    for (const [a, b] of pairs) {
      if (!pairBatchOrder.includes(a)) pairBatchOrder.push(a);
      if (!pairBatchOrder.includes(b)) pairBatchOrder.push(b);
    }

    const serverNow = getServerNowMs();
    const scoredSlots = [];
    const unloadedBatches = [];

    for (const p of observedPeriods) {
      for (const b of (p.batches || [])) {
        const bStatus = String(b.status || "").toUpperCase();
        const openMs = Date.parse(b.registerOpenAt || "");
        const closeMs = Date.parse(b.registerCloseAt || "");
        const withinWindow =
          (!Number.isFinite(openMs) || serverNow >= openMs - 50) &&
          (!Number.isFinite(closeMs) || serverNow <= closeMs);
        const batchOpen =
          (bStatus === "OPEN" && withinWindow) ||
          (bStatus === "NOT_OPEN" && Number.isFinite(openMs) && serverNow >= openMs - 50 && withinWindow);
        if (!batchOpen) continue;

        const bcode = extractBatchCode(b.code || b.name);
        let batchRank = -1;
        if (partnerBatches.length) {
          if (partnerBatches.includes(bcode)) batchRank = partnerBatches.indexOf(bcode);
          else if (allowedBatches.includes(bcode)) batchRank = 10 + allowedBatches.indexOf(bcode);
          else continue;
        } else if (allowedBatches.length) {
          if (allowedBatches.includes(bcode)) batchRank = allowedBatches.indexOf(bcode);
          else if (pairBatchOrder.includes(bcode)) batchRank = 10 + pairBatchOrder.indexOf(bcode);
          else continue;
        } else if (pairBatchOrder.length) {
          if (pairBatchOrder.includes(bcode)) batchRank = pairBatchOrder.indexOf(bcode);
          else continue;
        } else {
          batchRank = 0;
        }

        const cachedAvail = observedAvailByBatch.get(b.id);
        if (!cachedAvail) {
          unloadedBatches.push({ batchRank, bcode, period: p, batch: b });
          continue;
        }

        for (const loc of (cachedAvail.locations || [])) {
          const locHay = normLoose(`${loc.name || ""} ${loc.addressLine || ""}`);
          let locRank = 0;
          if (locNeedles.length) {
            locRank = locNeedles.findIndex((needle) => locHay.includes(needle));
            if (locRank === -1) continue;
          }

          for (const slot of (loc.slots || [])) {
            const sStatus = String(slot.status || "").toUpperCase();
            if (sStatus !== "OPEN" || slot.hasSeats === false) continue;
            const sCode = String(slot.code || "").trim();
            if (!sCode || activeCodes.has(norm(sCode))) continue;

            const examDate = isoToDDMMYYYY(slot.eventAt);
            const sDayMs = parseDDMMYYYY(examDate);
            if (sDayMs && activeDatesMs.length) {
              const tooClose = activeDatesMs.some((ad) => Math.round(Math.abs(sDayMs - ad) / 86400000) < minDays);
              if (tooClose) continue;
            }

            const shiftHay = normLoose(slot.name || "");
            let shiftRank = 0;
            if (shiftNeedles.length) {
              shiftRank = shiftNeedles.findIndex((needle) => shiftHay.includes(needle));
              if (shiftRank === -1) continue;
            }

            const candidate = {
              slot_key: `${p.code || ""}:${b.code || bcode}:${loc.id || ""}:${slot.id || sCode}`,
              period_id: p.id,
              period_code: p.code || "",
              period_name: p.name || "",
              batch_id: b.id,
              batch_code: b.code || bcode,
              batch_name: b.name || "",
              location_id: loc.id || "",
              location_name: loc.name || "",
              slot_id: slot.id || "",
              slot_code: sCode,
              slot_name: slot.name || "",
              exam_date: examDate,
              eventAt: slot.eventAt || "",
            };
            if (isLocallySkipped(candidate)) continue;
            scoredSlots.push({ batchRank, locRank, shiftRank, code: sCode, candidate });
          }
        }
      }
    }

    scoredSlots.sort((a, b) =>
      (a.batchRank - b.batchRank) ||
      (a.locRank - b.locRank) ||
      (a.shiftRank - b.shiftRank) ||
      a.code.localeCompare(b.code)
    );
    unloadedBatches.sort((a, b) => (a.batchRank - b.batchRank) || a.bcode.localeCompare(b.bcode));

    const ranked = scoredSlots.map((x) => x.candidate);
    if (unloadedBatches.length && (!scoredSlots.length || unloadedBatches[0].batchRank < scoredSlots[0].batchRank)) {
      const u = unloadedBatches[0];
      base.target = {
        slot_key: `SEED:${u.batch.id}`,
        period_id: u.period.id,
        period_code: u.period.code || "",
        period_name: u.period.name || "",
        batch_id: u.batch.id,
        batch_code: u.batch.code || u.bcode,
        batch_name: u.batch.name || "",
        location_name: "",
        slot_code: "",
        slot_name: "",
        exam_date: "",
        _isBatchSeed: true,
      };
      base.alternatives = ranked.slice(0, 7);
      return base;
    }

    base.target = ranked[0] || null;
    base.alternatives = ranked.slice(1, 8);
    return base;
  }

  function recomputeLocalPlan(triggerDom = true) {
    localPlan = computeLocalPlan();
    if (!isUsingLocalEngine()) return;
    const prevKey = currentTarget ? currentTarget.slot_key : "";
    botData = localPlan;
    currentTarget = pickNonSkippedTarget(localPlan);
    if (currentTarget && currentTarget.slot_key !== prevKey) {
      lastReportedFullKey = "";
      lastHighlightedConfirm = false;
      lastAutoConfirmedKey = "";
      stopTitleBlink();
      if (triggerDom && uiMounted && simStarted) scheduleDomAssist(0);
    }
    if (uiMounted) {
      renderBar();
      renderPreflightPanel();
    }
  }

  function getServerDateVN() {
    return new Date(getServerNowMs() + 7 * 3600 * 1000);
  }

  function fmtServerClock() {
    const vn = getServerDateVN();
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(vn.getUTCHours())}:${pad(vn.getUTCMinutes())}:${pad(vn.getUTCSeconds())}`;
  }

  function isoToDDMMYYYY(iso) {
    const m = String(iso || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
  }

  function parseDDMMYYYY(str) {
    const m = String(str || "").match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (!m) return null;
    return Date.UTC(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  }

  function minGapDaysFromActiveRegs(examDateDDMMYYYY) {
    const targetMs = parseDDMMYYYY(examDateDDMMYYYY);
    if (!targetMs || !knownActiveRegs.length) return null;
    let minDays = Infinity;
    for (const r of knownActiveRegs) {
      const rMs = parseDDMMYYYY(r.exam_date || isoToDDMMYYYY(r.eventAt));
      if (!rMs) continue;
      const diff = Math.round(Math.abs(targetMs - rMs) / 86400000);
      if (diff < minDays) minDays = diff;
    }
    return Number.isFinite(minDays) ? minDays : null;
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

  function playReadyChime() {
    playAlertBeep(980, 140);
    setTimeout(() => playAlertBeep(1240, 190), 170);
  }

  function startTitleBlink(tag) {
    if (titleBlinkTimer) return;
    originalDocTitle = document.title || "HSA";
    let flip = false;
    titleBlinkTimer = setInterval(() => {
      flip = !flip;
      document.title = flip ? tag : originalDocTitle;
    }, 800);
  }

  function stopTitleBlink() {
    if (!titleBlinkTimer) return;
    clearInterval(titleBlinkTimer);
    titleBlinkTimer = null;
    document.title = originalDocTitle;
  }

  function triggerReconnectRefetch() {
    // TanStack Query (Bc) sets refetchOnReconnect:true globally (even for GET /v1/exam/periods where refetchOnWindowFocus is false!)
    // Dispatch on PAGE_WIN (unsafeWindow) so it reaches React's onlineManager even inside Tampermonkey's sandbox!
    try {
      PAGE_WIN.dispatchEvent(new Event("offline"));
      PAGE_WIN.dispatchEvent(new Event("online"));
    } catch (_) {}
    try {
      PAGE_WIN.dispatchEvent(new Event("focus"));
    } catch (_) {}
  }

  let regSyncInFlight = false;
  async function syncRegistrationsFromApi(navigateIfDone = true) {
    if (regSyncInFlight) return;
    regSyncInFlight = true;
    try {
      const resp = await fetch(hsaApiUrl("/v1/exam/registrations/me"), {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) return;
      const data = await resp.json();
      const items = (data.items || []).filter((r) => {
        const st = String(r.status || "").toUpperCase();
        return st === "PENDING_PAYMENT" || st === "PAID" || st === "COMPLETED";
      });
      knownActiveRegs = items.map((r) => ({
        slot_code: String(r.slotCode || "").trim(),
        batch_code: extractBatchCode(r.batchName || r.batchCode || r.slotCode),
        exam_date: r.examDate || isoToDDMMYYYY(r.eventAt),
        eventAt: r.eventAt || "",
        status: r.status || "",
      }));
      recomputeLocalPlan(false);
      await syncAttemptsToBot(knownActiveRegs);
      renderPreflightPanel();
      const maxAtt = (botData && botData.max_attempts) || (localConfig && localConfig.maxAttempts) || 2;
      if (knownActiveRegs.length >= maxAtt) {
        if (navigateIfDone) navigateSpa("/danh-sach-dang-ky");
      } else {
        // Attempt 1 was already committed on server (e.g. silent commit before TCP drop) -> clear stuck error & pick Ca 2!
        lastAutoConfirmedKey = "";
        lastHighlightedConfirm = false;
        const pickOther =
          findButtonByText(document, "chọn ca thi khác") ||
          findButtonByText(document, "chọn ngày thi khác") ||
          findChangeButton("thay đổi đợt") ||
          findChangeButton("thay đổi ca");
        if (pickOther && !pickOther.disabled) pickOther.click();
        scheduleDomAssist(0);
      }
    } catch (_) {
    } finally {
      regSyncInFlight = false;
    }
  }

  // --- Read-only API Observer (hook fetch & XHR in page context without modifying requests) ---
  function handleObservedApiResponse(urlStr, method, status, retryAfterHdr, jsonBody) {
    const m = String(method || "GET").toUpperCase();
    const path = String(urlStr || "").split("?")[0];

    // 0. Observe /v1/auth/refresh (only mark dead if refresh itself returns 401/403 or SESSION_REVOKED!)
    if (m === "POST" && path.endsWith("/v1/auth/refresh")) {
      if (status >= 200 && status < 300) {
        sessionExpired401 = false;
        wasLoggedIn = true;
        renderBar();
        renderPreflightPanel();
      } else if (status === 401 || status === 403) {
        markSession401();
      }
      return;
    }

    // 1. Dynamic periods + serverTime clock skew + registerOpenAt detection from /v1/exam/periods
    if (m === "GET" && path.endsWith("/v1/exam/periods") && status >= 200 && status < 300 && jsonBody) {
      if (jsonBody.serverTime) {
        const srvMs = Date.parse(jsonBody.serverTime);
        if (Number.isFinite(srvMs)) {
          localClockSkewMs = srvMs - Date.now();
          hasLocalClockSkew = true;
        }
      }
      if (Array.isArray(jsonBody.items)) {
        observedPeriods = jsonBody.items;
      }
      const times = [];
      for (const p of (jsonBody.items || [])) {
        for (const b of (p.batches || [])) {
          const ts = Date.parse(b.registerOpenAt || "");
          if (Number.isFinite(ts)) times.push(ts);
        }
      }
      if (times.length) {
        dynamicOpenTimesMs = Array.from(new Set(times)).sort((a, b) => a - b);
      }
      recomputeLocalPlan(true);
      return;
    }

    // 1b. Direct 0ms availability observation from /v1/exam/batches/{batchId}/availability
    const availMatch = m === "GET" ? path.match(/\/v1\/exam\/batches\/([^/]+)\/availability$/) : null;
    if (availMatch && status >= 200 && status < 300 && jsonBody && Array.isArray(jsonBody.locations)) {
      observedAvailByBatch.set(availMatch[1], {
        locations: jsonBody.locations,
        fetchedAt: Date.now(),
      });
      recomputeLocalPlan(true);
      return;
    }

    // 2. Sync active registrations directly from /v1/exam/registrations/me
    if (m === "GET" && path.endsWith("/v1/exam/registrations/me") && status >= 200 && status < 300 && jsonBody) {
      const items = (jsonBody.items || []).filter((r) => {
        const st = String(r.status || "").toUpperCase();
        return st === "PENDING_PAYMENT" || st === "PAID" || st === "COMPLETED";
      });
      knownActiveRegs = items.map((r) => ({
        slot_code: String(r.slotCode || "").trim(),
        batch_code: extractBatchCode(r.batchName || r.batchCode || r.slotCode),
        exam_date: r.examDate || isoToDDMMYYYY(r.eventAt),
        eventAt: r.eventAt || "",
        status: r.status || "",
      }));
      recomputeLocalPlan(true);
      syncAttemptsToBot(knownActiveRegs);
      renderPreflightPanel();
      return;
    }

    // 3. Observe /v1/me/bootstrap directly
    if (m === "GET" && path.endsWith("/v1/me/bootstrap")) {
      const bcode = String((jsonBody && jsonBody.code) || "").toUpperCase();
      if (status === 401 && bcode === "SESSION_REVOKED") {
        markSession401();
      } else if (status >= 200 && status < 300 && jsonBody) {
        applyBootstrapData(jsonBody);
      }
      return;
    }

    // 4. Observe POST /v1/exam/registrations directly (exact RFC 7807 codes + 502/504/ERR_NETWORK)
    if (m === "POST" && path.endsWith("/v1/exam/registrations")) {
      if (status >= 200 && status < 300 && jsonBody) {
        sessionExpired401 = false;
        retryBackoffMs = 1500;
        retryNotBefore = 0;
        stopTitleBlink();
        const code = String(jsonBody.slotCode || "").trim();
        if (code) {
          // Immediately reflect committed slot in knownActiveRegs for 0ms Ca 1 -> Ca 2 handoff in Local Mode!
          if (!knownActiveRegs.some((r) => norm(r.slot_code) === norm(code))) {
            knownActiveRegs = knownActiveRegs.concat([{
              slot_code: code,
              batch_code: extractBatchCode(jsonBody.batchName || jsonBody.batchCode || code),
              exam_date: jsonBody.examDate || isoToDDMMYYYY(jsonBody.eventAt),
              eventAt: jsonBody.eventAt || "",
              status: jsonBody.status || "PENDING_PAYMENT",
            }]);
          }
          recomputeLocalPlan(false);
          reportSlotStatus(
            currentTarget && norm(currentTarget.slot_code) === norm(code) ? currentTarget.slot_key : "",
            code,
            "registered",
            "api_post_200",
            {
              batch_name: jsonBody.batchName || "",
              location_name: jsonBody.locationName || "",
              slot_name: jsonBody.slotName || "",
              exam_date: jsonBody.examDate || isoToDDMMYYYY(jsonBody.eventAt),
              payment_deadline: jsonBody.expiresAt || "",
            }
          );
        }
        return;
      }

      const code = String((jsonBody && jsonBody.code) || "").toUpperCase();
      if (status === 401) {
        // Distinguish permanent SESSION_REVOKED vs transient UNAUTHENTICATED (auto-refreshed by axios sr!)
        if (code === "SESSION_REVOKED") {
          markSession401();
        } else {
          setInfo("🔄 Phiên tạm hết hạn — đang tự làm mới token...");
        }
        return;
      }

      if (code === "CSRF_FAILED") {
        tryRefreshSession().then(() => scheduleDomAssist(200));
        setInfo("🔄 Làm mới mã bảo mật CSRF...");
        return;
      }

      if (code === "IDEMPOTENCY_KEY_REUSED") {
        // Generate a fresh key on next confirm click instead of looping on the reused key
        lastAutoConfirmedKey = "";
        retryNotBefore = Date.now() + 800;
        setInfo("🔄 Khóa trùng — tạo mã giao dịch mới...");
        scheduleDomAssist(850);
        return;
      }

      if (code === "EXAM_REGISTRATION_NOT_YET_OPEN") {
        // NEVER blacklist #1 target as FULL just because local clock was slightly early! Wait 1s and retry!
        lastAutoConfirmedKey = "";
        retryNotBefore = Date.now() + 1000;
        setInfo("⏰ Sắp đến giờ mở cổng — đợi 1s thử lại...");
        scheduleDomAssist(1050);
        return;
      }

      if (status === 0 || status === 408 || status === 429 || status === 500 ||
          status === 502 || status === 503 || status === 504 ||
          code === "REGISTRATION_COOLDOWN" || code === "SERVICE_BUSY" ||
          code === "RATE_LIMITED" || code === "IDEMPOTENCY_IN_PROGRESS" || code === "INTERNAL_ERROR") {
        const raSec = parseInt(retryAfterHdr || "", 10);
        const waitMs = Number.isFinite(raSec) && raSec > 0 ? raSec * 1000 : retryBackoffMs;
        retryNotBefore = Date.now() + waitMs;
        retryBackoffMs = Math.min(retryBackoffMs * 1.4, 8000);
        const tag = status === 0 ? "ERR_NETWORK" : `${status}${code ? ` ${code}` : ""}`;
        setInfo(`⏳ Nghẽn ${tag} — thử lại sau ${Math.ceil(waitMs / 1000)}s...`);
        return;
      }

      if (code === "EXAM_REGISTRATION_PAUSED") {
        paused = true;
        pausedReason = "Hệ thống đang tạm dừng nhận đăng ký!";
        const pBtn = document.getElementById("hsa-btn-pause");
        if (pBtn) pBtn.textContent = "▶";
        playAlertBeep(480, 400);
        renderBar();
        return;
      }

      if (code === "PHONE_NOT_VERIFIED" || code === "PROFILE_PHOTOS_MISSING" ||
          code === "PROFILE_FACE_NOT_VERIFIED" || code === "IDENTITY_NOT_VERIFIED" ||
          code === "CANDIDATE_OVERAGE_NOT_APPROVED") {
        if (code === "PHONE_NOT_VERIFIED") webIdentity.phoneVerified = false;
        if (code === "PROFILE_PHOTOS_MISSING") webIdentity.hasAllPhotos = false;
        if (code === "PROFILE_FACE_NOT_VERIFIED") webIdentity.faceBlocking = true;
        playAlertBeep(500, 350);
        renderBar();
        renderPreflightPanel();
        return;
      }

      if (code === "EXAM_SLOT_FULL" || code === "EXAM_SLOT_NOT_OPEN" ||
          code === "EXAM_DATE_TOO_CLOSE" || code === "EXAM_REGISTRATION_CLOSED") {
        lastAutoConfirmedKey = "";
        if (currentTarget) {
          reportSlotStatus(currentTarget.slot_key, currentTarget.slot_code, "full", `api_${code.toLowerCase()}`)
            .then(() => {
              const pickOther =
                findButtonByText(document, "chọn ca thi khác") ||
                findButtonByText(document, "chọn ngày thi khác") ||
                findButtonByText(document, "chọn ca khác");
              if (pickOther && !pickOther.disabled) pickOther.click();
              scheduleDomAssist(0);
            });
        }
        return;
      }

      if (code === "EXAM_ALREADY_REGISTERED" || code === "EXAM_PERIOD_QUOTA_EXCEEDED") {
        // Could happen after a TCP drop/504 where the server DID commit the slot! Sync real registrations & continue!
        setInfo(code === "EXAM_PERIOD_QUOTA_EXCEEDED"
          ? "✅ Đã đủ lượt đăng ký — đang đồng bộ danh sách..."
          : "✅ Ca này đã ghi nhận trên server — đồng bộ để chọn tiếp Ca 2...");
        syncRegistrationsFromApi(true);
        return;
      }
    }

    // 5. Generic 0/408/429/500/502/503/504 Retry-After awareness on any /v1/exam/* request
    if (path.includes("/v1/exam/") && (status === 0 || status === 408 || status === 429 || status >= 500)) {
      const raSec = parseInt(retryAfterHdr || "", 10);
      const waitMs = Number.isFinite(raSec) && raSec > 0 ? raSec * 1000 : retryBackoffMs;
      retryNotBefore = Date.now() + waitMs;
      retryBackoffMs = Math.min(retryBackoffMs * 1.4, 8000);
    } else if (path.includes("/v1/exam/") && status >= 200 && status < 300) {
      retryBackoffMs = 1500;
    }
  }

  function installReadOnlyApiObserver() {
    try {
      if (PAGE_WIN.__hsaHelperApiHooked) return;
      PAGE_WIN.__hsaHelperApiHooked = true;

      const origFetch = PAGE_WIN.fetch;
      if (typeof origFetch === "function") {
        PAGE_WIN.fetch = function (input, init) {
          const urlStr = typeof input === "string" ? input : (input && input.url) || "";
          const method = (init && init.method) || (input && input.method) || "GET";
          const prom = origFetch.apply(this, arguments);
          if (urlStr.includes("/v1/exam/periods")) sawPeriodsRequest = true;
          if (urlStr.includes("/v1/")) {
            prom.then((resp) => {
              try {
                const cloned = resp.clone();
                const ra = resp.headers.get("retry-after");
                cloned.json().then(
                  (data) => handleObservedApiResponse(urlStr, method, resp.status, ra, data),
                  () => handleObservedApiResponse(urlStr, method, resp.status, ra, null)
                );
              } catch (_) {}
            }).catch(() => {
              handleObservedApiResponse(urlStr, method, 0, null, null);
            });
          }
          return prom;
        };
      }

      const origOpen = PAGE_WIN.XMLHttpRequest.prototype.open;
      const origSend = PAGE_WIN.XMLHttpRequest.prototype.send;
      PAGE_WIN.XMLHttpRequest.prototype.open = function (method, url) {
        this.__hsaMethod = method;
        this.__hsaUrl = typeof url === "string" ? url : String(url || "");
        return origOpen.apply(this, arguments);
      };
      PAGE_WIN.XMLHttpRequest.prototype.send = function () {
        if (this.__hsaUrl && this.__hsaUrl.includes("/v1/exam/periods")) sawPeriodsRequest = true;
        if (this.__hsaUrl && this.__hsaUrl.includes("/v1/")) {
          this.addEventListener("load", function () {
            try {
              const ra = this.getResponseHeader("retry-after");
              let parsed = null;
              if (this.responseType === "" || this.responseType === "text") {
                try { parsed = JSON.parse(this.responseText || "null"); } catch (_) {}
              } else if (this.responseType === "json") {
                parsed = this.response;
              }
              handleObservedApiResponse(this.__hsaUrl, this.__hsaMethod, this.status, ra, parsed);
            } catch (_) {}
          });
          const onNetDrop = () => {
            try { handleObservedApiResponse(this.__hsaUrl, this.__hsaMethod, 0, null, null); } catch (_) {}
          };
          this.addEventListener("error", onNetDrop);
          this.addEventListener("timeout", onNetDrop);
        }
        return origSend.apply(this, arguments);
      };
    } catch (_) {}
  }

  installReadOnlyApiObserver();

  // --- Mount UI safely (supports @run-at document-start AND late inline injection) ---
  function mountUi() {
    if (uiMounted || !document.body) return;
    uiMounted = true;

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
    .hsa-confirm-summary {
      background: #ecfdf5;
      border: 1px solid #10b981;
      color: #065f46;
      border-radius: 8px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 600;
      margin-bottom: 6px;
      text-align: center;
      max-width: 560px;
    }
    .hsa-confirm-summary.warn {
      background: #fef2f2;
      border-color: #ef4444;
      color: #991b1b;
    }
    .hsa-copy-receipt-btn {
      margin-top: 8px;
      border: 1px solid #cbd5e1;
      background: #f8fafc;
      color: #0f172a;
      border-radius: 6px;
      padding: 3px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    .hsa-copy-receipt-btn:hover { background: #e2e8f0; }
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
      max-width: 220px;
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
    #hsa-mini-bar button.pf-ok { border-color: #10b981; color: #6ee7b7; }
    #hsa-mini-bar button.pf-warn { border-color: #f59e0b; background: rgba(245,158,11,.2); color: #fde68a; }
    #hsa-mini-bar button.auto-on { background: #059669; border-color: #34d399; color: #ecfdf5; box-shadow: 0 0 10px rgba(16,185,129,.45); }
    #hsa-mini-bar button.auto-off { border-color: #475569; color: #94a3b8; }
    #hsa-mini-bar button.mode-local { background: rgba(14,165,233,.2); border-color: #38bdf8; color: #7dd3fc; }
    #hsa-mini-bar button.mode-hybrid { background: rgba(168,85,247,.2); border-color: #c084fc; color: #e9d5ff; }
    #hsa-preflight-pop, #hsa-cfg-pop {
      position: fixed;
      right: 10px;
      bottom: 50px;
      z-index: 99999;
      width: 330px;
      max-width: calc(100vw - 20px);
      background: rgba(15, 23, 42, 0.97);
      color: #f1f5f9;
      border: 1px solid #334155;
      border-radius: 12px;
      padding: 10px 12px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.5);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 12px;
      display: none;
    }
    #hsa-preflight-pop h4, #hsa-cfg-pop h4 { margin: 0 0 8px; font-size: 12px; color: #93c5fd; display: flex; justify-content: space-between; align-items: center; }
    #hsa-preflight-pop .row { display: flex; justify-content: space-between; gap: 8px; padding: 3px 0; border-bottom: 1px solid rgba(51,65,85,.55); }
    #hsa-preflight-pop .row:last-of-type { border-bottom: none; }
    #hsa-preflight-pop .ok { color: #6ee7b7; font-weight: 700; }
    #hsa-preflight-pop .bad { color: #fca5a5; font-weight: 700; }
    #hsa-preflight-pop .hint, #hsa-cfg-pop .hint { margin-top: 7px; font-size: 11px; color: #94a3b8; }
    #hsa-cfg-pop label { display: block; margin: 6px 0 2px; font-size: 11px; color: #cbd5e1; font-weight: 600; }
    #hsa-cfg-pop input, #hsa-cfg-pop textarea {
      width: 100%; box-sizing: border-box; background: #0f172a; color: #f8fafc;
      border: 1px solid #334155; border-radius: 6px; padding: 5px 7px; font-size: 11px; font-family: inherit;
    }
    #hsa-cfg-pop .actions { display: flex; gap: 6px; margin-top: 9px; }
    #hsa-cfg-pop .actions button { flex: 1; border: 1px solid #334155; background: #1e293b; color: #f8fafc; border-radius: 6px; padding: 5px 8px; font-size: 11px; font-weight: 700; cursor: pointer; }
    #hsa-cfg-pop .actions button.primary { background: #059669; border-color: #10b981; color: #ecfdf5; }
  `;
    (document.head || document.documentElement).appendChild(styleEl);

    preflightPop = document.createElement("div");
    preflightPop.id = "hsa-preflight-pop";
    document.body.appendChild(preflightPop);

    cfgPop = document.createElement("div");
    cfgPop.id = "hsa-cfg-pop";
    document.body.appendChild(cfgPop);

    bar = document.createElement("div");
    bar.id = "hsa-mini-bar";
    bar.innerHTML = `
    <span class="dot" id="hsa-dot"></span>
    <span class="prof" id="hsa-prof" title="Bấm để đổi mã tài khoản (acc1, acc2, acc3...)">${profileId}</span>
    <button id="hsa-btn-mode" class="${runMode === "local" ? "mode-local" : "mode-hybrid"}" title="Đổi chế độ: ⚡ Local (0ms tự chủ, không cần bot) / 🔗 Bot (Hybrid)">${runMode === "local" ? "⚡ Local" : "🔗 Bot"}</button>
    <span class="info" id="hsa-info">⚡ Sẵn sàng (Local)...</span>
    <span class="clk" id="hsa-clk" title="Double-click để đổi URL bot">--:--:--</span>
    <button id="hsa-btn-auto" class="${autoConfirm ? "auto-on" : "auto-off"}" title="Bật/tắt tự bấm Xác nhận & nối mạch Ca 1→Ca 2→QR (Alt+A)">${autoConfirm ? "🤖 ON" : "🤖 OFF"}</button>
    <button id="hsa-btn-cfg" title="Cấu hình bộ lọc Local (đợt, điểm Hà Nội, ca đẹp)">⚙️</button>
    <button id="hsa-btn-pf" class="pf-ok" title="Kiểm tra Pre-flight hồ sơ & phiên">🩺</button>
    <button id="hsa-btn-go" class="go" style="display:none;">🚀 Ca 2</button>
    <button id="hsa-btn-skip" class="skip" title="Báo hết & đổi ca khác (Alt+S)">❌</button>
    <button id="hsa-btn-pause" title="Tạm dừng / Chạy tiếp (Alt+P)">⏸</button>
  `;
    document.body.appendChild(bar);
    wireUiEvents();
  }

  function setInfo(txt) {
    const el = document.getElementById("hsa-info");
    if (el) {
      el.textContent = txt;
      el.title = txt;
    }
  }

  function renderPreflightPanel() {
    if (!uiMounted) return;
    const pfBtn = document.getElementById("hsa-btn-pf");
    const hasCsrf = document.cookie.split(";").some((c) => c.trim().startsWith("hsa_csrf="));
    const sessionOk = hasCsrf && !sessionExpired401;
    const phoneOk = webIdentity.phoneVerified !== false;
    const photosOk = webIdentity.hasAllPhotos !== false && webIdentity.faceBlocking !== true;
    const readyOk = webIdentity.isReadyToRegister !== false;
    const allGood = sessionOk && !accountMismatch && phoneOk && photosOk && readyOk;

    if (pfBtn) {
      pfBtn.className = allGood ? "pf-ok" : "pf-warn";
      pfBtn.textContent = allGood ? "🩺✓" : "🩺!";
    }
    if (!preflightOpen || !preflightPop) return;

    const nextOpen = dynamicOpenTimesMs.find((t) => t > getServerNowMs());
    const nextOpenTxt = nextOpen
      ? new Date(nextOpen + 7 * 3600 * 1000).toISOString().replace("T", " ").slice(0, 19) + " VN"
      : "Đã mở / Chưa rõ";
    const regSummary = knownActiveRegs.length
      ? knownActiveRegs.map((r) => r.slot_code).join(", ")
      : "Chưa có (0/2)";
    const engineTxt = isUsingLocalEngine()
      ? `⚡ Local 0ms (${observedPeriods.length} kỳ · ${observedAvailByBatch.size} đợt RAM)`
      : `🔗 Hybrid Bot (${botConnected ? "Online" : "Fallback Local"})`;

    preflightPop.innerHTML = `
      <h4><span>Pre-flight Check (${IS_LOCAL_MOCK ? "MOCK" : "LIVE"})</span><span>${webIdentity.candidateCode || "--"}</span></h4>
      <div class="row"><span>Chế độ săn ca</span><span class="ok">${engineTxt}</span></div>
      <div class="row"><span>Phiên đăng nhập</span><span class="${sessionOk ? "ok" : "bad"}">${sessionOk ? "✓ Hợp lệ" : (sessionExpired401 ? "✗ 401 Hết phiên" : "✗ Chưa login")}</span></div>
      <div class="row"><span>Email tài khoản</span><span class="${accountMismatch ? "bad" : "ok"}">${webIdentity.email || "--"}</span></div>
      <div class="row"><span>Xác thực SĐT</span><span class="${phoneOk ? "ok" : "bad"}">${webIdentity.phoneVerified === null ? "…" : (phoneOk ? "✓ Đã xác thực" : "✗ Chưa xác thực")}</span></div>
      <div class="row"><span>Ảnh hồ sơ & mặt</span><span class="${photosOk ? "ok" : "bad"}">${webIdentity.hasAllPhotos === null ? "…" : (photosOk ? "✓ Đầy đủ" : (webIdentity.faceBlocking ? "✗ Chặn khuôn mặt" : "✗ Thiếu ảnh"))}</span></div>
      <div class="row"><span>Đủ ĐK đăng ký</span><span class="${readyOk ? "ok" : "bad"}">${webIdentity.isReadyToRegister === null ? "…" : (readyOk ? "✓ Sẵn sàng" : "✗ Chưa đủ ĐK")}</span></div>
      <div class="row"><span>Ca đã giữ</span><span>${regSummary}</span></div>
      <div class="row"><span>Mốc mở cổng kế</span><span>${nextOpenTxt}</span></div>
      <div class="hint">Phím tắt: Alt+A bật/tắt AUTO · Alt+P tạm dừng · Alt+S đổi ca · Alt+G mở /dang-ky-thi</div>
    `;
  }

  function renderCfgPanel() {
    if (!uiMounted || !cfgPop || !cfgOpen) return;
    const c = localConfig || DEFAULT_LOCAL_CONFIG;
    cfgPop.innerHTML = `
      <h4><span>⚙️ Bộ lọc Local-First (0ms)</span><span style="color:#6ee7b7">${runMode === "local" ? "⚡ Tự chủ" : "🔗 Hybrid"}</span></h4>
      <label>Cặp đợt săn 2 ca (cách ≥28 ngày)</label>
      <input id="hsa-cfg-pairs" value="${(c.targetPairs || []).join(", ")}" placeholder="703+705, 702+704" />
      <label>Đợt ưu tiên</label>
      <input id="hsa-cfg-batches" value="${(c.batches || []).join(", ")}" placeholder="703, 705" />
      <label>Địa điểm ưu tiên (theo thứ tự từ trái sang phải)</label>
      <textarea id="hsa-cfg-locs" rows="3">${(c.locations || []).join(", ")}</textarea>
      <label>Ca / Ngày đẹp ưu tiên</label>
      <input id="hsa-cfg-shifts" value="${(c.shifts || []).join(", ")}" placeholder="chiều - thứ bảy, chiều, sáng - chủ nhật, sáng" />
      <label>Email dự kiến chống nhầm acc (để trống nếu bỏ qua)</label>
      <input id="hsa-cfg-email" value="${c.expectedEmail || ""}" placeholder="email@gmail.com" />
      <div class="actions">
        <button id="hsa-cfg-save" class="primary">💾 Lưu & Áp dụng</button>
        <button id="hsa-cfg-reset">↺ Mặc định HN</button>
        <button id="hsa-cfg-close">✕</button>
      </div>
      <div class="hint">Chế độ ⚡ Local đọc thẳng JSON /periods & /availability từ trình duyệt (0ms, không gửi request thừa).</div>
    `;
    const splitCsv = (v) => String(v || "").split(",").map((x) => x.trim()).filter(Boolean);
    document.getElementById("hsa-cfg-save").addEventListener("click", () => {
      saveLocalConfig({
        targetPairs: splitCsv(document.getElementById("hsa-cfg-pairs").value),
        batches: splitCsv(document.getElementById("hsa-cfg-batches").value),
        locations: splitCsv(document.getElementById("hsa-cfg-locs").value),
        shifts: splitCsv(document.getElementById("hsa-cfg-shifts").value),
        maxAttempts: c.maxAttempts || 2,
        minDaysBetween: c.minDaysBetween ?? 28,
        expectedEmail: String(document.getElementById("hsa-cfg-email").value || "").trim(),
      });
      cfgOpen = false;
      cfgPop.style.display = "none";
      recomputeLocalPlan(true);
    });
    document.getElementById("hsa-cfg-reset").addEventListener("click", () => {
      saveLocalConfig({
        targetPairs: [...DEFAULT_LOCAL_CONFIG.targetPairs],
        batches: [...DEFAULT_LOCAL_CONFIG.batches],
        locations: [...DEFAULT_LOCAL_CONFIG.locations],
        shifts: [...DEFAULT_LOCAL_CONFIG.shifts],
        maxAttempts: DEFAULT_LOCAL_CONFIG.maxAttempts,
        minDaysBetween: DEFAULT_LOCAL_CONFIG.minDaysBetween,
        expectedEmail: "",
      });
      renderCfgPanel();
      recomputeLocalPlan(true);
    });
    document.getElementById("hsa-cfg-close").addEventListener("click", () => {
      cfgOpen = false;
      cfgPop.style.display = "none";
    });
  }

  function wireUiEvents() {
    document.getElementById("hsa-btn-mode").addEventListener("click", () => {
      runMode = runMode === "local" ? "hybrid" : "local";
      GM_setValue("hsa_run_mode_v3", runMode);
      const btn = document.getElementById("hsa-btn-mode");
      if (btn) {
        btn.className = runMode === "local" ? "mode-local" : "mode-hybrid";
        btn.textContent = runMode === "local" ? "⚡ Local" : "🔗 Bot";
      }
      if (runMode === "local") {
        botConnected = false;
        recomputeLocalPlan(true);
      } else {
        pollBotTarget();
      }
      renderBar();
      renderPreflightPanel();
      if (cfgOpen) renderCfgPanel();
    });

    document.getElementById("hsa-btn-cfg").addEventListener("click", () => {
      cfgOpen = !cfgOpen;
      if (cfgOpen && preflightOpen) {
        preflightOpen = false;
        if (preflightPop) preflightPop.style.display = "none";
      }
      if (cfgPop) cfgPop.style.display = cfgOpen ? "block" : "none";
      if (cfgOpen) renderCfgPanel();
    });

    document.getElementById("hsa-btn-auto").addEventListener("click", () => {
      autoConfirm = !autoConfirm;
      GM_setValue("hsa_bot_auto_confirm_v2", autoConfirm);
      const btn = document.getElementById("hsa-btn-auto");
      if (btn) {
        btn.className = autoConfirm ? "auto-on" : "auto-off";
        btn.textContent = autoConfirm ? "🤖 ON" : "🤖 OFF";
      }
      lastAutoConfirmedKey = "";
      renderBar();
      if (autoConfirm && !paused) scheduleDomAssist(0);
    });

    document.getElementById("hsa-btn-pf").addEventListener("click", () => {
      preflightOpen = !preflightOpen;
      if (preflightOpen && cfgOpen) {
        cfgOpen = false;
        if (cfgPop) cfgPop.style.display = "none";
      }
      if (preflightPop) preflightPop.style.display = preflightOpen ? "block" : "none";
      if (preflightOpen) {
        refreshWebIdentity();
        renderPreflightPanel();
      }
    });

    document.getElementById("hsa-prof").addEventListener("click", () => {
      const next = window.prompt(
        "Nhập mã tài khoản cho cửa sổ trình duyệt này (VD: acc1, acc2, acc3...):\n(Mỗi Chrome Profile lưu riêng 1 mã!)",
        profileId
      );
      if (next && next.trim()) {
        profileId = next.trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "") || "acc1";
        GM_setValue("hsa_bot_profile_id", profileId);
        const profEl = document.getElementById("hsa-prof");
        if (profEl) profEl.textContent = profileId;
        lastReportedFullKey = "";
        lastRegisteredKey = "";
        lastSyncedSig = "";
        lastHighlightedConfirm = false;
        stopTitleBlink();
        if (runMode === "hybrid") pollBotTarget();
        else recomputeLocalPlan(true);
      }
    });

    document.getElementById("hsa-btn-pause").addEventListener("click", () => {
      paused = !paused;
      if (!paused) pausedReason = "";
      document.getElementById("hsa-btn-pause").textContent = paused ? "▶" : "⏸";
      renderBar();
      if (!paused) scheduleDomAssist();
    });

    document.getElementById("hsa-btn-go").addEventListener("click", () => {
      navigateSpa("/dang-ky-thi");
    });

    document.getElementById("hsa-btn-skip").addEventListener("click", () => {
      if (currentTarget) {
        stopTitleBlink();
        reportSlotStatus(currentTarget.slot_key, currentTarget.slot_code, "full", "user_skip");
      }
    });

    document.getElementById("hsa-clk").addEventListener("dblclick", () => {
      const next = window.prompt("URL Dashboard Bot local (chế độ 🔗 Bot):", apiBase);
      if (next && next.trim()) {
        apiBase = next.trim().replace(/\/+$/, "");
        GM_setValue(API_BASE_KEY, apiBase);
        if (runMode === "hybrid") pollBotTarget();
      }
    });
  }

  window.addEventListener("keydown", (ev) => {
    if (!ev.altKey || ev.ctrlKey || ev.metaKey) return;
    const k = String(ev.key || "").toLowerCase();
    if (k === "a") {
      ev.preventDefault();
      document.getElementById("hsa-btn-auto").click();
    } else if (k === "p") {
      ev.preventDefault();
      document.getElementById("hsa-btn-pause").click();
    } else if (k === "s") {
      ev.preventDefault();
      document.getElementById("hsa-btn-skip").click();
    } else if (k === "g") {
      ev.preventDefault();
      navigateSpa("/dang-ky-thi");
    }
  });

  function markSession401() {
    sessionExpired401 = true;
    webIdentity = {
      email: "", fullName: "", candidateCode: "",
      isReadyToRegister: null, phoneVerified: null,
      hasAllPhotos: null, faceBlocking: null, blockingSections: [],
      checkedAt: Date.now(),
    };
    accountMismatch = false;
    stopTitleBlink();
    if (bar) bar.classList.add("session-drop");
    if (Date.now() - lastDropBeepAt > 12000) {
      lastDropBeepAt = Date.now();
      playAlertBeep(520, 380);
    }
    renderBar();
    renderPreflightPanel();
  }

  function applyBootstrapData(data) {
    sessionExpired401 = false;
    wasLoggedIn = true;
    const acc = (data && data.account) || {};
    const prof = (data && data.profile) || {};
    const docs = (data && data.documents) || {};
    const pvObj = prof.phoneVerification || {};
    webIdentity = {
      email: norm(acc.identity || ""),
      fullName: String(prof.fullName || "").trim(),
      candidateCode: String(acc.candidateCode || "").trim(),
      isReadyToRegister: typeof prof.isReadyToRegister === "boolean" ? prof.isReadyToRegister : null,
      phoneVerified: prof.contactPhoneVerified === true || pvObj.verified === true
        ? true
        : (prof.contactPhoneVerified === false || pvObj.verified === false ? false : null),
      hasAllPhotos: typeof docs.hasAllPhotos === "boolean" ? docs.hasAllPhotos : null,
      faceBlocking: Boolean(docs.faceGate && docs.faceGate.blocking),
      blockingSections: Array.isArray(prof.blockingSections) ? prof.blockingSections : [],
      checkedAt: Date.now(),
    };
    evaluateAccountOwnership();
    renderBar();
    renderPreflightPanel();
  }

  function checkSessionHealth() {
    const hasCsrf = document.cookie.split(";").some((c) => c.trim().startsWith("hsa_csrf="));
    if (hasCsrf && !sessionExpired401) {
      wasLoggedIn = true;
      if (bar && !accountMismatch) bar.classList.remove("session-drop");
      if (Date.now() - webIdentity.checkedAt > 30000) {
        refreshWebIdentity();
      }
      return true;
    }
    if (!hasCsrf && wasLoggedIn) {
      markSession401();
    }
    return false;
  }

  function getCsrfToken() {
    for (const part of document.cookie.split(";")) {
      const s = part.trim();
      if (s.startsWith("hsa_csrf=")) return decodeURIComponent(s.slice("hsa_csrf=".length));
    }
    return "";
  }

  async function tryRefreshSession() {
    const now = Date.now();
    if (now - lastRefreshAttemptAt < 10000) return false;
    lastRefreshAttemptAt = now;
    const csrf = getCsrfToken();
    if (!csrf) return false;
    try {
      const r = await fetch(hsaApiUrl("/v1/auth/refresh"), {
        method: "POST",
        credentials: "include",
        headers: { Accept: "application/json", "X-CSRF-Token": csrf },
      });
      return r.ok;
    } catch (_) {
      return false;
    }
  }

  let identityFetchInFlight = false;
  async function refreshWebIdentity() {
    if (identityFetchInFlight) return;
    identityFetchInFlight = true;
    try {
      let resp = await fetch(hsaApiUrl("/v1/me/bootstrap"), {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      if (resp.status === 401) {
        const refreshed = await tryRefreshSession();
        if (refreshed) {
          resp = await fetch(hsaApiUrl("/v1/me/bootstrap"), {
            method: "GET",
            credentials: "include",
            headers: { Accept: "application/json" },
          });
        }
      }
      if (resp.status === 401) {
        markSession401();
      } else if (resp.ok) {
        applyBootstrapData(await resp.json());
      } else {
        webIdentity.checkedAt = Date.now();
      }
    } catch (_) {
      webIdentity.checkedAt = Date.now();
    } finally {
      identityFetchInFlight = false;
      renderBar();
      renderPreflightPanel();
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
      if (bar) bar.classList.add("session-drop");
      clearHighlights();
      stopTitleBlink();
      if (Date.now() - lastMismatchBeepAt > 15000) {
        lastMismatchBeepAt = Date.now();
        playAlertBeep(440, 420);
      }
    } else if (wasLoggedIn && !sessionExpired401) {
      if (bar) bar.classList.remove("session-drop");
    }
    return ok;
  }

  function renderBar() {
    if (!uiMounted) return;
    const dot = document.getElementById("hsa-dot");
    const goBtn = document.getElementById("hsa-btn-go");
    const profEl = document.getElementById("hsa-prof");
    const hasSession = checkSessionHealth();
    evaluateAccountOwnership();
    const localActive = isUsingLocalEngine();
    const engineOk = localActive || botConnected;
    if (dot) dot.classList.toggle("ok", engineOk && hasSession && !accountMismatch);
    if (profEl) profEl.textContent = (botData && botData.profile_label) ? botData.profile_label : profileId;

    if (!hasSession) {
      if (goBtn) goBtn.style.display = "none";
      setInfo(sessionExpired401 || wasLoggedIn ? "🚨 RỚT PHIÊN! Đăng nhập lại ngay!" : "🔴 Chưa đăng nhập HSA!");
      return;
    }
    if (accountMismatch) {
      if (goBtn) goBtn.style.display = "none";
      setInfo(`⛔ NHẦM ACC! Web: ${webIdentity.email} ≠ ${profileId} (${(botData && botData.expected_email) || ""})`);
      return;
    }
    if (webIdentity.phoneVerified === false) {
      if (goBtn) goBtn.style.display = "none";
      setInfo("⚠️ Chưa xác thực SĐT — không thể đăng ký!");
      return;
    }
    if (webIdentity.hasAllPhotos === false || webIdentity.faceBlocking === true) {
      if (goBtn) goBtn.style.display = "none";
      setInfo(webIdentity.faceBlocking ? "⚠️ Hồ sơ bị chặn duyệt khuôn mặt!" : "⚠️ Thiếu ảnh hồ sơ (chân dung / CCCD)!");
      return;
    }
    if (webIdentity.isReadyToRegister === false) {
      if (goBtn) goBtn.style.display = "none";
      setInfo("⚠️ Hồ sơ chưa đủ ĐK đăng ký!");
      return;
    }
    if (IS_LOCAL_MOCK && !simStarted) {
      if (goBtn) goBtn.style.display = "none";
      setInfo("⏸ Chờ bấm ▶ Start trong ⚙️ Sim...");
      return;
    }
    if (paused) {
      setInfo(pausedReason ? `⏸ ${pausedReason}` : "⏸ Đã tạm dừng tự chọn");
      return;
    }

    const attNum = (botData && botData.attempt_number) || Math.min(knownActiveRegs.length + 1, localConfig.maxAttempts || 2);
    const maxAtt = (botData && botData.max_attempts) || localConfig.maxAttempts || 2;
    const doneAll = Boolean(botData && botData.completed_all_attempts) || knownActiveRegs.length >= maxAtt;
    const onRegPage = window.location.pathname.startsWith("/dang-ky-thi");
    const tag = localActive ? "⚡" : "🔗";

    if (doneAll) {
      if (goBtn) goBtn.style.display = "none";
      setInfo(`🎉 Xong đủ ${maxAtt}/${maxAtt} ca!`);
      return;
    }

    if (goBtn) goBtn.style.display = (!onRegPage && currentTarget) ? "inline-block" : "none";
    if (currentTarget) {
      if (goBtn) goBtn.textContent = `🚀 Ca ${attNum}/${maxAtt}`;
      if (currentTarget._isBatchSeed) {
        setInfo(`${tag} Ca ${attNum}/${maxAtt}: Đang mở ${currentTarget.batch_name}...`);
      } else {
        setInfo(`${tag} Ca ${attNum}/${maxAtt}: ${currentTarget.batch_name} · ${currentTarget.location_name} (${currentTarget.slot_name})`);
      }
    } else {
      setInfo(`${tag} Ca ${attNum}/${maxAtt}: Đang chờ giờ mở / ca trống...`);
    }
  }

  async function pollBotTarget() {
    if (runMode === "local") {
      botConnected = false;
      recomputeLocalPlan(false);
      return;
    }
    try {
      const data = await apiRequest("GET", `/api/userscript/target?profile=${encodeURIComponent(profileId)}`);
      botConnected = true;
      botData = data;
      if (IS_LOCAL_MOCK && typeof data.sim_started === "boolean") {
        simStarted = data.sim_started;
      }
      const prevKey = currentTarget ? currentTarget.slot_key : "";
      currentTarget = pickNonSkippedTarget(data);
      if (currentTarget && currentTarget.slot_key !== prevKey) {
        lastReportedFullKey = "";
        lastHighlightedConfirm = false;
        lastAutoConfirmedKey = "";
        stopTitleBlink();
        if (window.location.pathname.startsWith("/dang-ky-thi") && simStarted) {
          window.dispatchEvent(new Event("focus"));
        }
        if (simStarted) scheduleDomAssist(0);
      }
      renderBar();
    } catch (_) {
      botConnected = false;
      // Seamless automatic fallback to Local Engine if Python bot is offline!
      recomputeLocalPlan(false);
    }
  }

  async function reportSlotStatus(slotKey, slotCode, status, reason, extra = {}) {
    if (status === "full" && slotKey && slotKey === lastReportedFullKey) return;
    if (status === "full" && slotKey) lastReportedFullKey = slotKey;
    const now = Date.now();
    if (status === "full" && slotCode) localSkippedUntil.set(norm(slotCode), now + 90000);
    if (status === "full" && reason === "web_location_full" && currentTarget) {
      const lk = locKeyOf(currentTarget);
      if (lk && lk !== "|") localFullLocUntil.set(lk, now + 45000);
    }
    if (status === "registered") {
      const regToken = slotCode || slotKey || String(now);
      if (regToken === lastRegisteredKey) return;
      lastRegisteredKey = regToken;
    }

    const reqTargetSnap = currentTarget ? { ...currentTarget } : null;

    // Local-First 0ms instant recompute (picks next slot or next eligible batch in <1ms without any network roundtrip!)
    if (isUsingLocalEngine()) {
      recomputeLocalPlan(status === "full");
      if (status === "full") scheduleDomAssist(0);
      return;
    }

    // Hybrid mode: 0ms optimistic fallback from botData.alternatives while reporting to bot in background
    if (status === "full" && botData && Array.isArray(botData.alternatives)) {
      const nextAlt = botData.alternatives.find((a) => {
        const ac = norm(a && a.slot_code);
        return ac && !isLocallySkipped(a) && (!slotKey || a.slot_key !== slotKey);
      });
      if (nextAlt) {
        currentTarget = nextAlt;
        lastHighlightedConfirm = false;
        lastAutoConfirmedKey = "";
        stopTitleBlink();
        renderBar();
        scheduleDomAssist(0);
      }
    }

    const mySeq = ++reportSeq;
    try {
      const res = await apiRequest("POST", "/api/userscript/report", {
        profile_id: profileId,
        slot_key: slotKey || "",
        slot_code: slotCode || "",
        batch_name: extra.batch_name || (reqTargetSnap ? reqTargetSnap.batch_name : ""),
        exam_date: extra.exam_date || (reqTargetSnap ? reqTargetSnap.exam_date : ""),
        location_name: extra.location_name || (reqTargetSnap ? reqTargetSnap.location_name : ""),
        slot_name: extra.slot_name || (reqTargetSnap ? reqTargetSnap.slot_name : ""),
        payment_deadline: extra.payment_deadline || "",
        status,
        reason,
        cooldown_seconds: 90,
      });
      // Ignore stale out-of-order responses from earlier report requests
      if (mySeq !== reportSeq) return;
      botData = res;
      currentTarget = pickNonSkippedTarget(res);
      lastHighlightedConfirm = false;
      lastAutoConfirmedKey = "";
      stopTitleBlink();
      renderBar();
      if (status === "full") scheduleDomAssist(0);
    } catch (_) {
      recomputeLocalPlan(status === "full");
    }
  }

  async function syncAttemptsToBot(activeItems) {
    if (!botConnected) return;
    const sig = activeItems.map((x) => `${x.slot_code}:${x.exam_date}`).join("|");
    if (sig === lastSyncedSig) return;
    lastSyncedSig = sig;
    try {
      const res = await apiRequest("POST", "/api/userscript/sync-attempts", {
        profile_id: profileId,
        items: activeItems.map((x) => ({ slot_code: x.slot_code, exam_date: x.exam_date })),
      });
      botData = res;
      currentTarget = res.target || null;
      renderBar();
    } catch (_) {}
  }

  function enhanceRegistrationListPage() {
    if (!window.location.pathname.startsWith("/danh-sach-dang-ky")) return;
    const cards = Array.from(document.querySelectorAll("[data-slot-code]"));

    const activeItems = [];
    for (const card of cards) {
      const code = (card.getAttribute("data-slot-code") || "").trim();
      const txt = norm(card.textContent);
      const isCancelled = txt.includes("đã hủy") || txt.includes("đã huỷ") || txt.includes("hết hạn");
      const dm = String(card.textContent || "").match(/\b(\d{2}\/\d{2}\/\d{4})\b/);
      if (!isCancelled) {
        activeItems.push({
          slot_code: code,
          batch_code: extractBatchCode(code),
          exam_date: dm ? dm[1] : "",
        });
      }

      // Inject 1-click Copy Summary button once per card
      if (!card.querySelector(".hsa-copy-receipt-btn")) {
        const body = card.querySelector(".ant-card-body");
        if (body) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "hsa-copy-receipt-btn";
          btn.textContent = "📋 Copy tóm tắt";
          btn.addEventListener("click", () => {
            const lines = [
              `Thí sinh: ${webIdentity.fullName || "--"} (${webIdentity.candidateCode || profileId})`,
              `Mã ca: ${code}`,
              ...Array.from(card.querySelectorAll(".ant-flex"))
                .map((row) => row.textContent.replace(/\s+/g, " ").trim())
                .filter((t) => t.length > 0 && t.length < 180 && !t.includes("Hủy đăng ký") && !t.includes("Copy tóm tắt"))
                .slice(0, 8),
            ];
            navigator.clipboard.writeText(lines.join("\n")).then(() => {
              btn.textContent = "✅ Đã copy!";
              setTimeout(() => { btn.textContent = "📋 Copy tóm tắt"; }, 1800);
            }).catch(() => {});
          });
          body.appendChild(btn);
        }
      }
    }

    if (cards.length) {
      knownActiveRegs = activeItems;
      recomputeLocalPlan(false);
      syncAttemptsToBot(activeItems);
      renderPreflightPanel();
    }

    // Auto-flow on /danh-sach-dang-ky when 🤖 AUTO is ON
    if (autoConfirm && !paused && simStarted) {
      const doneAll = Boolean(botData && botData.completed_all_attempts);
      const modalOpen = Boolean(document.querySelector(".ant-modal-content"));
      const now = Date.now();
      // Jump straight to /dang-ky-thi for Attempt 1 (0/2) or Attempt 2 (1/2) when target is ready!
      if (!doneAll && currentTarget && !modalOpen && now - lastAutoNavAt > 2500) {
        lastAutoNavAt = now;
        const attNum = (botData && botData.attempt_number) || 1;
        setInfo(`🚀 AUTO: Chuyển SPA sang chọn Ca ${attNum}...`);
        navigateSpa("/dang-ky-thi");
        return;
      }
      // If all attempts done and auto-pay-modal flag is set -> open payment & pick V2 VietQR once!
      if (doneAll && sessionStorage.getItem("hsa_auto_open_pay") === "1") {
        const v2Btn = document.querySelector('[data-method="V2"]');
        if (v2Btn && !v2Btn.disabled && now - lastActionAt >= 200) {
          lastActionAt = now;
          sessionStorage.removeItem("hsa_auto_open_pay");
          v2Btn.click();
          setInfo("💳 AUTO: Đã mở sẵn VietQR — quét mã để thanh toán!");
          return;
        }
        if (!modalOpen) {
          const pendingPayBtn = cards
            .filter((c) => norm(c.textContent).includes("chờ thanh toán"))
            .map((c) => findButtonByText(c, "thanh toán"))
            .find((b) => b && !b.disabled);
          if (pendingPayBtn && now - lastActionAt >= 250) {
            lastActionAt = now;
            pendingPayBtn.click();
            scheduleDomAssist(80);
          }
        }
      }
    }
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
    document.querySelectorAll(".hsa-confirm-summary").forEach((el) => el.remove());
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
      if (panel.classList.contains("ant-collapse-item-active")) break;
      if (panel.classList.contains("hidden")) continue;
      const header = panel.querySelector(".ant-collapse-header");
      if (!header) continue;
      const hTxt = norm(header.textContent);
      const chgBtn = Array.from(panel.querySelectorAll("button")).find((b) => textIncludes(b.textContent, "thay đổi"));
      if (!chgBtn) continue;

      if (hTxt.includes("kỳ thi") && target.period_name && !textIncludes(hTxt, stripParenCode(target.period_name))) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) { lastActionAt = now; chgBtn.click(); scheduleDomAssist(0); }
        return true;
      }
      if (hTxt.includes("đợt thi") && target.batch_name && !textIncludes(hTxt, target.batch_name)) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) { lastActionAt = now; chgBtn.click(); scheduleDomAssist(0); }
        return true;
      }
      if (hTxt.includes("địa điểm") && target.location_name && !textIncludes(hTxt, target.location_name)) {
        if (now - lastActionAt >= CLICK_COOLDOWN_MS) { lastActionAt = now; chgBtn.click(); scheduleDomAssist(0); }
        return true;
      }
      if (hTxt.includes("ca thi") && target.slot_name) {
        const slotMatches = textIncludes(hTxt, target.slot_name) && (!target.exam_date || textIncludes(hTxt, target.exam_date));
        if (!slotMatches) {
          if (now - lastActionAt >= CLICK_COOLDOWN_MS) { lastActionAt = now; chgBtn.click(); scheduleDomAssist(0); }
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
        stopTitleBlink();
        const parsed = parseMotModal(modal);
        const now = Date.now();
        const maxAtt = (botData && botData.max_attempts) || 2;
        const doneAll = Boolean(botData && botData.completed_all_attempts);
        // NOTE: api_post_200 updates botData.attempt_number to 2 BEFORE this modal renders after Ca 1!
        // Therefore, check !doneAll (not attempt_number < maxAtt) so Ca 1 NEVER clicks "Nộp lệ phí ngay" by race!
        const needsMoreAttempts = !doneAll && knownActiveRegs.length < maxAtt;

        if (parsed.slot_code) {
          reportSlotStatus(
            currentTarget && norm(currentTarget.slot_code) === norm(parsed.slot_code) ? currentTarget.slot_key : "",
            parsed.slot_code,
            "registered",
            "web_mot_modal",
            parsed
          );
        }

        const laterBtn = findButtonByText(modal, "để sau");
        if (needsMoreAttempts) {
          if (laterBtn) laterBtn.classList.add("hsa-bot-confirm-ring");
          if (autoConfirm && !paused && laterBtn && !laterBtn.disabled && now - lastActionAt >= 250) {
            lastActionAt = now;
            setInfo("🚀 AUTO: Xong Ca 1 — bấm 'Để sau' để chọn Ca 2...");
            laterBtn.click();
          } else {
            setInfo("💡 Ca 1 xong — bấm 'Để sau' để chọn tiếp Ca 2!");
          }
        } else if (autoConfirm && !paused && !payNowBtn.disabled && now - lastActionAt >= 250) {
          lastActionAt = now;
          sessionStorage.setItem("hsa_auto_open_pay", "1");
          setInfo("💳 AUTO: Đủ lượt — mở màn hình thanh toán QR...");
          payNowBtn.click();
        }
        return true;
      }
    }

    const alerts = document.querySelectorAll(".ant-alert-error, .ant-message-error");
    const now = Date.now();
    for (const el of alerts) {
      const txt = String(el.textContent || "");
      if (txt.includes("tạm dừng nhận đăng ký")) {
        paused = true;
        pausedReason = "Hệ thống đang tạm dừng nhận đăng ký!";
        document.getElementById("hsa-btn-pause").textContent = "▶";
        renderBar();
        return true;
      }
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
          scheduleDomAssist(0);
          return true;
        }
      }
    }

    // Respect site's [data-testid="busy-countdown"] (OKe cooldown lock on 429/503)
    const busyCd = document.querySelector('[data-testid="busy-countdown"]');
    if (busyCd) {
      setInfo("⏳ Đang đếm ngược hàng chờ nghẽn tải...");
      return true;
    }

    // Smart Retry-After / exponential backoff on transient 503/429/502/504/ERR_NETWORK "Thử lại" button (preserves Idempotency-Key L.current!)
    const retryBtn = findButtonByText(document, "thử lại");
    if (retryBtn) {
      const confirmEl = findButtonByText(document, "xác nhận và đăng ký");
      const isConfirmBusy = Boolean(confirmEl && (confirmEl.disabled || confirmEl.classList.contains("ant-btn-loading")));
      if (!retryBtn.disabled && !isConfirmBusy && now >= retryNotBefore && now - lastRetryBtnAt >= retryBackoffMs) {
        lastRetryBtnAt = now;
        retryBtn.click();
        scheduleDomAssist(300);
      }
      // Always block clicking "Xác nhận và đăng ký" while "Thử lại" (same Idempotency-Key) is mounted!
      return true;
    }
    return false;
  }

  function renderConfirmSummaryStrip(confirmBtn, target) {
    const parent = confirmBtn.parentElement;
    if (!parent) return;
    let strip = parent.querySelector(".hsa-confirm-summary");
    if (!strip) {
      strip = document.createElement("div");
      strip.className = "hsa-confirm-summary";
      parent.insertBefore(strip, confirmBtn);
    }
    const gapDays = minGapDaysFromActiveRegs(target.exam_date);
    const gapWarn = gapDays !== null && gapDays < 28;
    strip.classList.toggle("warn", gapWarn);
    const gapTxt = gapDays === null
      ? "Lượt đầu tiên"
      : (gapWarn ? `⚠️ Cách ca trước ${gapDays} ngày (< 28 ngày!)` : `Cách ca trước ${gapDays} ngày ✓`);
    strip.textContent = `Đối chiếu: ${target.batch_name} · ${target.location_name} · ${target.slot_code} (${target.exam_date}) · ${gapTxt}`;
  }

  function hasInteractiveChallengeOnPage() {
    return Boolean(
      document.querySelector('[data-testid="waiting-room-countdown"]') ||
      document.querySelector('iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="turnstile"], .g-recaptcha')
    );
  }

  function maybeEscapeStalePeriodsCache(reason) {
    const now = Date.now();
    if (!staleOpenSince) {
      staleOpenSince = now;
      return;
    }
    const elapsed = now - staleOpenSince;
    if (elapsed >= 1200 && elapsed < 4500) {
      if (now - lastFocusRefetchAt >= 1200) {
        lastFocusRefetchAt = now;
        triggerReconnectRefetch();
      }
      return;
    }
    if (elapsed >= 5000) {
      const lastReload = Number(sessionStorage.getItem("hsa_stale_reload_at") || "0");
      if (now - lastReload >= 12000) {
        sessionStorage.setItem("hsa_stale_reload_at", String(now));
        staleOpenSince = 0;
        setInfo(`🔄 Đang tải lại danh sách đợt mở (${reason})...`);
        window.location.reload();
      }
    }
  }

  function inspectAndAssistDom() {
    if (!uiMounted) return;
    checkSessionHealth();
    if (!evaluateAccountOwnership()) {
      clearHighlights();
      renderBar();
      return;
    }
    if (IS_LOCAL_MOCK && !simStarted) {
      clearHighlights();
      stopTitleBlink();
      renderBar();
      return;
    }
    if (hasInteractiveChallengeOnPage()) {
      setInfo("🛑 Đang có hàng chờ / xác minh — vui lòng thao tác tay");
      return;
    }
    if (window.location.pathname.startsWith("/danh-sach-dang-ky")) {
      stopTitleBlink();
      enhanceRegistrationListPage();
      return;
    }
    if (!window.location.pathname.startsWith("/dang-ky-thi")) {
      stopTitleBlink();
      // Auto-jump from Home "/" straight to /dang-ky-thi when target opens and 🤖 AUTO is ON
      const onHome = window.location.pathname === "/" || window.location.pathname === "";
      const doneAll = Boolean(botData && botData.completed_all_attempts);
      const hasSession = checkSessionHealth();
      if (onHome && autoConfirm && !paused && simStarted && hasSession &&
          currentTarget && !doneAll && Date.now() - lastAutoNavAt > 2500) {
        lastAutoNavAt = Date.now();
        setInfo("🚀 AUTO: Đã mở ca — chuyển SPA sang /dang-ky-thi...");
        navigateSpa("/dang-ky-thi");
      }
      return;
    }
    if (checkGlobalAlerts()) return;
    if (paused) return;

    // Recover errored /v1/exam/periods or /availability panels EVEN BEFORE currentTarget exists (critical in Local Mode!)
    // Note: Exclude .ant-collapse-header which itself carries role="button" in Ant Design Collapse!
    const prePanel = document.querySelector(".ant-collapse-item-active");
    if (prePanel && !isLoadingIn(prePanel)) {
      const preCards = prePanel.querySelectorAll('.ant-collapse-content [role="button"]');
      const preErr = prePanel.querySelector(".ant-alert-error");
      const nowMs = Date.now();
      if (!preCards.length && preErr && nowMs >= retryNotBefore && nowMs - lastFocusRefetchAt >= Math.max(1500, retryBackoffMs)) {
        lastFocusRefetchAt = nowMs;
        setInfo(`🔄 Hồi phục bước ${detectActiveStep(prePanel)} sau lỗi nghẽn (0ms SPA)...`);
        triggerReconnectRefetch();
        return;
      }
    }

    if (!currentTarget) {
      clearHighlights();
      stopTitleBlink();
      return;
    }

    if (checkCollapsedMismatchAndBacktrack(currentTarget)) {
      lastHighlightedConfirm = false;
      stopTitleBlink();
      return;
    }

    // Final step: highlight + summary strip; if 🤖 AUTO is ON and all 4 safety checks pass, click confirm!
    const confirmBtn = findButtonByText(document, "xác nhận và đăng ký");
    if (confirmBtn && !currentTarget._isBatchSeed) {
      renderConfirmSummaryStrip(confirmBtn, currentTarget);
      const gapDays = minGapDaysFromActiveRegs(currentTarget.exam_date);
      const gapSafe = gapDays === null || gapDays >= 28;
      const isBusy = confirmBtn.disabled || confirmBtn.classList.contains("ant-btn-loading");
      const targetKey = currentTarget.slot_key || currentTarget.slot_code;
      const now = Date.now();

      if (isBusy) {
        setInfo(`⏳ Đang gửi đăng ký ${currentTarget.slot_code}...`);
        return;
      }

      if (autoConfirm && gapSafe && targetKey && now >= retryNotBefore &&
          lastAutoConfirmedKey !== targetKey && now - lastAutoConfirmAt >= 1500) {
        lastAutoConfirmedKey = targetKey;
        lastAutoConfirmAt = now;
        lastActionAt = now;
        confirmBtn.classList.add("hsa-bot-confirm-ring");
        setInfo(`🤖 AUTO: Đang xác nhận ${currentTarget.slot_code}...`);
        confirmBtn.click();
        return;
      }

      if (!lastHighlightedConfirm) {
        confirmBtn.classList.add("hsa-bot-confirm-ring");
        confirmBtn.scrollIntoView({ behavior: "auto", block: "center" });
        playReadyChime();
        startTitleBlink(`✅ [${profileId}] BẤM XÁC NHẬN · HSA`);
        lastHighlightedConfirm = true;
      }
      setInfo(gapSafe ? "✅ Sẵn sàng — Bấm 'Xác nhận và đăng ký'!" : "⚠️ Vi phạm cách 28 ngày — đã khóa AUTO!");
      return;
    }
    lastHighlightedConfirm = false;
    stopTitleBlink();

    const activePanel = document.querySelector(".ant-collapse-item-active");
    if (!activePanel || isLoadingIn(activePanel)) return;

    const step = detectActiveStep(activePanel);
    if (currentTarget._isBatchSeed && (step === "LOCATION" || step === "SLOT")) {
      // Availability JSON is either still in flight or loaded before our hook; hydrate once if needed
      const bid = currentTarget.batch_id;
      const lastTry = lastSeedAvailFetchAt.get(bid) || 0;
      if (bid && Date.now() - lastTry > 2500) {
        lastSeedAvailFetchAt.set(bid, Date.now());
        fetch(hsaApiUrl(`/v1/exam/batches/${encodeURIComponent(bid)}/availability`), {
          method: "GET",
          credentials: "include",
          headers: { Accept: "application/json" },
        }).catch(() => {});
      }
      return;
    }
    const cards = Array.from(activePanel.querySelectorAll('.ant-collapse-content [role="button"]'));
    if (!cards.length) {
      // got() / aot() / xot() render ONLY <kr error=.../> on 503/502/504/429 with NO "Thử lại" button!
      // Trigger offline->online reconnect refetch so TanStack Query retries BOTH periods AND availability without 3MB reload!
      const panelErr = activePanel.querySelector(".ant-alert-error");
      const nowMs = Date.now();
      if (panelErr && nowMs >= retryNotBefore && nowMs - lastFocusRefetchAt >= Math.max(1500, retryBackoffMs)) {
        lastFocusRefetchAt = nowMs;
        setInfo(`🔄 Hồi phục bước ${step} sau lỗi nghẽn (0ms SPA)...`);
        triggerReconnectRefetch();
      }
      if (step === "PERIOD" || step === "BATCH") maybeEscapeStalePeriodsCache("danh sách trống / lỗi tải");
      return;
    }

    const matched = matchCardForStep(step, cards, currentTarget);
    const now = Date.now();

    if (!matched) {
      if (step === "PERIOD" || step === "BATCH") maybeEscapeStalePeriodsCache("chưa thấy đợt mở");
      if (now - lastActionAt >= CLICK_COOLDOWN_MS) {
        if (step === "SLOT") {
          const chgLoc = findChangeButton("thay đổi địa điểm");
          if (chgLoc) { lastActionAt = now; chgLoc.click(); scheduleDomAssist(0); return; }
        } else if (step === "LOCATION") {
          const chgBatch = findChangeButton("thay đổi đợt");
          if (chgBatch) { lastActionAt = now; chgBatch.click(); scheduleDomAssist(0); return; }
        } else if (step === "BATCH") {
          const chgPeriod = findChangeButton("thay đổi kỳ");
          if (chgPeriod) { lastActionAt = now; chgPeriod.click(); scheduleDomAssist(0); return; }
        }
      }
      return;
    }

    const disabled =
      matched.getAttribute("aria-disabled") === "true" ||
      matched.hasAttribute("disabled");
    // If PERIOD or BATCH card is still disabled (stale 30s React Query cache right at 08:00), escape cache!
    if (disabled && (step === "PERIOD" || step === "BATCH")) {
      maybeEscapeStalePeriodsCache("đợt còn kẹt trạng thái Chưa mở");
      return;
    }
    staleOpenSince = 0;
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
      scheduleDomAssist(0);
      return;
    }

    const nextBtn = findButtonByText(activePanel, "tiếp theo");
    if (nextBtn && !nextBtn.disabled) {
      lastActionAt = now;
      nextBtn.click();
      scheduleDomAssist(0);
    }
  }

  function scheduleDomAssist(delayMs = 16) {
    if (!uiMounted) return;
    if (domDebounceTimer) clearTimeout(domDebounceTimer);
    if (delayMs <= 0 && typeof window.requestAnimationFrame === "function") {
      domDebounceTimer = setTimeout(() => {
        domDebounceTimer = null;
        window.requestAnimationFrame(inspectAndAssistDom);
      }, 0);
      return;
    }
    domDebounceTimer = setTimeout(() => {
      domDebounceTimer = null;
      inspectAndAssistDom();
    }, delayMs);
  }

  function startAssistant() {
    mountUi();
    const observer = new MutationObserver(() => scheduleDomAssist());
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["aria-pressed", "aria-disabled", "class"],
    });

    // Dynamic zero-hour refresh based on registerOpenAt from /v1/exam/periods (no hardcoded date!)
    setInterval(() => {
      const clk = document.getElementById("hsa-clk");
      if (clk) clk.textContent = fmtServerClock();
      if (!window.location.pathname.startsWith("/dang-ky-thi") || !dynamicOpenTimesMs.length) return;
      const nowMs = getServerNowMs();
      for (const openMs of dynamicOpenTimesMs) {
        const delta = nowMs - openMs;
        if (delta >= 100 && delta <= 4000 && !triggeredOpenWindows.has(openMs)) {
          triggeredOpenWindows.add(openMs);
          // rot() in Step 2 (BATCH) evaluates eZe(batch, Di()) without an internal timer!
          // Re-mounting Step 2 via "Thay đổi Kỳ thi" wakes rot() in ~30ms (SPA, zero 3MB reload) + triggers availability preload!
          const activePanel = document.querySelector(".ant-collapse-item-active");
          const onBatchStep = activePanel && detectActiveStep(activePanel) === "BATCH";
          const chgPeriod = onBatchStep ? findChangeButton("thay đổi kỳ") : null;
          triggerReconnectRefetch();
          if (isUsingLocalEngine()) recomputeLocalPlan(true);
          else pollBotTarget();
          if (chgPeriod && !chgPeriod.disabled) {
            chgPeriod.click();
            setInfo("🔔 Đúng giờ mở cổng — đánh thức danh sách đợt thi (0ms SPA)!");
          } else {
            setInfo("🔔 Đã tới giờ mở cổng — đang làm mới danh sách đợt thi...");
          }
          scheduleDomAssist(60);
        }
      }
    }, 250);

    if (IS_LOCAL_MOCK) {
      PAGE_WIN.addEventListener("hsa-sim-state", (ev) => {
        const started = Boolean(ev && ev.detail && ev.detail.started);
        simStarted = started;
        lastAutoConfirmedKey = "";
        lastHighlightedConfirm = false;
        renderBar();
        if (simStarted) {
          if (isUsingLocalEngine()) recomputeLocalPlan(true);
          else pollBotTarget();
          scheduleDomAssist(0);
        } else {
          clearHighlights();
          stopTitleBlink();
        }
      });
      // Quick one-time sim_started check on local simulator so Local Mode doesn't wait for Sim panel's first poll
      fetch("/__mock__/rush", { headers: { Accept: "application/json" } })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (d && typeof d.sim_started === "boolean") {
            simStarted = d.sim_started;
            recomputeLocalPlan(true);
            renderBar();
          }
        })
        .catch(() => {});
    }

    // Safety hydrate: only if script mounted AFTER React's initial /v1/exam/periods fetch (zero extra reqs otherwise!)
    setTimeout(() => {
      if (!sawPeriodsRequest && !observedPeriods.length && (window.location.pathname.startsWith("/dang-ky-thi") || window.location.pathname === "/")) {
        fetch(hsaApiUrl("/v1/exam/periods"), {
          method: "GET",
          credentials: "include",
          headers: { Accept: "application/json" },
        }).catch(() => {});
      }
    }, 450);

    if (runMode === "hybrid") pollBotTarget();
    else recomputeLocalPlan(true);
    setInterval(() => {
      if (runMode === "hybrid") pollBotTarget();
    }, POLL_MS);
    setInterval(inspectAndAssistDom, DOM_FALLBACK_MS);
  }

  if (document.body) {
    startAssistant();
  } else {
    document.addEventListener("DOMContentLoaded", startAssistant, { once: true });
  }
})();
