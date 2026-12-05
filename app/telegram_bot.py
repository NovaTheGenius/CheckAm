"""CheckAm on Telegram: Group Guard + DMs, as a webhook (serverless-friendly).

Telegram POSTs each update to /api/telegram/webhook. We verify the secret header,
answer within the same request, and always return 200 so Telegram never retries.

Behaviour
  Groups   Anyone posts a Solana token address (alone, or inside a pump.fun / dexscreener /
           birdeye / solscan / jup.ag link) -> the bot replies with the verdict.
           Not a token (e.g. a wallet) -> stays silent. The same token in the same chat is
           answered at most once every 30 min, so busy groups don't get spammed.
           /check <address|ticker> works too. Admins can /guard off and /guard on.
  DMs      Send an address, a ticker, or /check BONK NGN (13 currencies).

CLI
  python -m app.telegram_bot setup      # register webhook + commands with Telegram
  python -m app.telegram_bot info       # show webhook status
"""
import html
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx

from app.coingecko import check_token
from app.config import SUPPORTED_CURRENCIES, settings
from app.db import connect

API = "https://api.telegram.org/bot{token}/{method}"
DEDUP_MIN = 30
MAX_PER_MESSAGE = 3
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ADDR_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
DOT = {"green": "🟢", "amber": "🟠", "red": "🔴"}
SYM = {"USD": "$", "NGN": "₦", "EUR": "€", "GBP": "£", "INR": "₹", "BRL": "R$", "IDR": "Rp", "TRY": "₺",
       "AED": "AED ", "PHP": "₱", "KES": "KSh ", "ZAR": "R", "GHS": "GH₵"}
# Mints people paste constantly that aren't worth a reply in a group
SKIP_IN_GROUPS = {"So11111111111111111111111111111111111111112"}

SCHEMA = """CREATE TABLE IF NOT EXISTS tg_seen (chat_id TEXT, mint TEXT, at TEXT, PRIMARY KEY (chat_id, mint));
CREATE TABLE IF NOT EXISTS tg_chats (chat_id TEXT PRIMARY KEY, guard INTEGER DEFAULT 1, title TEXT, added_at TEXT)"""
_ready = False


# ----------------------------- storage -----------------------------
def _init():
    global _ready
    if _ready:
        return
    with connect() as c:
        for stmt in SCHEMA.split(";"):
            c.execute(stmt)
    _ready = True


def _now():
    return datetime.now(timezone.utc)


def _recently_answered(chat_id: int, mint: str) -> bool:
    """True if we answered this mint in this chat in the last DEDUP_MIN minutes. Records it otherwise."""
    _init()
    cutoff = (_now() - timedelta(minutes=DEDUP_MIN)).isoformat()
    with connect() as c:
        row = c.one("SELECT at FROM tg_seen WHERE chat_id=? AND mint=?", (str(chat_id), mint))
        if row and row["at"] > cutoff:
            return True
        c.execute("INSERT INTO tg_seen (chat_id, mint, at) VALUES (?, ?, ?) "
                  "ON CONFLICT (chat_id, mint) DO UPDATE SET at=excluded.at", (str(chat_id), mint, _now().isoformat()))
    return False


def _guard_on(chat_id: int) -> bool:
    _init()
    with connect() as c:
        row = c.one("SELECT guard FROM tg_chats WHERE chat_id=?", (str(chat_id),))
    return True if row is None else bool(row["guard"])


def _set_guard(chat_id: int, on: bool, title: str = ""):
    _init()
    with connect() as c:
        c.execute("INSERT INTO tg_chats (chat_id, guard, title, added_at) VALUES (?, ?, ?, ?) "
                  "ON CONFLICT (chat_id) DO UPDATE SET guard=excluded.guard",
                  (str(chat_id), 1 if on else 0, title, _now().isoformat()))


# ----------------------------- telegram api -----------------------------
async def tg(method: str, **params) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(API.format(token=settings.telegram_bot_token, method=method), json=params)
        try:
            return r.json()
        except ValueError:
            return {"ok": False, "description": r.text[:200]}


async def reply(msg: dict, text: str, buttons: list | None = None):
    params = {"chat_id": msg["chat"]["id"], "text": text, "parse_mode": "HTML",
              "link_preview_options": {"is_disabled": True},
              "reply_parameters": {"message_id": msg["message_id"], "allow_sending_without_reply": True}}
    if msg.get("message_thread_id") and msg.get("is_topic_message"):
        params["message_thread_id"] = msg["message_thread_id"]
    if buttons:
        params["reply_markup"] = {"inline_keyboard": [buttons]}
    return await tg("sendMessage", **params)


