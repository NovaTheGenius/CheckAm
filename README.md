# CheckAm — Before You Buy, Check It First 🌍

**A global, mobile-first Solana token safety checker.**
Paste any Solana token address → get a plain-English **Trust Score, red flags, and a your-money simulation in your currency** in under 5 seconds. No jargon. No 10-tab dashboard. Just: **Worth a look / Risky / Avoid — and why.**

Born in Lagos 🇳🇬 — the name comes from Nigerian Pidgin *"check am"* (verify it). Built for traders **everywhere**.

Built for the **Long Tail Hackathon (CoinGecko API × Superteam) — Consumer Apps track.**
Python + Mobile. Shippable in 14 days. Designed to win.

---

## The Problem (global, daily, expensive)

Every day, in the US, EU, India, Brazil, Indonesia, Nigeria, Turkey and beyond, people buy Solana meme coins from an X post, a Telegram pump group, or a WhatsApp link — with zero way to know if it's a rug. They lose $20–$500 in seconds. Existing tools (RugCheck, Birdeye, DexScreener) are desktop-first, jargon-heavy, and don't answer the only question a phone user cares about:

> *"If I put my $50 in right now, what happens?"*

## The Product (global by design)

**CheckAm** answers that in one screen, on any phone, in 13 currencies:

1. **Paste** a token mint address (or search `BONK`, `WIF`, `SOL`)
2. **Pick your currency** — USD, NGN, EUR, GBP, INR, BRL, IDR, TRY, AED, PHP, KES, ZAR, GHS
3. **Get** in <5s:
   - **Trust Score 0–100** with traffic-light verdict
   - **Price in USD + your currency** (live CoinGecko pricing)
   - **Red-flag checklist** in plain English: mint/freeze authority, holder concentration, liquidity depth, pool age, sell pressure
   - **Top holders donut** — who really owns this token?
   - **Your-money simulation** — estimated price impact, tokens you'd receive, can the pool absorb your buy?
   - **One-tap actions:** Open in Phantom/Jupiter (only if score is decent), Share verdict to WhatsApp/X/Telegram
4. **Telegram version:** paste the same address in Telegram (`/check BONK EUR`), get the same report. Alerts when a watched token's liquidity crashes.

### Why this wins (judge psychology)

| Judge criterion | How CheckAm nails it |
|---|---|
| **Usefulness** | Solves a daily money-losing problem for a specific global user: the mobile trader about to buy. Would be used *before every buy*, in any country. |
| **CoinGecko data at work** | Token Info (security), Top Holders, Pools, Recent Trades, OHLCV, Simple Price (13 currencies), Onchain Token Price, Search. Data *is* the product. |
| **Execution** | One command to run. Demo mode works **with zero API key**. Judge can run it from README in 2 minutes, on any phone. |
| **Solana integration** | Real mint addresses, Solana RPC verification of mint/freeze authority, Phantom + Jupiter deep links. |
| **Design & demo** | Mobile-first, multi-currency, 3-minute story: *paste a pump token → red flags → simulation shows your $50 would move price 18% → AVOID.* Memorable name + origin story judges remember. |

**Global moat:** Local insight, global product. We understand the emerging-market mobile trader (where Solana meme adoption is fastest) *and* serve the US/EU trader in dollars/euros. Nobody else in this hackathon is building the "check before you buy" layer for the world's phone-first traders. Consumer track currently has **0 submissions** — we ship polished, we stand out.

**Roadmap (post-hackathon):** i18n (Spanish, Portuguese, Hindi, Indonesian, French, Arabic), watchlist alerts, compare-two-tokens, browser extension, Blink integration.

---

## Run it in 2 minutes (judge path)

```bash
cd checkam
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# Open http://localhost:8000 on your phone browser (same Wi-Fi) or desktop
```

**No API key? No problem.** Without a key, CheckAm runs in **Demo Mode** with realistic bundled data for BONK, WIF, SOL and a rug example. Tap an example chip and it works instantly.

**With a live key (recommended for judging):**
1. Claim free Analyst access: https://tally.so/r/4arjxO
2. Copy `.env.example` to `.env` and paste your key:
   ```
   COINGECKO_API_KEY=your_key_here
   ```
