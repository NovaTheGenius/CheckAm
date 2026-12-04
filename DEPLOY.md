# Deploying CheckAm (Vercel + Neon + Vercel Schedules)

All free. About 15 minutes. **Secrets go only into Vercel's Environment Variables, never into the repo.**

| Piece | Job |
|---|---|
| **Vercel** | Hosts the FastAPI app (web app, API, Blink, share cards) |
| **Neon Postgres** | Stores the Receipts track record (survives deploys) |
| **Vercel Schedules** (beta) | Calls `/api/cron/receipts` every 15 min to score new tokens (declared in `vercel.json`) |

## 1. Put the code on GitHub
Create a **private** repo named `checkam` (no README, no .gitignore — the project has them).
Make it public later, after the final key-leak scan.

## 2. Import into Vercel
1. Sign in at vercel.com with GitHub → **Add New… → Project** → import `checkam`.
2. Framework preset: **FastAPI** (auto-detected). Leave build settings as they are.
3. **Environment Variables** — add these three:
   | Name | Value |
   |---|---|
   | `COINGECKO_API_KEY` | your CoinGecko key |
   | `SOLANA_RPC_URL` | your Helius mainnet URL |
   | `CRON_SECRET` | the long random string (in your local `.env`) |
4. **Deploy.** Then open `https://<your-app>.vercel.app/api/health` — expect `"mode":"live"`.

## 3. Add the database (Neon)
1. In the Vercel project: **Storage → Create Database → Neon** → Free plan → connect to **all environments**.
   This sets `DATABASE_URL` automatically.
2. **Deployments → latest → ⋯ → Redeploy** (env vars only apply to new deployments).
3. `/api/health` should now show `"db":"postgres"`.

## 4. Receipts collector (automatic)
`vercel.json` declares a Vercel Schedule, `receipts-collect`, at `*/15 * * * *`. Vercel creates it on the
first production deploy. Hobby allows every 15 min (15-min jitter window) and 5,000 runs per billing
period; this uses about 2,900. Vercel sends `Authorization: Bearer <CRON_SECRET>` automatically.
```
vercel schedules list                         # should show receipts-collect · Active
vercel schedules invoke receipts-collect      # run once now
vercel schedules executions list receipts-collect
```
Fallback if Schedules ever misbehaves (it is beta): any external pinger (e.g. cron-job.org) calling
`GET /api/cron/receipts` every 15 min with header `Authorization: Bearer <CRON_SECRET>`.
Without the header the endpoint returns 401, which is correct.

## 5. Carry over the evidence collected so far
Copy the Neon connection string (Vercel → Storage → your DB → `.env.local` tab → `DATABASE_URL`), then:
```
DATABASE_URL="postgresql://..." python3 scripts/migrate_sqlite_to_pg.py
```
Safe to run more than once.

## Checks
- `/api/health` → `mode: live`, `db: postgres`, `host: vercel`, `rpc: helius`
- `/receipts` → "Latest scored" list updates every 15 minutes
- Blink: `https://dial.to/?action=solana-action:https://<your-app>.vercel.app/api/actions/check?mint=DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`
- Before going public: `git log -p | grep -iE "CG-[A-Za-z0-9]{16,}|api-key="` must print nothing.
