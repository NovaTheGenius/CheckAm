"""
CoinGecko Onchain client + demo fallback (CheckAm v2).

Live mode uses the corrected onchain endpoints from the Builder Kit
(pro-api base). Demo mode (no key, or API unreachable) serves bundled
realistic data so a judge can run the whole product offline.

Every check — web, Blink, Telegram, Wallet X-Ray, Receipts — funnels
through check_token() -> scoring.compute_score_v2(). One brain, many doors.
"""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import FX_FALLBACK, SUPPORTED_CURRENCIES, settings
from app.jupiter import exit_test as jup_exit_test, honeypot_check
from app.models import CheckResult, Flag, Holder
from app.scoring import compute_score_v2, dump_pressure_index
from app.solana_rpc import get_mint_info

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_cache: dict[str, tuple[float, CheckResult]] = {}
CACHE_TTL = 90  # seconds — one full check is ~9 calls; cache hard


def _fx(currency: str) -> float:
    return FX_FALLBACK.get(currency.upper(), 1.0)


def _sym(currency: str) -> str:
    return {"USD": "$", "NGN": "₦", "EUR": "€", "GBP": "£", "INR": "₹",
            "BRL": "R$", "IDR": "Rp", "TRY": "₺", "AED": "د.إ", "PHP": "₱",
            "KES": "KSh", "ZAR": "R", "GHS": "GH₵"}.get(currency.upper(), currency + " ")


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


async def _resolve_address(query: str) -> str:
    q = query.strip()
    if len(q) >= 32 and q.isalnum():
        return q
    data = await _safe_cg("/search", {"query": q}, {"coins": []})
    for c in data.get("coins", []):
        if "solana" in str(c.get("asset_platform_id", "")).lower():
            return c.get("id", q)
    return (data.get("coins") or [{}])[0].get("id", q) if data.get("coins") else q