# ----------------------------- helpers -----------------------------
def _b58_is_32_bytes(s: str) -> bool:
    n = 0
    for ch in s:
        n = n * 58 + B58.index(ch)
    size = (n.bit_length() + 7) // 8 + (len(s) - len(s.lstrip("1")))
    return size == 32


def find_mints(text: str) -> list[str]:
    seen, out = set(), []
    for m in ADDR_RE.findall(text or ""):
        if m not in seen and _b58_is_32_bytes(m):
            seen.add(m); out.append(m)
    return out


def _money(n: float, cur: str) -> str:
    return SYM.get(cur, cur + " ") + (f"{n:,.0f}" if abs(n) >= 1000 else f"{n:,.2f}")


def format_result(r) -> tuple[str, list]:
    e = html.escape
    bad = [f for f in r.flags if f.status in ("bad", "warn")]
    lines = [f"<b>{e(r.symbol)}</b> · {e(r.name)}",
             f"{DOT.get(r.verdict_color, '🟠')} <b>{e(r.verdict)}</b> · {r.score}/95", ""]
    if r.honeypot is True:
        lines.append("• No way to sell. Looks like a honeypot.")
    for f in bad[:3]:
        if r.honeypot is True and "sell" in f.label.lower():
            continue
        lines.append(f"• {e(f.label)}")
    if not bad and r.honeypot is not True:
        lines.append(f"Nothing alarming across {len(r.flags)} checks.")
    if r.honeypot is not True:
        lines.append(f"\nSell test: put in {_money(r.sim_amount, r.currency)}, get back "
                     f"{_money(r.exit_recovered, r.currency)}"
                     + (" (estimate)" if r.exit_method != "jupiter" else ""))
    lines.append(f"\n<i>Powered by <a href=\"https://www.coingecko.com/en/api?utm_source=checkam&utm_medium=referral\">CoinGecko API</a> · not financial advice</i>")
    report = f"{settings.public_url}/?q={r.address}"
    buttons = [{"text": "Full report", "url": report}]
    if r.can_buy:
        buttons.append({"text": "Swap on Jupiter", "url": r.jupiter_url})
    return "\n".join(lines), buttons


INTRO_GROUP = ("Hi, I'm CheckAm. Post any Solana token address here and I'll reply with a quick "
               "risk check: who controls it, who holds it, and whether you can sell it.\n\n"
               "Admins: /guard off to pause me, /guard on to resume.")
INTRO_DM = ("Hi, I'm CheckAm. Send me any Solana token address or ticker and I'll check it before you buy.\n\n"
            "Examples:\n<code>BONK</code>\n<code>/check WIF NGN</code>  (prices in naira; 13 currencies)\n\n"
            "Add me to a group and I'll check every token address people post.")


async def _is_admin(chat_id: int, user_id: int) -> bool:
    res = await tg("getChatMember", chat_id=chat_id, user_id=user_id)
    return res.get("ok") and res["result"].get("status") in ("creator", "administrator")


async def _check_and_reply(msg: dict, query: str, currency: str = "USD", silent_if_missing: bool = False):
    try:
        r = await check_token(query, settings.default_sim_amount if currency == "USD" else
                              {"NGN": 50000, "INR": 4000, "IDR": 800000, "KES": 6500}.get(currency, 50), currency)
    except Exception as exc:  # never let one bad lookup break the webhook
        print(f"[telegram] check failed for {query}: {exc}", flush=True)
        r = None
    if r is None:
        if not silent_if_missing:
            await reply(msg, "I couldn't find that token on Solana. Check the address, or try the ticker.")
        return
    text, buttons = format_result(r)
    await reply(msg, text, buttons)
    from app import usage
    await usage.count("telegram")


