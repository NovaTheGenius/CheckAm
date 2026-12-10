// CheckAm frontend: vanilla JS, no build step.
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[\u202A-\u202E\u2066-\u2069\u200B\u200E\u200F\u2060\uFEFF\u061C]/g, "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SYM = { USD: "$", NGN: "₦", EUR: "€", GBP: "£", INR: "₹", BRL: "R$", IDR: "Rp", TRY: "₺", AED: "AED ", PHP: "₱", KES: "KSh ", ZAR: "R", GHS: "GH₵" };
const DEFAULT_AMOUNT = { USD: 50, NGN: 50000, EUR: 50, GBP: 40, INR: 4000, BRL: 250, IDR: 800000, TRY: 1700, AED: 180, PHP: 2900, KES: 6500, ZAR: 900, GHS: 600 };
const MINT_RE = /[1-9A-HJ-NP-Za-km-z]{32,44}/;
const CG = "https://www.coingecko.com/en/api?utm_source=checkam&utm_medium=referral";

const num = (n, d = 0) => Number(n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
// Money: no decimals for big amounts (₦49,982), two for small ($49.91)
const money = (n, cur) => (SYM[cur] || cur + " ") + num(n, Math.abs(n) >= 1000 ? 0 : 2);
// Compact for big secondary numbers: ₦16.2M
const compact = (n, cur) => (SYM[cur] || cur + " ") + (Math.abs(n) >= 1e6 ? Number(n).toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 }) : num(n, Math.abs(n) >= 1000 ? 0 : 2));
// Tiny prices the way traders read them: $0.0₅2135
function price(p, cur = "USD") {
  const s = SYM[cur] || cur + " ";
  if (!p) return s + "0";
  if (p >= 1) return s + num(p, p >= 1000 ? 0 : 2);
  if (p >= 0.01) return s + p.toPrecision(4).replace(/0+$/, "");
  const zeros = Math.floor(-Math.log10(p)) - 1;
  const digits = Math.round(p * 10 ** (zeros + 5)).toString().slice(0, 4);
  return s + "0.0<sub>" + zeros + "</sub>" + digits;
}

// ---------- languages (strings live in i18n.js) ----------
const I18N = window.CHECKAM_I18N, LANGS = window.CHECKAM_LANGS;
function pickLang() {
  const saved = localStorage.getItem("checkam.lang");
  if (saved && I18N[saved]) return saved;
  const nav = (navigator.language || "en").toLowerCase();
  if (nav.startsWith("tl") || nav.startsWith("fil")) return "fil";
  const two = nav.slice(0, 2);
  return I18N[two] ? two : "en";
}
let LANG = pickLang();
const t = (k, ...a) => {
  const v = (I18N[LANG] && I18N[LANG][k] !== undefined) ? I18N[LANG][k] : I18N.en[k];
  if (typeof v === "function") return v(...a);
  return typeof v === "string" ? v.replace(/\{(\d)\}/g, (_, i) => a[i] ?? "") : v;
};
const vword = (v) => t("v." + v) || v;
const age = (h) => (h < 1 ? t("u.min", Math.max(1, Math.round(h * 60))) : h < 48 ? t("u.h", Math.round(h))
  : h < 24 * 60 ? t("u.d", Math.round(h / 24)) : t("u.y", (h / 24 / 365).toFixed(1)));
const locale = () => ({ pcm: "en-NG", fil: "fil-PH" }[LANG] || LANG);

function applyLang() {
  const rtl = (window.CHECKAM_RTL || []).includes(LANG);
  document.documentElement.lang = LANG;
  document.documentElement.dir = rtl ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  // our own strings with a link slotted in
  $("alsoTg").innerHTML = esc(I18N[LANG]["also.tg.p"] || I18N.en["also.tg.p"]).replace("{0}", '<a href="https://t.me/AskCheckAm_BOT">@AskCheckAm_BOT</a>');
  $("alsoRec").innerHTML = esc(I18N[LANG]["also.rec.p"] || I18N.en["also.rec.p"]).replace("{0}", `<a href="/receipts">${esc(t("proof.link"))}</a>`);
  $("langSel").value = LANG;
  if (!$("checkBtn").disabled) $("checkBtn").textContent = t("form.go");
  if (lastResult) { render(lastResult); if (lastSeen !== undefined) renderSeen(lastSeen); }
  renderDesk();
  renderChips();
}
$("langSel").innerHTML = LANGS.map(([code, name]) => `<option value="${code}">${esc(name)}</option>`).join("");
$("langSel").addEventListener("change", () => {
  LANG = I18N[$("langSel").value] ? $("langSel").value : "en";
  localStorage.setItem("checkam.lang", LANG);
  applyLang();
});

