const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const C = { "Avoid": "red", "Risky": "amber", "Lower risk": "green" };
const OUT = { pending: "watching", rugged: "rugged", held: "held up", unresolved: "data gone" };
const ago = (iso) => {
  const m = Math.max(1, Math.round((Date.now() - new Date(iso)) / 60000));
  return m < 60 ? `${m}m ago` : m < 48 * 60 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`;
};

fetch("/api/receipts/stats").then((r) => r.json()).then((s) => {
  const v = s.by_verdict || {};
  const get = (k) => v[k] || { n: 0, rugged: 0, held: 0, pending: 0, resolved: 0, rug_rate: null };
  const since = s.tracking_since ? new Date(s.tracking_since) : null;
  // Until the first batch has had its full 72h, only rugs can have settled.
  // A rate computed then would be 100% by construction, so we show counts instead.
  const firstWindowDone = since && (Date.now() - since) > 72 * 3600 * 1000;
  const resolvedTotal = ["Avoid", "Risky", "Lower risk"].reduce((a, k) => a + get(k).resolved, 0);
  const MIN_SETTLED = 30; // per verdict, before its rate is shown (raised from 5 on 5 Dec 2026)
  const firstDue = since ? new Date(since.getTime() + 72 * 3600 * 1000) : null;

  const row = (label) => {
    const b = get(label), c = C[label];
    const showRate = firstWindowDone && b.resolved >= MIN_SETTLED && b.rug_rate != null;
    const right = showRate ? `<b class="c-${c}">${b.rug_rate}%</b>` : `<b class="mono" style="color:var(--ink-3);font-size:13px">${b.resolved}/${MIN_SETTLED} settled</b>`;
    const w = showRate ? b.rug_rate : 0;
    const sub = `${b.n} scored · ${b.rugged} rugged so far · ${b.resolved} settled (${b.settled_rugged ?? 0} rugged, ${b.held} held up) · ${b.pending} watching`;
    return `<div class="vrow"><div class="top-line"><span>Called <b class="c-${c}" style="font-family:var(--sans);font-size:15px">${label}</b></span>${right}</div>
      <div class="meter"><span class="bg-${c}" style="width:${w}%"></span></div><small>${sub}</small></div>`;
  };

  const avoid = get("Avoid"), lower = get("Lower risk");
  let headline;
  if (firstWindowDone && avoid.resolved >= MIN_SETTLED && lower.resolved >= MIN_SETTLED) {
    headline = `<p style="margin:0;font-size:18px">Of tokens we said to <b class="c-red">avoid</b>, <b class="mono c-red">${avoid.rug_rate}%</b> rugged within 72 hours.
      Of tokens we called <b class="c-green">lower risk</b>, <b class="mono c-green">${lower.rug_rate}%</b> did.</p>`;
  } else {
    headline = `<div class="headline-num">${s.total_scored}</div>
      <p style="margin:6px 0 0;color:var(--ink-2)">${firstWindowDone
        ? `tokens scored so far. A verdict's rug rate appears once ${MIN_SETTLED} of its calls have finished their 72-hour window. Most finish over the next few days.`
        : `tokens scored so far. The first batch reaches its 72-hour mark ${firstDue ? firstDue.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "soon"}. Rates appear after that.`}</p>`;
  }

  const recent = (s.recent || []).slice(0, 15).map((r) => `<tr>
      <td><b>${esc(r.symbol)}</b><small>${r.cohort === "trending" ? "trending" : "new launch"} · ${ago(r.checked_at)}</small></td>
      <td class="num c-${C[r.verdict] || "amber"}">${esc(r.score)}</td>
      <td class="num">${r.outcome === "rugged" ? `<span class="c-red">rugged</span>` : esc(OUT[r.outcome] || r.outcome)}</td></tr>`).join("");

  document.getElementById("stats").innerHTML = `
    <section class="sheet">${headline}
      <div class="kpis"><div><b>${s.total_scored}</b><span>scored</span></div><div><b>${resolvedTotal}</b><span>settled</span></div><div><b>${s.pending}</b><span>watching</span></div></div>
    </section>
    <section class="sheet"><h2>By verdict · rug rate</h2>${row("Avoid")}${row("Risky")}${row("Lower risk")}
      <p class="note">Scoring ${esc(s.scoring_version)} · tracking since ${since ? since.toLocaleDateString([], { day: "numeric", month: "short" }) : "—"}
      ${s.unresolved ? ` · ${s.unresolved} left out because their data disappeared` : ""}${s.mode === "sample" ? " · <b>sample data</b>" : ""}</p></section>
    <section class="sheet"><h2>Latest calls</h2>
      <table class="plain"><tr><th>Token</th><th class="num">Score</th><th class="num">Outcome</th></tr>${recent}</table></section>`;
  if (s.rug_definition) document.getElementById("rugdef").textContent = s.rug_definition.charAt(0).toLowerCase() + s.rug_definition.slice(1);
  const rc = s.rug_rule_change;
  if (rc) document.getElementById("rule-change").innerHTML =
    `<b>Rule change, ${esc(rc.date)}:</b> at first, a 90% liquidity drop counted as a rug on its own. But a pool's liquidity can read zero while the token is fine, ` +
    `when a token moves to a new pool or the data glitches. So a liquidity drop now also needs the price to fall at least 50%. We made this change before publishing any rates. ` +
    `${rc.rechecked} earlier rugs were re-checked under the new rule${rc.reclassified ? `, and ${rc.reclassified} (${rc.symbols.map(esc).join(", ")}) went back to being watched` : ""}. ` +
    `Real misses stay on the record.`;
  if (s.mode === "sample") document.getElementById("sample-note").textContent = "Offline demo: these are sample tokens. The live site only shows real calls.";
}).catch(() => { document.getElementById("stats").innerHTML = `<p class="status err">Couldn't load the record. Refresh to try again.</p>`; });
