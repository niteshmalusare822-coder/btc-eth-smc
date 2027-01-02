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
const SYMBOLS = ["BTC", "ETH", "SOL", "XRP", "AVAX", "LINK", "DOGE", "ADA", "DEXE", "BANK", "BNB", "SUI", "HBAR", "LTC", "BCH", "DOT", "1000PEPE", "XAU", "SKYAI"];
const REFRESH_MS = 30000;
const SENTIMENT_REFRESH_MS = 300000;
const PRICE_REFRESH_MS = 3000;
/* Render free tier cold-starts in ~50s+ and a cold /api/signals computes
 * all symbols sequentially, so the old 25s abort fired on essentially every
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
#status{min-height:40px;display:flex;align-items:center;justify-content:center;text-align:center}
.coin-card{min-height:250px}
.sig{font-size:13px;line-height:1.55;min-height:205px}
.sig .fresh-slot{min-height:34px;margin:8px 0}
.sig .livepx{min-height:16px}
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
.sig.greyed{opacity:.55}
.sig .fresh{padding:6px;border-radius:6px;font-size:11px;margin:8px 0;border:1px solid}
.sig .fresh.stale{background:rgba(210,153,34,.12);border-color:#d29922;color:#d29922}
.sig .fresh.bad{background:rgba(218,54,51,.12);border-color:#da3633;color:#ff7b72}
.sig .livepx{color:#8b949e;font-size:11px;margin-top:4px}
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
#early-watch{max-width:900px;margin:12px auto 0;color:#ddd}
#market-shock{max-width:900px;margin:12px auto 0}
.shock-banner{border:2px solid #d29922;border-radius:10px;padding:12px;
  background:rgba(210,153,34,.16);color:#f0c75e;text-align:center}
.shock-banner b{font-size:15px;letter-spacing:.04em}
.shock-banner .sub{color:#e8d9a8;font-size:12px;margin-top:4px}
.ew{border:1px solid #5c6bc0;border-radius:10px;padding:12px;background:rgba(92,107,192,.08)}
.ew h3{margin:0 0 4px;font-size:14px;letter-spacing:.04em}
.ew .sub{color:#8b949e;font-size:11px;margin-bottom:8px}
.ew-card{border-top:1px solid #2a2a3e;padding:8px 0;font-size:12px;line-height:1.55}
.ew-card b.dir-buy{color:#3fb950}.ew-card b.dir-sell{color:#ff7b72}
.ew-card.zone-near{background:rgba(46,160,67,.12);border-left:3px solid #2ea043;padding-left:8px}
.q-best{color:#3fb950;font-weight:700}.q-watch{color:#d29922;font-weight:700}.q-weak{color:#8b949e;font-weight:700}
.bias-warn{color:#ff7b72;font-weight:700}.zone-near-tag{color:#3fb950;font-weight:700}
.lbl{color:#8b949e;font-size:10px;text-transform:uppercase;margin:12px 0 4px}
/* Simple mode: cost/risk/score/tier/reasons/diagnostics live in .more,
 * hidden until the Details toggle adds body.show-details. The toggle
 * state is on <body>, so 30s re-renders never reset it (blink fix). */
