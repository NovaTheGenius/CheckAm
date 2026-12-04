# Dialect Blinks Registry application: CheckAm

**Send to:** hello@dialect.to
**From:** your own email. Fill in the three `[brackets]` at the bottom before sending.
**Subject:** Blink registry submission: CheckAm (Solana token safety check, gated Jupiter swap)

---

Hi Dialect team,

I'd like to submit CheckAm's Blink to the Blinks registry so it can unfurl on X.

**What it is**
CheckAm is a Solana token safety checker. The Blink shows a token's risk verdict right in the
timeline: a 0 to 95 score, the main red flags, and a live sell test. It only offers buy buttons
when the token rates "Lower risk". For risky or scam tokens (honeypots, active mint or freeze
authority, Token-2022 traps, thin liquidity) the Blink shows the warning and no buy button.

Data comes from the CoinGecko onchain API, Solana RPC (Helius) and Jupiter. CheckAm is being built for
the CoinGecko × Superteam Long Tail Hackathon (Consumer Apps track).

**URLs**
- Website: https://checkam-beige.vercel.app
- actions.json: https://checkam-beige.vercel.app/actions.json (also at /.well-known/actions.json)
- Action API: `https://checkam-beige.vercel.app/api/actions/check?mint=<TOKEN_MINT>`
- Report link (external-link POST): `https://checkam-beige.vercel.app/api/actions/report?mint=<TOKEN_MINT>`
- Test, Lower risk token with buy buttons (BONK):
  https://dial.to/?action=solana-action:https%3A%2F%2Fcheckam-beige.vercel.app%2Fapi%2Factions%2Fcheck%3Fmint%3DDezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263
- Test, honeypot with no buy button (FG):
  https://dial.to/?action=solana-action:https%3A%2F%2Fcheckam-beige.vercel.app%2Fapi%2Factions%2Fcheck%3Fmint%3D69BybHTt8gdHKxes3xfrX4XByPS1uvbRkTsg3m9Vpump

**How the transaction works and why it's safe**
- The only transaction CheckAm ever returns is an **unsigned Jupiter swap, SOL to the token, built for
  the user's own wallet**. It's created by Jupiter's public swap API (`lite-api.jup.ag/swap/v1`) and
  passed through unmodified. There are no extra instructions, no approvals or delegations, no
  transfers to us, and **no fee**. CheckAm never signs, never holds funds, and never asks for keys.
- **The gate is enforced on the server.** The POST endpoint re-scores the token and refuses to
  build a swap unless it rates Lower risk, even if someone calls the API directly.
- Inputs are validated: wallet and mint must be valid 32-byte base58 keys, the amount must be
  between 0.001 and 10 SOL, and slippage is capped at 1%. Errors return `{"message": ...}` with a 4xx status.
- The spec is followed: v2.4 headers (`X-Action-Version`, `X-Blockchain-Ids` for mainnet), CORS on
  every endpoint including OPTIONS and actions.json, typed linked actions (`transaction`,
  `external-link`), and a parameterised custom amount.
- Tested: GET, OPTIONS and POST on production. The returned BONK swap transaction simulates
  successfully on mainnet (`simulateTransaction`, no error), and the gate refuses Risky and Avoid tokens.

**Contact**
- Name: [YOUR NAME]
- Email: [YOUR EMAIL]
- X / Telegram: [YOUR HANDLE] · Bot: https://t.me/AskCheckAm_BOT

Thanks for running the registry. Happy to make any changes you need.

[YOUR NAME]
