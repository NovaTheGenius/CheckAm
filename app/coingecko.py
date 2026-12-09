"""
CoinGecko Onchain client + demo fallback (CheckAm v2).

Live mode uses the CoinGecko Pro onchain endpoints (validated against the real
API on Day 1 — see scripts/smoke_live.py). Demo mode (no key, or API
unreachable) serves bundled data so anyone can run the product offline.

Every check — web, Blink, Telegram, Wallet X-Ray, Receipts — funnels
through check_token() -> scoring.compute_score_v2(). One brain, many doors.
"""
import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import FX_FALLBACK, SOL_MINT, settings
from app.jupiter import exit_test as jup_exit_test
from app.models import CheckResult, Holder
from app.scoring import clean_text, compute_score_v2, dump_pressure_index
from app.solana_rpc import get_largest_holders, get_mint_info

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_cache: dict[str, tuple[float, CheckResult]] = {}
CACHE_TTL = 90           # seconds — one full check is ~6 CoinGecko calls; cache hard
_resolve_cache: dict[str, str] = {}
CACHE_MAX = 2000         # entries per cache; keys come from user input, so memory must stay bounded


def _cache_put(d: dict, key, value) -> None:
    """Insert as newest; when full, evict the oldest 10% (dicts keep insertion order)."""
    d.pop(key, None)
    if len(d) >= CACHE_MAX:
        for k in list(d)[: CACHE_MAX // 10]:
            d.pop(k, None)
    d[key] = value
_fx_live: dict[str, float] = {}
_fx_ts = 0.0
BASE58 = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
# Top-holder labels that are pools / exchanges, not people — excluded from concentration.
NON_WALLET = re.compile(r"\b(LP|pool|vault|authority|bonding|raydium|orca|meteora|pump\.?fun|pumpswap|"
                        r"jupiter|binance|coinbase|okx|bybit|kraken|kucoin|gate|bitget|mexc|htx|upbit|"
                        r"crypto\.com|robinhood|wormhole|treasury)\b", re.I)


def _fx(currency: str) -> float:
    c = currency.upper()
    return _fx_live.get(c) or FX_FALLBACK.get(c, 1.0)


def _sym(currency: str) -> str:
    return {"USD": "$", "NGN": "₦", "EUR": "€", "GBP": "£", "INR": "₹",
            "BRL": "R$", "IDR": "Rp", "TRY": "₺", "AED": "د.إ", "PHP": "₱",
            "KES": "KSh", "ZAR": "R", "GHS": "GH₵"}.get(currency.upper(), currency + " ")


SOLD_ONCHAIN_MIN = 5  # distinct 24h sellers that rule out a strict honeypot

async def _cg_get(path: str, params: dict | None = None) -> dict:
    headers = {"accept": "application/json"}
    if settings.coingecko_api_key:
        # Pro/Analyst keys use the pro host + pro header; Demo keys use the public host.
        hdr = "x-cg-pro-api-key" if "pro-api" in settings.coingecko_base else "x-cg-api-key"
        headers[hdr] = settings.coingecko_api_key
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{settings.coingecko_base}{path}", params=params, headers=headers)
        r.raise_for_status()
        return r.json()


async def _safe_cg(path: str, params=None, default=None):
    try:
        return await _cg_get(path, params)
    except Exception:
        return default


async def refresh_fx() -> None:
    """Live local-currency rates from /exchange_rates (BTC-denominated), hourly."""
    global _fx_ts
    if time.time() - _fx_ts < 3600 and _fx_live:
        return
    data = await _safe_cg("/exchange_rates", default={})
    rates = (data or {}).get("rates", {})
    usd = float((rates.get("usd") or {}).get("value") or 0)
    if usd > 0:
        for cur in FX_FALLBACK:
            v = (rates.get(cur.lower()) or {}).get("value")
            if v:
                _fx_live[cur] = float(v) / usd
        _fx_ts = time.time()


async def _resolve_address(query: str) -> str | None:
    """Ticker/name -> Solana mint. Addresses pass straight through."""
    q = query.strip()
    if BASE58.match(q):
        return q
    key = q.lower().lstrip("$")
    if key in ("sol", "solana", "wsol"):
        return SOL_MINT
    if key in _resolve_cache:
        return _resolve_cache[key]
    # 1) CoinGecko coin search -> platforms.solana
    data = await _safe_cg("/search", {"query": key}, {"coins": []})
    for c in (data or {}).get("coins", [])[:4]:
        coin = await _safe_cg(f"/coins/{c['id']}", {"localization": "false", "tickers": "false",
                              "market_data": "false", "community_data": "false",
                              "developer_data": "false"}, {})
        mint = ((coin or {}).get("platforms") or {}).get("solana")
        if mint:
            _cache_put(_resolve_cache, key, mint)
            return mint
    # 2) Onchain pool search (catches tokens not listed on CoinGecko yet)
    pools = await _safe_cg("/onchain/search/pools", {"query": key, "network": "solana"}, {})
    for p in (pools or {}).get("data", [])[:5]:
        name = p.get("attributes", {}).get("name", "")
        if name.split(" / ")[0].strip().lower() == key:
            mint = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            _cache_put(_resolve_cache, key, mint)
            return mint
    return None


def _build_result(query, address, name, symbol, price_usd, currency, sim_amount,
                  bundle, sim_tokens, sim_impact, exit_recovered, exit_pct,
                  honeypot, top_holders, top10_pct, sell_p, dump_p, holder_trend,
                  listed, source, **extra) -> CheckResult:
    currency = currency.upper()
    fx = _fx(currency)
    score, flags, verdict, color, hard_fail = compute_score_v2(bundle)
    name, symbol = clean_text(name), clean_text(symbol)   # disguise already scored; never display it raw
    price_local = price_usd * fx
    if honeypot is True:
        sim_note = "⚠️ You could buy this, but we found no way to sell it back to SOL. Likely a honeypot."
    elif sim_impact >= 10:
        sim_note = "Your buy alone would move the price a lot — the pool is too thin for this size."
    elif sim_impact >= 5:
        sim_note = "Your buy would move the price noticeably. Consider a smaller amount."
    else:
        sim_note = "Pool can absorb this buy without major price movement."

    top3 = [f for f in flags if f.status in ("bad", "warn")][:3]
    flags_txt = "; ".join(f.label for f in top3) or "no major red flags"
    share = (f"CheckAm: {symbol} — {verdict} ({score}/95). {flags_txt}. "
             f"Before you buy, check am. 🌍")
    can_buy = score >= 60 and honeypot is False
    buy_caution = honeypot is not True and (40 <= score < 60 or (score >= 60 and honeypot is None))

    return CheckResult(
        query=query, address=address, name=name, symbol=symbol,
        price_usd=price_usd, currency=currency, price_local=price_local,
        price_ngn=price_usd * _fx("NGN"), usd_ngn=_fx("NGN"), market_cap_usd=bundle.get("market_cap_usd", 0.0),
        liquidity_usd=bundle.get("liquidity_usd", 0.0), pool_age_hours=bundle.get("pool_age_hours", 0.0),
        score=score, verdict=verdict, verdict_color=color, flags=flags,
        top_holders=top_holders, top10_pct=top10_pct, sell_pressure_pct=sell_p,
        dump_pressure=dump_p, holder_trend_pct=holder_trend,
        sim_amount=sim_amount, sim_currency=currency, sim_ngn=sim_amount / fx * _fx("NGN"),
        sim_tokens=sim_tokens, sim_price_impact_pct=sim_impact, sim_note=sim_note,
        honeypot=honeypot, exit_recovered=exit_recovered, exit_pct=exit_pct,
        can_buy=can_buy, buy_caution=buy_caution,
        phantom_url=f"https://phantom.app/ul/browse/token/{address}",
        jupiter_url=f"https://jup.ag/swap?sell={SOL_MINT}&buy={address}",
        receipts_url=f"{settings.public_url}/receipts",
        share_text=share, source=source,
        checked_at=datetime.now(timezone.utc).isoformat(),
        **extra,
    )


# ----------------------------- DEMO MODE -----------------------------
def _load_demo() -> dict:
    with open(DATA_DIR / "demo_tokens.json") as f:
        return json.load(f)


def _demo_result(query: str, sim_amount: float, currency: str) -> CheckResult | None:
    demo = _load_demo()
    key = query.strip()
    entry = None
    for v in demo.values():
        if key == v["address"] or key.lower() == v["symbol"].lower() or key.lower() == v["name"].lower():
            entry = v
            break
    if entry is None:
        return None
    currency = currency.upper()
    fx = _fx(currency)
    price_usd = entry["price_usd"]
    liq = entry["liquidity_usd"]
    buy_usd = sim_amount / fx
    sim_impact = (buy_usd / (2 * liq) * 100) if liq > 0 else 100.0
    sim_impact = min(sim_impact, 99.0)
    tokens = (buy_usd / price_usd) if price_usd > 0 else 0.0
    honeypot = entry.get("honeypot", False)
    exit_pct = entry.get("exit_pct", 97.0) if not honeypot else 0.0
    exit_rec = sim_amount * exit_pct / 100.0 if not honeypot else 0.0
    holders = [Holder(label=h["label"], pct=h["pct"], tag=h.get("tag", "")) for h in entry["top_holders"]]
    bundle = {
        "mint_authority_live": entry["mint_authority_live"],
        "freeze_authority_live": entry["freeze_authority_live"],
        "token2022_traps": entry.get("token2022_traps", []),
        "honeypot": honeypot,
        "top10_pct": entry["top10_pct"],
        "dump_pressure": entry.get("dump_pressure", 0.0),
        "liquidity_usd": liq,
        "buy_size_usd": buy_usd,
        "pool_age_hours": entry["pool_age_hours"],
        "sell_pressure_pct": entry["sell_pressure_pct"],
        "holder_trend_pct": entry.get("holder_trend_pct", 0.0),
        "listed": entry.get("listed", False),
        "market_cap_usd": entry.get("market_cap_usd", 0.0),
    }
    return _build_result(query, entry["address"], entry["name"], entry["symbol"], price_usd,
                         currency, sim_amount, bundle, tokens, sim_impact, exit_rec, exit_pct,
                         honeypot, holders, entry["top10_pct"], entry["sell_pressure_pct"],
                         entry.get("dump_pressure", 0.0), entry.get("holder_trend_pct", 0.0),
                         entry.get("listed", False), "demo")


# ----------------------------- LIVE MODE -----------------------------
def _f(x, default=0.0):
    try:
        return float(x) if x is not None else default
    except (TypeError, ValueError):
        return default


def _iso_hours_ago(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return max(0.0, (datetime.now(timezone.utc) - t).total_seconds() / 3600)
    except ValueError:
        return None


def _authority(rpc_val, cg_val):
    """Chain read (RPC) wins; CoinGecko info ("yes"/"no") is the fallback."""
    if rpc_val is not None:
        return bool(rpc_val)
    if cg_val in ("yes", "no"):
        return cg_val == "yes"
    return False


async def _live_check(query: str, sim_amount: float, currency: str) -> CheckResult | None:
    currency = currency.upper()
    await refresh_fx()
    fx = _fx(currency)
    address = await _resolve_address(query)
    if not address:
        return None
    T = f"/onchain/networks/solana/tokens/{address}"

    price_j, info_j, th_j, pools_j, chart_j, rpc = await asyncio.gather(
        _safe_cg(f"/onchain/simple/networks/solana/token_price/{address},{SOL_MINT}",
                 {"include_24hr_price_change": "true"}, {}),
        _safe_cg(f"{T}/info", default={}),
        _safe_cg(f"{T}/top_holders", {"holders": "20", "include_pnl_details": "true"}, {}),
        _safe_cg(f"{T}/pools", default={}),
        _safe_cg(f"{T}/holders_chart", default={}),
        get_mint_info(address),
    )

    # --- price (+ SOL price for the Exit Test, same call) ---
    pa = (price_j or {}).get("data", {}).get("attributes", {})
    prices = {k.lower(): v for k, v in (pa.get("token_prices") or {}).items()}
    changes = {k.lower(): v for k, v in (pa.get("h24_price_change_percentage") or {}).items()}
    price_usd = _f(prices.get(address.lower()))
    sol_usd = _f(prices.get(SOL_MINT.lower()))
    chg = changes.get(address.lower())
    price_change_24h = _f(chg, None) if chg is not None else None

    # --- token info ---
    info = (info_j or {}).get("data", {}).get("attributes", {}) or {}
    if not info and price_usd == 0:
        return None  # CoinGecko doesn't know this token at all
    name = info.get("name") or query
    symbol = (info.get("symbol") or query).upper().lstrip("$")
    decimals = info.get("decimals")
    listed = bool(info.get("coingecko_coin_id"))
    holders_meta = info.get("holders") or {}
    holder_count = holders_meta.get("count")

    rpc = rpc or {}
    if rpc.get("not_a_mint"):
        return None  # a wallet / program / token account, not a token: "not found", no crash
    mint_live = _authority(rpc.get("mint_authority_live"), info.get("mint_authority"))
    freeze_live = _authority(rpc.get("freeze_authority_live"), info.get("freeze_authority"))
    traps = rpc.get("token2022_traps", [])

    # --- pools: total liquidity, deepest pool, oldest pool, 24h buys vs sells ---
    pdata = (pools_j or {}).get("data", []) or []
    liq_total, deepest, ages, buys, sells, mcap = 0.0, 0.0, [], 0, 0, 0.0
    sellers = 0
    reserves_tokens = []
    for p in pdata:
        a = p.get("attributes", {})
        r = _f(a.get("reserve_in_usd"))
        liq_total += r
        if r > deepest:
            deepest, mcap = r, _f(a.get("market_cap_usd")) or _f(a.get("fdv_usd"))
        h = _iso_hours_ago(a.get("pool_created_at"))
        if h is not None:
            ages.append(h)
        tx = (a.get("transactions") or {}).get("h24") or {}
        buys += int(tx.get("buys") or 0)
        sells += int(tx.get("sells") or 0)
        sellers += int(tx.get("sellers") or 0)
        if price_usd > 0 and r > 0:
            reserves_tokens.append(r / 2 / price_usd)
    pool_age = max(ages) if ages else 0.0
    sell_p = round(sells / (buys + sells) * 100, 1) if (buys + sells) else 50.0

    # --- holders: concentration (pools/CEX excluded) + Dump Pressure ---
    thd = (th_j or {}).get("data")
    raw = (thd.get("attributes", {}).get("holders", []) if isinstance(thd, dict) else []) or []
    holders: list[Holder] = []
    top10, top10_source, dump_rows = None, "", []
    if raw:
        people = [h for h in raw if not NON_WALLET.search(h.get("label") or "")]
        top10 = round(sum(_f(h.get("percentage")) for h in people[:10]), 1)
        top10_source = "CoinGecko top_holders (pools/LP/exchanges excluded)"
        for h in raw[:5]:
            lbl = h.get("label") or ""
            tag = "LP" if NON_WALLET.search(lbl) else ""
            holders.append(Holder(label=lbl if tag else f"Wallet #{h.get('rank')}",
                                  pct=round(_f(h.get("percentage")), 2), tag=tag))
        dump_rows = [{"pct": _f(h.get("percentage")), "upnl_pct": h.get("unrealized_pnl_percentage")
                      if h.get("unrealized_pnl_percentage") is None else _f(h.get("unrealized_pnl_percentage"))}
                     for h in people[:10]]
    elif (holders_meta.get("distribution_percentage") or {}).get("top_10"):
        top10 = round(_f(holders_meta["distribution_percentage"]["top_10"]), 1)
        top10_source = "CoinGecko token info (holder distribution)"
    else:
        # Brand-new token: read the largest accounts straight from chain,
        # skipping accounts that look like the pool's own reserve.
        lh = await get_largest_holders(address)
        if lh:
            supply = lh["supply"]
            people = [a for a in lh["accounts"]
                      if not a.get("program_owned")
                      and not any(abs(a["amount"] - rt) / rt < 0.25 for rt in reserves_tokens if rt > 0)]
            # merge accounts held by the same owner wallet
            by_owner: dict[str, float] = {}
            for a in people:
                k = a.get("owner") or a["address"]
                by_owner[k] = by_owner.get(k, 0.0) + a["amount"]
            ranked = sorted(by_owner.values(), reverse=True)
            people = [{"amount": v} for v in ranked]
            top10 = round(min(100.0, sum(a["amount"] for a in people[:10]) / supply * 100), 1)
            top10_source = "Solana RPC (pools, bonding curves & program vaults excluded)"
            for i, a in enumerate(people[:5], 1):
                holders.append(Holder(label=f"Wallet #{i}", pct=round(a["amount"] / supply * 100, 2)))
    if holders:
        holders.append(Holder(label="Everyone else", pct=round(max(0.0, 100 - sum(h.pct for h in holders)), 1)))
    dump_p = dump_pressure_index(dump_rows)

    # --- holder trend: count now vs ~24h ago ---
    holder_trend = 0.0
    series = ((chart_j or {}).get("data", {}).get("attributes", {}) or {}).get("token_holders_list") or []
    if len(series) >= 2:
        try:
            pts = [(datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp(), float(c)) for t, c in series]
            # Data-glitch guard: a single-step jump >15% on a token with 10k+ holders is a
            # re-index, not real behaviour — only use points after the jump.
            for k in range(len(pts) - 1, 0, -1):
                a_, b_ = pts[k - 1][1], pts[k][1]
                if max(a_, b_) > 10_000 and a_ > 0 and abs(b_ - a_) / a_ > 0.15:
                    pts = pts[k:]
                    break
            last_t, last_c = pts[-1]
            prev_c = min(pts, key=lambda x: abs((last_t - x[0]) - 86400))[1]
            if prev_c > 0 and last_t - pts[0][0] >= 12 * 3600:
                holder_trend = round((last_c - prev_c) / prev_c * 100, 2)
            holder_count = holder_count or int(last_c)
        except Exception:
            pass

    # --- Exit Test (live Jupiter round trip) ---
    buy_usd = sim_amount / fx if fx else 0.0
    ex = await jup_exit_test(address, sim_amount, fx, sol_usd, deepest,
                             int(decimals) if decimals is not None else None)
    honeypot = True if info.get("is_honeypot") == "yes" else ex["honeypot"]
    sold_onchain = False
    if honeypot is True and info.get("is_honeypot") != "yes" and sellers >= SOLD_ONCHAIN_MIN:
        # Jupiter found no sell route, but real wallets sold it on-chain today: not a honeypot.
        honeypot, sold_onchain = None, True
    hp_source = ("GeckoTerminal honeypot flag" if info.get("is_honeypot") == "yes"
                 else "Jupiter round-trip quote (SOL → token → SOL)")
    exit_pct = 0.0 if honeypot is True else round(ex["pct"], 1)
    exit_rec = 0.0 if honeypot is True else ex["recovered_local"]
    sim_impact = min(99.0, (buy_usd / (2 * deepest) * 100) if deepest > 0 else 99.0)
    tokens = ex["tokens"] if ex["tokens"] else ((buy_usd / price_usd) if price_usd > 0 else 0.0)

    bundle = {
        "mint_authority_live": mint_live, "freeze_authority_live": freeze_live,
        "token2022_traps": traps, "honeypot": honeypot, "honeypot_source": hp_source,
        "top10_pct": top10, "top10_source": top10_source,
        "dump_pressure": dump_p, "liquidity_usd": liq_total, "buy_size_usd": buy_usd,
        "pool_age_hours": pool_age, "sell_pressure_pct": sell_p,
        "holder_trend_pct": holder_trend, "listed": listed, "market_cap_usd": mcap,
        "address": address, "launch_curve": ex.get("curve", False),
        "launch_venue": ex.get("venue"), "sold_onchain": sold_onchain, "sellers_24h": sellers, "symbol": symbol, "name": name,
    }
    return _build_result(query, address, name, symbol, price_usd, currency, sim_amount,
                         bundle, tokens, sim_impact, exit_rec, exit_pct, honeypot,
                         holders, top10, sell_p, dump_p, holder_trend, listed, "live",
                         exit_method=ex["method"], holder_count=holder_count,
                         price_change_24h=price_change_24h, image_url=info.get("image_url") or "")


# ----------------------------- ENTRY -----------------------------
DEMO_ONLY = {"rug"}  # fictional teaching example — always served from demo data


async def check_token(query: str, sim_amount: float = 50.0, currency: str = "USD") -> CheckResult | None:
    currency = currency.upper()
    cache_key = f"{query.strip().lower()}:{sim_amount}:{currency}"
    now = time.time()
    if cache_key in _cache and now - _cache[cache_key][0] < CACHE_TTL:
        return _cache[cache_key][1]

    result = None
    if settings.coingecko_api_key and query.strip().lower() not in DEMO_ONLY:
        try:
            result = await _live_check(query, sim_amount, currency)
        except Exception as e:  # never crash a user check — fall back to demo
            print(f"[live_check] {type(e).__name__}: {e}")
            result = None

    if result is None:
        result = _demo_result(query, sim_amount, currency)

    if result is not None:
        _cache_put(_cache, cache_key, (now, result))
    return result
