# CheckAm — 14-Day Winning Sprint Plan (Global)

**Track:** Consumer Apps · **Stack:** Python (FastAPI) + Mobile-first PWA + Telegram
**Positioning:** Global product, Lagos origin story. 13 currencies, plain English, any phone.
**Goal:** Ship a polished, demo-ready MVP by Day 10, submit by Day 12, buffer Days 13–14.

> Rule of the sprint: **Demo > Features.** Every day ends with something you can show on a phone.

---

## What's already built (global version)

✅ Trust Score engine, CoinGecko client with demo fallback, **multi-currency mobile UI (USD/NGN/EUR/GBP/INR/BRL/IDR/TRY/AED/PHP/KES/ZAR/GHS)**, Telegram bot with currency support, README + this plan.
You can run it today: `pip install -r requirements.txt && uvicorn app.main:app --reload`

## Day-by-day

**Days 1–2 — Data + Brain**
- Claim Analyst API key (tally.so/r/4arjxO), put in `.env`, test live endpoints in USD + EUR + NGN
- Tune `scoring.py` thresholds against 5 real tokens (BONK, WIF, POPCAT, a dead token, a fresh launch)
- Add OHLCV sparkline (CoinGecko pool OHLCV) — visual wow for judges
- *Done when:* live check works for any mint in <5s, in any currency

**Days 3–4 — Mobile UI polish (global)**
- Test on a real phone, fix tap targets, font sizes, score ring animation
- Currency selector defaults per locale (browser language → suggested currency)
- PWA icons + manifest so it installs like an app worldwide
- *Done when:* it feels like a real app on a budget Android phone on 4G

**Days 5–6 — Share + Telegram**
- WhatsApp/X/Telegram share text (auto-formatted per currency)
- Telegram bot live: `/check BONK EUR`, `/watch <address>` alerts
- Watchlist page (localStorage + optional backend list)
- *Done when:* you can share a verdict to any chat in 2 taps

**Days 7–8 — Solana depth**
- Phantom deep link + Jupiter swap link (only shown when score ≥ 50)
- Solana RPC mint/freeze verification as second source (already in code, test it)
- "Compare two tokens" side-by-side view — judges love this in demos
- *Done when:* a judge can go Check → Phantom in one tap

**Days 9–10 — Deploy + Harden**
- Deploy to Render/Railway (free tier), e.g. `checkam.onrender.com`
- Rate-limit cache, error states ("token not found" in plain English), loading skeletons
- Record a rough demo video switching USD → EUR → NGN, watch it, fix weakest moments
- *Done when:* live URL works on phone with no laptop involved

**Days 11–12 — Submission pack**
- Final 3-min demo video (script in README), captions, thumbnail
- Update README with live URL, screenshots, video link
- Submit on Superteam Earn → Consumer Apps listing
- *Done when:* submitted, with 2 days to spare

**Days 13–14 — Buffer + hype**
- Post demo on X with #LongTailHackathon #Solana, tag @SuperteamEarn @CoinGecko
- Fix any judge feedback, respond to comments
- Prepare 30-second elevator pitch: *"Born in Lagos, built for the world's phone traders."*

## What you do vs. what AI does

- **AI (me):** all code, scoring logic, UI, bot, README, deploy config, demo script
- **You:** claim API key, test on your phone, record video (your face/voice = trust), deploy (or I give you click-by-click), submit, post on X
- **Together:** tune the score on real tokens, pick final tagline, rehearse demo

## Risks + mitigations

| Risk | Mitigation |
|---|---|
| CoinGecko rate limits | In-memory cache (60s), demo fallback, Analyst plan has higher limits |
| API key delayed | Demo Mode ships first — never blocked |
| Token not found / new token | Plain-English error + "score it anyway with RPC data" fallback |
| FX quote missing for a currency | Fallback FX table in `config.py`, live CoinGecko quote preferred |
| Deploy free tier sleeps | Render free sleeps after 15 min — wake it before judging, note in README |
| Scope creep | Feature freeze Day 8. Only polish after that. |

## Winning checklist (judge criteria)

- [ ] One-sentence pitch a judge can repeat: *"CheckAm tells phone traders anywhere if a Solana token is safe before they buy — in their own currency."*
- [ ] Live URL + GitHub + video all linked in submission
- [ ] Demo works with no wallet, no key, on a phone, in <5s per check, in USD/EUR/NGN
- [ ] CoinGecko data visibly drives score/flags/simulation (cite endpoints in README)
- [ ] Solana integration visible: real mints, RPC check, Phantom/Jupiter links
- [ ] 3-min video follows README script exactly

*Ship ugly-but-working by Day 5. Make it beautiful Days 6–10. Submit Day 12. Win Day 22.* 🦾
