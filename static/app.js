// CheckAm frontend — vanilla JS, no build step.
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[\u202A-\u202E\u2066-\u2069\u200B\u200E\u200F\u2060\uFEFF\u061C]/g, "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SYM = { USD: "$", NGN: "₦", EUR: "€", GBP: "£", INR: "₹", BRL: "R$", IDR: "Rp", TRY: "₺", AED: "AED ", PHP: "₱", KES: "KSh ", ZAR: "R", GHS: "GH₵" };
const DEFAULT_AMOUNT = { USD: 50, NGN: 50000, EUR: 50, GBP: 40, INR: 4000, BRL: 250, IDR: 800000, TRY: 1700, AED: 180, PHP: 2900, KES: 6500, ZAR: 900, GHS: 600 };

const num = (n, d = 0) => Number(n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
// Money: no decimals for big amounts (₦49,982), two for small ($49.91)
const money = (n, cur) => (SYM[cur] || cur + " ") + num(n, Math.abs(n) >= 1000 ? 0 : 2);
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
const age = (h) => (h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `${Math.round(h)} hours` : h < 24 * 60 ? `${Math.round(h / 24)} days` : `${(h / 24 / 365).toFixed(1)} years`);

// ---------- currency: guess from timezone, remember the user's choice ----------
function guessCurrency() {
  const saved = localStorage.getItem("checkam.cur");
  if (saved && DEFAULT_AMOUNT[saved]) return saved;
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  const map = { "Africa/Lagos": "NGN", "Africa/Nairobi": "KES", "Africa/Johannesburg": "ZAR", "Africa/Accra": "GHS",
    "Asia/Kolkata": "INR", "Asia/Calcutta": "INR", "Europe/London": "GBP", "Europe/Istanbul": "TRY",
    "America/Sao_Paulo": "BRL", "Asia/Jakarta": "IDR", "Asia/Manila": "PHP", "Asia/Dubai": "AED" };
  if (map[tz]) return map[tz];
  if (tz.startsWith("Europe/")) return "EUR";
  return "USD";
}
function setCurrency(cur, resetAmount = true) {
  $("currency").value = cur;
  if (resetAmount) $("sim").value = DEFAULT_AMOUNT[cur] || 50;
}
setCurrency(guessCurrency());
$("currency").addEventListener("change", () => { localStorage.setItem("checkam.cur", $("currency").value); setCurrency($("currency").value); });

// ---------- inputs ----------
$("pasteBtn").addEventListener("click", async () => {
  try { $("q").value = (await navigator.clipboard.readText()).trim(); $("q").focus(); } catch { $("q").focus(); }
});
$("form").addEventListener("submit", (e) => { e.preventDefault(); check(); });
document.querySelectorAll(".try button").forEach((b) => b.addEventListener("click", () => { $("q").value = b.dataset.q; check(); }));

// ---------- loading copy that says what's actually happening ----------
const STEPS = ["Looking up the token…", "Checking who controls it…", "Counting who holds it…", "Testing if you can sell…"];
let stepTimer;
function loading(on) {
  $("checkBtn").disabled = on;
  $("checkBtn").textContent = on ? "Checking…" : "Check token";
  clearInterval(stepTimer);
  if (on) {
    let i = 0; $("status").className = "status"; $("status").textContent = STEPS[0];
    stepTimer = setInterval(() => { i = Math.min(i + 1, STEPS.length - 1); $("status").textContent = STEPS[i]; }, 900);
  } else $("status").textContent = "";
}

// ---------- render helpers ----------
const COLORS = ["#16150f", "#4a473e", "#77736a", "#a29d90", "#c4bfb2"];
function holdersBlock(d) {
  const hs = d.top_holders || [];
  if (!hs.length) return `<p class="nothing">No holder data for this token yet.</p>`;
  const segs = hs.map((h, i) => {
    const color = h.label === "Everyone else" ? "transparent" : (h.tag ? "#d9c9a3" : COLORS[i % COLORS.length]);
    return { ...h, color };
  });
  const bar = segs.map((s) => `<span style="width:${Math.max(0, s.pct)}%;background:${s.color}" title="${esc(s.label)} ${num(s.pct, 1)}%"></span>`).join("");
  const legend = segs.map((s) => `<li><i style="background:${s.color === "transparent" ? "var(--line)" : s.color}"></i>${esc(s.label)}
      ${s.tag ? `<span class="lp">pool</span>` : ""}<span class="pct">${num(s.pct, 1)}%</span></li>`).join("");
  const t10 = d.top10_pct == null ? "" :
    `<p class="note">The 10 biggest wallets own <b class="mono">${num(d.top10_pct, 1)}%</b> of the supply (pools and exchanges not counted).</p>`;
  return `<div class="bar">${bar}</div><ul class="legend">${legend}</ul>${t10}`;
}

function summaryLine(d, bad, warn) {
  if (d.honeypot === true) return "You can buy this, but we found no way to sell it.";
  if (bad.length) return `${bad.length} serious ${bad.length === 1 ? "problem" : "problems"}${warn.length ? `, ${warn.length} more to watch` : ""}.`;
  if (warn.length) return `No serious problems. ${warn.length} ${warn.length === 1 ? "thing" : "things"} to keep an eye on.`;
  return `Nothing alarming across ${d.flags.length} checks.`;
}

function moneyBlock(d) {
  const put = money(d.sim_amount, d.currency);
  if (d.honeypot === true) {
    return `<div class="r-sec money bad"><p class="k">If you put in ${put}</p>
      <p class="big">You couldn't get it back out.</p>
      <p class="sub">A live quote found a way to buy this token but no way to sell it.</p></div>`;
  }
  const how = d.exit_method === "jupiter" ? "Checked with a live Jupiter quote, buy and sell." : "Estimated from the pool size (live quote unavailable).";
  const pct = d.exit_pct;
  return `<div class="r-sec money"><p class="k">Put in ${put} and sell right away, you get back</p>
    <p class="big"><span class="mono">${money(d.exit_recovered, d.currency)}</span></p>
    <p class="sub">That's ${num(Math.floor(pct * 10) / 10, pct >= 99 ? 1 : 0)}% of your money${d.sim_price_impact_pct >= 0.1 ? `, and your buy alone would move the price ${num(d.sim_price_impact_pct, 1)}%` : ""}. ${how}</p></div>`;
}

function actionsBlock(d) {
  const share = `<div class="share">
      <a href="https://wa.me/?text=${encodeURIComponent(d.share_text + " " + location.origin + "/?q=" + d.address)}" target="_blank" rel="noopener">WhatsApp</a>
      <a href="https://twitter.com/intent/tweet?text=${encodeURIComponent(d.share_text)}&url=${encodeURIComponent(location.origin + "/?q=" + d.address)}" target="_blank" rel="noopener">Post on X</a>
      <a href="/api/sharecard?address=${encodeURIComponent(d.address)}&currency=${d.currency}" target="_blank" rel="noopener">Save image</a></div>`;
  if (d.can_buy) {
    return `<div class="r-sec actions"><div class="row2">
        <a class="btn" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">Swap on Jupiter</a>
        <a class="btn alt" href="${esc(d.phantom_url)}" target="_blank" rel="noopener">Open in Phantom</a></div>${share}</div>`;
  }
  if (d.buy_caution) {
    return `<div class="r-sec actions">
        <button class="btn warnbtn" id="reveal" type="button">I understand the risks, show swap</button>
        <a class="btn hidden" id="swapLink" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">Swap on Jupiter</a>${share}</div>`;
  }
  return `<div class="r-sec actions">
      <a class="btn redbtn" href="https://wa.me/?text=${encodeURIComponent("Careful with " + d.symbol + ". " + d.share_text + " " + location.origin + "/?q=" + d.address)}" target="_blank" rel="noopener">Warn your friends on WhatsApp</a>
      <p class="why">No buy button. We don't link to swaps for tokens that fail.</p>${share}</div>`;
}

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
      (tail.length ? `<details class="more"><summary>${tail.length} more ${tail.length === 1 ? "finding" : "findings"}</summary><ul class="findings">${tail.map(li).join("")}</ul></details>` : "")
    : `<p class="nothing">Nothing worrying turned up.</p>`;
  const allHtml = rest.length ? `<details class="all"><summary>${findings.length ? "Passed checks" : "See all checks"} (${rest.length})</summary>
      <ul>${rest.map((f) => `<li><span class="dot ${f.status}"></span><div>${esc(f.label)} <span>· ${esc(f.source)}</span></div></li>`).join("")}</ul></details>` : "";

  const trend = d.holder_trend_pct ? ` <small>${d.holder_trend_pct > 0 ? "+" : ""}${num(d.holder_trend_pct, 1)}% 24h</small>` : "";
  const facts = [
    ["Price", price(d.price_usd) + (d.price_change_24h != null ? ` <small>${d.price_change_24h > 0 ? "+" : ""}${num(d.price_change_24h, 1)}%</small>` : "")],
    d.currency !== "USD" ? [`Price in ${d.currency}`, price(d.price_local, d.currency)] : null,
    ["Liquidity", "$" + num(d.liquidity_usd)],
    d.market_cap_usd ? ["Market cap", "$" + num(d.market_cap_usd)] : null,
    ["Trading for", age(d.pool_age_hours)],
    d.holder_count ? ["Holders", num(d.holder_count) + trend] : null,
    ["Sells, last 24h", num(d.sell_pressure_pct) + "% of trades"],
  ].filter(Boolean).map(([k, val]) => `<div><dt>${k}</dt><dd>${val}</dd></div>`).join("");

  $("result").innerHTML = `
    <div class="r-sec r-head">
      <div><div class="sym">${esc(d.symbol)}</div>
        <div class="name">${esc(d.name)} · <span class="tag ${d.source === "live" ? "live" : "demo"}">${d.source === "live" ? "live" : "demo"}</span></div></div>
      ${d.image_url ? `<img src="${esc(d.image_url)}" alt="" loading="lazy" data-drop-on-error>` : ""}
    </div>
    <div class="r-sec verdict ${v}">
      <div class="score"><span class="n">${d.score}</span><span class="of">/95</span></div>
      <div class="stamp">${esc(d.verdict)}</div>
      <p class="summary">${esc(summaryLine(d, bad, warn))}</p>
    </div>
    ${moneyBlock(d)}
    <div class="r-sec"><h2>What we found</h2>${findingsHtml}${allHtml}</div>
    ${actionsBlock(d)}
    <div class="r-sec"><h2>The numbers</h2><dl class="facts">${facts}</dl></div>
    <div class="r-sec"><h2>Who holds it</h2>${holdersBlock(d)}</div>
    <div class="r-sec foot-sec">
      <div class="addr"><code>${esc(d.address)}</code><button type="button" id="copyAddr">Copy</button></div>
      <div>Powered by <a href="https://www.coingecko.com/en/api?utm_source=checkam&utm_medium=referral" target="_blank" rel="noopener">CoinGecko API</a> · checked ${new Date(d.checked_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · <a href="/how-we-score">how we score</a></div>
    </div>`;

  const reveal = $("reveal");
  if (reveal) reveal.addEventListener("click", () => { reveal.classList.add("hidden"); $("swapLink").classList.remove("hidden"); });
  $("copyAddr").addEventListener("click", async (e) => {
    try { await navigator.clipboard.writeText(d.address); e.target.textContent = "Copied"; } catch { e.target.textContent = "Select it"; }
  });
  $("result").classList.remove("hidden");
}