const SAMPLE_SHILL = "$LAURA is SENDING TONIGHT 🚀 1M mc before morning!! Whales are loading, dev is doxxed, NOT A RUG. Remake your losses here, don't miss it: GS7SUwpzeVuwibC52hfZKsy73CkxtbLn75n3ryYXmPU7";

// ---------- currency: USD first, naira always one glance away ----------
function savedCurrency() {
  const saved = localStorage.getItem("checkam.cur");
  return saved && DEFAULT_AMOUNT[saved] ? saved : "USD";
}
function setCurrency(cur, resetAmount = true) {
  $("currency").value = cur;
  if (resetAmount) $("sim").value = DEFAULT_AMOUNT[cur] || 50;
}
setCurrency(savedCurrency());
$("currency").addEventListener("change", () => { localStorage.setItem("checkam.cur", $("currency").value); setCurrency($("currency").value); });

// Secondary line: naira under every main figure (or dollars, if you picked naira)
function second(d, amountInCur) {
  const toNgn = d.sim_amount ? d.sim_ngn / d.sim_amount : 0;      // 1 unit of the chosen currency in NGN
  if (d.currency === "NGN") {
    const usd = d.usd_ngn ? amountInCur / d.usd_ngn : 0;
    return usd ? "≈ " + money(usd, "USD") : "";
  }
  return toNgn ? "≈ " + compact(amountInCur * toNgn, "NGN") : "";
}
const usdSecond = (d, usd) => {
  if (!d.usd_ngn) return "";
  return d.currency === "NGN" || d.currency === "USD" ? "≈ " + compact(usd * d.usd_ngn, "NGN") : "≈ " + compact(usd * d.usd_ngn, "NGN");
};

// ---------- inputs ----------
$("pasteBtn").addEventListener("click", async () => {
  try { $("q").value = (await navigator.clipboard.readText()).trim(); $("q").focus(); } catch { $("q").focus(); }
});
$("form").addEventListener("submit", (e) => { e.preventDefault(); check(); });
document.querySelectorAll(".try button").forEach((b) => b.addEventListener("click", () => { $("q").value = b.dataset.q; check(); }));

// ---------- loading copy that says what's actually happening ----------
let stepTimer;
function loading(on) {
  $("checkBtn").disabled = on;
  $("checkBtn").textContent = on ? t("form.going") : t("form.go");
  clearInterval(stepTimer);
  if (on) {
    const steps = t("steps");
    let i = 0; $("status").className = "status"; $("status").textContent = steps[0];
    stepTimer = setInterval(() => { i = Math.min(i + 1, steps.length - 1); $("status").textContent = t("steps")[i]; }, 900);
  } else $("status").textContent = "";
}

// ---------- render helpers ----------
const COLORS = ["#16150f", "#4a473e", "#77736a", "#a29d90", "#c4bfb2"];
function holdersBlock(d) {
  const hs = d.top_holders || [];
  if (!hs.length) return `<p class="nothing">${t("h.none")}</p>`;
  const segs = hs.map((h, i) => {
    const color = h.label === "Everyone else" ? "transparent" : (h.tag ? "#d9c9a3" : COLORS[i % COLORS.length]);
    return { ...h, color };
  });
  const bar = segs.map((s) => `<span style="width:${Math.max(0, s.pct)}%;background:${s.color}" title="${esc(s.label)} ${num(s.pct, 1)}%"></span>`).join("");
  const legend = segs.map((s) => `<li><i style="background:${s.color === "transparent" ? "var(--line)" : s.color}"></i>${esc(s.label)}
      ${s.tag ? `<span class="lp">pool</span>` : ""}<span class="pct">${num(s.pct, 1)}%</span></li>`).join("");
  const t10 = d.top10_pct == null ? "" : `<p class="note">${esc(t("h.top10", "\u0000")).replace("\u0000", `<b class="mono">${num(d.top10_pct, 1)}%</b>`)}</p>`;
  return `<div class="bar">${bar}</div><ul class="legend">${legend}</ul>${t10}`;
}

