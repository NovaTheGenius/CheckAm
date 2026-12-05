"""
Jupiter quotes — Exit Test + honeypot detection (CheckAm v2).

The Exit Test is a REAL round-trip quote:
    SOL --(buy)--> token --(sell)--> SOL
"If you panic-sell right after, you get back X% of what you put in."

Honeypot logic is tri-state on purpose:
    True  -> a buy route exists but NO sell route (classic honeypot)
    False -> both legs quoted fine
    None  -> Jupiter unreachable / token not routable yet (unknown — never
             penalise a token because a third-party API was down)
"""
import httpx

from app.config import SOL_MINT, settings

NO_ROUTE_CODES = ("COULD_NOT_FIND_ANY_ROUTE", "TOKEN_NOT_TRADABLE", "NO_ROUTES_FOUND")


# Route labels Jupiter uses for launchpad venues -> display name.
LAUNCHPADS = (("pump.fun amm", "PumpSwap"), ("pumpswap", "PumpSwap"), ("pump", "pump.fun"), ("launchlab", "Raydium LaunchLab"), ("dynamic bonding", "Meteora"),
              ("dbc", "Meteora"), ("moonshot", "Moonshot"), ("boop", "boop.fun"))


async def _quote(in_mint: str, out_mint: str, amount: int) -> tuple[str, dict | None]:
    """Returns ("ok", quote) | ("noroute", None) | ("error", None)."""
    if amount <= 0:
        return "error", None
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{settings.jupiter_base}/quote", params={
                "inputMint": in_mint, "outputMint": out_mint,
                "amount": int(amount), "swapMode": "ExactIn", "slippageBps": 100})
        if r.status_code == 200:
            j = r.json()
            if float(j.get("outAmount", 0) or 0) > 0:
                return "ok", j
            return "noroute", None
        body = r.text.upper()
        if r.status_code in (400, 404) and any(code in body or code.replace("_", " ") in body
                                               for code in NO_ROUTE_CODES):
            return "noroute", None
        return "error", None
    except Exception:
        return "error", None


def _estimate(amount_local: float, buy_usd: float, liquidity_usd: float) -> tuple[float, float]:
    """Constant-product fallback when Jupiter can't be reached."""
    if liquidity_usd <= 0:
        return 0.0, 0.0
    one_leg = buy_usd / (2 * liquidity_usd) * 100          # % impact per leg
    pct = max(0.0, min(100.0, 100 - 2 * one_leg - 0.5))    # two legs + ~0.25% fee each
    return amount_local * pct / 100, pct


async def exit_test(token_mint: str, amount_local: float, fx: float, sol_usd: float,
                    liquidity_usd: float, decimals: int | None = None) -> dict:
    """Round-trip test. Returns dict:
        recovered_local, pct, honeypot (True/False/None), method ("jupiter"|"estimate"),
        tokens (float|None)
    """
    out = {"recovered_local": 0.0, "pct": 0.0, "honeypot": None, "method": "estimate", "tokens": None,
           "curve": False, "venue": None}
    if fx <= 0 or amount_local <= 0:
        return out
    buy_usd = amount_local / fx

    if token_mint == SOL_MINT:  # SOL itself: no round trip needed
        out.update(recovered_local=amount_local, pct=100.0, honeypot=False, method="jupiter")
        return out

    if sol_usd > 0:
        lamports_in = int(buy_usd / sol_usd * 1e9)
        b_status, buy_q = await _quote(SOL_MINT, token_mint, lamports_in)
        if b_status == "ok":
            raw_tokens = int(float(buy_q["outAmount"]))
            if decimals is not None:
                out["tokens"] = raw_tokens / (10 ** decimals)
            s_status, sell_q = await _quote(token_mint, SOL_MINT, raw_tokens)
            if s_status == "ok":
                sol_back = float(sell_q["outAmount"])
                pct = max(0.0, min(100.0, sol_back / lamports_in * 100))
                out.update(recovered_local=amount_local * pct / 100, pct=pct,
                           honeypot=False, method="jupiter")
                return out
            if s_status == "noroute":
                labels = " ".join(str((x.get("swapInfo") or {}).get("label", "")) for x in buy_q.get("routePlan", []))
                venue = next((name for key, name in LAUNCHPADS if key in labels.lower()), None)
                if venue:
                    # Bought through a launchpad (pump.fun, Raydium LaunchLab, Meteora DBC...). These
                    # programs let you sell, but Jupiter often can't quote that leg. Unknown, NOT a
                    # honeypot (v2.2 rule; widened beyond pump.fun on 5 Dec).
                    out["curve"] = True
                    out["venue"] = venue
                else:
                    # You can buy it, but there is no way back. Textbook honeypot.
                    out.update(recovered_local=0.0, pct=0.0, honeypot=True, method="jupiter")
                    return out
        # buy noroute (not routable yet) or errors -> unknown, fall through to estimate

    rec, pct = _estimate(amount_local, buy_usd, liquidity_usd)
    out.update(recovered_local=rec, pct=pct)
    return out


async def honeypot_check(token_mint: str, sol_usd: float = 0.0) -> bool | None:
    """Back-compat helper: tri-state honeypot via a $5 round trip."""
    r = await exit_test(token_mint, 5.0, 1.0, sol_usd or 150.0, 0.0)
    return r["honeypot"]
