"""CheckAm v2 — FastAPI app. Serves the mobile PWA + JSON API + Solana Blink.

Surfaces (all front doors to scoring.py):
  Web/PWA  /            report, /receipts, /how-we-score
  API      /api/check   token safety
  Wallet   /api/wallet  Wallet X-Ray
  Blink    /api/actions/check  Solana Action (unfurl + gated swap)
  Telegram /check       (app/telegram_bot.py)
"""
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import receipts
from app.actions import BLINK_HEADERS, build_action_card, build_swap_tx
from app.sharecard import sharecard_response
from app.coingecko import check_token
from app.config import SUPPORTED_CURRENCIES, settings
from app.models import CheckRequest, CheckResult
from app.solana_rpc import get_token_accounts

BASE = Path(__file__).resolve().parent.parent
STATIC = BASE / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    from datetime import datetime, timedelta
    if settings.coingecko_api_key:
        receipts.purge_samples()          # live evidence only
    else:
        receipts.seed_if_empty()          # offline demo
    scheduler = AsyncIOScheduler()
    soon = datetime.now() + timedelta(seconds=20)
    scheduler.add_job(receipts.collect_new, "interval", minutes=15, id="receipts_new",
                      next_run_time=soon, max_instances=1, coalesce=True)
    scheduler.add_job(receipts.collect_trending, "interval", hours=1, id="receipts_trending",
                      next_run_time=soon + timedelta(minutes=2), max_instances=1, coalesce=True)
    scheduler.add_job(receipts.measure_outcomes, "interval", hours=1, id="receipts_measure",
                      next_run_time=soon + timedelta(minutes=5), max_instances=1, coalesce=True)
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(
    title="CheckAm",
    description="Before you buy, check am. Global Solana token safety for mobile — X Blink, Telegram Group Guard, Receipts track record.",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/receipts")
def receipts_page():
    return FileResponse(STATIC / "receipts.html")


@app.get("/how-we-score")
def how_page():
    return FileResponse(STATIC / "how.html")


@app.get("/manifest.json")
def manifest():
    return FileResponse(STATIC / "manifest.json", media_type="application/manifest+json")


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "live" if settings.coingecko_api_key else "demo",
            "product": "CheckAm", "currencies": SUPPORTED_CURRENCIES}


@app.get("/api/currencies")
def currencies():
    return {"currencies": SUPPORTED_CURRENCIES, "default": settings.default_currency}


@app.get("/api/examples")
def examples():
    return {"examples": [
        {"label": "BONK (healthy)", "query": "BONK"},
        {"label": "WIF (healthy)", "query": "WIF"},
        {"label": "SOL", "query": "SOL"},
        {"label": "Rug example 🚩", "query": "RUG"},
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
    """Wallet X-Ray: score every token a wallet holds. (Needs live RPC + API key.)"""
    holdings = await get_token_accounts(wallet)
    results = []
    for h in holdings[:30]:
        r = await check_token(h["mint"], 50, currency)
        if r:
            results.append({"symbol": r.symbol, "score": r.score, "verdict": r.verdict,
                            "verdict_color": r.verdict_color, "address": r.address,
                            "liquidity_usd": r.liquidity_usd})
    results.sort(key=lambda x: x["score"])
    at_risk = [r for r in results if r["verdict"] == "Avoid"]
    return {"wallet": wallet, "count": len(results),
            "at_risk": len(at_risk), "results": results,
            "demo": not bool(settings.coingecko_api_key)}


@app.get("/api/receipts/stats")
def receipts_stats():
    return receipts.stats()


# ----------------------------- SOLANA BLINK -----------------------------
@app.get("/actions.json")
def actions_json():
    return {"rules": [{"pathPattern": "/api/actions/*", "apiPath": "/api/actions/*"}]}


@app.get("/api/actions/check")
async def blink_get(mint: str = Query(..., min_length=32, max_length=44)):
    card = await build_action_card(mint)
    return JSONResponse(content=card, headers=BLINK_HEADERS)


@app.post("/api/actions/check")
async def blink_post(mint: str = Query(..., min_length=32, max_length=44),
                     amount: float = 0.1, account: str = Query(...)):
    tx = await build_swap_tx(mint, amount, account)
    if not tx:
        return JSONResponse(status_code=400, content={"message": "Could not build swap (token may be unsafe or illiquid)."},
                            headers=BLINK_HEADERS)
    return JSONResponse(content={"transaction": tx, "message": f"Swapping {amount} SOL via CheckAm."},
                        headers=BLINK_HEADERS)


@app.options("/api/actions/check")
def blink_options():
    return JSONResponse(content={}, headers=BLINK_HEADERS)


@app.get("/api/sharecard")
async def sharecard(address: str = Query(..., min_length=32, max_length=44), currency: str = "USD"):
    return await sharecard_response(address, currency)
