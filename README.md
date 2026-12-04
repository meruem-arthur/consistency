# CONSISTENCY Wi-Fi: single Vercel project (FastAPI + static frontend) + Neon Postgres

## Deploy
1. **Neon**: create a project (Postgres 18), copy the *pooled* connection string.
2. **Vercel**: import this repo (or `npm i && npx vercel`). Add the env vars from `.env.example`
   (`DATABASE_URL`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `PAYMENT_MODE`, `PAYSTACK_SECRET_KEY`).
   `public/` is the portal (`/`) and admin (`/admin`); the API is under `/api`.
3. **Paystack**: dashboard > Settings > API & Webhooks: set the webhook URL to `https://YOUR-DOMAIN/api/payments/webhook`. Use `sk_test_` + `PAYMENT_MODE=live` first to test with Paystack test mode, then switch to `sk_live_`.
4. Tables and the first admin are created automatically on first start (no Alembic migrations yet).

`PAYMENT_MODE` must be exactly `sandbox` or `live`; any other value stops the app from starting.

**Dashboard Live/Test switch (optional):** set `ALLOW_MODE_SWITCH=true` and `PAYSTACK_TEST_SECRET_KEY=sk_test_...`, then use Admin > Settings. Test mode runs the real Paystack flow with the test key only (no real money, no free vouchers). Remove `ALLOW_MODE_SWITCH` before launch and the switch disappears.

Live mode refuses to start unless JWT_SECRET, ADMIN_PASSWORD, PAYSTACK_SECRET_KEY and DATABASE_URL are set.

## Frontend (Next.js + Tailwind)
Source is in `web/` (Next.js, Tailwind v4, lucide-react, static export). The built site is committed in `public/` so Vercel needs no Node build.
After editing `web/`, run `npm run build:web` from the repo root and commit `public/`.

## Local
    python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
    pytest
    npm install && npx vercel dev      # or: uvicorn index:app --reload (serves API only)

## How payment works
Customer picks package + network + number > backend calls Paystack Charge API > customer approves on phone >
Paystack webhook (HMAC-SHA512 verified) and/or status polling > backend verifies with Paystack and checks amount (GHS) > voucher issued.
Vouchers are never issued from a webhook body or frontend claim alone. `PAYMENT_MODE=sandbox` uses a simulated approval button.

## Known gaps
- MikroTik: simulator only; the RouterOS REST driver is untested. Starlink CGNAT means a cloud backend cannot reach the router directly: use a WireGuard/Cloudflare tunnel.
- No Alembic migrations, no global rate limiting (only a per-phone pending-payment cap), no Telecel-specific voucher flow, no analytics beyond 7-day revenue.
- Walled garden: allow your Vercel domain, api.paystack.co and Paystack checkout domains in the MikroTik hotspot.
