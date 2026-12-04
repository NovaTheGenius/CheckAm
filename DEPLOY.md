# Deploying CheckAm (Vercel + Neon + cron-job.org)

All free. About 15 minutes. **Secrets go only into Vercel's Environment Variables, never into the repo.**

| Piece | Job |
|---|---|
| **Vercel** | Hosts the FastAPI app (web app, API, Blink, share cards) |
| **Neon Postgres** | Stores the Receipts track record (survives deploys) |
| **cron-job.org** | Calls `/api/cron/receipts` every 15 min to score new tokens |
| Vercel Cron (built-in) | Daily backup call, in case the 15-min scheduler ever stops |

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

## 4. Schedule the Receipts collector (cron-job.org)
1. Sign up at cron-job.org → **Create cronjob**.
2. URL: `https://<your-app>.vercel.app/api/cron/receipts`
3. Schedule: **every 15 minutes**.
4. **Advanced → Headers:** add `Authorization` = `Bearer <CRON_SECRET>`.
5. Save → **Test run**. Expect HTTP 200 and JSON like `{"new": 12, ...}`.
   Without the header it returns 401 — that's correct.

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
