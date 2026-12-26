/* script.js — wired to the SMC multi-timeframe API.
 *
 * Written against the EXISTING index.html, so no HTML or CSS changes are
 * needed. Element ids used: #status, #viability, #btc-content, #eth-content,
 * #dexe-content, #bank-content.
 *
 * Styles are injected from here, so style.css does not need touching either.
 *
 * The strategy uses 1H bias, 15M setup, and 5M entry quality. A setup card
 * reports the actual 15M setup side separately from the 1H directional bias.
 */

const API = "https://btc-eth-smc.onrender.com";
const SYMBOLS = ["BTC", "ETH", "SOL", "XRP", "AVAX", "LINK", "DOGE", "ADA", "DEXE", "BANK", "BNB", "SUI", "HBAR", "LTC", "BCH", "DOT", "1000PEPE"];
const REFRESH_MS = 30000;
const SENTIMENT_REFRESH_MS = 300000;
const PRICE_REFRESH_MS = 3000;
/* Render free tier cold-starts in ~50s+ and a cold /api/signals computes
 * 17 symbols sequentially, so the old 25s abort fired on essentially every
 * cold load and blanked every card. First attempt gets 90s; retries get
 * 45s (the server keeps computing / caches, so a retry usually lands on a
 * warm cache) with backoff between attempts. */
const SIGNALS_TIMEOUT_MS = 90000;
const SIGNALS_RETRY_TIMEOUT_MS = 45000;
const SIGNALS_MAX_ATTEMPTS = 3;
const SIGNALS_BACKOFF_MS = [2000, 5000];
let signalsLoading = false;
let signalsLoadedOnce = false;
let viabilityStarted = false;

const CSS = `
.sig{font-size:13px;line-height:1.55}
.sig .act{display:inline-block;padding:3px 10px;border-radius:20px;
  font-size:11px;font-weight:700;letter-spacing:.05em;margin-bottom:8px}
.sig .act.buy{background:#2ea043;color:#fff}
.sig .act.sell{background:#da3633;color:#fff}
.sig .act.setup{background:#5c6bc0;color:#fff}
.sig .act.flat{background:#484f58;color:#fff}
.sig .px{font-size:20px;font-weight:600;margin:4px 0 8px}
.sig .chips{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px}
.sig .chip{font-size:10px;padding:3px 7px;border-radius:4px;
  border:1px solid #3a3a4e;color:#8b949e}
.sig .chip.on{color:#e6edf3;border-color:#5c6bc0}
.sig table{width:100%;border-collapse:collapse;margin:8px 0}
.sig td{padding:4px 3px;border-bottom:1px solid #2a2a3e;font-size:12px}
.sig tr.sl td{color:#da3633}
.sig tr.dead{opacity:.4}
.sig .kv{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0}
.sig .kv label{display:block;color:#8b949e;font-size:10px;text-transform:uppercase}
.sig .kv b{font-size:13px}
.sig .why{color:#8b949e;font-size:12px;margin-top:8px}
.sig .src{color:#484f58;font-size:10px;margin-top:5px}
.sig .warn{background:rgba(210,153,34,.12);border:1px solid #d29922;
  color:#d29922;padding:7px;border-radius:6px;font-size:11px;margin:8px 0}
.verdict{padding:14px;border-radius:10px;border:1px solid}
.verdict.good{background:rgba(46,160,67,.1);border-color:#2ea043}
.verdict.bad{background:rgba(218,54,51,.1);border-color:#da3633}
.verdict.wait{background:rgba(92,107,192,.1);border-color:#5c6bc0}
.verdict b{font-size:14px;letter-spacing:.04em;color:#fff}
.verdict p{margin:6px 0 0;font-size:13px;color:#ccc}
.arms{width:100%;border-collapse:collapse;font-size:12px;margin:10px 0}
.arms th{color:#8b949e;font-size:10px;text-transform:uppercase;
  text-align:left;padding:5px 4px;border-bottom:1px solid #333}
.arms td{padding:5px 4px;border-bottom:1px solid #2a2a3e}
.arms tr.hero td{color:#e6edf3;font-weight:600}
.mtf-meta{display:flex;gap:14px;flex-wrap:wrap;color:#8b949e;font-size:11px;margin-top:8px}
.fine{color:#484f58;font-size:11px;margin-top:10px}
.lbl{color:#8b949e;font-size:10px;text-transform:uppercase;margin:12px 0 4px}
`;

