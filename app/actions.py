"""
CheckAm Blink (Solana Action), spec v2.4: https://solana.com/docs/advanced/actions

GET  /api/actions/check?mint=<MINT>
     Card with the verdict, score and top flags. Icon = a per-token square verdict image.
     Buy buttons (0.1 / 0.5 / 1 SOL + custom amount) ONLY when the token scores Lower risk.
     Otherwise: no buy buttons, just the report. A Blink that refuses to sell you a rug.
POST /api/actions/check?mint=<MINT>&amount=<SOL>   body: {"account": "<wallet pubkey>"}
     Re-checks the token server-side (the gate is enforced here, not just in the UI),
     validates every input, and returns Jupiter's unsigned swap transaction untouched.
     CheckAm never signs, never custodies, and takes no fee.
POST /api/actions/report?mint=<MINT>
     {"type": "external-link"} to the full report on the website.

actions.json at the domain root maps the site to these endpoints (see main.py).
Test without registry approval: https://dial.to/?action=solana-action:<url>
"""
import httpx

from app.coingecko import check_token
from app.config import SOL_MINT, settings

BLINK_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding, X-Action-Version, X-Blockchain-Ids",
    "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
    "X-Action-Version": "2.4",
    "X-Blockchain-Ids": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",   # Solana mainnet
}
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
MIN_SOL, MAX_SOL = 0.001, 10.0
PRESETS = ("0.1", "0.5", "1")


class ActionError(Exception):
    """Raised with a user-facing message; returned as {"message": ...} with HTTP 400."""


def is_pubkey(s: str) -> bool:
    if not s or not 32 <= len(s) <= 44 or any(ch not in B58 for ch in s):
        return False
    n = 0
    for ch in s:
        n = n * 58 + B58.index(ch)
    return (n.bit_length() + 7) // 8 + (len(s) - len(s.lstrip("1"))) == 32


def _icon(mint: str | None = None) -> str:
    base = settings.public_url
    return f"{base}/api/sharecard?address={mint}&format=square" if mint else f"{base}/static/icons/icon-512.png"


async def build_action_card(mint: str) -> dict:
    base = settings.public_url
    res = await check_token(mint, 50, "USD") if is_pubkey(mint) else None
    if not res:
        return {
            "type": "action", "icon": _icon(), "label": "Not found", "disabled": True,
            "title": "CheckAm: token not found",
            "description": "We couldn't find this Solana token. Double-check the mint address.",
            "links": {"actions": [{"type": "external-link", "label": "Open CheckAm",
                                   "href": f"{base}/api/actions/report"}]},
        }
    bad = [f for f in res.flags if f.status in ("bad", "warn")]
    flags_txt = "\n".join(f"• {f.label}" for f in bad[:3]) or f"• Nothing alarming across {len(res.flags)} checks"
    report = {"type": "external-link", "label": "Full report",
              "href": f"{base}/api/actions/report?mint={res.address}"}
    if res.can_buy:
        desc = (f"{res.verdict} · {res.score}/95\n{flags_txt}\n\n"
                f"Swaps route through Jupiter. CheckAm never holds your funds and takes no fee.")
        swap = f"{base}/api/actions/check?mint={res.address}"
        actions = [{"type": "transaction", "label": f"Buy {a} SOL", "href": f"{swap}&amount={a}"} for a in PRESETS]
        actions.append({"type": "transaction", "label": "Buy", "href": swap + "&amount={amount}",
                        "parameters": [{"type": "number", "name": "amount", "label": "SOL amount",
                                        "required": True, "min": MIN_SOL, "max": MAX_SOL}]})
        actions.append(report)
    else:
        why = ("CheckAm says avoid. No buy button: we won't help anyone buy this."
               if res.verdict == "Avoid" else "Risky. No buy button here; read the full report first.")
        desc = f"{res.verdict} · {res.score}/95\n{flags_txt}\n\n{why}"
        actions = [report]
    return {
        "type": "action",
        "icon": _icon(res.address),
        "title": f"CheckAm: {res.symbol} is {res.verdict.lower()} ({res.score}/95)",
        "description": desc + "\n\nPowered by CoinGecko API. Not financial advice.",
        "label": "Check",
        "links": {"actions": actions},
    }


async def build_swap(mint: str, amount_raw, account: str) -> dict:
    """Validate, re-gate, and return an ActionPostResponse (type=transaction)."""
    if not is_pubkey(account):
        raise ActionError("That wallet address doesn't look right.")
    if not is_pubkey(mint):
        raise ActionError("That token address doesn't look right.")
    try:
        amount = float(amount_raw)
    except (TypeError, ValueError):
        raise ActionError("Enter an amount in SOL, like 0.1.")
    if not MIN_SOL <= amount <= MAX_SOL:
        raise ActionError(f"Amount must be between {MIN_SOL} and {MAX_SOL:g} SOL.")
    res = await check_token(mint, 50, "USD")
    if not res:
        raise ActionError("We couldn't find this token.")
    if not res.can_buy:   # same gate as the card; enforced server-side
        raise ActionError(f"CheckAm rates {res.symbol} as {res.verdict} ({res.score}/95), so we won't build this swap.")
    lamports = int(round(amount * 1e9))
    async with httpx.AsyncClient(timeout=20) as c:
        q = await c.get(f"{settings.jupiter_base}/quote", params={
            "inputMint": SOL_MINT, "outputMint": res.address, "amount": lamports,
            "swapMode": "ExactIn", "slippageBps": 100})
        if q.status_code != 200:
            raise ActionError("Jupiter couldn't find a route for this swap right now. Try again shortly.")
        s = await c.post(f"{settings.jupiter_base}/swap", json={
            "quoteResponse": q.json(), "userPublicKey": account, "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True, "prioritizationFeeLamports": "auto"})
        tx = s.json().get("swapTransaction") if s.status_code == 200 else None
    if not tx:
        raise ActionError("Jupiter couldn't build this swap right now. Try again shortly.")
    return {"type": "transaction", "transaction": tx,   # base64, unsigned, exactly as Jupiter built it
            "message": f"Buying {res.symbol} with {amount:g} SOL via Jupiter. Rated {res.verdict} ({res.score}/95) by CheckAm."}


def report_link(mint: str | None) -> dict:
    url = f"{settings.public_url}/?q={mint}" if mint and is_pubkey(mint) else f"{settings.public_url}/"
    return {"type": "external-link", "externalLink": url, "message": "Opening the full CheckAm report."}
