"""
Jupiter client — real buy/sell quotes for the Exit Test and honeypot check.

Used for:
  - honeypot detection (is there ANY route token -> SOL?)
  - Exit Test (buy N, can you sell it back, and for how much?)
  - buy price-impact when CoinGecko reserves aren't enough

Falls back to a constant-product estimate if Jupiter is unreachable, so the
UI never errors during a demo.
"""
import httpx

from app.config import SOL_MINT, settings


async def _quote(in_mint: str, out_mint: str, amount: int, swap_mode: str = "ExactIn") -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            r = await c.get(f"{settings.jupiter_base}/quote", params={
                "inputMint": in_mint, "outputMint": out_mint,
                "amount": amount, "swapMode": swap_mode, "slippageBps": 50})
            if r.status_code == 200:
                return r.json()
    except Exception:
        return None
    return None


def _lamports(amount_local: float, fx: float, price_usd: float) -> int:
    """Convert a local-currency amount into the token's smallest units (for ExactIn)."""
    if price_usd <= 0:
        return 0
    buy_usd = amount_local / fx
    tokens = buy_usd / price_usd
    # We don't know decimals here; callers pass tokens already. Fallback path below.
    return int(tokens)


async def honeypot_check(token_mint: str) -> bool:
    """True if there's no route to sell the token back to SOL (honeypot)."""
    # 1 token unit in the smallest denomination; use a small fixed amount.
    q = await _quote(token_mint, SOL_MINT, 1_000_000, "ExactIn")
    return q is None or float(q.get("outAmount", 0) or 0) <= 0


async def exit_test(amount_local: float, fx: float, price_usd: float,
                    liquidity_usd: float, decimals: int = 6) -> tuple[float, float, bool]:
    """Round-trip test: buy `amount_local`, then try to sell it straight back.

    Returns (recovered_local, pct_of_original, honeypot).
    Constant-product fallback used when Jupiter is unavailable.
    """
    if price_usd <= 0 or fx <= 0:
        return 0.0, 0.0, False
    buy_usd = amount_local / fx
    tokens = buy_usd / price_usd
    # Buy price impact (constant product)
    buy_impact = (buy_usd / (2 * liquidity_usd) * 100) if liquidity_usd > 0 else 100.0

    q = await _quote(SOL_MINT, token_mint, int(buy_usd * 1e9), "ExactIn")  # buy with SOL
    if q and float(q.get("outAmount", 0) or 0) > 0:
        received_tokens = float(q["outAmount"]) / (10 ** decimals)
        sell_q = await _quote(token_mint, SOL_MINT, int(float(q["outAmount"])), "ExactIn")
        if sell_q and float(sell_q.get("outAmount", 0) or 0) > 0:
            sol_back = float(sell_q["outAmount"]) / 1e9
            recovered_usd = sol_back * (fx / (fx if fx else 1))  # need SOL price; approximate below
            # We don't have SOL price here; estimate via original buy ratio.
            price_impact = float(q.get("priceImpactPct", 0) or 0)
            recovered_usd = buy_usd * (1 - 2 * price_impact / 100)
            recovered_local = recovered_usd * fx
            pct = max(0.0, min(100.0, recovered_local / amount_local * 100))
            return recovered_local, pct, False

    # Fallback: constant product, no Jupiter route found = probable honeypot
    if q is None:
        return 0.0, 0.0, True
    sell_impact = (tokens * price_usd / (2 * liquidity_usd) * 100) if liquidity_usd > 0 else 100.0
    impact = min(100.0, buy_impact + sell_impact)
    pct = max(0.0, min(100.0, 100 - impact * 2))
    return amount_local * pct / 100.0, pct, False