function injectCss() {
  if (document.getElementById("sig-css")) return;
  const s = document.createElement("style");
  s.id = "sig-css";
  s.textContent = CSS;
  document.head.appendChild(s);
}

const inr = n => (n === null || n === undefined || isNaN(n)) ? "—" :
  "₹" + Number(n).toLocaleString("en-IN", { maximumFractionDigits: 0 });
const px = n => (n === null || n === undefined || isNaN(n)) ? "—" :
  Number(n).toLocaleString("en-US", { maximumFractionDigits: 6 });
const pc = n => (n === null || n === undefined || isNaN(n)) ? "—" :
  Number(n).toFixed(2) + "%";

function setStatus(text, colour) {
  const el = document.getElementById("status");
  if (el) { el.textContent = text; el.style.color = colour || "#8b949e"; }
}

function chip(label, value, on) {
  return `<span class="chip ${on ? "on" : ""}">${label} ${value}</span>`;
}

function signalTime(s) {
  const value = s.signal_generated_at || s.last_closed;
  return value
    ? new Date(value).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short"
      }) + " IST"
    : "";
}

/* A NO_TRADE renders its reason and all available gate state. */
function nearestPoiLine(s) {
  const n = s.nearest_poi || s.watchlist;
  if (!n) return `<div class="why">Watchlist: no POI within validity</div>`;
  const miss = (n.missing || []).join(", ") || "nothing — awaiting 5M trigger";
  return `<div class="why">Watchlist nearest POI: ${n.poi_quality} ${n.zone_bottom}–${n.zone_top} · entry ${n.entry} · ${n.distance_pct}% away · score ${n.context_score ?? "—"} · tier ${n.poi_tier ?? "—"} · missing: ${miss}</div>`;
}
function renderFlat(s) {
  const bias = s.htf_bias_1h || "—";
  const trig = s.trigger_5m || "none";
  const cancelled = s.blocker === "FORWARD_ENTRY_NEAR_MISS" ||
    s.blocker === "FORWARD_ENTRY_STALE";
  const status = cancelled
    ? ((bias === "BULLISH" ? "BUY" : bias === "BEARISH" ? "SELL" : "ENTRY") + " CANCELLED")
    : s.action === "WATCHING" ? "WATCHING"
    : s.action === "ENTRY_READY" ? "ENTRY READY"
    : s.action === "NO_DATA" ? "NO DATA"
    : "NO TRADE";
  const statusClass = cancelled ? "flat"
    : s.action === "WATCHING" ? "watching"
    : s.action === "ENTRY_READY" ? "ready"
    : "flat";

  const setupLabel = s.setup_15m ? (s.poi_quality || "setup")
    : s.setup_state === "SETUP_EXPIRED" ? "expired"
    : s.setup_state === "SETUP_MITIGATED" ? "mitigated"
    : "none";
  return `<div class="sig">
    <span class="act ${statusClass}">${status}</span>
    <div class="px">${px(s.price)}</div>
    <div class="chips">
      ${chip("1H", bias, bias === "BULLISH" || bias === "BEARISH")}
      ${chip("15M", setupLabel, !!s.setup_15m)}
      ${chip("5M", trig, trig !== "none" && trig !== "")}
    </div>
    <div class="why">${s.reason || s.error || "no alignment"}</div>
    ${nearestPoiLine(s)}
    <div class="why">Score ${s.context_score ?? s.nearest_poi?.context_score ?? "—"} · tier ${s.poi_tier ?? s.nearest_poi?.poi_tier ?? "—"}${(s.missing||[]).length ? " · missing: " + s.missing.join(", ") : ""}</div>
    <div class="src">${s.blocker ? s.blocker + " · " : ""}${s.source || ""} · ⏱️ ${signalTime(s)}</div>
  </div>`;
}

function tpRow(tp) {
  if (!tp) return "";
  const dead = tp.reachable ? "" : "dead";
  const note = tp.reachable ? `${tp.r_multiple}R` :
    `<span style="color:#8b949e">${tp.note}</span>`;
  return `<tr class="${dead}"><td>${tp.level}</td><td>${px(tp.price)}</td>
    <td>${inr(tp.net_inr)}</td><td>${note}</td></tr>`;
}

