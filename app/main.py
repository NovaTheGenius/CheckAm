"""CheckAm v2 — FastAPI app. Serves the mobile PWA + JSON API + Solana Blink.

Surfaces (all front doors to scoring.py):
  Web/PWA  /            report, /receipts, /how-we-score
  API      /api/check   token safety
  Wallet   /api/wallet  Wallet X-Ray
  Chat     /api/chat    Ask CheckAm + Shill Decoder (grounded in check_token, optional Gemini)
  Blink    /api/actions/check  Solana Action (unfurl + gated swap)
  Telegram bot         (app/telegram_bot.py, webhook at /api/telegram/webhook)
"""
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import receipts
from app.actions import BLINK_HEADERS, ActionError, build_action_card, build_swap, report_link
from app.sharecard import sharecard_response
from app import telegram_bot, usage
from app.coingecko import check_token
from app.config import SUPPORTED_CURRENCIES, settings
from app.models import CheckRequest, CheckResult
from app.solana_rpc import TooLarge, get_token_accounts

BASE = Path(__file__).resolve().parent.parent
STATIC = BASE / "static"
BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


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
    docs_url=None, redoc_url=None, openapi_url=None,   # no public API explorer in production
)


# ----------------------------- security -----------------------------
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: https:; connect-src 'self'; font-src 'self' data:; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# Per-IP sliding-window limits (requests per 60 s). Serverless instances each keep their own
# window, so this stops a single script from draining our API quotas; it isn't a DDoS shield.
RATE_LIMITS = [("/api/chat", 12), ("/api/seen", 60), ("/api/wallet", 8), ("/api/check", 40), ("/api/sharecard", 60), ("/api/actions/", 120), ("/t/", 60)]
_hits: dict[tuple[str, str], list[float]] = {}


def _client_ip(request: Request) -> str:
    # On Vercel, x-real-ip / x-forwarded-for are set by the edge, not the client
    return (request.headers.get("x-real-ip")
            or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))


def _rate_limited(request: Request) -> int:
    """0 if allowed, else seconds to wait."""
    import time
    path = request.url.path
    rule = next(((pfx, lim) for pfx, lim in RATE_LIMITS if path.startswith(pfx)), None)
    if not rule or request.method == "OPTIONS":
        return 0
    now = time.time()
    key = (_client_ip(request), rule[0])
    window = [t for t in _hits.get(key, ()) if now - t < 60]
    if len(window) >= rule[1]:
        _hits[key] = window
        return max(1, int(60 - (now - window[0])) + 1)
    window.append(now)
    _hits[key] = window
    if len(_hits) > 20000:                       # bound memory: forget idle clients
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
            _hits.pop(k, None)
    return 0


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    wait = _rate_limited(request)
    if wait:
        resp = JSONResponse({"detail": "Too many requests. Wait a minute and try again.",
                             "message": "Too many requests. Wait a minute and try again."},
                            status_code=429, headers={"Retry-After": str(wait)})
        if request.url.path.startswith("/api/actions/"):
            resp.headers.update(BLINK_HEADERS)
    else:
        resp = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        resp.headers.setdefault(k, v)
    return resp


def _currency(currency: str) -> str:
    c = (currency or "USD").upper()
    if c not in SUPPORTED_CURRENCIES:
        raise HTTPException(status_code=400, detail=f"Unsupported currency. Try: {', '.join(SUPPORTED_CURRENCIES)}")
    return c


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.api_route("/", methods=["GET", "HEAD"])
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/t/{mint}", include_in_schema=False)
async def token_share_page(mint: str):
    """Share link for one token: /t/<mint>. X, WhatsApp and Telegram read the meta tags and show the
    verdict card as a large preview, with no Blink registry needed. People get sent straight to the full check."""
    from html import escape
    from fastapi.responses import HTMLResponse, RedirectResponse
    from app.coingecko import BASE58
    if not BASE58.match(mint) or not 32 <= len(mint) <= 44:
        return RedirectResponse("/", status_code=302)
    base = settings.public_url
    try:
        r = await check_token(mint, 50, "USD")
    except Exception:
        r = None
    if r:
        title = f"{r.symbol}: {r.score}/95 · {r.verdict}"
        bad = [f.label for f in sorted(r.flags, key=lambda f: f.status != "bad") if f.status in ("bad", "warn")][:3]
        desc = ("No way to sell found. " if r.honeypot is True else "") + (
            "; ".join(bad) + "." if bad else f"Nothing alarming across {len(r.flags)} checks.")
        image = f"{base}/api/sharecard?address={mint}"
    else:
        title, desc, image = "Check this token on CheckAm", "Who controls it, who holds it, and whether you can sell it.", \
            f"{base}/static/icons/icon-512.png"
    desc += " Powered by CoinGecko API. Not financial advice."
    t, d, img, url = escape(title), escape(desc), escape(image), escape(f"{base}/t/{mint}")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{t} | CheckAm</title>
