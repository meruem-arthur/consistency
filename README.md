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


## Router-pull mode (behind Starlink / CGNAT)

Vercel cannot reach a router that has no public address, so in this mode the **router calls your site** instead.
Every 30 seconds it downloads `/api/router/sync` (a short RouterOS script) and adds or removes hotspot users to match your vouchers.

1. In the server environment set `MIKROTIK_MODE=pull` and `ROUTER_SYNC_TOKEN` (random, 24+ chars), then redeploy.
2. Admin > Routers > **Setup script**: copy it and paste it once into the MikroTik terminal.
3. The router must trust your site's certificate (the script uses `check-certificate=yes`, which matters because the router runs what it downloads). RouterOS does not ship with Let's Encrypt's root: import it once (`/certificate import`) if `/tool fetch` reports a certificate error.
4. Admin > Routers > **Test connection** shows when the router last checked in.

Only vouchers made by this app are touched on the router (they are tagged `comment="consistency"`). A voucher works on the router within about 30 seconds of payment.
To try it without the client's hardware, run MikroTik's free CHR image in VirtualBox.
