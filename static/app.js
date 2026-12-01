// CheckAm v2 frontend — vanilla JS, no build step. Global, multi-currency, Blink-ready.
const $ = (id) => document.getElementById(id);
const SYM = { USD: "$", NGN: "₦", EUR: "€", GBP: "£", INR: "₹", BRL: "R$", IDR: "Rp", TRY: "₺", AED: "د.إ", PHP: "₱", KES: "KSh", ZAR: "R", GHS: "GH₵" };
const fmt = (n, d = 2) => Number(n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
const fmtInt = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
const money = (n, cur) => `${SYM[cur] || cur + " "}${fmt(n)} ${cur}`;

async function loadExamples() {
  try {
    const r = await fetch("/api/examples"); const { examples } = await r.json();
    $("examples").innerHTML = examples.map(e => `<button type="button" class="chip" data-q="${e.query}">${e.label}</button>`).join("");
    document.querySelectorAll(".chip").forEach(c => c.addEventListener("click", () => { $("q").value = c.dataset.q; check(); }));
  } catch {}
}
$("pasteBtn").addEventListener("click", async () => { try { $("q").value = await navigator.clipboard.readText(); } catch { $("q").focus(); } });
$("checkBtn").addEventListener("click", check);
$("q").addEventListener("keydown", (e) => { if (e.key === "Enter") check(); });
$("currency").addEventListener("change", () => {
  const d = { USD: 50, NGN: 50000, EUR: 50, GBP: 50, INR: 4000, BRL: 250, IDR: 800000, TRY: 1700, AED: 180, PHP: 2900, KES: 6500, ZAR: 900, GHS: 600 };
  $("sim").value = d[$("currency").value] || 50;
});

function donut(holders) {
  const colors = ["#9945ff", "#14f195", "#f59e0b", "#3b82f6", "#ef4444", "#64748b"];
  const total = holders.reduce((s, h) => s + h.pct, 0) || 100;
  let acc = 0; const segs = holders.map((h, i) => {
    const start = acc / total * 360; acc += h.pct; const end = acc / total * 360;
    const large = end - start > 180 ? 1 : 0;
    const polar = (a) => [50 + 38 * Math.cos((a - 90) * Math.PI / 180), 50 + 38 * Math.sin((a - 90) * Math.PI / 180)];
    const [x1, y1] = polar(start), [x2, y2] = polar(end);
    return `<path d="M50 50 L${x1} ${y1} A38 38 0 ${large} 1 ${x2} ${y2} Z" fill="${colors[i % colors.length]}" stroke="#0b1220" stroke-width="1"/>`;
  }).join("");
  const legend = holders.map((h, i) => `<div><span style="color:${colors[i % colors.length]}">●</span> ${h.label}${h.tag ? `<span class="tag">${h.tag}</span>` : ""}: ${fmt(h.pct, 1)}%</div>`).join("");
  return `<div class="donut-wrap"><svg width="110" height="110" viewBox="0 0 100 100">${segs}</svg><div class="legend">${legend}</div></div>`;
}
function ring(score, color) {
  const c = { green: "#22c55e", amber: "#f59e0b", red: "#ef4444" }[color];
  const circ = 2 * Math.PI * 46, off = circ * (1 - score / 95);
  return `<div class="ring"><svg width="110" height="110"><circle cx="55" cy="55" r="46" fill="none" stroke="#22304f" stroke-width="9"/>
    <circle cx="55" cy="55" r="46" fill="none" stroke="${c}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${off}"/></svg>
    <div class="num"><b>${score}</b><span>/ 95</span></div></div>`;
}

async function check() {
  const q = $("q").value.trim(); const sim = parseFloat($("sim").value) || 50; const currency = $("currency").value;
  if (q.length < 2) { $("status").textContent = "Paste a token address or type a ticker like BONK."; return; }
  $("status").textContent = "Checking… ⏳"; $("result").classList.add("hidden");
  try {
    const r = await fetch(`/api/check?q=${encodeURIComponent(q)}&sim_amount=${sim}&currency=${currency}`);
    if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(e.detail || "Check failed."); }
    const d = await r.json(); const icon = (s) => s === "ok" ? "✅" : s === "warn" ? "⚠️" : s === "info" ? "ℹ️" : "🚩";
    const canBuy = d.can_buy, caution = d.buy_caution;
    const exitHtml = d.honeypot
      ? `<p class="exit-bad">❌ We couldn't find any way to sell this token. Likely a honeypot — you could buy but never sell.</p>`
      : `<p class="${d.exit_pct >= 80 ? 'exit-ok' : 'exit-bad'}">If you sold right after, you'd get back <b>${money(d.exit_recovered, d.currency)}</b> (${d.exit_pct.toFixed(0)}% of your ${money(d.sim_amount, d.currency)}).</p>`;
    let actions = "";
    if (canBuy) {
      actions = `<a href="${d.jupiter_url}" target="_blank" rel="noopener">Swap on Jupiter →</a>
                 <a href="${d.phantom_url}" target="_blank" rel="noopener">Open in Phantom</a>`;
    } else if (caution) {
      actions = `<button class="caution" onclick="this.outerHTML='<a href=\\'${d.jupiter_url}\\' target=\\'_blank\\' rel=\\'noopener\\' style=\\'flex:1;text-align:center;text-decoration:none;background:var(--card2);border:1px solid #2b3d63;color:var(--text);border-radius:12px;padding:12px;font-weight:700\\'>Swap on Jupiter →</a>'">I understand the risks — show swap</button>`;
    } else {
      actions = `<a href="https://wa.me/?text=${encodeURIComponent(d.share_text)}" target="_blank" rel="noopener">⚠️ Share the warning</a>`;
    }
    $("result").innerHTML = `
      <div class="score-wrap">${ring(d.score, d.verdict_color)}
        <div><div class="verdict ${d.verdict_color}">${d.verdict}</div>
        <div class="meta"><b>${d.symbol}</b> · ${d.name}${d.source === "demo" ? " · <i>demo data</i>" : " · live data"}</div>
        <div class="meta">Liquidity $${fmtInt(d.liquidity_usd)} · Pool age ${d.pool_age_hours < 24 ? fmt(d.pool_age_hours, 1) + "h" : fmtInt(d.pool_age_hours / 24) + "d"}</div></div>
      </div>
      <div class="price-grid">
        <div><span>Price (USD)</span><b>$${d.price_usd}</b></div>
        <div><span>Price (${d.currency})</span><b>${money(d.price_local, d.currency)}</b></div>
        <div><span>Market cap</span><b>$${fmtInt(d.market_cap_usd)}</b></div>
        <div><span>Top 10 wallets</span><b>${fmt(d.top10_pct, 1)}%</b></div>
      </div>
      <div class="section-title">Red-flag check <span class="attrib">— every number traceable to its source ⓘ</span></div>
      <ul class="flags">${d.flags.map(f => `<li>${icon(f.status)} <b>${f.label}</b><span class="detail">${f.detail}</span><span class="src">ⓘ ${f.source}</span></li>`).join("")}</ul>
      <div class="section-title">Who owns it?</div>${donut(d.top_holders)}
      <div class="sim-box"><div class="section-title">Your-money simulation</div>
        <p>Buying ${money(d.sim_amount, d.currency)} gets you about <b>${fmtInt(d.sim_tokens)} ${d.symbol}</b> and moves the price <b>${fmt(d.sim_price_impact_pct, 1)}%</b>.</p>
        <p class="meta">${d.sim_note}</p>
        <div class="section-title" style="margin-top:8px">Exit Test</div>${exitHtml}
      </div>
      <div class="actions">${actions}
        <a href="https://wa.me/?text=${encodeURIComponent(d.share_text)}" target="_blank" rel="noopener">Share (WhatsApp)</a>
        <a href="https://twitter.com/intent/tweet?text=${encodeURIComponent(d.share_text)}" target="_blank" rel="noopener">Share to X</a>
        <a href="/api/sharecard?address=${d.address}&currency=${d.currency}" target="_blank" rel="noopener">Share card 🖼️</a>
      </div>
      <p class="fine">Data by CoinGecko API · Address: ${d.address} · Checked ${new Date(d.checked_at).toLocaleString()}</p>`;
    $("result").classList.remove("hidden"); $("status").textContent = "";
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) { $("status").textContent = err.message; }
}
loadExamples();