3. Restart. All checks now hit live CoinGecko Onchain API.

**Telegram bot (optional):**
```
TELEGRAM_BOT_TOKEN=your_bot_token
python -m app.telegram_bot
```
Then message your bot: `/check BONK EUR` · `/check BONK NGN` · `/check WIF`

---

## Demo script (3 minutes — use this for your video)

1. **Hook (0:00–0:30):** "Every day, people around the world lose money buying Solana tokens from social links. CheckAm stops that — in any currency."
2. **Safe token (0:30–1:15):** Paste BONK mint, switch currency USD → EUR → NGN to show global pricing. Score 100, green. "This is what a healthy token looks like."
3. **Rug token (1:15–2:15):** Paste the rug example. Score 0, red. Mint authority live, top 10 hold 71%, liquidity $3k, $50 simulation = huge impact. "CheckAm says AVOID — before you send anything."
4. **Mobile + share (2:15–2:45):** Show it on a phone, tap Share. Show Telegram bot giving same answer in another currency.
5. **Close (2:45–3:00):** "Built in Lagos with CoinGecko Onchain data, Solana RPC, Phantom deep links. Before you buy — check it first."

---

## Tech stack (Python + Mobile, nothing heavy)

- **Backend:** Python 3.10+, FastAPI, httpx, pydantic, python-dotenv
- **Solana:** CoinGecko Onchain API (primary) + Solana mainnet RPC `getAccountInfo` (mint/freeze authority verification)
- **Frontend:** Mobile-first HTML/CSS/JS PWA — no build step, no Node, works on any phone browser, "Add to Home Screen" ready
- **Telegram:** python-telegram-bot (optional, same scoring engine)
- **Deploy:** Render / Railway / Fly.io free tier — one `uvicorn` command

**Skills/packages needed:** Only the 6 in `requirements.txt`. No ML, no GPU, no Node, no database required for MVP (in-memory cache). Optional free keys: CoinGecko Analyst (hackathon link above), Telegram bot token (BotFather, 2 mins), Helius RPC (optional, mainnet RPC works free).

---

## CoinGecko endpoints used

- `GET /search` — ticker/name → coin
- `GET /simple/price` — USD + 12 local currencies pricing
- `GET /onchain/networks/{network}/tokens/{address}` — Token Info / security
- `GET /onchain/networks/{network}/tokens/{address}/top_holders` — holder concentration
- `GET /onchain/networks/{network}/tokens/{address}/pools` — liquidity, pool age
- `GET /onchain/networks/{network}/tokens/{address}/trades/recent` — sell pressure
- `GET /onchain/networks/{network}/tokens/{address}/price` — onchain token price
- `GET /onchain/networks/{network}/pools/{pool}/ohlcv/{timeframe}` — price history (roadmap: sparkline)

Full mapping + fallback logic: see `app/coingecko.py`.

## Project structure

```
checkam/
├── README.md            ← you are here
├── PLAN.md              ← 14-day sprint plan, day by day
├── requirements.txt
├── .env.example
├── app/
│   ├── main.py          ← FastAPI app + API routes
│   ├── config.py        ← settings, currencies, FX fallbacks
│   ├── coingecko.py     ← CoinGecko client + demo fallback
│   ├── scoring.py       ← Trust Score engine (the brain)
│   ├── models.py        ← pydantic models
│   └── telegram_bot.py  ← Telegram version (optional)
├── static/
│   ├── index.html       ← mobile-first UI (13 currencies)
│   ├── style.css
│   ├── app.js
│   └── manifest.json    ← PWA
└── data/
    └── demo_tokens.json ← offline demo data (BONK / WIF / SOL / rug)
```

## Submission checklist (Superteam Earn)

- [ ] Register on Superteam Earn + claim Analyst API (tally link above)
- [ ] Deploy live URL (Render/Railway) — put it first in submission
- [ ] GitHub repo public, README = this file
- [ ] 3-min demo video (script above) — upload to YouTube, link it
- [ ] Submit to **Consumer Apps** listing: https://superteam.fun/earn/listing/long-tail-consumer-apps-with-coingecko-data
- [ ] Deadline: **15 Dec 2026** · Results: 22 Dec 2026

*Before you buy, check it first.* 🌍🦾
