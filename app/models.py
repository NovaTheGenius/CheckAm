"""Pydantic models for CheckAm v2 API responses (global, multi-currency)."""
from pydantic import BaseModel, Field


class Flag(BaseModel):
    label: str
    status: str          # "ok" | "warn" | "bad" | "info" (unverified, no penalty)
    detail: str
    source: str = ""     # which endpoint / RPC produced this (for the ⓘ receipt)


class Holder(BaseModel):
    label: str
    pct: float
    tag: str = ""        # CoinGecko wallet_tag: "CEX" | "DEX" | "Contract" | ""


class CheckResult(BaseModel):
    query: str
    address: str
    name: str
    symbol: str
    price_usd: float
    currency: str = "USD"
    price_local: float = 0.0
    price_ngn: float = 0.0           # back-compat
    usd_ngn: float = 0.0             # live USD->NGN rate (CoinGecko /exchange_rates) for the secondary Naira line
    market_cap_usd: float
    liquidity_usd: float
    pool_age_hours: float
    score: int
    verdict: str                     # "Lower risk" | "Risky" | "Avoid"
    verdict_color: str               # green | amber | red
    flags: list[Flag]
    top_holders: list[Holder]
    top10_pct: float | None = None      # None = no holder data yet
    sell_pressure_pct: float
    dump_pressure: float | None = None  # None = no PnL data from CoinGecko
    holder_trend_pct: float = 0.0
    holder_count: int | None = None
    price_change_24h: float | None = None
    image_url: str = ""
    # Your-money simulation (round trip)
    sim_amount: float = 50.0
    sim_currency: str = "USD"
    sim_ngn: float = 50000.0         # back-compat
    sim_tokens: float
    sim_price_impact_pct: float
    sim_note: str
    # Exit Test
    honeypot: bool | None = False     # None = sell test couldn't run
    exit_method: str = "estimate"     # "jupiter" (live round-trip) | "estimate"
    exit_recovered: float = 0.0      # amount in sim_currency you'd get back
    exit_pct: float = 100.0          # % of sim_amount recovered
    # Actions gating
    can_buy: bool = False            # score >= 60 -> show Swap / Phantom
    buy_caution: bool = False        # 40-59 -> behind "I understand"
    # Links
    phantom_url: str
    jupiter_url: str
    receipts_url: str = ""
    share_text: str
    source: str                      # "live" | "demo"
    checked_at: str


class CheckRequest(BaseModel):
    address: str = Field(..., min_length=32, max_length=44)
    sim_amount: float = Field(50.0, gt=0, le=1e9, allow_inf_nan=False)
    currency: str = Field("USD", max_length=8)