function renderSetup(s) {
  const bias = s.htf_bias_1h || "—";
  // The setup direction is not necessarily the 1H bias (wrong-way setups are
  // displayed as blocked). Never label a setup BUY/SELL using bias alone.
  const rawSide = s.setup_side || s.setup_15m_side || s.side || "";
  const setupSide = String(rawSide).toLowerCase();
  const isBull = setupSide === "bull" || setupSide === "buy";
  const isBear = setupSide === "bear" || setupSide === "sell";
  const side = isBull ? "BUY" : isBear ? "SELL" : "SETUP";
  const dir = isBull ? "buy" : isBear ? "sell" : "flat";
  const blocked = s.action === "NO_TRADE";
  // renderSetup only runs for non-actionable actions (BUY/SELL use
  // renderTicket), so never label these as a plain BUY/SELL setup.
  const watchState = s.action === "TOUCHED" ? "TOUCHED"
    : s.action === "PAPER_BUY" ? "PAPER BUY"
    : s.action === "PAPER_SELL" ? "PAPER SELL" : "WATCHING";
  const waiting = s.blocker === "AWAITING_RETEST" ||
    s.setup_state === "WAITING_FOR_RETEST";
  const status = s.paper_actionable ? `${watchState} — paper only, not live`
    : waiting ? "SETUP WAITING RETEST — not actionable"
    : blocked ? "SETUP BLOCKED"
    : `${side} SETUP (${watchState} — not actionable)`;
  const poi = s.poi_quality || s.zone?.poi_quality ||
    (s.zone?.has_fvg ? "OB + FVG" : "OB/FVG");
  const entry = s.entry ?? s.entry_level;
  const stop = s.sl ?? s.stop_level;
  const tpRows = [s.tp1, s.tp2, s.tp3].filter(tp => tp && tp.price).map(tp => {
    const reachable = tp.reachable !== false;
    return `<tr class="${reachable ? "" : "dead"}"><td>${tp.level || "TP"}</td>
      <td>${px(tp.price)}</td><td>${inr(tp.net_inr || 0)}</td>
      <td>${reachable ? `${tp.r_multiple || "—"}R` : (tp.note || "unreachable")}</td></tr>`;
  }).join("");

  return `<div class="sig">
    <span class="act setup ${dir}">${status}</span>
    <div class="px">${px(s.price)}</div>
    <div class="chips">
      ${chip("1H", bias, bias === "BULLISH" || bias === "BEARISH")}
      ${chip("15M", poi, !!s.setup_15m)}
      ${chip("5M", s.trigger_5m || "informational", false)}
    </div>
    <table>
      ${entry != null ? `<tr><td>Entry</td><td>${px(entry)}</td><td colspan="2">planned POI limit</td></tr>` : ""}
      ${stop != null ? `<tr class="sl"><td>SL</td><td>${px(stop)}</td><td colspan="2">planned stop</td></tr>` : ""}
      ${tpRows}
    </table>
    <div class="why">${s.reason || "Valid 15M setup; waiting for the planned entry."}</div>
    ${nearestPoiLine(s)}
    <div class="why">Score ${s.context_score ?? "—"} · tier ${s.poi_tier ?? "—"} · ${(s.reasons || []).join(" · ") || poi}${(s.missing || []).length ? " · missing: " + s.missing.join(", ") : ""} · age ${s.setup_age_min ?? "—"}m · expires ${s.expires_at || s.setup_expires_ts || "—"} · invalidation ${s.invalidation ?? stop ?? "—"} · zone ${s.entry_zone ? s.entry_zone.join("–") : (s.zone ? s.zone.bottom + "–" + s.zone.top : "—")}</div>
    ${s.paper_actionable ? `<div class="why">${s.manual_verify || "Scanner only — cross-verify on CoinDCX before any manual trade; no orders placed."}</div>` : ""}
    <div class="src">${s.blocker || s.order_status || "PENDING_LIMIT"} · no price chasing · ${s.source || ""} · ⏱️ ${signalTime(s)}</div>
  </div>`;
}

