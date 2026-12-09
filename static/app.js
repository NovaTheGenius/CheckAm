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

// ---------- English / Pidgin ----------
const I18N = {
  en: {
    "nav.receipts": "Receipts", "nav.how": "How we score", "langbtn": "Pidgin",
    lede: "Paste any Solana token. In a few seconds you'll know who controls it, who holds it, and whether you can actually sell it.",
    proof: "new tokens scored at launch, and what happened next. Misses included.", "proof.go": "See the receipts →",
    "form.label": "Token address or ticker", "form.ph": "Paste an address, or type BONK", "form.paste": "Paste",
    "form.test": "Test it with", "form.go": "Check token", "form.going": "Checking…", "form.try": "Try", "form.rug": "a rug (demo)",
    "form.tip": "Tip: paste a token address or a pump.fun link anywhere on this page. Press / to type.",
    "cta.title": "Got a shill post?", "cta.body": "Paste the whole thing into Ask CheckAm. It finds the token, checks it, and points out the hype tricks.",
    "also.h": "Also works where you trade", "also.x": "On X",
    "also.x.p": "Share a CheckAm link and the verdict card shows up right in the timeline. Open it as a Blink and the buy button only appears when a token passes.",
    "also.tg": "On Telegram", "also.tg.p": 'Add <a href="https://t.me/AskCheckAm_BOT">@AskCheckAm_BOT</a> to your group and it checks every token address people post. Or message it directly.',
    "also.rec": "On the record", "also.rec.p": 'We score new Solana tokens the moment they launch, then publish what happened to them. <a href="/receipts">See the receipts</a>.',
    "also.pc": "On your computer", "also.pc.p": "Drag this button to your bookmarks bar. On any pump.fun, DexScreener or Birdeye page, click it to check that token.",
    "bm.click": "Drag it to your bookmarks bar first, then click it on a pump.fun or DexScreener page.",
    "chat.sub": "Paste a token, a link, or a whole shill post.", "chat.ph": "Ask, or paste a post…",
    "chat.foot": "Every number comes from a live CheckAm check.",
    "foot.plus": "Plus Solana RPC and Jupiter quotes.", "foot.nfa": "CheckAm shows public risk signals. It is not financial advice.",
    "foot.made": "Made in Lagos. “Check am” is Nigerian Pidgin for “check it”.",
    steps: ["Looking up the token…", "Checking who controls it…", "Counting who holds it…", "Testing if you can sell…"],
    "err.short": "Paste a token address, or type a ticker like BONK.",
    "err.404": "We couldn't find that token on Solana. Check the address, or try the ticker.",
    "err.net": "No connection. Check your internet and try again.", "err.generic": "Something went wrong. Try again in a moment.",
    "sum.honeypot": "You can buy this, but we found no way to sell it.",
    "sum.bad": (b, w) => `${b} serious ${b === 1 ? "problem" : "problems"}${w ? `, ${w} more to watch` : ""}.`,
    "sum.warn": (w) => `No serious problems. ${w} ${w === 1 ? "thing" : "things"} to keep an eye on.`,
    "sum.ok": (n) => `Nothing alarming across ${n} checks.`,
    "money.hp.k": (put) => `If you put in ${put}`, "money.hp.big": "You couldn't get it back out.",
    "money.hp.sub": "A live quote found a way to buy this token but no way to sell it.",
    "money.k": (put) => `Put in ${put} and sell right away, you get back`,
    "money.sub": (pct, impact) => `That's ${pct}% of your money${impact ? `, and your buy alone would move the price ${impact}%` : ""}.`,
    "money.jup": "Checked with a live Jupiter quote, buy and sell.", "money.est": "Estimated from the pool size (live quote unavailable).",
    "h.found": "What we found", "h.numbers": "The numbers", "h.holders": "Who holds it",
    "f.none": "Nothing worrying turned up.", "f.more": (n) => `${n} more ${n === 1 ? "finding" : "findings"}`,
    "f.passed": "Passed checks", "f.all": "See all checks",
    "k.price": "Price", "k.liq": "Liquidity", "k.mcap": "Market cap", "k.age": "Trading for", "k.holders": "Holders", "k.sells": "Sells, last 24h",
    "k.sells.v": (p) => `${p}% of trades`, "k.inNgn": "In naira", "k.inUsd": "In dollars",
    "h.none": "No holder data for this token yet.",
    "h.top10": (p) => `The 10 biggest wallets own <b class="mono">${p}%</b> of the supply (pools and exchanges not counted).`,
    "a.swap": "Swap on Jupiter", "a.phantom": "Open in Phantom", "a.reveal": "I understand the risks, show swap",
    "a.warn": "Warn your friends on WhatsApp", "a.why": "No buy button. We don't link to swaps for tokens that fail.",
    "a.save": "Save image", "a.x": "Post on X", "a.ask": "Ask about this token", "a.copy": "Copy", "a.copied": "Copied",
    "foot.checked": "checked", "foot.how": "how we score",
    age: (h) => (h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `${Math.round(h)} hours` : h < 24 * 60 ? `${Math.round(h / 24)} days` : `${(h / 24 / 365).toFixed(1)} years`),
    "seen.k": "We've seen this token before",
    "seen.body": (s, when, after) => `Our Receipts scored it <b>${s.score} · ${esc(s.verdict)}</b> on ${when}${after}.`,
    "seen.after": (sec) => sec < 120 ? `, ${sec} seconds after launch` : `, ${Math.round(sec / 60)} minutes after launch`,
    "seen.rugged": (fall) => `Since then it rugged${fall ? ` (price down ${fall}%)` : ""}.`,
    "seen.held": "It held up through our 72-hour watch.", "seen.pending": "We're still watching it. The outcome goes on the record either way.",
    "seen.unresolved": "We lost track of its pool before the 72 hours were up.",
    "desk.h": "From the Receipts desk", "desk.sub": "Real calls, scored at launch. Click one to check it again now.",
    "desk.called": "Recently called", "desk.missed": "Recently missed", "desk.rugged": (f) => `rugged, −${f}%`,
    "desk.all": "See the full record →", "desk.paste": "Or paste a token address anywhere on this page.",
    "chat.hi": "Paste a token address, a pump.fun or DexScreener link, or a whole shill post. I'll check the token and point out the hype tricks.",
    "chat.chips": [["decode", "Decode a shill post"], ["q", "What's a honeypot?"], ["q", "Is BONK risky?"], ["q", "How do you score?"]],
    "chat.ai": "AI answer · facts from CheckAm", "chat.builtin": "Built-in answer", "chat.open": "Full check →",
    "chat.tactics": "Hype tricks", "chat.err": "I couldn't reach the server. Check your connection and try again.",
    "chat.slow": "Too many questions at once. Wait a minute and try again.", "chat.thinking": "Checking…",
    "chat.about": (sym) => `What should I know about ${sym}?`,
    "paste.go": "Pasted. Checking…", "paste.decode": "Pasted a post. Sending it to Ask CheckAm…",
  },
  pcm: {
    "nav.receipts": "Receipts", "nav.how": "How we dey score", "langbtn": "English",
    lede: "Paste any Solana token. For few seconds you go know who dey control am, who hold am, and whether you fit sell am at all.",
    proof: "new tokens wey we score as dem launch, plus wetin happen after. Even the ones we miss.", "proof.go": "See the receipts →",
    "form.label": "Token address or ticker", "form.ph": "Paste address, or type BONK", "form.paste": "Paste",
    "form.test": "Test am with", "form.go": "Check am", "form.going": "We dey check…", "form.try": "Try", "form.rug": "one rug (demo)",
    "form.tip": "Tip: paste token address or pump.fun link anywhere for this page. Press / to type.",
    "cta.title": "Person send you shill post?", "cta.body": "Paste the whole thing give Ask CheckAm. E go find the token, check am, and show you the hype tricks wey dem use.",
    "also.h": "E dey work where you dey trade too", "also.x": "For X",
    "also.x.p": "Share CheckAm link and the verdict card go show for timeline. Open am as Blink and buy button go only show if the token pass.",
    "also.tg": "For Telegram", "also.tg.p": 'Add <a href="https://t.me/AskCheckAm_BOT">@AskCheckAm_BOT</a> to your group, e go check every token address wey people post. Or message am direct.',
    "also.rec": "On the record", "also.rec.p": 'We dey score new Solana tokens as dem launch, then we publish wetin happen to dem. <a href="/receipts">See the receipts</a>.',
    "also.pc": "For your computer", "also.pc.p": "Drag this button put for your bookmarks bar. For any pump.fun, DexScreener or Birdeye page, click am to check that token.",
    "bm.click": "First drag am put for your bookmarks bar, then click am for pump.fun or DexScreener page.",
    "chat.sub": "Paste token, link, or the whole shill post.", "chat.ph": "Ask, or paste post…",
    "chat.foot": "Every number na from live CheckAm check.",
    "foot.plus": "Plus Solana RPC and Jupiter quotes.", "foot.nfa": "CheckAm dey show public risk signals. E no be financial advice.",
    "foot.made": "Made in Lagos. “Check am” na Pidgin for “check it”.",
    steps: ["We dey find the token…", "We dey check who control am…", "We dey count who hold am…", "We dey test if you fit sell…"],
    "err.short": "Paste token address, or type ticker like BONK.",
    "err.404": "We no see that token for Solana. Check the address again, or try the ticker.",
    "err.net": "Network no dey. Check your data and try again.", "err.generic": "Something no work. Try again small time.",
    "sum.honeypot": "You fit buy am, but we no see any way to sell am.",
    "sum.bad": (b, w) => `${b} serious wahala${w ? `, ${w} more wey you suppose watch` : ""}.`,
    "sum.warn": (w) => `No serious wahala. ${w} ${w === 1 ? "thing" : "things"} wey you suppose watch.`,
    "sum.ok": (n) => `We check ${n} things, nothing scary show.`,
    "money.hp.k": (put) => `If you put ${put}`, "money.hp.big": "You no go fit comot am.",
    "money.hp.sub": "Live quote show say you fit buy this token, but no way to sell am.",
    "money.k": (put) => `Put ${put} and sell am sharp sharp, na this one go come back`,
    "money.sub": (pct, impact) => `Na ${pct}% of your money${impact ? `, and your buy alone go shift the price ${impact}%` : ""}.`,
    "money.jup": "We check am with live Jupiter quote, buy and sell.", "money.est": "Na estimate from the pool size (live quote no dey).",
    "h.found": "Wetin we see", "h.numbers": "The numbers", "h.holders": "Who hold am",
    "f.none": "Nothing scary show.", "f.more": (n) => `${n} more ${n === 1 ? "finding" : "findings"}`,
    "f.passed": "Checks wey pass", "f.all": "See all the checks",
    "k.price": "Price", "k.liq": "Liquidity", "k.mcap": "Market cap", "k.age": "E don dey trade for", "k.holders": "Holders", "k.sells": "Sells, last 24h",
    "k.sells.v": (p) => `${p}% of trades`, "k.inNgn": "For naira", "k.inUsd": "For dollar",
    "h.none": "No holder data for this token yet.",
    "h.top10": (p) => `The 10 biggest wallets hold <b class="mono">${p}%</b> of the supply (we no count pools and exchanges).`,
    "a.swap": "Swap for Jupiter", "a.phantom": "Open for Phantom", "a.reveal": "I understand the risk, show swap",
    "a.warn": "Warn your people for WhatsApp", "a.why": "No buy button. We no dey link swap for token wey fail.",
    "a.save": "Save image", "a.x": "Post am for X", "a.ask": "Ask about this token", "a.copy": "Copy", "a.copied": "E don copy",
    "foot.checked": "checked", "foot.how": "how we dey score",
    age: (h) => (h < 1 ? `${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `${Math.round(h)} hours` : h < 24 * 60 ? `${Math.round(h / 24)} days` : `${(h / 24 / 365).toFixed(1)} years`),
    "seen.k": "We don see this token before",
    "seen.body": (s, when, after) => `Our Receipts score am <b>${s.score} · ${esc(s.verdict)}</b> on ${when}${after}.`,
    "seen.after": (sec) => sec < 120 ? `, ${sec} seconds after e launch` : `, ${Math.round(sec / 60)} minutes after e launch`,
    "seen.rugged": (fall) => `Since then, e don rug${fall ? ` (price fall ${fall}%)` : ""}.`,
    "seen.held": "E hold through our 72-hour watch.", "seen.pending": "We still dey watch am. Whatever happen go enter the record.",
    "seen.unresolved": "We lose track of the pool before the 72 hours finish.",
    "desk.h": "From the Receipts desk", "desk.sub": "Real calls wey we score as dem launch. Click one make you check am again now.",
    "desk.called": "Wetin we call", "desk.missed": "Wetin we miss", "desk.rugged": (f) => `e rug, −${f}%`,
    "desk.all": "See the full record →", "desk.paste": "Or paste token address anywhere for this page.",
    "chat.hi": "Paste token address, pump.fun or DexScreener link, or the whole shill post. I go check the token and show you the hype tricks wey dem use.",
    "chat.chips": [["decode", "Decode shill post"], ["q", "Wetin be honeypot?"], ["q", "BONK get risk?"], ["q", "How una dey score?"]],
    "chat.ai": "AI answer · facts from CheckAm", "chat.builtin": "Built-in answer", "chat.open": "Full check →",
    "chat.tactics": "Hype tricks", "chat.err": "I no fit reach the server. Check your network and try again.",
    "chat.slow": "Too many questions at once. Wait one minute and try again.", "chat.thinking": "I dey check…",
    "chat.about": (sym) => `Wetin I suppose know about ${sym}?`,
    "paste.go": "E don paste. We dey check…", "paste.decode": "You paste post. I dey send am give Ask CheckAm…",
  },
};
let LANG = localStorage.getItem("checkam.lang") === "pcm" ? "pcm" : "en";
const t = (k, ...a) => { const v = I18N[LANG][k] ?? I18N.en[k]; return typeof v === "function" ? v(...a) : v; };

function applyLang() {
  document.documentElement.lang = LANG === "pcm" ? "pcm" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-html]").forEach((el) => { el.innerHTML = t(el.dataset.i18nHtml); });  // our own strings only
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  $("langBtn").textContent = t("langbtn");
  $("langBtn").setAttribute("aria-label", LANG === "pcm" ? "Switch to English" : "Switch to Nigerian Pidgin");
  if (!$("checkBtn").disabled) $("checkBtn").textContent = t("form.go");
  if (lastResult) { render(lastResult); if (lastSeen !== undefined) renderSeen(lastSeen); }
  renderDesk();
  renderChips();
}
$("langBtn").addEventListener("click", () => {
  LANG = LANG === "pcm" ? "en" : "pcm";
  localStorage.setItem("checkam.lang", LANG);
  applyLang();
});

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
  const t10 = d.top10_pct == null ? "" : `<p class="note">${t("h.top10", num(d.top10_pct, 1))}</p>`;
  return `<div class="bar">${bar}</div><ul class="legend">${legend}</ul>${t10}`;
}

function summaryLine(d, bad, warn) {
  if (d.honeypot === true) return t("sum.honeypot");
  if (bad.length) return t("sum.bad", bad.length, warn.length);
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
    <p class="sub">${t("money.sub", num(Math.floor(pct * 10) / 10, pct >= 99 ? 1 : 0), d.sim_price_impact_pct >= 0.1 ? num(d.sim_price_impact_pct, 1) : "")} ${how}</p></div>`;
}

function actionsBlock(d) {
  const share = `<div class="share">
      <a href="https://wa.me/?text=${encodeURIComponent(d.share_text + " " + location.origin + "/t/" + d.address)}" target="_blank" rel="noopener">WhatsApp</a>
      <a href="https://twitter.com/intent/tweet?text=${encodeURIComponent(d.share_text)}&url=${encodeURIComponent(location.origin + "/t/" + d.address)}" target="_blank" rel="noopener">${t("a.x")}</a>
      <a href="/api/sharecard?address=${encodeURIComponent(d.address)}&currency=${d.currency}" target="_blank" rel="noopener">${t("a.save")}</a>
      </div><button type="button" class="askline" id="askAbout">${t("a.ask")} →</button>`;
  if (d.can_buy) {
    return `<div class="r-sec actions"><div class="row2">
        <a class="btn" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">${t("a.swap")}</a>
        <a class="btn alt" href="${esc(d.phantom_url)}" target="_blank" rel="noopener">${t("a.phantom")}</a></div>${share}</div>`;
  }
  if (d.buy_caution) {
    return `<div class="r-sec actions">
        <button class="btn warnbtn" id="reveal" type="button">${t("a.reveal")}</button>
        <a class="btn hidden" id="swapLink" href="${esc(d.jupiter_url)}" target="_blank" rel="noopener">${t("a.swap")}</a>${share}</div>`;
  }
  return `<div class="r-sec actions">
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
    [t("k.age"), t("age", d.pool_age_hours)],
    d.holder_count ? [t("k.holders"), num(d.holder_count) + trend] : null,
    [t("k.sells"), t("k.sells.v", num(d.sell_pressure_pct))],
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
    <div id="seenSlot"></div>
    ${moneyBlock(d)}
    <div class="r-grid">
      <div class="r-sec r-found"><h2>${t("h.found")}</h2>${findingsHtml}${allHtml}</div>
      ${actionsBlock(d)}
      <div class="r-sec r-nums"><h2>${t("h.numbers")}</h2><dl class="facts">${facts}</dl></div>
      <div class="r-sec r-hold"><h2>${t("h.holders")}</h2>${holdersBlock(d)}</div>
    </div>
    <div class="r-sec foot-sec">
      <div class="addr"><code>${esc(d.address)}</code><button type="button" id="copyAddr">${t("a.copy")}</button></div>
      <div>Powered by <a href="${CG}" target="_blank" rel="noopener">CoinGecko API</a> · ${t("foot.checked")} ${new Date(d.checked_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · <a href="/how-we-score">${t("foot.how")}</a></div>
    </div>`;

  const reveal = $("reveal");
  if (reveal) reveal.addEventListener("click", () => { reveal.classList.add("hidden"); $("swapLink").classList.remove("hidden"); });
  $("copyAddr").addEventListener("click", async (e) => {
    try { await navigator.clipboard.writeText(d.address); e.target.textContent = t("a.copied"); } catch { e.target.textContent = "Select it"; }
  });
  $("askAbout").addEventListener("click", () => { openChat(); sendChat(t("chat.about", d.symbol)); });
  $("result").classList.remove("hidden");
  $("desk").classList.add("hidden");
}

// ---------- "We've seen this token before" (Receipts lookup) ----------
function renderSeen(s) {
  const slot = $("seenSlot");
  if (!slot) return;
  if (!s) { slot.innerHTML = ""; return; }
  const d = new Date(s.checked_at);
  const when = isNaN(d) ? String(s.checked_at).slice(0, 10) : d.toLocaleDateString([], { day: "numeric", month: "short" });
  const after = s.seconds_after_launch != null && s.seconds_after_launch < 3600 ? t("seen.after", s.seconds_after_launch) : "";
  const fall = s.worst_price_ratio != null && s.worst_price_ratio < 1 ? Math.round((1 - s.worst_price_ratio) * 100) : null;
  const out = s.outcome === "rugged" ? t("seen.rugged", fall) : s.outcome === "held" ? t("seen.held")
    : s.outcome === "unresolved" ? t("seen.unresolved") : t("seen.pending");
  const cls = s.outcome === "rugged" ? "o-rug" : s.outcome === "held" ? "o-held" : "o-pend";
  slot.innerHTML = `<div class="r-sec seen ${cls}"><p class="k">${t("seen.k")} <span class="ver mono">${esc(s.version || "")}</span></p>
    <p>${t("seen.body", s, esc(when), after)} ${out}</p><a href="/receipts">${t("desk.all")}</a></div>`;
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
    if (!wide()) $("result").scrollIntoView({ behavior: "smooth", block: "start" });
    else $("result").scrollIntoView({ behavior: "smooth", block: "nearest" });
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
    <span class="d-score mono ${cls}">${r.score} ${esc(r.verdict)}</span>
    <span class="d-out">${r.outcome === "rugged" ? t("desk.rugged", fall ?? 90) : esc(r.outcome)}</span></button></li>`;
}
function renderDesk() {
  const el = $("desk");
  if (!el || !stats || stats.mode !== "live") { if (el) el.innerHTML = ""; return; }
  const called = (stats.called || []).slice(0, 5), missed = (stats.missed || []).slice(0, 3);
  if (!called.length && !missed.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="desk-card"><h2>${t("desk.h")}</h2><p class="desk-sub">${t("desk.sub")}</p>
    <div class="desk-cols"><div><h3>${t("desk.called")}</h3><ul>${called.map(deskRow).join("")}</ul></div>
    <div><h3>${t("desk.missed")}</h3><ul>${missed.map(deskRow).join("")}</ul></div></div>
    <p class="desk-foot"><a href="/receipts">${t("desk.all")}</a> <span>${t("desk.paste")}</span></p>
    <p class="desk-cg">Powered by <a href="${CG}" target="_blank" rel="noopener">CoinGecko API</a></p></div>`;
  el.querySelectorAll("button[data-mint]").forEach((b) => b.addEventListener("click", () => check(b.dataset.mint)));
}

// ---------- Ask CheckAm (chat + Shill Decoder) ----------
const chatLog = $("chatLog"), chatIn = $("chatIn");
const chatHistory = [];
let chatBusy = false;
const SAMPLE_SHILL = "$LAURA is SENDING TONIGHT 🚀 1M mc before morning!! Whales are loading, dev is doxxed, NOT A RUG. Remake your losses here, don't miss it: GS7SUwpzeVuwibC52hfZKsy73CkxtbLn75n3ryYXmPU7";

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
      <span class="mini-stamp">${esc(c.verdict)}</span><button type="button" class="linkbtn" data-open="${esc(c.address)}">${t("chat.open")}</button></div>`;
  }
  h += `<div class="msg-body">${fmt(res.reply)}</div>`;
  if (res.source === "ai" && res.tactics && res.tactics.length) {
    h += `<div class="tactics"><span>${t("chat.tactics")}</span>${res.tactics.map((x) => `<i title="${esc(x.why)}">${esc(x.label)}${x.quote ? ` <q>${esc(x.quote)}</q>` : ""}</i>`).join("")}</div>`;
  }
  h += `<p class="src">${res.source === "ai" ? t("chat.ai") : t("chat.builtin")}</p>`;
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
    wait.querySelectorAll("button[data-open]").forEach((b) => b.addEventListener("click", () => { if (!wide()) closeChat(); check(b.dataset.open); }));
    chatHistory.push({ role: "user", text: text.slice(0, 1500) }, { role: "bot", text: res.reply.slice(0, 1500) });
  } catch (e) {
    wait.classList.remove("pending");
    wait.innerHTML = `<p>${esc(e.message === "Failed to fetch" ? t("chat.err") : e.message)}</p>`;
  } finally {
    chatBusy = false; $("chatSend").disabled = false;
    chatLog.scrollTop = chatLog.scrollHeight;
  }
}

function renderChips() {
  const box = $("chatChips");
  box.innerHTML = t("chat.chips").map(([kind, label]) => `<button type="button" data-kind="${kind}">${esc(label)}</button>`).join("");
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

const docked = () => window.matchMedia("(min-width: 1280px)").matches;
function openChat() {
  document.body.classList.add("chat-open");
  $("askFab").setAttribute("aria-expanded", "true");
  setTimeout(() => chatIn.focus({ preventScroll: true }), 50);
}
function closeChat() {
  document.body.classList.remove("chat-open");
  $("askFab").setAttribute("aria-expanded", "false");
}
$("askFab").addEventListener("click", () => (document.body.classList.contains("chat-open") ? closeChat() : openChat()));
$("chatClose").addEventListener("click", closeChat);
$("decodeCta").addEventListener("click", () => { openChat(); if (!chatIn.value) { chatIn.value = SAMPLE_SHILL; autoGrow(); } });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.body.classList.contains("chat-open") && !docked()) closeChat();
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
