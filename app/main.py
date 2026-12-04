"""CheckAm v2 — FastAPI app. Serves the mobile PWA + JSON API + Solana Blink.

Surfaces (all front doors to scoring.py):
  Web/PWA  /            report, /receipts, /how-we-score
  API      /api/check   token safety
  Wallet   /api/wallet  Wallet X-Ray
  Blink    /api/actions/check  Solana Action (unfurl + gated swap)
  Telegram bot         (app/telegram_bot.py, webhook at /api/telegram/webhook)
"""
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import receipts
from app.actions import BLINK_HEADERS, ActionError, build_action_card, build_swap, report_link
from app.sharecard import sharecard_response
from app import telegram_bot
from app.coingecko import check_token
from app.config import SUPPORTED_CURRENCIES, settings
from app.models import CheckRequest, CheckResult
from app.solana_rpc import get_token_accounts

BASE = Path(__file__).resolve().parent.parent
STATIC = BASE / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    try:
        if settings.coingecko_api_key:
            receipts.purge_samples()          # live evidence only
        else:
            receipts.seed_if_empty()          # offline demo
    except Exception as e:                    # never block startup on the DB
        print(f"[startup] receipts db unavailable: {e}")
    # Long-running hosts (local / Railway): in-process scheduler.
    # Vercel is serverless: external schedulers call /api/cron/receipts instead.
    if not settings.on_vercel:
        from datetime import datetime, timedelta
        scheduler = AsyncIOScheduler()
        scheduler.add_job(receipts.run_scheduled, "interval", minutes=15, id="receipts_tick",
                          next_run_time=datetime.now() + timedelta(seconds=20),
                          max_instances=1, coalesce=True)
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="CheckAm",
    description="Before you buy, check am. Global Solana token safety for mobile — X Blink, Telegram Group Guard, Receipts track record.",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.api_route("/", methods=["GET", "HEAD"])
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/receipts")
def receipts_page():
    return FileResponse(STATIC / "receipts.html")


@app.get("/how-we-score")
def how_page():
    return FileResponse(STATIC / "how.html")


@app.post("/api/telegram/webhook", include_in_schema=False)
async def telegram_webhook(request: Request):
    """Telegram -> CheckAm. Rejects calls without our secret header; otherwise always 200
    (a non-200 makes Telegram retry the same update over and over)."""
    secret = settings.telegram_webhook_secret
    if not secret or request.headers.get("x-telegram-bot-api-secret-token") != secret:
        raise HTTPException(status_code=401, detail="unauthorized")
    try:
        await telegram_bot.handle_update(await request.json())
    except Exception as exc:
        print(f"[telegram] update failed: {exc!r}", flush=True)
    return {"ok": True}


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC / "icons" / "favicon.ico", media_type="image/x-icon")


@app.get("/manifest.json")
def manifest():
    return FileResponse(STATIC / "manifest.json", media_type="application/manifest+json")


@app.get("/api/health")
def health():
    from app.db import backend
    return {"status": "ok", "mode": "live" if settings.coingecko_api_key else "demo",
            "product": "CheckAm", "db": backend(), "host": "vercel" if settings.on_vercel else "server",
            "rpc": "helius" if "helius" in settings.solana_rpc_url else "public",
            "currencies": SUPPORTED_CURRENCIES}


@app.get("/api/currencies")
def currencies():
    return {"currencies": SUPPORTED_CURRENCIES, "default": settings.default_currency}


@app.get("/api/examples")
def examples():
    return {"examples": [
        {"label": "BONK (healthy)", "query": "BONK"},
        {"label": "WIF (healthy)", "query": "WIF"},
        {"label": "SOL", "query": "SOL"},
        {"label": "Rug example", "query": "RUG"},
    ]}


@app.get("/api/check", response_model=CheckResult)
async def check_get(q: str = Query(..., min_length=2),
                    sim_amount: float = 50.0, currency: str = "USD"):
    if currency.upper() not in SUPPORTED_CURRENCIES:
        raise HTTPException(status_code=400, detail=f"Unsupported currency. Try: {', '.join(SUPPORTED_CURRENCIES)}")
    result = await check_token(q, sim_amount, currency)
    if result is None:
        raise HTTPException(status_code=404, detail="Token not found. Check the address and try again, or try BONK / WIF.")
    return result


@app.post("/api/check", response_model=CheckResult)
async def check_post(body: CheckRequest):
    result = await check_token(body.address, body.sim_amount, body.currency)
    if result is None:
        raise HTTPException(status_code=404, detail="Token not found.")
    return result