function renderTicket(s) {
  const dir = s.action === "BUY" ? "buy" : "sell";
  const warn = s.tradeable ? "" :
    `<div class="warn">Fee is ${(s.cost_in_r * 100).toFixed(0)}% of the stop distance — above the ${s.max_cost_pct ?? '?'}% limit. Flagged not tradeable.</div>`;

  return `<div class="sig">
    <span class="act ${dir}">${s.action}</span>
    <div class="px">${px(s.price)}</div>
    <div class="chips">
      ${chip("1H", s.htf_bias_1h, true)}
      ${chip("15M", s.zone && s.zone.has_fvg ? "OB+FVG" : "OB", true)}
      ${chip("5M(info)", s.trigger_5m, true)}
    </div>
    ${warn}
    <table>
      <tr><td>Entry</td><td>${px(s.entry)}</td><td colspan="2">limit at ${s.zone?.entry_mode || "planned level"}</td></tr>
      <tr class="sl"><td>SL</td><td>${px(s.sl)}</td><td>${inr(s.risk_inr)}</td><td>${pc(s.sl_distance_pct)}</td></tr>
      ${tpRow(s.tp1)}${tpRow(s.tp2)}${tpRow(s.tp3)}
    </table>
    <div class="kv">
      <div><label>Size</label><b>${px(s.position_size_qty)}</b></div>
      <div><label>Notional</label><b>${inr(s.notional_inr)}</b></div>
      <div><label>Margin</label><b>${inr(s.margin_inr)}</b></div>
      <div><label>Leverage</label><b>${s.leverage_used}x</b></div>
      <div><label>Risk</label><b>${inr(s.risk_inr)}</b></div>
      <div><label>R:R</label><b>${s.risk_reward ?? "—"}</b></div>
      <div><label>Fees</label><b>${inr(s.fees_inr)}</b></div>
      <div><label>Slippage</label><b>${inr(s.slippage_inr)}</b></div>
    </div>
    <div class="why">${s.reason || ""}</div>
    <div class="src">${s.source || ""} · ⏱️ <b>Signal Time:</b> ${signalTime(s)}</div>
  </div>`;
}

let livePricesLoading = false;
let livePricesSeq = 0;
let livePricesAppliedSeq = 0;
async function loadLivePrices() {
  /* Timeout + in-flight + sequence guards: overlapping 3s polls used
   * to be able to complete out of order, letting an older price
   * overwrite a newer one, and a hung fetch accumulated polls. */
  if (livePricesLoading) return;
  livePricesLoading = true;
  const seq = ++livePricesSeq;
  try {
    const ctrl = new AbortController();
    const killer = setTimeout(() => ctrl.abort(), 8000);
    let d;
    try {
      const r = await fetch(`${API}/api/live-prices`,
        { cache: "no-store", signal: ctrl.signal });
      if (!r.ok) return;
      d = await r.json();
    } finally {
      clearTimeout(killer);
    }
    if (seq < livePricesAppliedSeq) return;  // stale response, ignore
    livePricesAppliedSeq = seq;
    Object.entries(d.prices || {}).forEach(([sym, info]) => {
      const card = document.getElementById(sym.toLowerCase() + "-content");
      const el = card ? card.querySelector(".px") : null;
      if (el && info.live_price != null && info.age_sec < 10) {
        el.textContent = px(info.live_price);
      }
    });
  } catch (e) {
    // silent — 30s full poll recovers automatically
  } finally {
    livePricesLoading = false;
  }
}

