# Judge question: "What are you planning to build with CoinGecko API on Solana?"

## Full answer (~230 words)

**CheckAm: a scam shield for Solana that shows up where people actually get scammed: X, Telegram and WhatsApp.**

Paste any Solana token address and in seconds you get a 0–95 Trust Score with a plain verdict: **Lower risk / Risky / Avoid**. It's priced in your own currency (₦, €, ₹, R$ and 9 more). No token ever scores 100, and we never call anything "safe."

**What it checks:**
- **CoinGecko onchain API:** price and 24h change (`simple/token_price`), liquidity and pool age (`pools`), buy/sell pressure (`trades`), holder growth or decline (`holders_chart`), and a **Dump Pressure Meter** built from `top_holders` with PnL details. It shows which big holders are sitting on large profits and could sell.
- **Solana RPC:** active mint/freeze authority, plus Token-2022 traps (permanent delegate, hidden transfer fees, frozen-by-default).
- **Exit Test (Jupiter round-trip):** "If you panic-sell 5 minutes later, you get back ₦X of your ₦50,000." This catches honeypots before you buy.

**It comes to you, three ways:**
1. **Blink:** share a CheckAm link on X and the verdict opens right in the timeline. The buy button only appears when the score is decent. Tokens marked "Avoid" get no buy button.
2. **Group Guard:** a Telegram bot that replies on its own to every Solana address posted in a group.
3. **Mobile web app:** shareable verdict cards made for WhatsApp.

**We keep score on ourselves.** *The Receipts* scores every new Solana pool (`new_pools`) and shows publicly how each verdict turned out 72 hours later, including the ones we got wrong.

*Data by CoinGecko API. Not financial advice.*

## 350-char answer (334 chars)

CheckAm: a Solana scam shield inside X, Telegram & WhatsApp. CoinGecko onchain data (pools, trades, top holders with PnL, holder trends) + mint/freeze checks + a Jupiter sell test = a 0–95 Trust Score in your currency. Ships as a Blink, a Telegram group bot and a mobile app, with public Receipts showing how every verdict played out.

## Short answer (~60 words)

CheckAm is a Solana scam shield that lives inside X, Telegram and WhatsApp. It combines CoinGecko onchain data (pools, trades, top holders with PnL, holder trends), Solana RPC checks and a Jupiter sell test into a 0–95 Trust Score in your local currency. It comes as a Blink, a Telegram group bot and a mobile app. A public "Receipts" page tracks how each verdict turned out.

## One-liner

The scam shield that lives where people actually get scammed: X, Telegram and WhatsApp, powered by CoinGecko onchain data on Solana.
