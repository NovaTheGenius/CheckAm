<p align="center"><img src="static/logo.svg" width="72" alt="CheckAm logo"></p>

<h1 align="center">CheckAm</h1>
<p align="center"><b>Before you buy, check am.</b><br>A Solana token safety check that works where people actually buy tokens: in X, in Telegram, and on their phones.<br><b>And it publishes its own track record.</b></p>

<p align="center">
  <a href="https://checkam-beige.vercel.app"><b>Live app</b></a> ·
  <a href="https://youtu.be/1-Udv9h_iMQ"><b>3-min video (YouTube)</b></a> ·
  <a href="https://dial.to/?action=solana-action:https%3A%2F%2Fcheckam-beige.vercel.app%2Fapi%2Factions%2Fcheck%3Fmint%3DDezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"><b>Blink (dial.to)</b></a> ·
  <a href="https://t.me/AskCheckAm_BOT"><b>Telegram: @AskCheckAm_BOT</b></a> ·
  <a href="https://checkam-beige.vercel.app/receipts"><b>Public track record</b></a>
</p>

<p align="center"><img src="docs/demo.gif" width="300" alt="Checking BONK (95, lower risk: get back ₦49,969 of ₦50,000, buy buttons shown), then LAURA (25, avoid: get back ₦5.91, no buy button), then the public Receipts page"></p>

---

### Other token checkers give you a score. CheckAm also shows you its track record.