function summaryLine(d, bad, warn) {
  if (d.honeypot === true) return t("sum.honeypot");
  if (bad.length) return t("sum.bad", bad.length) + (warn.length ? " " + t("sum.watch", warn.length) : "");
  if (warn.length) return t("sum.warn", warn.length);
  return t("sum.ok", d.flags.length);
}

function moneyBlock(d) {
  const put = money(d.sim_amount, d.currency);
  const put2 = second(d, d.sim_amount);
  const putTxt = put + (put2 ? ` <span class="alt-cur">(${put2})</span>` : "");
  if (d.honeypot === true) {
    return `<div class="r-sec money bad"><p class="k">${t("money.hp.k", putTxt)}</p>
      <p class="big">${t("money.hp.big")}</p>
      <p class="sub">${t("money.hp.sub")}</p></div>`;
  }
  const how = d.exit_method === "jupiter" ? t("money.jup") : t("money.est");
  const pct = d.exit_pct;
  const back2 = second(d, d.exit_recovered);
  return `<div class="r-sec money"><p class="k">${t("money.k", putTxt)}</p>
    <p class="big"><span class="mono">${money(d.exit_recovered, d.currency)}</span>${back2 ? `<span class="alt-big mono">${back2}</span>` : ""}</p>
    <p class="sub">${t("money.sub", num(Math.floor(pct * 10) / 10, pct >= 99 ? 1 : 0))}${d.sim_price_impact_pct >= 0.1 ? " " + t("money.impact", num(d.sim_price_impact_pct, 1)) : ""} ${how}</p></div>`;
}

function actionsBlock(d) {
  const share = `<div class="share">
      <a href="https://wa.me/?text=${encodeURIComponent(d.share_text + " " + location.origin + "/t/" + d.address)}" target="_blank" rel="noopener">WhatsApp</a>
      <a href="https://twitter.com/intent/tweet?text=${encodeURIComponent(d.share_text)}&url=${encodeURIComponent(location.origin + "/t/" + d.address)}" target="_blank" rel="noopener">${t("a.x")}</a>
      <a href="/api/sharecard?address=${encodeURIComponent(d.address)}&currency=${d.currency}" target="_blank" rel="noopener">${t("a.save")}</a>
      </div><button type="button" class="askline" id="askAbout">${t("a.ask")} →</button>`;
  if (d.can_buy) {
    return `<div class="r-sec actions r-acts"><div class="row2">
        <a class="btn" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">${t("a.swap")}</a>
        <a class="btn alt" href="${esc(d.phantom_url)}" target="_blank" rel="noopener">${t("a.phantom")}</a></div>${share}</div>`;
  }
  if (d.buy_caution) {
    return `<div class="r-sec actions r-acts">
        <button class="btn warnbtn" id="reveal" type="button">${t("a.reveal")}</button>
        <a class="btn hidden" id="swapLink" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">${t("a.swap")}</a>${share}</div>`;
  }
  return `<div class="r-sec actions r-acts">
      <a class="btn redbtn" href="https://wa.me/?text=${encodeURIComponent("Careful with " + d.symbol + ". " + d.share_text + " " + location.origin + "/t/" + d.address)}" target="_blank" rel="noopener">${t("a.warn")}</a>
      <p class="why">${t("a.why")}</p>${share}</div>`;
}

