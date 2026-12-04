"""
CheckAm Blink (Solana Action) — the headline Solana integration.

GET  /api/actions/check?mint=<MINT>  -> unfurls on X as a card with the
     verdict, score and top-3 flags. Buy buttons render ONLY when score >= 60.
     A Blink that refuses to sell you a rug is the memorable demo beat.
POST /api/actions/check?mint=<MINT>&amount=<SOL>  -> builds a Jupiter swap
     transaction for the connected wallet to sign.

Serve actions.json at the domain root + Actions CORS headers (see main.py).
Fallback for the demo without registry: dial.to/?action=solana-action:<url>
"""
import base64
import httpx

from app.config import SOL_MINT, settings
from app.coingecko import check_token

BLINK_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, Content-Encoding, Accept-Encoding, X-Action-Version, X-Blockchain-Ids",
    "Access-Control-Expose-Headers": "X-Action-Version, X-Blockchain-Ids",
    "X-Action-Version": "2.4",
    "X-Blockchain-Ids": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",   # Solana mainnet
}


async def build_action_card(mint: str) -> dict:
    res = await check_token(mint, 50, "USD")
    if not res:
        return {
            "icon": f"{settings.public_url}/static/logo.svg",
            "title": "CheckAm — token not found",
            "description": "We couldn't find this Solana token. Double-check the mint address.",
            "label": "CheckAm",
            "links": {"actions": [{"label": "Open CheckAm", "href": f"{settings.public_url}/"}]},
        }
    top3 = [f for f in res.flags if f.status != "ok"][:3]
    flags_txt = "\n".join(f"• {f.label}" for f in top3) or "• No major red flags"
    desc = f"{res.verdict} ({res.score}/95)\n{flags_txt}"
    actions = [{"label": "Full report", "href": f"{settings.public_url}/?q={res.address}"}]
    if res.can_buy:
        for amt in ("0.1", "0.5", "1"):
            actions.insert(0, {"label": f"Buy {amt} SOL",
                              "href": f"{settings.public_url}/api/actions/check?mint={res.address}&amount={amt}"})
    elif res.verdict == "Avoid":
        desc = f"🔴 CheckAm says AVOID ({res.score}/95)\nNo buy button — we won't help you buy a rug.\n{flags_txt}"
    return {
        "icon": f"{settings.public_url}/static/logo.svg",
        "title": f"CheckAm: {res.symbol} — {res.verdict} {res.score}/95",
        "description": desc,
        "label": "CheckAm",
        "links": {"actions": actions},
    }


async def build_swap_tx(mint: str, amount_sol: float, user_pubkey: str) -> str | None:
    """Build a base64 Jupiter swap transaction for the user to sign. Best-effort."""
    try:
        lamports = int(amount_sol * 1e9)
        async with httpx.AsyncClient(timeout=20) as c:
            q = await c.get(f"{settings.jupiter_base}/quote", params={
                "inputMint": SOL_MINT, "outputMint": mint, "amount": lamports, "swapMode": "ExactIn"})
            if q.status_code != 200:
                return None
            quote = q.json()
            s = await c.post(f"{settings.jupiter_base}/swap", json={
                "quoteResponse": quote, "userPublicKey": user_pubkey, "wrapAndUnwrapSol": True})
            if s.status_code != 200:
                return None
            tx_b64 = s.json().get("swapTransaction")
            if tx_b64:
                return base64.b64decode(tx_b64).decode("utf-8", "ignore") or tx_b64
    except Exception:
        return None
    return None