async function loadSignals() {
  if (signalsLoading) return;
  signalsLoading = true;
  const targets = {};
  SYMBOLS.forEach(s => {
    const el = document.getElementById(s.toLowerCase() + "-content");
    targets[s] = el;
    if (el && !el.innerHTML.trim()) {
      el.innerHTML = `<div class="sig"><div class="why">Loading…</div></div>`;
    }
  });

  let lastError = null;
  try {
    for (let attempt = 1; attempt <= SIGNALS_MAX_ATTEMPTS; attempt++) {
      try {
        if (attempt > 1) {
          setStatus(`🟡 Server waking — retrying signals (attempt ${attempt}/${SIGNALS_MAX_ATTEMPTS})…`,
            "#d29922");
        } else {
          /* Status must move during attempt 1 too: a slow scan used
           * to leave the previous "Live" line frozen for 24-45s. */
          setStatus(signalsLoadedOnce
            ? "🟡 Refreshing signals…"
            : "🟡 Loading signals — server may be waking…", "#d29922");
        }
        const ctrl = new AbortController();
        const killer = setTimeout(() => ctrl.abort(),
          attempt === 1 ? SIGNALS_TIMEOUT_MS : SIGNALS_RETRY_TIMEOUT_MS);
        let r;
        try {
          r = await fetch(`${API}/api/signals`, { cache: "no-store", signal: ctrl.signal });
        } finally {
          clearTimeout(killer);
        }
        if (!r.ok) throw new Error("HTTP " + r.status);
        const d = await r.json();

        (d.results || []).forEach(s => {
          const el = targets[s.symbol];
          if (!el) return;
          el.innerHTML = (s.action === "PAPER_BUY" || s.action === "PAPER_SELL")
            ? renderSetup(s)
            : (s.action === "BUY" || s.action === "SELL")
            ? renderTicket(s)
            // Render valid setups even if a separate gate blocks taking the trade.
            : s.setup_15m
              ? renderSetup(s)
              : renderFlat(s);
          el.dataset.loaded = "1";
        });

        const n = d.paper_actionable ?? d.actionable ?? 0;
        const profileNote = d.profile_label ? ` · ${d.profile_label}` : "";
        const setupCount = (d.results || []).filter(s => s.setup_15m).length;
        const staleNote = d.stale_results
          ? ` · ${d.stale_results} refreshing` : "";
        setStatus(`🟢 Live · ${n} paper signals · ${setupCount} 15M setups${staleNote}${profileNote} · ${new Date().toLocaleTimeString("en-IN")}`,
          n > 0 || setupCount > 0 ? "#2ea043" : "#8b949e");
        signalsLoadedOnce = true;
        /* Viability (/api/report/ETH?bars=2000) is a 3-arm diagnostic backtest. It used to
         * fire on page load in parallel with the first signals scan and
         * compete for the same single Render worker. Start it only after
         * signals have loaded once; it is not awaited, so its own timeout
         * never blocks the signals poll. */
        if (!viabilityStarted) {
          viabilityStarted = true;
          loadViability();
        }
        return;
      } catch (e) {
        lastError = e;
        if (attempt < SIGNALS_MAX_ATTEMPTS) {
          await new Promise(res =>
            setTimeout(res, SIGNALS_BACKOFF_MS[attempt - 1] || 5000));
        }
      }
    }
    throw lastError || new Error("signals unavailable");
  } catch (e) {
    const msg = e.name === "AbortError" ? "timed out — server may be waking" : e.message;
    setStatus(signalsLoadedOnce
      ? `🟡 Disconnected (${msg}) — showing last known signals, retrying`
      : `🟡 Server waking (${msg}) — retrying`, "#d29922");
    /* Never blank a card that already shows real data: keep the stale
     * card. Only placeholders that never loaded get the unreachable note. */
    SYMBOLS.forEach(s => {
      const el = targets[s];
      if (el && el.dataset.loaded !== "1") {
        el.innerHTML = `<div class="sig"><div class="why">API unreachable — retrying…</div></div>`;
      }
    });
  } finally {
    signalsLoading = false;
  }
}

let viabilityLoading = false;
/* Dashboard viability uses a 2,000-bar diagnostic window only.
 * Research/full-history reports keep the backend 30,000-bar default. */
const DASHBOARD_REPORT_BARS = 2000;
const REPORT_WINDOW_LABEL =
  "9-Day Diagnostic Window — Not Valid for Edge/Profitability Assessment";