.more{display:none}
body.show-details .more{display:block}
.sig .more,.ew-card .more{border-top:1px dashed #2a2a3e;margin-top:8px;padding-top:6px;color:#8b949e;font-size:12px}
.details-bar{max-width:900px;margin:10px auto 0;text-align:right;padding:0 4px}
.details-toggle{background:#21262d;color:#e6edf3;border:1px solid #3a3a4e;
  border-radius:16px;padding:5px 14px;font-size:12px;cursor:pointer}
.details-toggle[aria-pressed="true"]{border-color:#5c6bc0;color:#fff}
.simple-meta{color:#c9d1d9;font-size:12px;margin-top:6px}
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
  if (!el) return;
  const c = colour || "#8b949e";
  if (el.textContent !== text) el.textContent = text;
  if (el.style.color !== c) el.style.color = c;
}

/* --- Blink fix: in-place DOM morphing ---------------------------------
 * Polls used to replace every card's innerHTML, so the whole grid
 * repainted and heights jumped. updateCard() skips identical HTML
 * outright and otherwise morphs the existing DOM node by node,
 * touching only changed text/attributes. Live-price text (updated
 * every 3s in place) is preserved across signal renders so a 30s
 * signal poll never reverts it to the older signal price. */
const cardHtmlCache = new Map();
/* Structural signature: sequence of element tags+classes. Positional
 * morphing across a structure change (banner row added/removed,
 * flat<->setup card) shifted nodes and left ghost/duplicate rows
 * visible in the browser. Same signature -> morph text/attrs in
 * place; different signature -> ONE atomic replaceChildren(), so
 * old and new card never coexist in the DOM. */
function structureSignature(node) {
  if (node.nodeType !== Node.ELEMENT_NODE) return "#text";
  const kids = [...node.childNodes].map(structureSignature).join(",");
  return `${node.nodeName}.${node.className}[${kids}]`;
}
function morphNode(oldNode, newNode) {
  if (oldNode.nodeType === Node.TEXT_NODE) {
    if (oldNode.textContent !== newNode.textContent) {
      oldNode.textContent = newNode.textContent;
    }
    return;
  }
  if (oldNode.nodeType !== Node.ELEMENT_NODE) return;
  for (const attr of [...oldNode.attributes]) {
    if (!newNode.hasAttribute(attr.name)) oldNode.removeAttribute(attr.name);
  }
  for (const attr of [...newNode.attributes]) {
    if (oldNode.getAttribute(attr.name) !== attr.value) {
      oldNode.setAttribute(attr.name, attr.value);
    }
  }
  const oldKids = [...oldNode.childNodes];
  const newKids = [...newNode.childNodes];
  /* Same signature guarantees equal length and matching node kinds. */
  for (let i = 0; i < oldKids.length; i++) morphNode(oldKids[i], newKids[i]);
}
function updateCard(el, html) {
  if (!el) return;
  /* Keyed container invariant: exactly one .sig child, ever. Prune
   * any ghost duplicates left by older renders before deciding. */
  const sigs = el.querySelectorAll(":scope > .sig");
  sigs.forEach((n, i) => { if (i > 0) n.remove(); });
  if (cardHtmlCache.get(el.id) === html && sigs.length === 1) return;
  cardHtmlCache.set(el.id, html);
  const livePx = el.querySelector(".livepx")?.textContent || "";
  const price = el.querySelector(".px")?.textContent || "";
  const tpl = document.createElement("template");
  tpl.innerHTML = html.trim();
  const fresh = tpl.content.firstElementChild;
  const existing = el.firstElementChild;
  if (!fresh) return;
  if (!existing || el.childElementCount !== 1 ||
      structureSignature(existing) !== structureSignature(fresh)) {
    el.replaceChildren(fresh);  // atomic: no ghost, no duplicate
  } else {
    morphNode(existing, fresh);
  }
  const lp = el.querySelector(".livepx");
  if (lp && livePx && lp.textContent !== livePx) lp.textContent = livePx;
  const pxEl = el.querySelector(".px");
  const sig = el.querySelector(".sig");
  const isFresh = !sig || ["FRESH_SIGNAL","FRESH_NO_TRADE",""].includes(sig.dataset.freshness || "");
  if (pxEl && price && livePx && isFresh && pxEl.textContent !== price) {
    pxEl.textContent = price;
  }
}
function setHtmlIfChanged(el, html) {
  if (el && cardHtmlCache.get(el.id) !== html) {
    cardHtmlCache.set(el.id, html);
    el.innerHTML = html;
  }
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

function fmtIST(value) {
  if (!value) return "—";
  const d = new Date(typeof value === "number" ? value * 1000 : value);
  return isNaN(d) ? String(value) : d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short"}) + " IST";
}
function freshnessBanner(s) {
  const st = s.freshness_state;
  if (!st || st === "FRESH_SIGNAL" || st === "FRESH_NO_TRADE") return `<div class="fresh-slot"></div>`;
  const age = s.data_age_sec != null ? ` · data ${Math.round(s.data_age_sec / 60)}m old` : "";
  const err = s.refresh_error ? ` · refresh failed: ${s.refresh_error}` : s.refreshing ? " · refreshing…" : "";
  const label = st === "DATA_UNAVAILABLE" ? "🔴 DATA UNAVAILABLE — not a NO TRADE decision"
    : st === "EXPIRED" ? "EXPIRED SETUP — levels are historical only"
    : "🟠 STALE — not actionable";
  return `<div class="fresh-slot fresh ${st === "STALE" ? "stale" : "bad"}">${label}${age} · data as of ${fmtIST(s.data_asof || s.signal_generated_at)}${err}</div>`;
}
function livePxLine(s) {
  return s.live_price != null
    ? `<div class="livepx">Live price ${px(s.live_price)} · ${fmtIST(s.live_price_at)} · ${s.live_price_source || "coindcx"}</div>`
    : `<div class="livepx"></div>`;
}
function deltaLine(s) {
  const d = s && s.delta;
  if (!d || !d.available) return `<div class="why delta">Delta: unavailable (unvalidated)</div>`;
  const sign = d.delta_5m > 0 ? "+" : "";
  return `<div class="why delta">Delta 5m ${sign}${d.delta_5m} · ${d.strength} · ${d.trend} (unvalidated)</div>`;
}
function deltaDetails(s) {
  const d = s && s.delta;
  if (!d || !d.available) return "";
  const align = s.delta_alignment
    ? ` · delta ${s.delta_alignment > 0 ? "with +1" : "against −1"}` : "";
  return `Delta cumulative ${d.cumulative_delta}${align}`;
}
function qualityBadge(w) {
  if (!w || !w.quality_label) return "";
  return `<span class="q-${String(w.quality_label).toLowerCase()}">${w.quality_label}</span>`;
}
function distanceExpiryLine(distancePct, expiresAt) {
  const dist = distancePct != null ? `Distance ${distancePct}%` : "";
  const exp = expiresAt ? `expires ${fmtIST(expiresAt)}` : "";
  const line = [dist, exp].filter(Boolean).join(" · ");
  return line ? `<div class="simple-meta">${line}</div>` : "";
}
function entryDistancePct(s, entry) {
  if (s.watch_candidate && s.watch_candidate.distance_pct != null) {
    return s.watch_candidate.distance_pct;
  }
  if (s.distance_pct != null) return s.distance_pct;
  const price = s.live_price ?? s.price;
  return (entry != null && price)
    ? Math.round(Math.abs(entry - price) / price * 1000) / 1000 : null;
}
function setupAgeMin(s) {
  const t = s.setup_confirmed_ts ? new Date(s.setup_confirmed_ts).getTime() : NaN;
  return isNaN(t) ? (s.setup_age_min ?? "—") : Math.round((Date.now() - t) / 60000);
}

/* A NO_TRADE renders its reason and all available gate state. */
function nearestPoiLine(s) {
  const n = s.nearest_poi || s.watchlist;
  if (!n) return `<div class="why">Watchlist: no POI within validity</div>`;
  const miss = (n.missing || []).join(", ") || "nothing — awaiting 5M trigger";
  return `<div class="why">Watchlist nearest POI: ${n.poi_quality} ${n.zone_bottom}–${n.zone_top} · entry ${n.entry} · ${n.distance_pct}% away · score ${n.context_score ?? "—"} · tier ${n.poi_tier ?? "—"} · missing: ${miss}</div>`;
}
function nearestPoiSimple(s) {
  const n = s.nearest_poi || s.watchlist;
  if (!n) return `<div class="why">No entry setup right now.</div>`;
  return `<div class="simple-meta">Nearest zone ${px(n.zone_bottom)}–${px(n.zone_top)} · entry ${px(n.entry)} · ${n.distance_pct ?? "—"}% away</div>`;
}

/* Mitigated distinction (display only): never_live = mitigated at confirmation,
   never went live; zone_broken = was live, then the zone broke. */
function mitigatedBadge(s) {
  if (!s || (s.setup_state || s.nearest_poi?.state) !== "SETUP_MITIGATED") return "";
  const kind = s.mitigated_kind || s.nearest_poi?.mitigated_kind;
  if (kind === "never_live")
    return ` <span class="bias-warn">⚠️ mitigated at confirmation — never went live</span>`;
  if (kind === "zone_broken")
    return ` <span class="bias-warn">⚠️ zone broken — setup mitigated</span>`;
  return ` <span class="bias-warn">⚠️ setup mitigated</span>`;
}
/* BOS FORMING shadow (display only): forming 15m candle beyond swing
   level. It can repaint — not confirmed, not BEST/paper. */
function bosBadge(s) {
  const b = s && s.bos_forming;
  if (!b || !b.forming) return "";
  return ` <span class="bias-warn">👀 BOS FORMING ${b.direction} — not confirmed (shadow)</span>`;
}
/* MARKET SHOCK warning (display only): fast BTC/ETH move from live
   CoinDCX data. Hidden when calm; never changes signals/BEST. */
function renderMarketShock(d) {
  const el = document.getElementById("market-shock");
  if (!el) return;
  const s = d && d.market_shock;
  if (!s || !s.active) { setHtmlIfChanged(el, ""); return; }
  const pct = Number(s.pct || 0);
  const sign = pct > 0 ? "+" : "";
  setHtmlIfChanged(el, `<div class="shock-banner"><b>⚠️ MARKET SHOCK — high volatility</b>`
    + `<div class="sub">${s.symbol} ${sign}${pct.toFixed(2)}% in ${s.window_min} min`
    + ` · trade carefully, do not chase</div></div>`);
}
function renderBosForming(d) {
  const el = document.getElementById("bos-forming");
  if (!el) return;
  const rows = (d && d.results || []).filter(r => r.bos_forming && r.bos_forming.forming)
    .sort((a, b) => (a.bos_forming.distance_pct ?? 99) - (b.bos_forming.distance_pct ?? 99));
  const shown = rows.slice(0, 5);
  const log = (d && d.bos_forming_log) || {};
  const cards = shown.map(r => `<div class="ew-card"><b>${r.symbol}/USDT</b> `
    + `<b class="dir-${r.bos_forming.direction === "BUY" ? "buy" : "sell"}">${r.bos_forming.direction}</b>`
    + ` level ${px(r.bos_forming.level)} · forming close ${px(r.bos_forming.forming_close)}`
    + ` · distance ${Number(r.bos_forming.distance_pct ?? 0).toFixed(3)}%`
    + `<br><span class="why">Zone may be live — check on CoinDCX, consider a pending limit. Confirmation only on candle close; this is not a BEST/paper signal.</span></div>`).join("")
    + (rows.length > shown.length ? `<div class="ew-card">+${rows.length - shown.length} more BOS forming (farther away).</div>` : "");
  setHtmlIfChanged(el, `<div class="ew"><h3>👀 BOS FORMING — not confirmed (shadow)</h3>`
    + `<div class="sub">Forming 15m candle is crossing the swing level. It can repaint. Nearest top 5 only. Forward log: ${log.forming_seen ?? 0} seen · ${log.converted ?? 0} confirmed.</div>`
    + `${rows.length ? cards : `<div class="ew-card">No BOS forming right now.</div>`}</div>`);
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
    : s.freshness_state === "DATA_UNAVAILABLE" || s.action === "NO_DATA" ? "DATA UNAVAILABLE"
    : s.freshness_state === "EXPIRED" ? "EXPIRED SETUP"
    : s.freshness_state === "STALE" ? "STALE — NO TRADE (not fresh)"
    : "NO TRADE";
  const statusClass = cancelled ? "flat"
    : s.action === "WATCHING" ? "watching"
    : s.action === "ENTRY_READY" ? "ready"
    : "flat";

  const setupLabel = s.setup_15m ? (s.poi_quality || "setup")
    : s.setup_state === "SETUP_EXPIRED" ? "expired"
    : s.setup_state === "SETUP_MITIGATED" ? "mitigated"
    : "none";
  const greyed = ["STALE","EXPIRED","DATA_UNAVAILABLE"].includes(s.freshness_state);
  return `<div class="sig ${greyed ? "greyed" : ""}" data-freshness="${s.freshness_state || ""}">
    <span class="act ${statusClass}">${status}</span>
    ${freshnessBanner(s)}
    <div class="px">${px(s.price)}</div>
    ${livePxLine(s)}
    ${deltaLine(s)}
    ${nearestPoiSimple(s)}
    ${(mitigatedBadge(s) || bosBadge(s)) ? `<div class="simple-meta">${mitigatedBadge(s)}${bosBadge(s)}</div>` : ""}
    ${distanceExpiryLine(null, s.expires_at)}
    <div class="more">
      <div class="chips">
        ${chip("1H", bias, bias === "BULLISH" || bias === "BEARISH")}
        ${chip("15M", setupLabel, !!s.setup_15m)}
        ${chip("5M", trig, trig !== "none" && trig !== "")}
      </div>
      <div class="why">${s.reason || s.error || "no alignment"}</div>
      ${nearestPoiLine(s)}
      <div class="why">Score ${s.context_score ?? s.nearest_poi?.context_score ?? "—"} · tier ${s.poi_tier ?? s.nearest_poi?.poi_tier ?? "—"}${(s.missing||[]).length ? " · missing: " + s.missing.join(", ") : ""}</div>
      <div class="why">${deltaDetails(s)}</div>
      <div class="src">${s.blocker ? s.blocker + " · " : ""}${s.source || ""} · ⏱️ ${signalTime(s)}</div>
    </div>
  </div>`;
}

function tpRow(tp) {
  if (!tp) return "";
  const dead = tp.reachable ? "" : "dead";
  const note = tp.reachable ? `${tp.r_multiple}R` :
    `<span style="color:#8b949e">${tp.note}</span>`;
  return `<tr class="${dead}"><td>${tp.level}</td><td>${px(tp.price)}</td>
    <td colspan="2">${note}</td></tr>`;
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
  const freshSignal = s.paper_actionable && s.freshness_state === "FRESH_SIGNAL";
  const status = s.freshness_state === "DATA_UNAVAILABLE" ? "DATA UNAVAILABLE — not actionable"
    : s.freshness_state === "EXPIRED" ? "EXPIRED SETUP — not actionable"
    : s.freshness_state === "STALE" ? "STALE SETUP — not actionable"
    : freshSignal ? `${watchState} — paper only, not live`
    : waiting ? "SETUP WAITING RETEST — not actionable"
    : blocked ? "SETUP BLOCKED"
    : `${side} SETUP (${watchState} — not actionable)`;
  const poi = s.poi_quality || s.zone?.poi_quality ||
    (s.zone?.has_fvg ? "OB + FVG" : "OB/FVG");
  const entry = s.entry ?? s.entry_level;
  const stop = s.sl ?? s.stop_level;
  const wcTps = s.watch_candidate || {};
  const tpRows = [s.tp1 || wcTps.tp1, s.tp2 || wcTps.tp2, s.tp3 || wcTps.tp3].filter(tp => tp && tp.price).map(tp => {
    const reachable = tp.reachable !== false;
    return `<tr class="${reachable ? "" : "dead"}"><td>${tp.level || "TP"}</td>
      <td>${px(tp.price)}</td>
      <td colspan="2">${reachable ? `${tp.r_multiple || "—"}R` : (tp.note || "unreachable")}</td></tr>`;
  }).join("");

  const greyed = ["STALE","EXPIRED","DATA_UNAVAILABLE"].includes(s.freshness_state);
  return `<div class="sig ${greyed ? "greyed" : ""}" data-freshness="${s.freshness_state || ""}">
    <span class="act setup ${dir}">${status}</span>
    ${freshnessBanner(s)}
    <div class="px">${px(s.price)}</div>
    ${livePxLine(s)}
    ${deltaLine(s)}
    <div class="simple-meta">${qualityBadge(s.watch_candidate)}${s.symbol === "SKYAI" || s.observation_only ? ` <span class="bias-warn">⚠️ HIGH RISK · unvalidated · observation only</span>` : ""}${s.watch_candidate?.bias_warning ? ` <span class="bias-warn">⚠️ against 1H bias</span>` : ""}${s.watch_candidate?.tp1_passed ? ` <span class="bias-warn">⚠️ TP1 already passed — do not chase</span>` : ""}${s.watch_candidate?.tp_warning ? ` <span class="bias-warn">⚠️ TP not reachable</span>` : ""}${s.watch_candidate?.zone_near ? ` <span class="zone-near-tag">📍 near zone — time for a pending limit</span>` : ""}${mitigatedBadge(s)}${bosBadge(s)}</div>
    ${s.watch_candidate?.tp1_passed ? `<div class="why">TP1 already passed — setup missed, entry/SL/TP removed from the actionable display. Do not chase; wait for a new setup.</div>` : `<table>
      ${entry != null ? `<tr><td>Entry</td><td>${px(entry)}</td><td colspan="2">zone ${s.entry_zone ? s.entry_zone.map(px).join("–") : (s.zone ? px(s.zone.bottom) + "–" + px(s.zone.top) : "—")}</td></tr>` : ""}
      ${stop != null ? `<tr class="sl"><td>SL</td><td>${px(stop)}</td><td colspan="2"></td></tr>` : ""}
      ${tpRows}
    </table>`}
    ${distanceExpiryLine(entryDistancePct(s, entry), s.expires_at || s.setup_expires_ts)}
    ${freshSignal ? `<div class="why">Cross-verify on CoinDCX — the scanner does not place orders.</div>` : ""}
    <div class="more">
      <div class="chips">
        ${chip("1H", bias, bias === "BULLISH" || bias === "BEARISH")}
        ${chip("15M", poi, !!s.setup_15m)}
        ${chip("5M", s.trigger_5m || "informational", false)}
      </div>
      <div class="why">${s.reason || "Valid 15M setup; waiting for the planned entry."}</div>
      ${nearestPoiLine(s)}
      <div class="why">Score ${s.context_score ?? "—"} · tier ${s.poi_tier ?? "—"}${s.watch_candidate?.quality_score != null ? " · quality score " + s.watch_candidate.quality_score : ""}${s.cost_in_r != null ? " · cost " + Number(s.cost_in_r).toFixed(2) + "R" : ""}${s.risk_inr != null ? " · risk " + inr(s.risk_inr) : ""} · ${(s.reasons || []).join(" · ") || poi}${(s.missing || []).length ? " · missing: " + s.missing.join(", ") : ""} · age ${setupAgeMin(s)}m · invalidation ${s.invalidation ?? stop ?? "—"}</div>
      <div class="why">${deltaDetails(s.watch_candidate || s)}</div>
      <div class="src">${s.blocker || s.order_status || "PENDING_LIMIT"} · no price chasing · ${s.source || ""} · ⏱️ ${signalTime(s)}</div>
    </div>
  </div>`;
}

function renderTicket(s) {
  const dir = s.action === "BUY" ? "buy" : "sell";
  const warn = s.tradeable ? "" :
    `<div class="warn">⚠️ Not tradeable — reason in Details.</div>`;
  const warnDetail = s.tradeable ? "" :
    `Fee is ${(s.cost_in_r * 100).toFixed(0)}% of the stop distance — above the ${s.max_cost_pct ?? '?'}% limit. Flagged not tradeable. `;

  const greyed = ["STALE","EXPIRED","DATA_UNAVAILABLE"].includes(s.freshness_state);
  return `<div class="sig ${greyed ? "greyed" : ""}" data-freshness="${s.freshness_state || ""}">
    <span class="act ${dir}">${greyed ? s.freshness_state + " — not actionable" : s.action}</span>
    ${freshnessBanner(s)}
    <div class="px">${px(s.price)}</div>
    ${livePxLine(s)}
    ${deltaLine(s)}
    <div class="simple-meta">${qualityBadge(s.watch_candidate)}</div>
    ${warn}
    <table>
      <tr><td>Entry</td><td>${px(s.entry)}</td><td colspan="2">zone ${s.entry_zone ? s.entry_zone.map(px).join("–") : (s.zone ? px(s.zone.bottom) + "–" + px(s.zone.top) : "—")}</td></tr>
      <tr class="sl"><td>SL</td><td>${px(s.sl)}</td><td colspan="2"></td></tr>
      ${tpRow(s.tp1)}${tpRow(s.tp2)}${tpRow(s.tp3)}
    </table>
    ${distanceExpiryLine(entryDistancePct(s, s.entry), s.expires_at)}
    <div class="more">
      <div class="chips">
        ${chip("1H", s.htf_bias_1h, true)}
        ${chip("15M", s.zone && s.zone.has_fvg ? "OB+FVG" : "OB", true)}
        ${chip("5M(info)", s.trigger_5m, true)}
      </div>
      <div class="why">${warnDetail}TP net: ${[s.tp1, s.tp2, s.tp3].filter(Boolean).map(t => `${t.level} ${inr(t.net_inr)}`).join(" · ")}</div>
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
      <div class="why">${deltaDetails(s.watch_candidate || s)}</div>
      <div class="src">${s.source || ""} · ⏱️ <b>Signal Time:</b> ${signalTime(s)}</div>
    </div>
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
      const sig = card ? card.querySelector(".sig") : null;
      const el = card ? card.querySelector(".px") : null;
      const fresh = !sig || ["FRESH_SIGNAL","FRESH_NO_TRADE",""].includes(sig.dataset.freshness || "");
      if (el && fresh && info.live_price != null && info.age_sec < 10) {
        const t = px(info.live_price);
        if (el.textContent !== t) el.textContent = t;
      }
      const lp = card ? card.querySelector(".livepx") : null;
      if (lp && info.live_price != null) {
        const t = `Live price ${px(info.live_price)} · ${new Date().toLocaleTimeString("en-IN", {timeZone:"Asia/Kolkata"})} IST · ${info.source || "coindcx"}`;
        if (lp.textContent !== t) lp.textContent = t;
      }
    });
  } catch (e) {
    // silent — 30s full poll recovers automatically
  } finally {
    livePricesLoading = false;
  }
}


/* Early WATCH: confirmed setups shown at confirmation time so a manual
 * pending limit can be prepared before price runs away. Fresh only;
 * backend watch_candidates already excludes stale/expired. Rendered
 * in place via setHtmlIfChanged (no blink regression). */
function renderEarlyWatch(d) {
  const el = document.getElementById("early-watch");
  if (!el) return;
  const list = (d && d.watch_candidates) || [];
  const tp = t => t && t.price != null ? px(t.price) + (t.r_multiple != null ? ` (${Number(t.r_multiple).toFixed(2)}R)` : "") : "—";
  const cards = list.map(w => `
    <div class="ew-card${w.zone_near ? " zone-near" : ""}">
      ${qualityBadge(w) || `<span class="q-watch">WATCH</span>`}
      <b class="dir-${w.direction === "BUY" ? "buy" : "sell"}">${w.direction}</b>
      <b>${w.symbol}/USDT${w.symbol === "XAU" ? " · GOLD" : ""}</b>
      ${w.symbol === "SKYAI" || w.observation_only ? `<span class="bias-warn">⚠️ HIGH RISK · unvalidated · observation only</span>` : ""}
      ${w.paper_actionable ? "· PAPER signal" : w.observation_only ? "· observation only" : "· confirmation pending"}
      ${w.bias_warning ? `<span class="bias-warn">⚠️ against 1H bias</span>` : ""}
      ${w.tp1_passed ? `<span class="bias-warn">⚠️ TP1 already passed — do not chase</span>` : ""}
      ${w.tp_warning ? `<span class="bias-warn">⚠️ TP not reachable</span>` : ""}
      ${w.zone_near ? `<span class="zone-near-tag">📍 near zone — time for a pending limit</span>` : ""}
      <br>Entry ${px(w.entry)} (zone ${w.entry_zone ? w.entry_zone.map(px).join("–") : "—"})
      · SL ${px(w.sl)} · TP1 ${tp(w.tp1)} · TP2 ${tp(w.tp2)} · TP3 ${tp(w.tp3)}
      <br>${deltaLine(w).replace(/<\/?div[^>]*>/g, "")}
      <br>Distance ${w.distance_pct ?? "—"}% · expires ${fmtIST(w.expires_at)}
      <div class="more">score ${w.context_score ?? "—"} · tier ${w.poi_tier ?? "—"}${w.quality_score != null ? " · quality score " + w.quality_score : ""}${w.cost_in_r != null ? " · cost " + Number(w.cost_in_r).toFixed(2) + "R" : ""} · source ${w.source || "coindcx"}
      <br>${deltaDetails(w)}
      <br><span class="why">${(w.reasons || []).join(" · ")}${(w.missing || []).length ? " · missing: " + w.missing.join(", ") : ""}</span></div>
    </div>`).join("");
  setHtmlIfChanged(el, `<div class="ew"><h3>👀 EARLY WATCH — for pending limit</h3>
    <div class="sub">Shown as soon as the setup confirms. Cross-verify on CoinDCX; the scanner does not place orders.</div>
    ${list.length ? cards : `<div class="ew-card">No confirmed WATCH setup right now.</div>`}
    </div>`);
}

async function loadSignals() {
  if (signalsLoading) return;
  signalsLoading = true;
  const targets = {};
  SYMBOLS.forEach(s => {
    const el = document.getElementById(s.toLowerCase() + "-content");
    targets[s] = el;
    if (el && !el.innerHTML.trim()) {
      updateCard(el, `<div class="sig"><div class="why">Loading…</div></div>`);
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

        /* Dedupe by symbol (last wins): a duplicated result row must
         * never render a card twice in one poll. */
        [...new Map((d.results || []).map(s => [s.symbol, s])).values()].forEach(s => {
          const el = targets[s.symbol];
          if (!el) return;
          updateCard(el, (s.action === "PAPER_BUY" || s.action === "PAPER_SELL")
            ? renderSetup(s)
            : (s.action === "BUY" || s.action === "SELL")
            ? renderTicket(s)
            // Render valid setups even if a separate gate blocks taking the trade.
            : s.setup_15m
              ? renderSetup(s)
              : renderFlat(s));
          el.dataset.loaded = "1";
        });

        renderMarketShock(d);
        renderBosForming(d);
        renderEarlyWatch(d);
        const n = d.paper_actionable ?? d.actionable ?? 0;
        const nNow = d.paper_actionable_now ?? n;
        const nOther = d.paper_actionable_other ?? 0;
        const profileNote = d.profile_label ? ` · ${d.profile_label}` : "";
        const results = d.results || [];
        const setupCount = results.filter(s => s.setup_15m && s.freshness_state === "FRESH_SIGNAL" || s.setup_15m && s.freshness_state === "FRESH_NO_TRADE").length;
        const freshCount = d.fresh_count ?? (results.length - (d.stale_results || 0)) ?? results.filter(s => ["FRESH_SIGNAL","FRESH_NO_TRADE"].includes(s.freshness_state)).length;
        const allFresh = results.length > 0 && freshCount === results.length;
        const head = allFresh ? "🟢 Live"
          : (d.unavailable_count > 0 ? "🔴 Data unavailable" : "🟠 Stale");
        const counts = ` · ${freshCount}/${results.length} fresh${d.stale_count ? ` · ${d.stale_count} stale` : ""}${d.expired_count ? ` · ${d.expired_count} expired` : ""}${d.unavailable_count ? ` · ${d.unavailable_count} unavailable` : ""}`;
        setStatus(`${head} · ${nNow} paper signals now · ${nOther} expiring/far/weak · ${setupCount} 15M setups${counts}${profileNote} · data as of ${fmtIST(d.data_asof_oldest || d.served_at)}`,
          allFresh ? "#2ea043" : (d.unavailable_count > 0 ? "#da3633" : "#d29922"));
        if (!allFresh && !(d.unavailable_count === results.length)) {
          setTimeout(loadSignals, 7000);  // fast repoll while stale
        }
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
        updateCard(el, `<div class="sig"><div class="why">API unreachable — retrying…</div></div>`);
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
    setHtmlIfChanged(el, `<div class="verdict wait"><b>MEASURING</b>
      <p>${REPORT_WINDOW_LABEL}</p><p>${note}</p></div>`);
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
          setHtmlIfChanged(el, `<div class="verdict ${v.profitable ? "good" : "bad"}">
            <b>${v.profitable ? "EDGE FOUND" : "NO EDGE"}</b>${staleNote}
            <p>${REPORT_WINDOW_LABEL}</p>
            <p>${v.statement || "no verdict returned"}</p></div>`);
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
    setHtmlIfChanged(el, `<div class="verdict wait"><b>UNMEASURED</b>
      <p>${REPORT_WINDOW_LABEL}</p>
      <p>Could not reach the report endpoint (${e.name === "AbortError" ? "timed out" : e.message}) after retries. The latest stored audit result remains the source of truth until the report endpoint is available.</p></div>`);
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
function injectDetailsToggle() {
  if (document.getElementById("details-toggle")) return;
  const bar = document.createElement("div");
  bar.className = "details-bar";
  const btn = document.createElement("button");
  btn.id = "details-toggle";
  btn.className = "details-toggle";
  btn.type = "button";
  const apply = (show) => {
    document.body.classList.toggle("show-details", show);
    btn.setAttribute("aria-pressed", show ? "true" : "false");
    btn.textContent = show ? "Hide details" : "Show details";
  };
  let show = false;
  try { show = localStorage.getItem("smc-show-details") === "1"; } catch (e) {}
  apply(show);
  btn.addEventListener("click", () => {
    show = !document.body.classList.contains("show-details");
    apply(show);
    try { localStorage.setItem("smc-show-details", show ? "1" : "0"); } catch (e) {}
  });
  bar.appendChild(btn);
  const ew = document.getElementById("early-watch");
  if (ew && ew.parentNode) ew.parentNode.insertBefore(bar, ew);
  else document.body.appendChild(bar);
}

document.addEventListener("DOMContentLoaded", () => {
  injectCss();
  injectDetailsToggle();
  const tf = document.getElementById("bt-tf");
  if (tf) {
    tf.innerHTML = `<option>1H bias · 15M setup · 5M entry</option>`;
    tf.disabled = true;
  }

  const viabilityEl = document.getElementById("viability");
  if (viabilityEl) {
    setHtmlIfChanged(viabilityEl, `<div class="verdict wait"><b>WAITING</b>
      <p>${REPORT_WINDOW_LABEL}</p>
      <p>Viability report loads after the first signals response, so it does not compete with the signals scan on a cold start.</p></div>`);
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
      if (sentEl && sentEl.innerText !== `${sentiment} (${value}/100)`) sentEl.innerText = `${sentiment} (${value}/100)`;
    }
  } catch (error) {
    console.log("Sentiment load error", error);
    const sentEl = document.getElementById("sentiment-text");
    if (sentEl) sentEl.innerText = "Unavailable";
  }
}
