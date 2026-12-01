"""CheckAm Telegram bot — same scoring engine, inside Telegram (global).

Run:  TELEGRAM_BOT_TOKEN=... python -m app.telegram_bot
Commands:
  /start                  — intro
  /check <address|ticker> — safety report (USD default)
  /check <ticker> NGN     — report in Naira (also EUR, GBP, INR, BRL...)
  /examples               — demo tokens
"""
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from app.coingecko import check_token
from app.config import SUPPORTED_CURRENCIES, settings


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🌍 Welcome to CheckAm — Before you buy, check it first.\n\n"
        "Send: /check <token address or ticker>\n"
        "Example: /check BONK\n"
        "In your currency: /check BONK NGN · /check BONK EUR · /check BONK INR\n\n"
        "I'll tell you the Trust Score, red flags, and what your buy would do.")


async def examples(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Try: /check BONK · /check WIF · /check SOL · /check RUG")


async def check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /check <address or ticker> [CURRENCY] — e.g. /check BONK EUR")
        return
    currency = "USD"
    args = list(context.args)
    if args[-1].upper() in SUPPORTED_CURRENCIES:
        currency = args.pop().upper()
    query = " ".join(args)
    await update.message.reply_text(f"Checking {query} ({currency})… ⏳")
    result = await check_token(query, 50.0, currency)
    if result is None:
        await update.message.reply_text("Token not found. Check the address and try again.")
        return
    flags = "\n".join(f"{'✅' if f.status=='ok' else '⚠️' if f.status=='warn' else '🚩'} {f.label} — {f.detail}"
                      for f in result.flags)
    await update.message.reply_text(
        f"*{result.symbol}* — {result.verdict} ({result.score}/100)\n"
        f"Price: ${result.price_usd:.6f} / {result.currency} {result.price_local:,.2f}\n"
        f"Liquidity: ${result.liquidity_usd:,.0f}\n\n{flags}\n\n"
        f"Simulation: ~{result.sim_tokens:,.0f} tokens, price impact ~{result.sim_price_impact_pct:.1f}%\n"
        f"{result.sim_note}\n\nBefore you buy, check it first. 🌍",
        parse_mode="Markdown")


def main():
    if not settings.telegram_bot_token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env (get one from @BotFather).")
    app = Application.builder().token(settings.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("examples", examples))
    app.add_handler(CommandHandler("check", check))
    print("CheckAm Telegram bot running…")
    app.run_polling()


if __name__ == "__main__":
    main()
