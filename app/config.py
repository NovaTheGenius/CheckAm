"""Settings + published Trust Score weights + currency table."""
from pydantic_settings import BaseSettings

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
    "top10": 20,               # CoinGecko top_holders (+ wallet_tag)
    "dump_pressure": 15,       # CoinGecko top_holders?include_pnl_details=true
    "liquidity": 20,           # CoinGecko tokens/{addr}/pools
    "pool_age": 10,            # CoinGecko pool pool_created_at
    "sell_pressure": 10,       # CoinGecko tokens/{addr}/trades (24h)
    "holder_trend": 10,        # CoinGecko holders_chart
    "listed_bonus": 5,         # CoinGecko token info exists
}
THRESHOLDS = {"lower_risk": 60, "risky": 40, "cap": 95}

SOL_MINT = "So11111111111111111111111111111111111111112"


class Settings(BaseSettings):
    # v2 uses the Pro base (onchain endpoints need Analyst+ tier).
    coingecko_base: str = "https://pro-api.coingecko.com/api/v3"
    coingecko_api_key: str = ""
    solana_rpc_url: str = "https://api.mainnet-beta.solana.com"
    jupiter_base: str = "https://lite-api.jup.ag/swap/v1"
    telegram_bot_token: str = ""
    ngn_per_usd: float = 1550.0
    default_currency: str = "USD"
    default_sim_amount: float = 50.0
    public_url: str = "https://checkam.app"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
