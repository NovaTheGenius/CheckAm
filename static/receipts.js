// Strip direction-flipping / invisible characters, then HTML-escape
const esc = (t) => String(t ?? "").replace(/[\u202A-\u202E\u2066-\u2069\u200B\u200E\u200F\u2060\uFEFF\u061C]/g, "")
  .replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const C = { "Avoid": "red", "Risky": "amber", "Lower risk": "green" };
const OUT = { pending: "watching", rugged: "rugged", held: "held up", unresolved: "data gone" };
const MIN_SETTLED = 30; // per verdict, before its rate is shown (raised from 5 on 5 Dec 2026)
const H72 = 72 * 3600 * 1000;
const ago = (iso) => {
  const m = Math.max(1, Math.round((Date.now() - new Date(iso)) / 60000));
  return m < 60 ? `${m}m ago` : m < 48 * 60 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`;
};
const day = (iso) => iso ? new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" }) : "—";
const when = (d) => d.toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const blank = { n: 0, rugged: 0, held: 0, pending: 0, resolved: 0, settled_rugged: 0, rug_rate: null };

// One verdict row. A rate appears only after the version's first 72h AND 30 settled calls.
const row = (bucket, label, since) => {
  const b = (bucket || {})[label] || blank, c = C[label];
  const windowDone = since && (Date.now() - new Date(since)) > H72;
  const showRate = windowDone && b.resolved >= MIN_SETTLED && b.rug_rate != null;
  const right = showRate ? `<b class="c-${c}">${b.rug_rate}%</b>`
    : `<b class="mono" style="color:var(--ink-3);font-size:13px">${b.resolved}/${MIN_SETTLED} settled</b>`;
  const sub = `${b.n} scored · ${b.rugged} rugged so far · ${b.resolved} settled (${b.settled_rugged ?? 0} rugged, ${b.held} held up) · ${b.pending} watching`;
  return `<div class="vrow"><div class="top-line"><span>Called <b class="c-${c}" style="font-family:var(--sans);font-size:15px">${label}</b></span>${right}</div>
    <div class="meter"><span class="bg-${c}" style="width:${showRate ? b.rug_rate : 0}%"></span></div><small>${sub}</small></div>`;
};
const ready = (bucket, since) => since && (Date.now() - new Date(since)) > H72 &&
  ["Avoid", "Lower risk"].every((k) => ((bucket || {})[k] || blank).resolved >= MIN_SETTLED);

const drop = (r) => r.min_price_ratio != null ? `price −${Math.round((1 - r.min_price_ratio) * 100)}%` : "";
const caseRow = (r) => `<tr>
  <td><b>${esc(r.symbol) || "?"}</b><small>${esc(r.scoring_version)} · scored ${day(r.checked_at)} · $${Math.round(r.liquidity_usd || 0).toLocaleString()} pool</small></td>
  <td class="num c-${C[r.verdict]}">${esc(r.score)}</td>
  <td class="num"><span class="c-red">rugged</span><small>${drop(r)}</small></td></tr>`;

fetch("/api/receipts/stats").then((r) => r.json()).then((s) => {
  const versions = s.versions || [];
  const cur = versions.find((v) => v.current) || { version: s.scoring_version, by_verdict: s.by_verdict, from: s.tracking_since, n: s.total_scored };
  const past = versions.filter((v) => !v.current);
  const cb = cur.by_verdict || {};
  const curSince = cur.from;

  let headline;
  if (ready(cb, curSince)) {
    headline = `<p style="margin:0;font-size:18px">Scoring ${esc(cur.version)}: of tokens we said to <b class="c-red">avoid</b>, <b class="mono c-red">${cb["Avoid"].rug_rate}%</b> rugged within 72 hours.
      Of tokens we called <b class="c-green">lower risk</b>, <b class="mono c-green">${cb["Lower risk"].rug_rate}%</b> did.</p>`;
  } else {
    const due = curSince ? new Date(new Date(curSince).getTime() + H72) : null;
    headline = `<div class="headline-num">${s.total_scored.toLocaleString()}</div>
      <p style="margin:6px 0 0;color:var(--ink-2)">new Solana tokens scored at launch, every one tracked for 72 hours.
      ${past.length ? `Receipts showed us where our first model went wrong, so we fixed it in public (below).
      The new model, ${esc(cur.version)}, is judged only on calls it made itself: ${cur.n.toLocaleString()} so far.
      ${due && due > new Date() ? `Its first calls settle ${when(due)}; a verdict's rate appears once ${MIN_SETTLED} of its calls have settled.` : `A verdict's rate appears once ${MIN_SETTLED} of its calls have settled.`}` :
      `A verdict's rug rate appears once ${MIN_SETTLED} of its calls have finished their 72-hour window.`}</p>`;
  }

  const curRows = `<section class="sheet"><h2>Current model · ${esc(cur.version)} · rug rate by verdict</h2>
    ${row(cb, "Avoid", curSince)}${row(cb, "Risky", curSince)}${row(cb, "Lower risk", curSince)}
    <p class="note">Scoring ${esc(cur.version)} · ${curSince ? `live since ${day(curSince)}` : "goes live with the next 15-minute collection"}${s.mode === "sample" ? " · <b>sample data</b>" : ""}</p></section>`;

  const called = (s.called || []).slice(0, 6).map(caseRow).join("");
  const missed = (s.missed || []).slice(0, 6).map(caseRow).join("");
  const cases = `<section class="sheet"><h2>Called it, and missed it</h2>
    <p class="note" style="margin-top:0">The latest tokens we said to avoid that went on to rug, next to the latest ones we called lower risk that rugged anyway. Both lists use the same filter: pools of $1,000 or more when we scored them.
    All versions, all time: <b class="c-red">${s.called_total ?? 0}</b> avoid calls rugged · <b class="c-green">${s.missed_total ?? 0}</b> lower-risk calls rugged.</p>
    <h3 style="margin:14px 0 4px;font-size:14px">We said avoid. It rugged.</h3>
    <table class="plain"><tr><th>Token</th><th class="num">Score</th><th class="num">Outcome</th></tr>${called || `<tr><td colspan="3"><small>None yet.</small></td></tr>`}</table>
    <h3 style="margin:18px 0 4px;font-size:14px">We said lower risk. It rugged anyway.</h3>
    <table class="plain"><tr><th>Token</th><th class="num">Score</th><th class="num">Outcome</th></tr>${missed || `<tr><td colspan="3"><small>None yet.</small></td></tr>`}</table></section>`;

  const history = past.map((v) => `<section class="sheet"><h2>Earlier model · ${esc(v.version)} · ${day(v.from)} to ${day(v.to)}</h2>
    <p style="margin-top:0">${v.n.toLocaleString()} calls. Still tracked to the end of their 72-hour window and never edited.</p>
    ${row(v.by_verdict, "Avoid", v.from)}${row(v.by_verdict, "Risky", v.from)}${row(v.by_verdict, "Lower risk", v.from)}
    ${(v.found || []).length ? `<h3 style="margin:16px 0 4px;font-size:14px">What Receipts showed us it got wrong</h3><ul>${v.found.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${(cur.changes || []).length ? `<h3 style="margin:16px 0 4px;font-size:14px">What we changed in ${esc(cur.version)} (${esc(cur.date)})</h3><ul>${cur.changes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
  </section>`).join("");

  const recent = (s.recent || []).slice(0, 15).map((r) => `<tr>
      <td><b>${esc(r.symbol) || "?"}</b><small>${r.cohort === "trending" ? "trending" : "new launch"} · ${esc(r.scoring_version)} · ${ago(r.checked_at)}</small></td>
      <td class="num c-${C[r.verdict] || "amber"}">${esc(r.score)}</td>
      <td class="num">${r.outcome === "rugged" ? `<span class="c-red">rugged</span>` : esc(OUT[r.outcome] || r.outcome)}</td></tr>`).join("");

  document.getElementById("stats").innerHTML = `
    <section class="sheet">${headline}
      <div class="kpis"><div><b>${s.total_scored.toLocaleString()}</b><span>scored</span></div><div><b>${(s.settled_total ?? 0).toLocaleString()}</b><span>settled</span></div><div><b>${s.pending.toLocaleString()}</b><span>watching</span></div></div>
    </section>
    ${curRows}${cases}${history}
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