let lastResult = null, lastSeen;
function render(d) {
  const findings = d.flags.filter((f) => f.status === "bad" || f.status === "warn" ||
    (f.status === "info" && /Regulated|Sell test/.test(f.label)));
  const bad = d.flags.filter((f) => f.status === "bad"), warn = d.flags.filter((f) => f.status === "warn");
  const rest = d.flags.filter((f) => !findings.includes(f));
  const v = { green: "v-green", amber: "v-amber", red: "v-red" }[d.verdict_color] || "v-amber";

  const li = (f) => `<li><span class="dot ${f.status}"></span><div><b>${esc(f.label)}</b>
         <p>${esc(f.detail)}</p><small>${esc(f.source)}</small></div></li>`;
  const SHOW = 4, head = findings.slice(0, SHOW), tail = findings.slice(SHOW);
  const findingsHtml = findings.length
    ? `<ul class="findings">${head.map(li).join("")}</ul>` +
      (tail.length ? `<details class="more"><summary>${t("f.more", tail.length)}</summary><ul class="findings">${tail.map(li).join("")}</ul></details>` : "")
    : `<p class="nothing">${t("f.none")}</p>`;
  const allHtml = rest.length ? `<details class="all"><summary>${findings.length ? t("f.passed") : t("f.all")} (${rest.length})</summary>
      <ul>${rest.map((f) => `<li><span class="dot ${f.status}"></span><div>${esc(f.label)} <span>· ${esc(f.source)}</span></div></li>`).join("")}</ul></details>` : "";

  const trend = d.holder_trend_pct ? ` <small>${d.holder_trend_pct > 0 ? "+" : ""}${num(d.holder_trend_pct, 1)}% 24h</small>` : "";
  const ngnPrice = d.usd_ngn ? d.price_usd * d.usd_ngn : d.price_ngn;
  const altPrice = d.currency === "NGN" ? null
    : (d.currency === "USD" ? [t("k.inNgn"), price(ngnPrice, "NGN")] : [`${t("k.price")} (${d.currency})`, price(d.price_local, d.currency)]);
  const sub2 = (usd) => (d.usd_ngn && usd ? ` <small>${usdSecond(d, usd)}</small>` : "");
  const facts = [
    [t("k.price"), price(d.price_usd) + (d.price_change_24h != null ? ` <small>${d.price_change_24h > 0 ? "+" : ""}${num(d.price_change_24h, 1)}%</small>` : "")],
    altPrice,
    d.currency === "NGN" ? [`${t("k.price")} (NGN)`, price(d.price_local, "NGN")] : null,
    [t("k.liq"), "$" + num(d.liquidity_usd) + sub2(d.liquidity_usd)],
    d.market_cap_usd ? [t("k.mcap"), "$" + num(d.market_cap_usd) + sub2(d.market_cap_usd)] : null,
    [t("k.age"), age(d.pool_age_hours)],
    d.holder_count ? [t("k.holders"), num(d.holder_count) + trend] : null,
    [t("k.sells"), t("k.sells.v", num(d.sell_pressure_pct))],
  ].filter(Boolean).map(([k, val]) => `<div><dt>${k}</dt><dd>${val}</dd></div>`).join("");

  $("result").innerHTML = `
    <div class="r-band">
      <div class="r-sec r-head">
        ${d.image_url ? `<img src="${esc(d.image_url)}" alt="" loading="lazy" data-drop-on-error>` : ""}
        <div><div class="sym">${esc(d.symbol)}</div>
          <div class="name">${esc(d.name)} · <span class="tag ${d.source === "live" ? "live" : "demo"}">${d.source === "live" ? "live" : "demo"}</span></div></div>
      </div>
      <div class="r-sec verdict ${v}">
        <div class="score"><span class="n">${d.score}</span><span class="of">/95</span></div>
        <div class="stamp">${esc(vword(d.verdict))}</div>
        <p class="summary">${esc(summaryLine(d, bad, warn))}</p>
      </div>
      ${moneyBlock(d)}
    </div>
    <div id="seenSlot"></div>
    <div class="r-body">
      <div class="r-sec r-found"><h2>${t("h.found")}</h2>${findingsHtml}${allHtml}</div>
      ${actionsBlock(d)}
      <div class="r-sec r-nums"><h2>${t("h.numbers")}</h2><dl class="facts">${facts}</dl></div>
      <div class="r-sec r-hold"><h2>${t("h.holders")}</h2>${holdersBlock(d)}</div>
    </div>
    <div class="r-sec foot-sec">
      <div class="addr"><code>${esc(d.address)}</code><button type="button" id="copyAddr">${t("a.copy")}</button></div>
      <div>Powered by <a href="${CG}" target="_blank" rel="noopener">CoinGecko API</a> · ${t("foot.checked")} ${new Date(d.checked_at).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" })} · <a href="/how-we-score">${t("foot.how")}</a></div>
    </div>`;

  if (wide()) { const all = $("result").querySelector("details.all"); if (all) all.open = true; }
  const reveal = $("reveal");
  if (reveal) reveal.addEventListener("click", () => { reveal.classList.add("hidden"); $("swapLink").classList.remove("hidden"); });
  $("copyAddr").addEventListener("click", async (e) => {
    try { await navigator.clipboard.writeText(d.address); e.target.textContent = t("a.copied"); } catch { e.target.textContent = "Select it"; }
  });
  $("askAbout").addEventListener("click", () => { openChat(); sendChat(t("chat.about", d.symbol)); });
  $("result").classList.remove("hidden");
  document.body.classList.add("has-result");
}