Since 1 Dec 2026, CheckAm has scored **9,600+ new Solana tokens the minute they launched**, watched each one for 72 hours, and published every outcome on **[a public Receipts page](https://checkam-beige.vercel.app/receipts)**, misses included.

That record already paid for itself. It showed that our first model (**v2.1**) had blind spots, the worst being that **brand-new pools with big liquidity were rated Lower risk, and about half of them rugged**. So we fixed it in public: **v2.2** went live on 5 Dec, v2.1's calls stay on the page unedited, and v2.2 is judged only on calls it made itself. **Result so far: v2.1's Lower-risk calls rugged 36.5% of the time (23 of 63). v2.2's: 3.9% (4 of 102).** [What we found and what we changed ↓](#what-receipts-caught-in-our-own-model)

---

Paste a Solana token address, or just type `BONK`. In a few seconds you get:

- **A 0–95 Trust Score** and a verdict: *Lower risk*, *Risky* or *Avoid*. It never says "safe", and it never gives 100.
- **The reasons in plain words.** For example: who can still mint or freeze the token, how much the top 10 wallets own, how thin the liquidity is, and whether holders are leaving.
- **A real sell test.** CheckAm asks Jupiter for a round-trip quote: *put in ₦50,000 → what comes back?* If you can buy but there's no way to sell, it's a honeypot, and the score is capped at 10. (Tokens still on a launchpad curve such as pump.fun or Raydium LaunchLab are marked "unverified" instead, because the curve lets you sell even when Jupiter can't quote it. Same if 5+ wallets sold the token on-chain in the last 24h.)
- **Prices in 13 currencies:** USD, NGN, EUR, GBP, INR, BRL, IDR, TRY, AED, PHP, KES, ZAR and GHS.
- **12 languages,** one for every currency we support: English, Nigerian Pidgin, French, Spanish, German, Portuguese, Hindi, Indonesian, Turkish, Arabic (right-to-left), Filipino and Swahili.
- **"We've seen this token before."** If our Receipts already scored the token at launch, the result says so, along with what happened next (e.g. *"scored 39, Avoid, 49 seconds after launch. Since then, it rugged."*).
- **Ask CheckAm, with a Shill Decoder.** Paste a whole shill post (*"$LAURA is SENDING TONIGHT, dev is doxxed, NOT A RUG…"*). It finds the token, runs the full check, tells you if we've seen it before, and names the hype tricks in the post: price promises, rushing you, "win back your losses", borrowed trust. It only explains real CheckAm results and never invents numbers.

<p align="center"><img src="docs/ui-desktop.jpg" width="720" alt="Desktop: LAURA scores 25/95, Avoid, with a 'we've seen this token before' banner, while Ask CheckAm decodes the shill post and names 4 hype tricks"><br><sub>Desktop: a shill post pasted into Ask CheckAm. Score, sell test, our launch-day call (it rugged), and the hype tricks it used.</sub></p>

<p align="center"><img src="docs/blink-cards.png" width="640" alt="Blink verdict cards: BONK 95/95 Lower risk and LAURA 25/95 Avoid"><br><sub>The Blink's verdict cards. BONK (left) gets buy buttons. LAURA gets none: we scored it Avoid 49 seconds after launch, and its pool was drained within 20 minutes.</sub></p>

The same check shows up in four places:

| Where | What it does |
|---|---|
| **X (Blink)** | A Solana Action (Blink) that shows the verdict card. It shows **buy buttons only when the token rates Lower risk**. For a rug, it shows the warning and nothing to click. The rule is enforced on the server, so even a hand-built request can't get a swap for a token we rate Risky or Avoid. Try it on [dial.to](https://dial.to/?action=solana-action:https%3A%2F%2Fcheckam-beige.vercel.app%2Fapi%2Factions%2Fcheck%3Fmint%3DDezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263) or in any Blink-enabled wallet. (Blinks unfurl inside X only once Dialect's registry approves them; ours was submitted on 4 Dec and is pending.) Meanwhile, every CheckAm share link, `checkam-beige.vercel.app/t/<token>`, unfurls on X, WhatsApp and Telegram as a large verdict card. |
| **Telegram** | Add [@AskCheckAm_BOT](https://t.me/AskCheckAm_BOT) to a group. When someone posts a token address (or a pump.fun / DexScreener / Birdeye / Jupiter link), it replies with the verdict. It stays quiet on wallet addresses and normal chat, and replies once per token per 30 minutes. Admins can pause it with `/guard off`. DMs work too: `/check WIF NGN`. |
| **Phone & computer** | A mobile-first web app you can add to your home screen. It has a share card for WhatsApp/X, and a "Warn your friends" button when the verdict is Avoid. On a computer you can paste a token anywhere on the page, and a one-click bookmarklet checks the token on any pump.fun, DexScreener or Birdeye page. |
| **Receipts** | Every 15 minutes, CheckAm scores brand-new Solana pools at launch, then watches them for 72 hours. Whatever happens gets published, misses included. |

## The Receipts

> **Since 1 Dec 2026, CheckAm has scored 9,600+ new Solana tokens at launch and published how each call played out.**
> Live numbers: **[checkam-beige.vercel.app/receipts](https://checkam-beige.vercel.app/receipts)**

**Settled results for v2.2** (as of 12 Dec, 12:00 UTC; only calls whose 72 hours are up count), next to the v2.1 model it replaced:

| Verdict | v2.2: settled calls | v2.2: rugged within 72h | v2.1 (retired 5 Dec): rugged |
|---|---|---|---|
| Lower risk | 102 | **4 (3.9%)** | 23 of 63 (36.5%) |
| Risky | 533 | 302 (56.7%) | 44 of 74 (59.5%) |
| Avoid | 3,980 | 751 (18.9%) | 276 of 1,289 (21.4%) |

These numbers will keep moving; the live page is the source of truth. 4 more v2.2 Lower-risk calls have rugged while still inside their window, so they aren't counted yet but will be. Why does Avoid rug less often than Risky? Most Avoid calls are tokens with almost no money in them. They rarely "crash", they just die quietly, which our strict crash rule counts as "held up" (see the rules below).

Every 15 minutes CheckAm scores the 12 newest Solana pools, plus every token newly entering CoinGecko's trending pools each hour, using the same engine as the app. Each call is stored with its score, verdict, price, liquidity and scoring version. CoinGecko's `tokens/multi` endpoint then tracks every open call until its 72 hours are up. The page shows both lists side by side: **"We said avoid. It rugged."** and **"We said lower risk. It rugged anyway."**

<p align="center">
  <img src="docs/receipts-cases.png" width="300" alt="Receipts page: 'We said avoid. It rugged.' next to 'We said lower risk. It rugged anyway.'">
  &nbsp;
  <img src="docs/receipts-v21-findings.png" width="300" alt="Receipts page: the v2.1 record, what it got wrong, and what changed in v2.2">
  <br><sub>Live Receipts page, 5 Dec. Left: hits and misses side by side. Right: v2.1's record, what it got wrong, and the v2.2 fixes.</sub>
</p>

The rules are fixed and public:
- **A rug** is a price drop of 90%+ within 72 hours of scoring, *or* a liquidity drop of 90%+ together with a price drop of 50%+.
- **Rates only count calls whose full 72-hour window has closed.** A rug can be recorded early, but "held up" can only be confirmed at 72 hours. Counting early rugs would make every rate look worse than it is.
- **A verdict's rate is only shown once it has 30+ settled calls.** With fewer, one or two tokens swing it by tens of points. Until then the page shows raw counts. (This threshold was 5 until 5 Dec; that change is disclosed on the page.)
- **Each scoring version is frozen while it runs,** and every call stores the version it was made with. When the record shows a flaw, we release a new version instead of quietly editing the old one. Old calls are never re-scored or deleted, and each version is judged only on its own calls.
- **"Held up" is not "good buy".** Most tokens we say to avoid never crash, because almost nobody trades them; they just quietly die. That still counts as "held up", so Avoid's rug rate understates how bad those tokens are. We kept the strict crash rule anyway, because it's harder to bend in our favour.
- **The rug rule was changed once,** on 4 Dec, to require that the price falls too (a liquidity drain alone no longer counts). That change is dated and disclosed on the page, with the 4 calls it reclassified. Calls that were genuinely wrong stay counted.

### What Receipts caught in our own model

After four days, v2.1's record (1,426 calls) showed four problems:

| What v2.1 got wrong | Evidence on the record | v2.2 fix (5 Dec) |
|---|---|---|
| Brand-new pools with **big** liquidity were rated Lower risk. Seeding a big pool and then pulling it is a classic rug. | Among brand-new pools, 13 of 26 calls rated Lower risk had rugged by 5 Dec (e.g. KRON scored 90 with a $257k pool, then its price fell 100%). | Any pool under 24h old is capped at **55 (Risky)**, whatever its liquidity. |
| Nearly empty pools could still score well | Pools holding $2 and $29 scored 60 and 70 | Under $1,000 of liquidity is always **Avoid** |
| Launchpad tokens (pump.fun, Raydium LaunchLab) were flagged as honeypots | Up to 637 false "no way to sell" flags, 596 of them pump.fun launches: Jupiter quotes the buy but not the sell on launchpad venues (every one we re-tested traded on a launchpad) | Marked "unverified", not "honeypot" (any launchpad curve, or 5+ wallets sold it today) |
| Disguised tickers weren't penalised: hidden right-to-left characters, and look-alike letters such as a Cyrillic "Т" posing as a Latin "T" | Only 4 such calls, but 3 rugged (vs 21% for everything else). Small sample; the real reason for the rule is that these tricks have no honest use | Always **Avoid**; the name is cleaned before display everywhere |

The fixes add rules. No existing weight was changed.

## How we score

The score starts at 100, penalties are subtracted, and the result is clamped to **0–95**. **≥ 60 Lower risk · 40–59 Risky · < 40 Avoid.** Any hard fail is always Avoid.

| Signal | Source | Penalty |
|---|---|---|
| Creator can still mint more | Solana RPC (mint account) + CoinGecko | −25 |
| Creator can freeze your tokens | Solana RPC + CoinGecko | −20 |
| Token-2022 trap: permanent delegate, non-transferable, transfer fee > 5%, frozen by default, transfer hook | Solana RPC (Token-2022 extensions) | −40, **hard fail** |
| No way to sell (honeypot) | Jupiter round-trip quote | **score capped at 10**, hard fail |
| Top 10 wallets hold ≥ 50% (≥ 35%: half) | CoinGecko `top_holders` | −20 / −10 |
| **Dump pressure:** top holders sitting on huge unrealised profit | CoinGecko `top_holders` with PnL | −15 / −7 |
| Liquidity < $10k (< $50k, < $100k: smaller penalties) | CoinGecko `pools` | −20 / −12 / −5 |
| Pool < 24h old (< 7 days: half) | CoinGecko `pools` | −10 / −5 |
| Sells ≥ 70% of trades in 24h (≥ 55%: half) | CoinGecko `pools` | −10 / −5 |
| Holder count fell ≥ 20% in 24h (≥ 5%: half) | CoinGecko `holders_chart` | −10 / −5 |
| No holder data and < 7 days old | CoinGecko | −10 |
| Listed on CoinGecko | CoinGecko `info` | +5 |

There are also caps for the riskiest tokens. Under 24h old with under $10k liquidity: capped at 39 (Avoid). Under 24h old with any other liquidity: capped at 55 (Risky; v2.2). Under $1,000 of liquidity: capped at 25. A ticker with hidden or look-alike characters: capped at 30 (both v2.2). Every flag in the app shows the exact data source it came from. The full method, in plain English, is at **[/how-we-score](https://checkam-beige.vercel.app/how-we-score)**.

## Run it in 2 minutes

```bash
git clone <this repo> && cd checkam
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000, on your phone if it's on the same Wi-Fi.

- **No API key?** It runs in **demo mode** with bundled data for BONK, WIF, SOL and a fictional rug (`RUG`). Every screen works offline. The Receipts page shows clearly labelled sample data.
- **Live data:** copy `.env.example` to `.env` and set `COINGECKO_API_KEY`. A free [Helius](https://dashboard.helius.dev) URL in `SOLANA_RPC_URL` is recommended, because the public RPC rate-limits.
- **Receipts collector:** `curl -H "Authorization: Bearer $CRON_SECRET" localhost:8000/api/cron/receipts` runs one collection pass. In production a Vercel Schedule calls it every 15 minutes.
- **Ask CheckAm AI (optional):** set `GEMINI_API_KEY`. Without it the assistant uses built-in answers.
- **Telegram:** set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET`, deploy, then run `python -m app.telegram_bot setup https://your-domain`.
- **Deploying:** see [DEPLOY.md](DEPLOY.md) (Vercel + Neon Postgres). Locally it uses SQLite with no setup.

The API key lives only in the backend `.env`. The browser never sees it, and every CoinGecko call goes through the server.

## How CoinGecko API is used

CoinGecko's onchain API is the core data source. Every verdict, flag and Receipts outcome comes from it, cross-checked with Solana RPC where it matters (mint and freeze authority). We use **14 endpoints**:


| Endpoint | Powers |
|---|---|
| `/onchain/networks/solana/tokens/{addr}/info` | name, symbol, holder count, CoinGecko listing, mint/freeze authority (cross-checked with RPC) |
| `/onchain/networks/solana/tokens/{addr}/top_holders?include_pnl_details=true` | holder concentration, **Dump Pressure** (unrealised PnL of the top wallets) |
| `/onchain/networks/solana/tokens/{addr}/holders_chart` | holder trend (are people leaving?) |
| `/onchain/networks/solana/tokens/{addr}/pools` | liquidity, pool age, buy/sell mix, the pool used for the sell test |
| `/onchain/simple/networks/solana/token_price/{addr},{SOL}` | price + 24h change, and the SOL price for the sell test, in one call |
| `/onchain/networks/solana/new_pools` · `/trending_pools` | the Receipts feed: every new pool, scored at launch |
| `/onchain/networks/solana/tokens/multi/{addrs}` | the 72-hour outcome tracking for Receipts, in batches |
| `/onchain/search/pools` · `/search` · `/coins/{id}` | typing `BONK` instead of an address |
| `/onchain/networks/solana/pools/{addr}` | turning a pasted DexScreener / pool link into the token behind it |
| `/exchange_rates` | the 13 local currencies |

<p align="center"><img src="docs/ui-mobile-pidgin.jpg" width="260" alt="Phone, in Nigerian Pidgin: BONK 95/95 Lower risk. 'Put $50 and sell am sharp sharp, na this one go come back: $49.96'. 'We don see this token before'"><br><sub>On a phone, in Nigerian Pidgin. Every number on this screen comes from CoinGecko, Jupiter or Solana RPC.</sub></p>

## How Solana is used

- **Solana Actions / Blink** (spec v2.4): typed linked actions, a custom-amount parameter, `actions.json`, CORS, and unsigned Jupiter swap transactions passed through untouched. CheckAm never signs, never holds funds, and takes no fee. A test swap simulates cleanly on mainnet. Registry review with Dialect is pending; until it's approved, the Blink runs on dial.to.
- **Token-2022 extension parsing** straight from the mint account via RPC.
- **Jupiter** quotes for the sell test and swaps; **Phantom** deep links.

## API

| Route | |
|---|---|
| `GET /api/check?q=<mint or ticker>&currency=NGN&sim_amount=50` | full report (JSON) |
| `GET /api/wallet?wallet=<address>` | Wallet X-Ray: scores every token a wallet holds (API only for now) |
| `GET /api/sharecard?address=<mint>&currency=NGN` | verdict share image (PNG; `&format=square` for the Blink icon) |
| `GET /api/receipts/stats` | the public track record |
| `GET /api/seen?mint=<mint>` | "we've seen this token before": our launch-day call and its outcome |
| `POST /api/chat` | Ask CheckAm / Shill Decoder (`{message, lang, currency}`; rate-limited) |
| `GET, POST /api/actions/check?mint=<mint>` | Solana Action (Blink) |
| `POST /api/telegram/webhook` | Telegram bot (secret-header protected) |

## Built during the hackathon

Everything in this repo was built from **1 Dec 2026** onward, for this hackathon. The first commit is dated 1 Dec, and the full history is public. It includes the scoring engine, the Blink, the Telegram bot, Receipts, the PWA and the share cards. Nothing was forked or reskinned from a template.

## Stack

Python 3.12, FastAPI, httpx, Pillow, Postgres (Neon) or SQLite. The frontend is plain HTML/CSS/JS, with no build step and no framework. It's hosted on Vercel.

Tested from a 320px iPhone SE up to a 1920px desktop, in all 12 languages including right-to-left Arabic.

**Ask CheckAm without and with AI.** By default it answers from built-in templates (English and Pidgin) filled with the live check, so it works with no extra key. If you set `GEMINI_API_KEY` (free tier), Google Gemini rewrites the answer in any of the 12 languages. Gemini only ever sees the user's message and the CheckAm result, never any wallet, and it falls back to the built-in answer if it's slow or down. Note: on Google's free tier, Google may use prompts to improve its products.

## Demo video

<a href="https://youtu.be/1-Udv9h_iMQ"><img src="docs/demo-poster.jpg" width="720" alt="CheckAm demo video (2:54): a Blink that scores LAURA 25/95, Avoid, with no buy button"></a>

▶ **[Watch the demo on YouTube (2:54)](https://youtu.be/1-Udv9h_iMQ)** · [download the mp4](docs/demo.mp4) · captions: [`docs/demo.srt`](docs/demo.srt) · 42-second cut [on X](https://x.com/anonhuman1000/status/2129884140707479559)

What's in it: a Blink that refuses to sell you a rug (0:11), buy buttons only for lower-risk tokens (0:43), the sell test in naira (0:59), your currency (1:26), the Telegram group guard (1:33), the public track record (1:52), and what's under the hood (2:26).

---

**Powered by [CoinGecko API](https://www.coingecko.com/en/api?utm_source=checkam&utm_medium=referral).** Built in Lagos for the CoinGecko × Superteam Long Tail Hackathon (Consumer Apps). *"Check am"* is Nigerian Pidgin for *"check it"*.

*CheckAm reports risk signals from public data. It is not financial advice and can't guarantee any token is safe.*
