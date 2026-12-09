"""Settings + published Trust Score weights + currency table."""
import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fallback FX rates (per 1 USD). Live mode prefers CoinGecko's own vs_currencies.
FX_FALLBACK = {
    "USD": 1.0, "NGN": 1550.0, "EUR": 0.92, "GBP": 0.79, "INR": 83.0,
    "BRL": 5.1, "IDR": 15800.0, "TRY": 34.0, "AED": 3.67, "PHP": 58.0,
    "KES": 129.0, "ZAR": 18.0, "GHS": 12.0,
}
CURRENCY_SYMBOLS = {
    "USD": "$", "NGN": "₦", "EUR": "€", "GBP": "£", "INR": "₹",
    "BRL": "R$", "IDR": "Rp", "TRY": "₺", "AED": "د.إ", "PHP": "₱",
    "KES": "KSh", "ZAR": "R", "GHS": "GH₵",
}
SUPPORTED_CURRENCIES = list(FX_FALLBACK.keys())

# Published, explainable Trust Score weights (v2) — rendered on /how-we-score.
# Judges and users both trust a formula they can read.
WEIGHTS = {
    "mint_authority": 25,      # Solana RPC getAccountInfo
    "freeze_authority": 20,    # Solana RPC getAccountInfo
    "token2022_trap": 40,      # Solana RPC Token-2022 extensions (hard cap -> Avoid)
    "top10": 20,               # CoinGecko top_holders (LP/exchanges excluded); RPC fallback
    "dump_pressure": 15,       # CoinGecko top_holders?include_pnl_details=true
    "liquidity": 20,           # CoinGecko tokens/{addr}/pools
    "pool_age": 10,            # CoinGecko pool pool_created_at
    "sell_pressure": 10,       # CoinGecko pools — 24h buys vs sells
    "holder_trend": 10,        # CoinGecko holders_chart
    "listed_bonus": 5,         # CoinGecko token info exists
}
THRESHOLDS = {"lower_risk": 60, "risky": 40, "cap": 95}

# Score caps (v2.1 calibration, Day 1 — frozen before Receipts starts).
# Brand-new, thin pools are the highest rug-risk group; no mix of "clean"
# signals should rate them Lower risk.
CAPS = {
    "honeypot": 10,                 # no sell route
    "new_and_tiny": 39,             # pool < 24h AND liquidity < $10k  -> Avoid
    "new_and_thin": 55,             # pool < 24h AND liquidity < $50k  -> Risky at best
    # v2.2 (5 Dec 2026), added after Receipts showed where v2.1 failed:
    "new_pool": 55,                 # pool < 24h, ANY liquidity        -> Risky at best
    "dead_pool": 25,                # liquidity < $1k                  -> Avoid
    "disguised_name": 30,           # bidi/zero-width/lookalike chars  -> Avoid
}
DEAD_POOL_USD = 1_000
UNVERIFIED_HOLDERS_PENALTY = 10     # token < 7 days old and no holder data at all

# Weights + caps above are FROZEN as SCORING_VERSION "v2.2" (frozen 5 Dec 2026; v2.1 = 4 Dec, without
# the three v2.2 caps and with Jupiter's pump.fun no-sell-quote counted as a honeypot).
# Receipts records the version with every verdict. Do not edit without bumping the version.

# Regulated stablecoin issuers: context only — never changes the score.
# These issuers really can mint, freeze or claw back tokens; we say so, then explain why.
REGULATED_ISSUERS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "Circle",        # USDC
    "HzwqbKZw8HxMN6bF2yFZNrht3c2iXXzpKcFu7uBEDKtr": "Circle",        # EURC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "Tether",        # USDT
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo": "Paxos",         # PYUSD
    "2u1tszSeqZ3qBWF3uNGPFc8TzMk2tdiwknnRMWGWjGWH": "Paxos",         # USDG
}

SOL_MINT = "So11111111111111111111111111111111111111112"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # v2 uses the Pro base (onchain endpoints need Analyst+ tier).
    coingecko_base: str = "https://pro-api.coingecko.com/api/v3"
    coingecko_api_key: str = ""
    solana_rpc_url: str = "https://api.mainnet-beta.solana.com"
    jupiter_base: str = "https://lite-api.jup.ag/swap/v1"
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""   # Telegram echoes it in X-Telegram-Bot-Api-Secret-Token
    telegram_bot_username: str = "AskCheckAm_BOT"
    ngn_per_usd: float = 1550.0
    default_currency: str = "USD"
    default_sim_amount: float = 50.0
    # Postgres in production (Neon via Vercel sets DATABASE_URL / POSTGRES_URL); SQLite locally.
    database_url: str = Field(default="", validation_alias=AliasChoices("DATABASE_URL", "POSTGRES_URL"))
    # Shared secret for /api/cron/* (Vercel Cron sends it as "Authorization: Bearer <secret>").
    cron_secret: str = ""
    # Optional: Google Gemini key for the "Ask CheckAm" chat (aistudio.google.com, free tier).
    # Without it the chat still works with built-in answers. Server-side only, never sent to the browser.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    public_url_override: str = Field(default="", validation_alias=AliasChoices("PUBLIC_URL"))

    @property
    def public_url(self) -> str:
        if self.public_url_override:
            return self.public_url_override.rstrip("/")
        prod = os.getenv("VERCEL_PROJECT_PRODUCTION_URL")  # set automatically on Vercel
        if prod:
            return f"https://{prod}"
        return "http://localhost:8000"

    @property
    def on_vercel(self) -> bool:
        return bool(os.getenv("VERCEL"))


settings = Settings()
