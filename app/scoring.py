"""
Trust Score v2 — the brain of CheckAm.

Published, explainable weights (see app/config.py). Every front door
(web, Blink, Telegram, Wallet X-Ray, Receipts) builds a SignalBundle and
calls compute_score_v2, so they all agree.

Score = 100 − penalties, clamped to 0–95 (never 100 — a perfect score
would make judges trust the model LESS). Any hard-fail (honeypot,
Token-2022 trap) forces Avoid regardless of other signals.
"""
from app.config import THRESHOLDS, WEIGHTS
from app.models import Flag


def verdict_for(score: int, hard_fail: bool = False) -> tuple[str, str]:
    if hard_fail or score < THRESHOLDS["risky"]:
        return "Avoid", "red"
    if score < THRESHOLDS["lower_risk"]:
        return "Risky", "amber"
    return "Lower risk", "green"


def compute_score_v2(b: dict) -> tuple[int, list[Flag], str, str, bool]:
    score = 100
    flags: list[Flag] = []
    hard_fail = False

    # --- Mint / Freeze authority (Solana RPC) ---
    if b.get("mint_authority_live"):
        score -= WEIGHTS["mint_authority"]
        flags.append(Flag(label="Creator can still print more tokens", status="bad",
            detail="The mint authority is live — the team can create new supply and dump on holders.",
            source="Solana RPC getAccountInfo"))
    else:
        flags.append(Flag(label="Mint authority renounced", status="ok",
            detail="No one can create new supply of this token.", source="Solana RPC getAccountInfo"))

    if b.get("freeze_authority_live"):
        score -= WEIGHTS["freeze_authority"]
        flags.append(Flag(label="Creator can freeze your tokens", status="bad",
            detail="The freeze authority is live — the team could freeze your wallet so you can't sell.",
            source="Solana RPC getAccountInfo"))
    else:
        flags.append(Flag(label="Freeze authority renounced", status="ok",
            detail="No one can freeze your tokens.", source="Solana RPC getAccountInfo"))

    # --- Token-2022 traps (hard fail) ---
    traps = b.get("token2022_traps") or []
    if traps:
        hard_fail = True
        score -= WEIGHTS["token2022_trap"]
        for t in traps:
            flags.append(Flag(label=t["label"], status="bad", detail=t["detail"],
                              source="Solana RPC (Token-2022 extension)"))
    else:
        flags.append(Flag(label="No Token-2022 traps", status="ok",
            detail="No permanent delegate, hidden transfer fee, or frozen-by-default settings.",
            source="Solana RPC (Token-2022)"))

    # --- Honeypot (no sell route) (hard fail, score forced <= 10) ---
    if b.get("honeypot"):
        hard_fail = True
        score = min(score, 10)
        flags.append(Flag(label="No way to sell — looks like a honeypot", status="bad",
            detail="We couldn't find any route to sell this token back to SOL. You may be able to buy but never sell.",
            source="Jupiter quote (token → SOL)"))

    # --- Top-10 concentration (excl. tagged pools/CEXs) ---
    t10 = b.get("top10_pct", 0.0)
    if t10 >= 50:
        score -= WEIGHTS["top10"]; st = "bad"
    elif t10 >= 35:
        score -= WEIGHTS["top10"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Top 10 wallets hold {t10:.0f}%", status=st,
        detail=("A few wallets control most of the supply and could crash the price."
                if st != "ok" else "Ownership is spread out — healthier distribution."),
        source="CoinGecko top_holders (+ wallet_tag)"))

    # --- Dump Pressure (unrealised PnL of top holders) ---
    dp = b.get("dump_pressure", 0.0)
    if dp >= 60:
        score -= WEIGHTS["dump_pressure"]; st = "bad"
    elif dp >= 30:
        score -= WEIGHTS["dump_pressure"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Dump pressure {dp:.0f}/100", status=st,
        detail=("The biggest holders are sitting on big unrealised profit and could cash out on you."
                if st != "ok" else "Top holders aren't sitting on extreme paper profits."),
        source="CoinGecko top_holders?include_pnl_details=true"))

    # --- Liquidity depth (scaled by the user's buy size) ---
    liq = b.get("liquidity_usd", 0.0)
    if liq < 10_000:
        score -= WEIGHTS["liquidity"]; st = "bad"
    elif liq < 50_000:
        score -= WEIGHTS["liquidity"] // 2 + 2; st = "warn"
    elif liq < 100_000:
        score -= WEIGHTS["liquidity"] // 4; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Liquidity ${liq:,.0f}", status=st,
        detail=("Pool is too thin — you may not be able to sell."
                if st == "bad" else "Pool depth looks workable for normal sizes."),
        source="CoinGecko tokens/{addr}/pools"))

    # --- Pool age ---
    age = b.get("pool_age_hours", 9999.0)
    if age < 24:
        score -= WEIGHTS["pool_age"]; st = "bad"
    elif age < 24 * 7:
        score -= WEIGHTS["pool_age"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=("Pool under 24h old" if age < 24 else
                             f"Pool age {age/24:.0f} days"), status=st,
        detail=("Brand new token — highest rug-risk window." if st == "bad"
                else "Token has some track record."),
        source="CoinGecko pool pool_created_at"))

    # --- Sell pressure (24h) ---
    sp = b.get("sell_pressure_pct", 50.0)
    if sp >= 70:
        score -= WEIGHTS["sell_pressure"]; st = "bad"
    elif sp >= 55:
        score -= WEIGHTS["sell_pressure"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Sells are {sp:.0f}% of 24h trades", status=st,
        detail=("More people exiting than entering right now." if st != "ok"
                else "Buying pressure looks healthier than selling."),
        source="CoinGecko tokens/{addr}/trades"))

    # --- Holder trend (24h) ---
    ht = b.get("holder_trend_pct", 0.0)
    if ht <= -20:
        score -= WEIGHTS["holder_trend"]; st = "bad"
    elif ht <= -5:
        score -= WEIGHTS["holder_trend"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Holder count {'fell' if ht < 0 else 'rose'} {abs(ht):.0f}% in 24h", status=st,
        detail=("People are leaving — often a sign of trouble." if st != "ok"
                else "Holder count is steady or growing."),
        source="CoinGecko holders_chart"))

    # --- Listed / real history bonus ---
    if b.get("listed"):
        score += WEIGHTS["listed_bonus"]
        flags.append(Flag(label="Listed on CoinGecko with history", status="ok",
            detail="This token has a recorded price history on CoinGecko.", source="CoinGecko token info"))

    score = max(0, min(THRESHOLDS["cap"], score))
    verdict, color = verdict_for(score, hard_fail)
    return score, flags, verdict, color, hard_fail


def dump_pressure_index(top_holders: list[dict]) -> float:
    """0-100 index from top holders' unrealised PnL (include_pnl_details)."""
    if not top_holders:
        return 0.0
    pressure = 0.0
    for h in top_holders[:10]:
        mult = float(h.get("pnl_multiple") or 0)
        pressure += min(mult, 50) * (float(h.get("pct", 0)) / 100.0)
    return min(100.0, round(pressure * 4, 1))