async function check() {
  const q = $("q").value.trim();
  const sim = parseFloat($("sim").value) || DEFAULT_AMOUNT[$("currency").value] || 50;
  const currency = $("currency").value;
  if (q.length < 2) { $("status").className = "status err"; $("status").textContent = "Paste a token address, or type a ticker like BONK."; $("q").focus(); return; }
  loading(true);
  try {
    const r = await fetch(`/api/check?q=${encodeURIComponent(q)}&sim_amount=${sim}&currency=${currency}`);
    if (!r.ok) {
      const e = await r.json().catch(() => ({}));
      throw new Error(r.status === 404 ? "We couldn't find that token on Solana. Check the address, or try the ticker." : (e.detail || "Something went wrong. Try again in a moment."));
    }
    const d = await r.json();
    loading(false);
    render(d);
    history.replaceState(null, "", `/?q=${encodeURIComponent(d.address)}`);
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    loading(false);
    $("status").className = "status err";
    $("status").textContent = err.message === "Failed to fetch" ? "No connection. Check your internet and try again." : err.message;
  }
}

// Shared links: /?q=<address> runs the check straight away
const shared = new URLSearchParams(location.search).get("q");
if (shared) { $("q").value = shared; check(); }

// Broken token logos just disappear (no inline handlers: the CSP forbids them)
document.addEventListener("error", (e) => {
  const t = e.target;
  if (t && t.tagName === "IMG" && t.hasAttribute("data-drop-on-error")) t.remove();
}, true);

// Proof strip: live count of scored launches (fails silently to the static text)
fetch("/api/receipts/stats").then((r) => r.ok ? r.json() : null).then((s) => {
  const el = document.getElementById("proofN");
  if (el && s && s.total_scored) el.textContent = Number(s.total_scored).toLocaleString();
}).catch(() => {});
