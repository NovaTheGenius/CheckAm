"""
Trust Score v2 — the brain of CheckAm.

Published, explainable weights (see app/config.py). Every front door
(web, Blink, Telegram, Wallet X-Ray, Receipts) builds a SignalBundle and
calls compute_score_v2, so they all agree.

Score = 100 − penalties, clamped to 0–95 (never 100 — a perfect score
would make judges trust the model LESS). Any hard-fail (honeypot,
Token-2022 trap) forces Avoid regardless of other signals.
"""
import unicodedata

from app.config import CAPS, DEAD_POOL_USD, REGULATED_ISSUERS, THRESHOLDS, UNVERIFIED_HOLDERS_PENALTY, WEIGHTS
from app.models import Flag

# Characters with no honest use in a token name: they reverse or hide text (e.g. "\u202eSWOLLEF" shows as FELLOWS).
# Zero-width joiner / non-joiner are NOT here: emoji sequences (🐈‍⬛) and some scripts need them.
HIDDEN_CHARS = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f\u061c"
                   "\u200b\u2060\ufeff\u180e")
LOOKALIKE_SCRIPTS = ("CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC", "LISU", "ROMAN NUMERAL")


def clean_text(s: str) -> str:
    """Strip direction-flipping and invisible characters (for display on every surface)."""
    return "".join(ch for ch in (s or "") if ch not in HIDDEN_CHARS)