<meta name="description" content="{d}">
<meta property="og:type" content="website"><meta property="og:site_name" content="CheckAm">
<meta property="og:title" content="{t}"><meta property="og:description" content="{d}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{img}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="CheckAm verdict card: {t}">
<meta name="twitter:card" content="{'summary_large_image' if r else 'summary'}">
<meta name="twitter:title" content="{t}"><meta name="twitter:description" content="{d}"><meta name="twitter:image" content="{img}">
<link rel="canonical" href="{url}"><meta name="theme-color" content="#f3f0e8">
<style>body{{margin:0;font:16px/1.5 system-ui,sans-serif;background:#f3f0e8;color:#16150f;display:grid;place-items:center;min-height:100vh}}
a{{color:#16150f}}main{{text-align:center;padding:24px}}</style></head>
<body><main><p><b>{t}</b></p><p>Opening the full check…</p><p><a href="/?q={escape(mint)}">Open it now</a></p></main>
<script>location.replace("/?q=" + {json.dumps(mint)});</script></body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "public, max-age=60, s-maxage=300"})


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
    import hmac
    secret = settings.telegram_webhook_secret
    if not secret or not hmac.compare_digest(request.headers.get("x-telegram-bot-api-secret-token", ""), secret):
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
async def check_get(q: str = Query(..., min_length=2, max_length=100),
                    sim_amount: float = Query(50.0, gt=0, le=1e9, allow_inf_nan=False),
                    currency: str = Query("USD", max_length=8)):
    currency = _currency(currency)
    result = await check_token(q, sim_amount, currency)
    if result is None and BASE58_RE.match(q.strip()):
        # DexScreener / Birdeye links carry the *pool* address: resolve it to the token and retry
        from app.assistant import resolve_token
        mint = await resolve_token(q.strip())
        if mint and mint != q.strip():
            result = await check_token(mint, sim_amount, currency)
    await usage.count("web")
    if result is None:
        raise HTTPException(status_code=404, detail="Token not found. Check the address and try again, or try BONK / WIF.")
    return result


@app.post("/api/check", response_model=CheckResult)
async def check_post(body: CheckRequest):
    result = await check_token(body.address, body.sim_amount, _currency(body.currency))
    await usage.count("web")
    if result is None:
        raise HTTPException(status_code=404, detail="Token not found.")
    return result


class ChatTurn(BaseModel):
    role: str = Field("user", max_length=8)
    text: str = Field("", max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    lang: str = Field("en", max_length=4)
    currency: str = Field("USD", max_length=8)
    context_mint: str = Field("", max_length=44)


@app.post("/api/chat")
async def chat_api(body: ChatRequest):
    """Ask CheckAm. Answers are grounded in check_token() + Receipts; the AI key never leaves the server."""
    from app import assistant
    cur = body.currency.upper() if body.currency.upper() in SUPPORTED_CURRENCIES else "USD"
    ctx = body.context_mint if BASE58_RE.match(body.context_mint or "") else ""
    out = await assistant.chat(body.message, [h.model_dump() for h in body.history], body.lang, cur, ctx)
    await usage.count("chat")
    return out


@app.get("/api/seen")
def seen_api(mint: str = Query(..., min_length=32, max_length=44)):
    """"We've seen this token before": the Receipts launch call for a mint, if there is one."""
    from app.assistant import seen_before
    if not BASE58_RE.match(mint):
        raise HTTPException(status_code=400, detail="Not a Solana address.")
    return {"mint": mint, "seen": seen_before(mint)}


@app.get("/api/wallet")
async def wallet_xray(wallet: str = Query(..., min_length=32, max_length=44),
                      currency: str = Query("USD", max_length=8)):
    """Wallet X-Ray: find the holdings that actually matter (by value) and score them in parallel."""
    import asyncio
    from app.coingecko import BASE58, _safe_cg, _fx
    currency = _currency(currency)
    if not BASE58.match(wallet):
        raise HTTPException(status_code=400, detail="That doesn't look like a Solana wallet address.")
    try:
        holdings = await get_token_accounts(wallet)
    except TooLarge:
        raise HTTPException(status_code=422, detail="This wallet holds thousands of tokens (probably an exchange "
                            "or a program), too many to scan. Try a personal wallet.")
    await usage.count("wallet")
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
    # ~10 queries on Neon: cache for 60 s per instance (data only changes every 15 min anyway)
    import time
    now = time.time()
    if _stats_cache["t"] and now - _stats_cache["t"] < 60:
        return _stats_cache["v"]
    v = receipts.stats()
    _stats_cache.update(t=now, v=v)
    return v


_stats_cache: dict = {"t": 0.0, "v": None}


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
    card = await build_action_card(mint)
    await usage.count("blink")
    return _blink(card)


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
async def sharecard(address: str = Query(..., min_length=32, max_length=44),
                    currency: str = Query("USD", max_length=8), format: str = Query("wide", max_length=8)):
    from app.coingecko import BASE58
    currency = _currency(currency)
    if not BASE58.match(address):
        raise HTTPException(status_code=400, detail="That doesn't look like a Solana token address.")
    return await sharecard_response(address, currency, "square" if format == "square" else "wide")