@app.get("/api/wallet")
async def wallet_xray(wallet: str = Query(..., min_length=32, max_length=44), currency: str = "USD"):
    """Wallet X-Ray: find the holdings that actually matter (by value) and score them in parallel."""
    import asyncio
    from app.coingecko import _safe_cg, _fx
    holdings = await get_token_accounts(wallet)
    amounts: dict[str, float] = {}
    for h in holdings:
        amounts[h["mint"]] = amounts.get(h["mint"], 0.0) + h["amount"]
    mints = list(amounts)[:300]                       # hard ceiling: 10 batch calls

    # 1) value every holding with CoinGecko tokens/multi (30 per call, parallel)
    async def price_batch(batch):
        d = await _safe_cg("/onchain/networks/solana/tokens/multi/" + ",".join(batch), default={})
        return {x["attributes"]["address"]: float(x["attributes"].get("price_usd") or 0)
                for x in (d or {}).get("data", [])}
    prices: dict[str, float] = {}
    if settings.coingecko_api_key:
        for part in await asyncio.gather(*[price_batch(mints[k:k + 30]) for k in range(0, len(mints), 30)]):
            prices.update(part)
    valued = sorted(((m, amounts[m] * prices.get(m, 0.0)) for m in mints), key=lambda x: -x[1])
    to_score = [m for m, v in valued if v >= 1.0][:12] or [m for m, _ in valued[:12]]

    # 2) score the top holdings concurrently (bounded to stay inside rate limits)
    sem = asyncio.Semaphore(4)
    async def score(m):
        async with sem:
            try:
                return m, await check_token(m, 50, currency)
            except Exception:
                return m, None
    fx = _fx(currency)
    results = []
    for m, r in await asyncio.gather(*[score(m) for m in to_score]):
        if r:
            results.append({"symbol": r.symbol, "name": r.name, "score": r.score, "verdict": r.verdict,
                            "verdict_color": r.verdict_color, "address": r.address,
                            "value_local": round(amounts[m] * prices.get(m, r.price_usd) * fx, 2),
                            "liquidity_usd": r.liquidity_usd, "honeypot": r.honeypot})
    results.sort(key=lambda x: (x["score"], -x["value_local"]))
    at_risk = [r for r in results if r["verdict"] == "Avoid"]
    return {"wallet": wallet, "currency": currency.upper(), "count": len(results),
            "holdings_found": len(amounts), "not_scored": max(0, len(amounts) - len(results)),  # outside top-12 by value
            "at_risk": len(at_risk),
            "value_at_risk_local": round(sum(r["value_local"] for r in at_risk), 2),
            "results": results, "demo": not bool(settings.coingecko_api_key)}


@app.api_route("/api/cron/receipts", methods=["GET", "POST"])
async def cron_receipts(request: Request, key: str = ""):
    """Receipts tick. Called every 15 min by cron-job.org (header or ?key=) and daily by Vercel Cron."""
    import hmac
    secret = settings.cron_secret
    auth = request.headers.get("authorization", "")
    ok = bool(secret) and (hmac.compare_digest(auth, f"Bearer {secret}") or hmac.compare_digest(key, secret))
    if not ok:
        raise HTTPException(status_code=401, detail="unauthorized")
    return await receipts.run_scheduled()


@app.get("/api/receipts/stats")
def receipts_stats():
    return receipts.stats()


# ----------------------------- SOLANA BLINK -----------------------------
@app.api_route("/actions.json", methods=["GET", "OPTIONS"])
@app.api_route("/.well-known/actions.json", methods=["GET", "OPTIONS"], include_in_schema=False)
def actions_json():
    return JSONResponse(content={"rules": [{"pathPattern": "/api/actions/**", "apiPath": "/api/actions/**"}]},
                        headers=BLINK_HEADERS)


def _blink(content: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(status_code=status, content=content, headers=BLINK_HEADERS)


@app.get("/api/actions/check")
async def blink_get(mint: str = Query("", max_length=64)):
    return _blink(await build_action_card(mint))


@app.post("/api/actions/check")
async def blink_post(request: Request, mint: str = Query("", max_length=64), amount: str = Query("")):
    try:
        body = await request.json()
    except Exception:
        body = {}
    body = body if isinstance(body, dict) else {}
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    try:
        if not amount or "{" in amount:          # template not filled in by the client -> use body data
            amount = data.get("amount")
        return _blink(await build_swap(mint, amount, str(body.get("account", ""))))
    except ActionError as e:
        return _blink({"message": str(e)}, 400)
    except Exception as e:  # never leak internals to a wallet popup
        print(f"[blink] swap failed: {e!r}", flush=True)
        return _blink({"message": "Something went wrong building the swap. Try again shortly."}, 500)


@app.post("/api/actions/report")
async def blink_report(mint: str = Query("", max_length=64)):
    return _blink(report_link(mint))


@app.options("/api/actions/{rest:path}", include_in_schema=False)
def blink_options(rest: str = ""):
    return _blink({})


@app.get("/api/sharecard")
async def sharecard(address: str = Query(..., min_length=32, max_length=44), currency: str = "USD",
                    format: str = "wide"):
    return await sharecard_response(address, currency, "square" if format == "square" else "wide")