def _build_result(query, address, name, symbol, price_usd, currency, sim_amount,
                  bundle, sim_tokens, sim_impact, exit_recovered, exit_pct,
                  honeypot, top_holders, top10_pct, sell_p, dump_p, holder_trend,
                  listed, source) -> CheckResult:
    currency = currency.upper()
    fx = _fx(currency)
    score, flags, verdict, color, hard_fail = compute_score_v2(bundle)
    price_local = price_usd * fx
    sim_note = bundle.get("sim_note", "")
    if honeypot:
        sim_note = "⚠️ We couldn't find any way to sell this token back to SOL. Likely a honeypot — you could buy but never sell."
    elif sim_impact >= 10:
        sim_note = "Your buy alone would move the price a lot — the pool is too thin for this size."
    elif sim_impact >= 5:
        sim_note = "Your buy would move the price noticeably. Consider a smaller amount."
    else:
        sim_note = "Pool can absorb this buy without major price movement."

    top3 = [f for f in flags if f.status != "ok"][:3]
    flags_txt = "; ".join(f.label for f in top3) or "no major red flags"
    share = (f"CheckAm: {symbol} — {verdict} ({score}/95). {flags_txt}. "
             f"Price ${price_usd:.6f}. Before you buy, check am. 🌍")
    can_buy = score >= 60 and not honeypot
    buy_caution = 40 <= score < 60 and not honeypot

    return CheckResult(
        query=query, address=address, name=name, symbol=symbol,
        price_usd=price_usd, currency=currency, price_local=price_local,
        price_ngn=price_usd * _fx("NGN"), market_cap_usd=bundle.get("market_cap_usd", 0.0),
        liquidity_usd=bundle.get("liquidity_usd", 0.0), pool_age_hours=bundle.get("pool_age_hours", 0.0),
        score=score, verdict=verdict, verdict_color=color, flags=flags,
        top_holders=top_holders, top10_pct=top10_pct, sell_pressure_pct=sell_p,
        dump_pressure=dump_p, holder_trend_pct=holder_trend,
        sim_amount=sim_amount, sim_currency=currency, sim_ngn=sim_amount / fx * _fx("NGN"),
        sim_tokens=sim_tokens, sim_price_impact_pct=sim_impact, sim_note=sim_note,
        honeypot=honeypot, exit_recovered=exit_recovered, exit_pct=exit_pct,
        can_buy=can_buy, buy_caution=buy_caution,
        phantom_url=f"https://phantom.app/ul/browse/token/{address}",
        jupiter_url=f"https://jup.ag/swap?sell=So11111111111111111111111111111111111111112&buy={address}",
        receipts_url=f"{settings.public_url}/receipts",
        share_text=share, source=source,
        checked_at=datetime.now(timezone.utc).isoformat(),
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
async def _live_check(query: str, sim_amount: float, currency: str) -> CheckResult | None:
    currency = currency.upper()
    fx = _fx(currency)
    coin_id = await _resolve_address(query)
    address = coin_id if len(coin_id) >= 32 else coin_id

    price_usd, price_local, market_cap = 0.0, 0.0, 0.0
    try:
        p = await _cg_get(f"/onchain/simple/networks/solana/token_price/{address}",
                          {"include_24hr_price_change": "true"})
        price_usd = float(p.get("data", {}).get("attributes", {}).get("price_usd", 0) or 0)
    except Exception:
        pass
    if price_usd == 0:
        try:
            sp = await _cg_get("/simple/price", {"ids": coin_id,
                                                 "vs_currencies": f"usd,{currency.lower()}",
                                                 "include_market_cap": "true"})
            price_usd = float(sp.get(coin_id, {}).get("usd", 0) or 0)
            price_local = float(sp.get(coin_id, {}).get(currency.lower(), 0) or 0)
            market_cap = float(sp.get(coin_id, {}).get("usd_market_cap", 0) or 0)
        except Exception:
            pass
    if price_local == 0 and price_usd:
        price_local = price_usd * fx

    info, top_h, pools, trades, chart, rpc = await asyncio.gather(
        _safe_cg(f"/onchain/networks/solana/tokens/{address}/info", default={}),
        _safe_cg(f"/onchain/networks/solana/tokens/{address}/top_holders",
                 {"holders": "50", "include_pnl_details": "true"}, default={}),
        _safe_cg(f"/onchain/networks/solana/tokens/{address}/pools", default={}),
        _safe_cg(f"/onchain/networks/solana/tokens/{address}/trades", default={}),
        _safe_cg(f"/onchain/networks/solana/tokens/{address}/holders_chart", default={}),
        get_mint_info(address),
    )

    name = symbol = query
    listed = bool(info)
    sec = info.get("data", {}).get("attributes", {}).get("security", {}) if isinstance(info, dict) else {}
    mint_live = bool(rpc.get("mint_authority_live", True)) if rpc else True
    freeze_live = bool(rpc.get("freeze_authority_live", True)) if rpc else True
    traps = rpc.get("token2022_traps", []) if rpc else []
    if "mint_authority" in sec:
        mint_live = bool(sec["mint_authority"])
    if "freeze_authority" in sec:
        freeze_live = bool(sec["freeze_authority"])

    raw_holders = top_h.get("data", {}).get("attributes", {}).get("top_holders", []) if isinstance(top_h, dict) else []
    holders, top10 = [], 0.0
    for h in raw_holders[:5]:
        pct = float(h.get("percentage", 0) or 0)
        holders.append(Holder(label=f"Wallet #{len(holders)+1}", pct=pct, tag=h.get("wallet_tag", "") or ""))
        top10 += (float(h.get("percentage", 0) or 0) if h.get("wallet_tag") in (None, "") else 0)
    # concentration excludes tagged CEX/DEX pools
    tagged = sum(float(h.get("percentage", 0) or 0) for h in raw_holders[:10]
                if h.get("wallet_tag") not in (None, ""))
    top10 = round(min(100.0, sum(float(h.get("percentage", 0) or 0) for h in raw_holders[:10]) - tagged, 1)) if raw_holders else 60.0
    if holders:
        holders.append(Holder(label="Everyone else", pct=round(max(0, 100 - sum(h.pct for h in holders)), 1)))
    dump_p = dump_pressure_index([{"pct": float(h.get("percentage", 0) or 0),
                                   "pnl_multiple": float(h.get("pnl_details", {}).get("pnl_multiple", 0) or 0)}
                                  for h in raw_holders[:10]])

    liq = 0.0
    pool_age = 0.0
    pdata = pools.get("data", []) if isinstance(pools, dict) else []
    if pdata:
        attrs = pdata[0].get("attributes", {})
        liq = float(attrs.get("reserve_in_usd", 0) or 0)
        created = attrs.get("pool_created_at") or attrs.get("pool_creation_timestamp")
        if created:
            pool_age = max(0.0, (datetime.now(timezone.utc).timestamp() - float(created)) / 3600)

    sell_p = 50.0
    tdata = trades.get("data", []) if isinstance(trades, dict) else []
    if tdata:
        sells = sum(1 for t in tdata if str(t.get("attributes", {}).get("type", "")).lower() == "sell")
        sell_p = sells / len(tdata) * 100

    holder_trend = 0.0
    if isinstance(chart, dict) and chart.get("data"):
        series = chart["data"]
        if len(series) >= 2:
            holder_trend = (series[-1] - series[0]) / max(1.0, series[0]) * 100

    honeypot = await honeypot_check(address)
    buy_usd = sim_amount / fx
    sim_impact = (buy_usd / (2 * liq) * 100) if liq > 0 else 100.0
    tokens = (buy_usd / price_usd) if price_usd > 0 else 0.0
    exit_rec, exit_pct, _ = await jup_exit_test(sim_amount, fx, price_usd, liq)

    bundle = {
        "mint_authority_live": mint_live, "freeze_authority_live": freeze_live,
        "token2022_traps": traps, "honeypot": honeypot, "top10_pct": top10,
        "dump_pressure": dump_p, "liquidity_usd": liq, "buy_size_usd": buy_usd,
        "pool_age_hours": pool_age, "sell_pressure_pct": sell_p,
        "holder_trend_pct": holder_trend, "listed": listed, "market_cap_usd": market_cap,
    }
    return _build_result(query, address, name, symbol, price_usd, currency, sim_amount,
                         bundle, tokens, sim_impact, exit_rec, exit_pct, honeypot,
                         holders, top10, sell_p, dump_p, holder_trend, listed, "live")


# ----------------------------- ENTRY -----------------------------
async def check_token(query: str, sim_amount: float = 50.0, currency: str = "USD") -> CheckResult | None:
    currency = currency.upper()
    cache_key = f"{query.strip().lower()}:{sim_amount}:{currency}"
    now = datetime.now(timezone.utc).timestamp()
    if cache_key in _cache and now - _cache[cache_key][0] < CACHE_TTL:
        return _cache[cache_key][1]

    result = None
    if settings.coingecko_api_key:
        try:
            result = await _live_check(query, sim_amount, currency)
        except Exception:
            result = None

    if result is None:
        result = _demo_result(query, sim_amount, currency)

    if result is not None:
        _cache[cache_key] = (now, result)
    return result