// ---------- "We've seen this token before" (Receipts lookup) ----------
function renderSeen(s) {
  const slot = $("seenSlot");
  if (!slot) return;
  if (!s) { slot.innerHTML = ""; return; }
  const d = new Date(s.checked_at);
  const when = isNaN(d) ? String(s.checked_at).slice(0, 10) : d.toLocaleDateString(locale(), { day: "numeric", month: "short" });
  const sec = s.seconds_after_launch;
  const after = sec != null && sec < 3600 ? (sec < 120 ? t("seen.sec", sec) : t("seen.min", Math.round(sec / 60))) : "";
  const fall = s.worst_price_ratio != null && s.worst_price_ratio < 1 ? Math.round((1 - s.worst_price_ratio) * 100) : null;
  const out = s.outcome === "rugged" ? (fall ? t("seen.rugfall", fall) : t("seen.rugged")) : s.outcome === "held" ? t("seen.held")
    : s.outcome === "unresolved" ? t("seen.unresolved") : t("seen.pending");
  const cls = s.outcome === "rugged" ? "o-rug" : s.outcome === "held" ? "o-held" : "o-pend";
  slot.innerHTML = `<div class="r-sec seen ${cls}"><p class="k">${t("seen.k")} <span class="ver mono">${esc(s.version || "")}</span></p>
    <p>${esc(t("seen.body", "\u0000", when, after)).replace("\u0000", `<b>${s.score} · ${esc(vword(s.verdict))}</b>`)} ${esc(out)}</p><a href="/receipts">${t("desk.all")}</a></div>`;
}
async function loadSeen(mint) {
  lastSeen = undefined;
  try {
    const r = await fetch(`/api/seen?mint=${encodeURIComponent(mint)}`);
    if (!r.ok) return;
    const j = await r.json();
    if (lastResult && lastResult.address === mint) { lastSeen = j.seen; renderSeen(j.seen); }
  } catch { /* the record is a bonus; a check never fails because of it */ }
}

async function check(qOverride) {
  const q = (qOverride ?? $("q").value).trim();
  if (qOverride) $("q").value = q;
  const sim = parseFloat($("sim").value) || DEFAULT_AMOUNT[$("currency").value] || 50;
  const currency = $("currency").value;
  if (q.length < 2) { $("status").className = "status err"; $("status").textContent = t("err.short"); $("q").focus(); return; }
  loading(true);
  try {
    const r = await fetch(`/api/check?q=${encodeURIComponent(q)}&sim_amount=${sim}&currency=${currency}`);
    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      throw new Error(r.status === 404 ? t("err.404") : (e.detail || t("err.generic")));
    }
    const d = await r.json();
    loading(false);
    lastResult = d;
    render(d);
    loadSeen(d.address);
    history.replaceState(null, "", `/?q=${encodeURIComponent(d.address)}`);
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    loading(false);
    $("status").className = "status err";
    $("status").textContent = err.message === "Failed to fetch" ? t("err.net") : err.message;
  }
}
const wide = () => window.matchMedia("(min-width: 1024px)").matches;

