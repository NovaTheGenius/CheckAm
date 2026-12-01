"""Live smoke test: hits every CoinGecko endpoint CheckAm uses.
Run:  python3 scripts/smoke_live.py
Reads COINGECKO_API_KEY from .env. NEVER prints the key."""
import os, sys, json, time
import httpx
from dotenv import load_dotenv

load_dotenv()
KEY = os.getenv("COINGECKO_API_KEY", "").strip()
BASE = "https://pro-api.coingecko.com/api/v3"
if not KEY:
    sys.exit("❌ COINGECKO_API_KEY missing in .env")
print(f"🔑 key loaded: {KEY[:3]}…{'*'*6} (len {len(KEY)})")

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
T = f"/onchain/networks/solana/tokens/{BONK}"
CHECKS = [
    ("key / plan",        "/key", None),
    ("token_price",       f"/onchain/simple/networks/solana/token_price/{BONK}", {"include_24hr_price_change": "true"}),
    ("token info",        f"{T}/info", None),
    ("top_holders+pnl",   f"{T}/top_holders", {"include_pnl_details": "true"}),
    ("pools",             f"{T}/pools", None),
    ("trades",            f"{T}/trades", None),
    ("holders_chart",     f"{T}/holders_chart", None),
    ("new_pools (Receipts)", "/onchain/networks/solana/new_pools", None),
    ("exchange_rates (FX)", "/exchange_rates", None),
    ("search (ticker)",   "/search", {"query": "bonk"}),
    ("xStocks probe",     "/onchain/search/pools", {"query": "TSLAx", "network": "solana"}),
]

def summarize(name, j):
    try:
        d = j.get("data", j)
        if name == "key / plan":
            return {k: j.get(k) for k in ("plan", "rate_limit_request_per_minute", "monthly_call_credit", "current_remaining_monthly_calls")}
        if name == "token_price":
            a = d["attributes"]; return {"price": a.get("token_prices"), "24h": a.get("h24_price_change_percentage")}
        if name == "top_holders+pnl":
            h = d["attributes"]["holders"]; return {"n": len(h), "first_keys": list(h[0].keys())[:10] if h else []}
        if name == "holders_chart":
            return {"keys": list(d.get("attributes", {}).keys())[:5]}
        if isinstance(d, list):
            return {"items": len(d), "sample": (d[0].get("attributes", {}).get("name") if d else None)}
        if isinstance(d, dict) and "attributes" in d:
            return {"attr_keys": list(d["attributes"].keys())[:8]}
        if name == "exchange_rates (FX)":
            r = j["rates"]; return {c: r.get(c, {}).get("value") for c in ("usd", "ngn", "eur")}
        if name == "search (ticker)":
            return [(c["id"], c.get("symbol")) for c in j.get("coins", [])[:3]]
    except Exception as e:
        return f"(shape differs: {e})"
    return "ok"

ok = 0
with httpx.Client(timeout=20, headers={"x-cg-pro-api-key": KEY, "accept": "application/json"}) as c:
    for name, path, params in CHECKS:
        t = time.time()
        try:
            r = c.get(BASE + path, params=params)
            ms = int((time.time() - t) * 1000)
            if r.status_code == 200:
                ok += 1
                print(f"✅ {name:22} {ms:5}ms  {json.dumps(summarize(name, r.json()), default=str)[:220]}")
            else:
                print(f"❌ {name:22} HTTP {r.status_code}  {r.text[:160]}")
        except Exception as e:
            print(f"❌ {name:22} {type(e).__name__}: {e}")
print(f"\n{ok}/{len(CHECKS)} endpoints OK")