def disguised_name(symbol: str, name: str = "") -> str | None:
    """Why a ticker/name looks disguised, or None. Tickers are Latin by convention, so Latin-lookalike
    letters from other scripts (Cyrillic Т, Armenian Տ, Roman numeral Ⅾ, fullwidth Ｂ) are a red flag.
    Non-Latin names in general (Chinese, Arabic, emoji) are NOT flagged."""
    if any(ch in HIDDEN_CHARS for ch in (symbol or "") + (name or "")):
        return "it contains hidden characters that flip or hide text, so what you see isn't the real name"
    sym = (symbol or "").lstrip("$")
    for ch in sym:
        if ch.isascii():
            continue
        nm = unicodedata.name(ch, "")
        folded = unicodedata.normalize("NFKC", ch)
        if folded.isdigit():
            continue   # superscript/subscript digits (HOMER³) are styling, not impersonation
        if nm.startswith(LOOKALIKE_SCRIPTS) or folded != ch:
            return f"the ticker uses look-alike letters (\u201c{ch}\u201d is not a normal Latin letter), a common impersonation trick"
    return None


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
    hard = [t for t in traps if t.get("severity", "hard") == "hard"]
    soft = [t for t in traps if t.get("severity") == "soft"]
    if hard:
        hard_fail = True
        score -= WEIGHTS["token2022_trap"]
    for t in hard:
        flags.append(Flag(label=t["label"], status="bad", detail=t["detail"],
                          source="Solana RPC (Token-2022 extension)"))
    for t in soft:
        flags.append(Flag(label=t["label"], status="warn", detail=t["detail"] + " (warning only, no penalty)",
                          source="Solana RPC (Token-2022 extension)"))
    if not traps:
        flags.append(Flag(label="No Token-2022 traps", status="ok",
            detail="No permanent delegate, hidden transfer fee, or frozen-by-default settings.",
            source="Solana RPC (Token-2022)"))

    # --- Honeypot (no sell route) (hard fail, score forced <= 10) ---
    hp = b.get("honeypot")
    if hp is True:
        hard_fail = True
        score = min(score, CAPS["honeypot"])
        flags.append(Flag(label="No way to sell — looks like a honeypot", status="bad",
            detail="We could buy it, but found no route to sell it back to SOL. You may never get out.",
            source=b.get("honeypot_source", "Jupiter round-trip quote (SOL → token → SOL)")))
    elif hp is None and b.get("launch_curve"):
        venue = b.get("launch_venue") or "pump.fun"
        flags.append(Flag(label=f"Sell test unverified ({venue})", status="info",
            detail=(f"This token trades on {venue}, a launchpad venue that lets you sell, but Jupiter can't "
                    "quote the sale yet. So the sell test is unverified, not a honeypot (no penalty). "
                    "Normal for brand-new launchpad tokens."),
            source=f"Jupiter round-trip quote (buy routed via {venue})"))
    elif hp is None and b.get("sold_onchain"):
        flags.append(Flag(label="Sell route not found, but people are selling", status="info",
            detail=(f"Jupiter couldn't quote a sale, but {b.get('sellers_24h', 0)} wallets sold this token "
                    "on-chain in the last 24h, so it isn't a honeypot. Sell test unverified (no penalty)."),
            source="Jupiter quote + CoinGecko pool trades (24h sellers)"))
    elif hp is None:
        flags.append(Flag(label="Sell test couldn't run", status="info",
            detail="We couldn't get a live sell quote right now, so this check is unverified (no penalty applied).",
            source="Jupiter round-trip quote"))
    else:
        flags.append(Flag(label="Sell test passed", status="ok",
            detail="A live quote confirms you can sell this token back to SOL.",
            source="Jupiter round-trip quote (SOL → token → SOL)"))

    # --- Top-10 concentration (excl. tagged pools/CEXs) ---
    t10 = b.get("top10_pct")
    if t10 is None and b.get("pool_age_hours", 9999.0) < 24 * 7:
        score -= UNVERIFIED_HOLDERS_PENALTY
        flags.append(Flag(label="Can't verify who holds it", status="warn",
            detail="This token is new and no holder data exists yet — we can't rule out a few wallets owning most of it.",
            source="CoinGecko top_holders / Solana RPC"))
    elif t10 is None:
        flags.append(Flag(label="Holder concentration unavailable", status="info",
            detail="No holder data for this token right now (no penalty applied).",
            source="CoinGecko top_holders / Solana RPC"))
    elif t10 >= 50:
        score -= WEIGHTS["top10"]; st = "bad"
    elif t10 >= 35:
        score -= WEIGHTS["top10"] // 2; st = "warn"
    else:
        st = "ok"
    if t10 is not None:
        flags.append(Flag(label=f"Top 10 wallets hold {t10:.0f}%", status=st,
            detail=("A few wallets control most of the supply and could crash the price."
                    if st != "ok" else "Ownership is spread out — healthier distribution."),
            source=b.get("top10_source", "CoinGecko top_holders (pools/LP excluded)")))

    # --- Dump Pressure (unrealised PnL of top holders) ---
    dp = b.get("dump_pressure")
    if dp is None:
        flags.append(Flag(label="Dump pressure unavailable", status="info",
            detail="CoinGecko has no profit/loss data for this token's top holders yet (no penalty applied).",
            source="CoinGecko top_holders?include_pnl_details=true"))
    elif dp >= 60:
        score -= WEIGHTS["dump_pressure"]; st = "bad"
    elif dp >= 30:
        score -= WEIGHTS["dump_pressure"] // 2; st = "warn"
    else:
        st = "ok"
    if dp is not None:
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
        source="CoinGecko pools — 24h buys vs sells"))

    # --- Holder trend (24h) ---
    ht = b.get("holder_trend_pct", 0.0)
    if ht <= -20:
        score -= WEIGHTS["holder_trend"]; st = "bad"
    elif ht <= -5:
        score -= WEIGHTS["holder_trend"] // 2; st = "warn"
    else:
        st = "ok"
    flags.append(Flag(label=f"Holder count {'fell' if ht < 0 else 'rose'} {abs(ht):.1f}% in 24h", status=st,
        detail=("People are leaving — often a sign of trouble." if st != "ok"
                else "Holder count is steady or growing."),
        source="CoinGecko holders_chart"))

    # --- Listed / real history bonus ---
    if b.get("listed"):
        score += WEIGHTS["listed_bonus"]
        flags.append(Flag(label="Listed on CoinGecko with history", status="ok",
            detail="This token has a recorded price history on CoinGecko.", source="CoinGecko token info"))

    # --- Caps: brand-new + thin pool can never look "Lower risk" ---
    if age < 24 and liq < 10_000:
        if score > CAPS["new_and_tiny"]:
            score = CAPS["new_and_tiny"]
        flags.append(Flag(label="Brand-new token with a tiny pool", status="bad",
            detail="Under 24h old with under $10k liquidity — the group where most rugs happen. Score capped (Avoid).",
            source="CoinGecko pools (age + liquidity)"))
    elif age < 24 and liq < 50_000:
        if score > CAPS["new_and_thin"]:
            score = CAPS["new_and_thin"]
        flags.append(Flag(label="Brand-new token with a thin pool", status="warn",
            detail="Under 24h old with under $50k liquidity. Score capped at Risky until it builds a track record.",
            source="CoinGecko pools (age + liquidity)"))
    elif age < 24:
        # v2.2: in v2.1, half of brand-new pools rated Lower risk rugged. A big pool on day one
        # can be pulled just as fast; it needs a day of history before it can rate Lower risk.
        if score > CAPS["new_pool"]:
            score = CAPS["new_pool"]
        flags.append(Flag(label="Brand-new pool, big liquidity", status="warn",
            detail=("Under 24h old. A big pool on day one can be pulled just as fast, and many rugs start "
                    "exactly like this. Capped at Risky until it has 24 hours of history."),
            source="CoinGecko pools (age) · CheckAm Receipts v2.1 findings"))

    if liq < DEAD_POOL_USD:
        if score > CAPS["dead_pool"]:
            score = CAPS["dead_pool"]
        flags.append(Flag(label="Almost no money in the pool", status="bad",
            detail=f"Under ${DEAD_POOL_USD:,} of liquidity. Even a small sale would crash the price. Score capped (Avoid).",
            source="CoinGecko tokens/{addr}/pools"))

    why = disguised_name(b.get("symbol", ""), b.get("name", ""))
    if why:
        if score > CAPS["disguised_name"]:
            score = CAPS["disguised_name"]
        flags.insert(0, Flag(label="Name is disguised", status="bad",
            detail=f"Careful: {why}. Score capped (Avoid).",
            source="Token metadata (CoinGecko token info)"))

    issuer = REGULATED_ISSUERS.get(b.get("address", ""))
    if issuer:
        flags.insert(0, Flag(label=f"Regulated stablecoin issued by {issuer}", status="info",
            detail=(f"The red flags below are real: {issuer} can freeze or take back tokens. Regulated issuers "
                    "keep these powers on purpose, for legal compliance (e.g. sanctions or stolen funds). "
                    "For a meme coin they'd be a deal-breaker. Here the question is whether you trust the "
                    f"issuer. The score is unchanged — we score the code, not the company."),
            source="CheckAm curated list (context only, no score change)"))

    score = max(0, min(THRESHOLDS["cap"], score))
    verdict, color = verdict_for(score, hard_fail)
    return score, flags, verdict, color, hard_fail


def dump_pressure_index(top_holders: list[dict]) -> float | None:
    """0-100: how much supply sits with big holders on large paper profit.

    For top holders that CoinGecko returns PnL for (include_pnl_details):
      profit_share = sum(pct_i * min(unrealised_pnl_i / 300%, 1)) / sum(pct_i)
      size_factor  = min(1, sum(pct_i) / 30%)
      index        = 100 * profit_share * size_factor
    i.e. 100 = whales owning 30%+ of supply are all up 4x or more.
    Returns None when no PnL data exists (shown as 'unavailable', no penalty).
    """
    rows = [h for h in top_holders[:10] if h.get("upnl_pct") is not None]
    if not rows:
        return None
    total = sum(float(h["pct"]) for h in rows)
    if total <= 0:
        return 0.0
    weighted = sum(float(h["pct"]) * min(max(float(h["upnl_pct"]), 0.0) / 300.0, 1.0) for h in rows)
    return round(100 * (weighted / total) * min(1.0, total / 30.0), 1)