// ---------- Desktop: the Receipts desk fills the empty result column ----------
let stats = null;
function deskRow(r) {
  const fall = r.min_price_ratio != null ? Math.round((1 - r.min_price_ratio) * 100) : null;
  const cls = r.verdict === "Lower risk" ? "c-green" : r.verdict === "Risky" ? "c-amber" : "c-red";
  return `<li><button type="button" data-mint="${esc(r.mint)}"><span class="d-sym">${esc(r.symbol || "?")}</span>
    <span class="d-score mono ${cls}">${r.score} ${esc(vword(r.verdict))}</span>
    <span class="d-out">${r.outcome === "rugged" ? t("desk.rugged", fall ?? 90) : esc(r.outcome)}</span></button></li>`;
}
function renderDesk() {
  const el = $("desk");
  const sample = $("decodeSample");
  if (sample) sample.textContent = SAMPLE_SHILL;
  if (!el || !stats || stats.mode !== "live") { if (el) el.innerHTML = ""; return; }
  const called = (stats.called || []).slice(0, 4), missed = (stats.missed || []).slice(0, 4);
  if (!called.length && !missed.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="desk-head"><div><p class="eyebrow">${t("desk.h")}</p><p class="desk-sub">${t("desk.sub")}</p></div>
      <a href="/receipts">${t("desk.all")}</a></div>
    <div class="desk-cols"><div><h3>${t("desk.called")}</h3><ul>${called.map(deskRow).join("")}</ul></div>
    <div><h3>${t("desk.missed")}</h3><ul>${missed.map(deskRow).join("")}</ul></div></div>
    <p class="desk-cg">Powered by <a href="${CG}" target="_blank" rel="noopener">CoinGecko API</a></p>`;
  el.querySelectorAll("button[data-mint]").forEach((b) => b.addEventListener("click", () => check(b.dataset.mint)));
}

// ---------- Ask CheckAm (chat + Shill Decoder) ----------
const chatLog = $("chatLog"), chatIn = $("chatIn");
const chatHistory = [];
let chatBusy = false;

// Tiny, safe formatter: escape first, then **bold**, "- " bullets and paragraphs.
function fmt(text) {
  const isB = (l) => /^\s*[-*•]\s+/.test(l);
  return esc(text).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").split(/\n{2,}/).map((block) => {
    let out = "", list = [], para = [];
    const flushP = () => { if (para.length) out += `<p>${para.join("<br>")}</p>`; para = []; };
    const flushL = () => { if (list.length) out += `<ul>${list.map((x) => `<li>${x}</li>`).join("")}</ul>`; list = []; };
    for (const l of block.split("\n")) {
      if (!l.trim()) continue;
      if (isB(l)) { flushP(); list.push(l.replace(/^\s*[-*•]\s+/, "")); } else { flushL(); para.push(l); }
    }
    flushP(); flushL();
    return out;
  }).join("");
}

function addMsg(role, html, cls = "") {
  const div = document.createElement("div");
  div.className = `msg ${role} ${cls}`.trim();
  div.innerHTML = html;
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
  return div;
}

function botHtml(res) {
  let h = "";
  const c = res.token;
  if (c) {
    const v = { green: "v-green", amber: "v-amber", red: "v-red" }[c.verdict_color] || "v-amber";
    h += `<div class="mini ${v}"><span class="mini-sym">${esc(c.symbol)}</span><span class="mini-score mono">${c.score}<small>/95</small></span>
      <span class="mini-stamp">${esc(vword(c.verdict))}</span><button type="button" class="linkbtn" data-open="${esc(c.address)}">${t("chat.open")}</button></div>`;
  }
  h += `<div class="msg-body">${fmt(res.reply)}</div>`;
  if (res.source === "ai" && res.tactics && res.tactics.length) {
    h += `<div class="tactics"><span>${t("chat.tactics")}</span>${res.tactics.map((x) => `<i title="${esc(x.why)}">${esc(x.label)}${x.quote ? ` <q>${esc(x.quote)}</q>` : ""}</i>`).join("")}</div>`;
  }
  const enNote = res.source !== "ai" && res.reply_lang && res.reply_lang !== LANG ? " · " + t("chat.inEnglish") : "";
  h += `<p class="src">${res.source === "ai" ? t("chat.ai") : t("chat.builtin") + enNote}</p>`;
  return h;
}

async function sendChat(text) {
  text = (text || "").trim();
  if (!text || chatBusy) return;
  chatBusy = true; $("chatSend").disabled = true;
  addMsg("me", fmt(text.length > 600 ? text.slice(0, 600) + "…" : text));
  chatIn.value = ""; autoGrow();
  $("chatChips").classList.add("hidden");
  const wait = addMsg("bot", `<p class="typing"><span></span><span></span><span></span> ${t("chat.thinking")}</p>`, "pending");
  try {
    const r = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, history: chatHistory.slice(-6), lang: LANG, currency: $("currency").value,
        context_mint: lastResult ? lastResult.address : "" }),
    });
    if (r.status === 429) throw new Error(t("chat.slow"));
    if (!r.ok) throw new Error(t("chat.err"));
    const res = await r.json();
    wait.classList.remove("pending");
    wait.innerHTML = botHtml(res);
    wait.querySelectorAll("button[data-open]").forEach((b) => b.addEventListener("click", () => { closeChat(); check(b.dataset.open); }));
    chatHistory.push({ role: "user", text: text.slice(0, 1500) }, { role: "bot", text: res.reply.slice(0, 1500) });
    chatLog.scrollTop = Math.max(0, wait.offsetTop - chatLog.offsetTop - 8);   // start of the answer, so the token card shows
  } catch (e) {
    wait.classList.remove("pending");
    wait.innerHTML = `<p>${esc(e.message === "Failed to fetch" ? t("chat.err") : e.message)}</p>`;
  } finally {
    chatBusy = false; $("chatSend").disabled = false;
  }
}

function renderChips() {
  const box = $("chatChips");
  box.innerHTML = t("chat.chips").map((label, i) => `<button type="button" data-kind="${i === 0 ? "decode" : "q"}">${esc(label)}</button>`).join("");
  box.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.kind === "decode") { chatIn.value = SAMPLE_SHILL; autoGrow(); chatIn.focus(); }
    else sendChat(b.textContent);
  }));
  const hello = chatLog.querySelector(".msg.hello");
  if (hello) hello.innerHTML = `<p>${esc(t("chat.hi"))}</p>`;
}

function autoGrow() { chatIn.style.height = "auto"; chatIn.style.height = Math.min(chatIn.scrollHeight, 160) + "px"; }
chatIn.addEventListener("input", autoGrow);
chatIn.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(chatIn.value); } });
$("chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendChat(chatIn.value); });

function openChat() {
  document.body.classList.add("chat-open");
  $("askFab").setAttribute("aria-expanded", "true");
  setTimeout(() => chatIn.focus({ preventScroll: true }), 60);
}
function closeChat() {
  document.body.classList.remove("chat-open");
  $("askFab").setAttribute("aria-expanded", "false");
}
$("askFab").addEventListener("click", () => (document.body.classList.contains("chat-open") ? closeChat() : openChat()));
$("navAsk").addEventListener("click", () => (document.body.classList.contains("chat-open") ? closeChat() : openChat()));
$("chatClose").addEventListener("click", closeChat);
$("scrim").addEventListener("click", closeChat);
$("decodeCta").addEventListener("click", () => { openChat(); if (!chatIn.value) { chatIn.value = SAMPLE_SHILL; autoGrow(); } });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.body.classList.contains("chat-open")) closeChat();
  const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "");
  if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) { e.preventDefault(); $("q").focus(); $("q").select(); }
});
addMsg("bot", `<p>${esc(t("chat.hi"))}</p>`, "hello");

// ---------- Paste anywhere: an address checks it, a whole post goes to the Shill Decoder ----------
document.addEventListener("paste", (e) => {
  const tag = document.activeElement?.tagName || "";
  if (/INPUT|TEXTAREA|SELECT/.test(tag) || document.activeElement?.isContentEditable) return;
  const text = (e.clipboardData || window.clipboardData)?.getData("text") || "";
  if (!text.trim()) return;
  const m = text.match(MINT_RE);
  e.preventDefault();
  if (m && text.trim().length <= 200) {
    $("status").className = "status"; $("status").textContent = t("paste.go");
    check(m[0]);
  } else if (text.trim().length > 20) {
    openChat(); sendChat(text);
  } else {
    check(text.trim());
  }
});

// ---------- Bookmarklet: pump.fun / DexScreener / Birdeye page -> CheckAm ----------
(function bookmarklet() {
  const a = $("bookmarklet");
  if (!a) return;
  const code = `(function(){var s=String(window.getSelection()||'')+' '+location.href;var m=s.match(/[1-9A-HJ-NP-Za-km-z]{32,44}/);window.open('${location.origin}/?q='+(m?m[0]:''),'_blank');})()`;
  a.href = "javascript:" + encodeURIComponent(code);
  a.addEventListener("click", (e) => { e.preventDefault(); $("status").className = "status"; $("status").textContent = t("bm.click"); });
})();

// Shared links: /?q=<address> runs the check straight away
const shared = new URLSearchParams(location.search).get("q");
if (shared) { $("q").value = shared; check(); }

// Broken token logos just disappear (no inline handlers: the CSP forbids them)
document.addEventListener("error", (e) => {
  const tEl = e.target;
  if (tEl && tEl.tagName === "IMG" && tEl.hasAttribute("data-drop-on-error")) tEl.remove();
}, true);

// Proof strip + Receipts desk: live record (fails silently to the static text)
fetch("/api/receipts/stats").then((r) => r.ok ? r.json() : null).then((s) => {
  if (!s) return;
  stats = s;
  const el = document.getElementById("proofN");
  if (el && s.total_scored) el.textContent = Number(s.total_scored).toLocaleString();
  renderDesk();
}).catch(() => {});

applyLang();