# ----------------------------- update handler -----------------------------
async def handle_update(update: dict) -> None:
    # Bot added to a group -> introduce once
    mcm = update.get("my_chat_member")
    if mcm:
        new = mcm.get("new_chat_member", {}).get("status")
        chat = mcm.get("chat", {})
        if new in ("member", "administrator") and chat.get("type") in ("group", "supergroup"):
            _set_guard(chat["id"], True, chat.get("title", ""))
            await tg("sendMessage", chat_id=chat["id"], text=INTRO_GROUP)
        return

    msg = update.get("message")
    if not msg:
        return
    text = msg.get("text") or msg.get("caption") or ""
    chat = msg["chat"]
    is_group = chat.get("type") in ("group", "supergroup")
    if msg.get("from", {}).get("is_bot"):
        return

    # Commands (/check, /check@AskCheckAm_BOT, /start, /help, /guard)
    if text.startswith("/"):
        head, *rest = text.split()
        cmd = head[1:].split("@")[0].lower()
        if "@" in head and settings.telegram_bot_username and \
                head.split("@")[1].lower() != settings.telegram_bot_username.lower():
            return  # command meant for another bot
        if cmd in ("start", "help"):
            await reply(msg, INTRO_GROUP if is_group else INTRO_DM)
        elif cmd == "check":
            if not rest:
                await reply(msg, "Send it like this: <code>/check BONK</code> or <code>/check &lt;address&gt; NGN</code>")
                return
            cur = "USD"
            if len(rest) > 1 and rest[-1].upper() in SUPPORTED_CURRENCIES:
                cur = rest.pop().upper()
            mints = find_mints(" ".join(rest))
            await _check_and_reply(msg, mints[0] if mints else " ".join(rest), cur)
        elif cmd == "guard" and is_group:
            if not await _is_admin(chat["id"], msg["from"]["id"]):
                await reply(msg, "Only group admins can change this.")
                return
            on = not (rest and rest[0].lower() in ("off", "pause", "stop"))
            _set_guard(chat["id"], on, chat.get("title", ""))
            await reply(msg, "Group Guard is on. I'll check token addresses posted here." if on
                        else "Group Guard paused. /guard on to resume. /check still works.")
        return

    mints = find_mints(text)
    if is_group:
        if not mints or not _guard_on(chat["id"]):
            return
        for mint in [m for m in mints if m not in SKIP_IN_GROUPS][:MAX_PER_MESSAGE]:
            if not _recently_answered(chat["id"], mint):
                await _check_and_reply(msg, mint, silent_if_missing=True)   # wallets etc. -> no noise
        return

    # Private chat: address(es), or a bare ticker like "bonk" / "$WIF"
    if mints:
        for mint in mints[:MAX_PER_MESSAGE]:
            await _check_and_reply(msg, mint)
    elif re.fullmatch(r"\$?[A-Za-z0-9]{2,12}( [A-Za-z]{3})?", text.strip()):
        parts = text.strip().lstrip("$").split()
        cur = parts[1].upper() if len(parts) > 1 and parts[1].upper() in SUPPORTED_CURRENCIES else "USD"
        await _check_and_reply(msg, parts[0], cur)
    else:
        await reply(msg, INTRO_DM)


# ----------------------------- setup CLI -----------------------------
COMMANDS = [{"command": "check", "description": "Check a token: /check BONK or /check <address> NGN"},
            {"command": "guard", "description": "Admins: /guard off or /guard on"},
            {"command": "help", "description": "How CheckAm works"}]


async def setup(base_url: str) -> None:
    url = f"{base_url.rstrip('/')}/api/telegram/webhook"
    print("setWebhook:", await tg("setWebhook", url=url, secret_token=settings.telegram_webhook_secret,
                                  allowed_updates=["message", "my_chat_member"], drop_pending_updates=True,
                                  max_connections=20))
    print("setMyCommands:", await tg("setMyCommands", commands=COMMANDS))
    print("setMyDescription:", await tg("setMyDescription", description=(
        "Before you buy, check am. Send any Solana token address or ticker and get a risk check in seconds: "
        "who controls it, who holds it, and whether you can actually sell it. Add me to a group and I'll "
        "check every token address people post. Powered by CoinGecko API. Not financial advice.")))
    print("setMyShortDescription:", await tg("setMyShortDescription", short_description=(
        "Solana token risk checks, right in your chats. Powered by CoinGecko API.")))


if __name__ == "__main__":
    import asyncio
    if not settings.telegram_bot_token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (from @BotFather).")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
    if cmd == "setup":
        asyncio.run(setup(sys.argv[2] if len(sys.argv) > 2 else settings.public_url))
    else:
        print(asyncio.run(tg("getWebhookInfo")))