async function loadViability(symbol = "ETH") {
  const el = document.getElementById("viability");
  if (!el || viabilityLoading) return;
  viabilityLoading = true;
  const showMeasuring = (note) => {
    el.innerHTML = `<div class="verdict wait"><b>MEASURING</b>
      <p>${REPORT_WINDOW_LABEL}</p><p>${note}</p></div>`;
  };
  showMeasuring(`Running three arms on ${symbol}. The first run after a cold start takes a minute.`);
  /* The report endpoint is stale-while-revalidate: it answers 202
   * {pending:true} while the first computation runs in the
   * background, and serves the previous verdict (labelled stale)
   * during refreshes. Poll with backoff instead of one 120s shot
   * that left the panel UNMEASURED until manual reload. */
  const MAX_POLLS = 24;            // ~6 minutes of polling, bounded
  let delayMs = 5000;
  try {
    for (let poll = 1; poll <= MAX_POLLS; poll++) {
      try {
        const ctrl = new AbortController();
        const killer = setTimeout(() => ctrl.abort(), 30000);
        let r, d;
        try {
          r = await fetch(`${API}/api/report/${symbol}?bars=${DASHBOARD_REPORT_BARS}`,
            { signal: ctrl.signal, cache: "no-store" });
          d = await r.json().catch(() => ({}));
        } finally {
          clearTimeout(killer);
        }
        if (r.status === 202 || d.pending) {
          showMeasuring(`Report is computing in the background (poll ${poll}/${MAX_POLLS}). Signals above stay live meanwhile.`);
          delayMs = Math.max(delayMs, (d.retry_after_sec || 15) * 1000);
        } else if (!r.ok) {
          throw new Error("HTTP " + r.status);
        } else {
          const v = d.verdict || {};
          const staleNote = d.stale
            ? ` <span>(previous report, ${Math.round((d.cache_age_sec || 0) / 60)} min old — refreshing)</span>`
            : "";
          el.innerHTML = `<div class="verdict ${v.profitable ? "good" : "bad"}">
            <b>${v.profitable ? "EDGE FOUND" : "NO EDGE"}</b>${staleNote}
            <p>${REPORT_WINDOW_LABEL}</p>
            <p>${v.statement || "no verdict returned"}</p></div>`;
          return;
        }
      } catch (e) {
        if (poll === MAX_POLLS) throw e;
        showMeasuring(`Report endpoint unreachable (${e.name === "AbortError" ? "timed out" : e.message}) — retrying (poll ${poll}/${MAX_POLLS})…`);
      }
      await new Promise(res => setTimeout(res, delayMs));
      delayMs = Math.min(delayMs * 1.5, 30000);
    }
    throw new Error("report still computing after polling");
  } catch (e) {
    el.innerHTML = `<div class="verdict wait"><b>UNMEASURED</b>
      <p>${REPORT_WINDOW_LABEL}</p>
      <p>Could not reach the report endpoint (${e.name === "AbortError" ? "timed out" : e.message}) after retries. The latest stored audit result remains the source of truth until the report endpoint is available.</p></div>`;
  } finally {
    viabilityLoading = false;
  }
}

function armRow(m) {
  if (!m || !m.trades) {
    return `<tr><td>${m ? m.arm : "—"}</td><td colspan="7">no trades</td></tr>`;
  }
  const hero = m.arm === "SMC_MTF" ? "hero" : "";
  return `<tr class="${hero}">
    <td>${m.arm}</td><td>${m.trades}</td><td>${m.win_rate_pct}%</td>
    <td>${m.profit_factor ?? "—"}</td><td>${inr(m.expectancy_inr)}</td>
    <td>${inr(m.net_pnl_inr)}</td><td>${inr(m.max_drawdown_inr)}</td>
    <td>${m.median_cost_in_r}</td></tr>`;
}

/* Fixed multi-timeframe engine: 1H bias, 15M setup, 5M entry. */
document.addEventListener("DOMContentLoaded", () => {
  injectCss();
  const tf = document.getElementById("bt-tf");
  if (tf) {
    tf.innerHTML = `<option>1H bias · 15M setup · 5M entry</option>`;
    tf.disabled = true;
  }

  const viabilityEl = document.getElementById("viability");
  if (viabilityEl) {
    viabilityEl.innerHTML = `<div class="verdict wait"><b>WAITING</b>
      <p>${REPORT_WINDOW_LABEL}</p>
      <p>Viability report loads after the first signals response, so it does not compete with the signals scan on a cold start.</p></div>`;
  }
  loadSignals();
  loadMarketSentiment();
  setInterval(loadSignals, REFRESH_MS);
  setInterval(loadLivePrices, PRICE_REFRESH_MS);
  setInterval(loadMarketSentiment, SENTIMENT_REFRESH_MS);
});

async function loadMarketSentiment() {
  try {
    const res = await fetch("https://api.alternative.me/fng/");
    const result = await res.json();
    if (result && result.data && result.data.length > 0) {
      const sentiment = result.data[0].value_classification;
      const value = result.data[0].value;
      const sentEl = document.getElementById("sentiment-text");
      if (sentEl) sentEl.innerText = `${sentiment} (${value}/100)`;
    }
  } catch (error) {
    console.log("Sentiment load error", error);
    const sentEl = document.getElementById("sentiment-text");
    if (sentEl) sentEl.innerText = "Unavailable";
  }
}
