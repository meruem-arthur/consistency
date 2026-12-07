import hashlib
import hmac
import json
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import select

from .core import base_mode, env, switch_enabled, utcnow
from .mikrotik import RouterError, get_driver
from .models import *

ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code(db):
    for _ in range(20):
        c = (
            "CONS-"
            + "".join(secrets.choice(ALPHA) for _ in range(4))
            + "-"
            + "".join(secrets.choice(ALPHA) for _ in range(4))
        )
        if not db.scalar(select(Voucher).where(Voucher.code == c)):
            return c
    raise RuntimeError("code generation failed")


def provision(db, v):
    try:
        d = get_driver()
        d.create_user(v.code, v.package.duration_minutes, v.package)
        v.provisioned_simulated = d.simulated
        v.status = "active"
    except RouterError:
        v.status = "provisioning_failed"


def create_voucher(db, pkg, phone=None, payment_id=None):
    v = Voucher(
        code=new_code(db),
        package_id=pkg.id,
        phone=phone,
        payment_id=payment_id,
        package=pkg,
    )
    db.add(v)
    db.flush()
    return v


def sign(body: bytes):
    return hmac.new(
        env("WEBHOOK_SECRET", "dev-webhook").encode(), body, hashlib.sha256
    ).hexdigest()


PAYSTACK = "https://api.paystack.co"


def momo_provider(phone):
    p = phone[:3]
    return (
        "mtn"
        if p in ("024", "025", "053", "054", "055", "059")
        else "vod"
        if p in ("020", "050")
        else "atl"
        if p in ("026", "027", "056", "057")
        else None
    )


def get_mode(db):
    """Effective payment mode: sandbox | live | test. A dashboard choice only counts while ALLOW_MODE_SWITCH is on."""
    if switch_enabled():
        s = db.get(AppSetting, "payment_mode")
        if s and s.value in ("live", "test"):
            return s.value
    return base_mode()


def paystack_key(provider):
    """Key for a payment's provider. The test provider can only ever use an sk_test_ key."""
    if provider == "paystack_test":
        k = env("PAYSTACK_TEST_SECRET_KEY") or env("PAYSTACK_SECRET_KEY")
        return k if k.startswith("sk_test_") else ""
    return env("PAYSTACK_SECRET_KEY")


def key_kind(k):
    return (
        "missing"
        if not k
        else "test"
        if k.startswith("sk_test_")
        else "live"
        if k.startswith("sk_live_")
        else "unknown"
    )


def mode_options():
    lk, tk = paystack_key("paystack"), paystack_key("paystack_test")
    gaps = [n for n in ("JWT_SECRET", "ADMIN_PASSWORD", "DATABASE_URL") if not env(n)]
    return {
        "live": {
            "available": bool(lk) and not gaps,
            "key": key_kind(lk),
            "problem": "Set PAYSTACK_SECRET_KEY in the server environment"
            if not lk
            else ("Set " + ", ".join(gaps) + " in the server environment")
            if gaps
            else "",
        },
        "test": {
            "available": bool(tk),
            "key": key_kind(tk),
            "problem": ""
            if tk
            else "Set PAYSTACK_TEST_SECRET_KEY (an sk_test_ key) in the server environment",
        },
    }


def deletable(p):
    """Paid payments are never removable; a real-gateway payment still pending may be mid-approval, so it waits 15 minutes."""
    if p.status == "success":
        return False
    return (
        p.provider == "sandbox"
        or p.status != "pending"
        or utcnow() - p.created_at > timedelta(minutes=15)
    )


def _ps(method, path, provider="paystack", **kw):
    return httpx.request(
        method,
        PAYSTACK + path,
        headers={"Authorization": "Bearer " + paystack_key(provider)},
        timeout=20,
        **kw,
    ).json()


def _res(d):
    data = d.get("data") or {}
    return {
        "ok": bool(d.get("status")) and data.get("status") != "failed",
        "state": data.get("status", "error"),
        "message": data.get("display_text")
        or d.get("message")
        or "Approve the prompt on your phone.",
    }


def customer_email(phone):
    """Paystack insists on a valid email. Build one on a domain the operator controls (never a third party's, so no receipts leak)."""
    domain = (
        env("PAYSTACK_EMAIL_DOMAIN").strip()
        or env("VERCEL_PROJECT_PRODUCTION_URL").strip()
        or "example.com"
    )
    return (
        f"{phone}@{domain.removeprefix('https://').removeprefix('http://').strip('/')}"
    )


def paystack_charge(p, phone, network):
    try:
        res = _res(
            _ps(
                "POST",
                "/charge",
                provider=p.provider,
                json={
                    "email": customer_email(phone),
                    "amount": int(round(p.amount * 100)),
                    "currency": "GHS",
                    "reference": p.reference,
                    "mobile_money": {"phone": phone, "provider": network},
                },
            )
        )
        print("Paystack charge response:", res)
        return res
    except Exception:
        return {
            "ok": False,
            "state": "error",
            "message": "Payment service unreachable. Please try again.",
        }


def paystack_otp(ref, otp, provider="paystack"):
    try:
        res = _res(
            _ps(
                "POST",
                "/charge/submit_otp",
                provider=provider,
                json={"otp": otp, "reference": ref},
            )
        )
        print("Paystack OTP response:", res)
        return res
    except Exception:
        return {
            "ok": False,
            "state": "error",
            "message": "Payment service unreachable. Please try again.",
        }


def valid_paystack_sig(raw, sig):
    keys = {k for k in (paystack_key("paystack"), paystack_key("paystack_test")) if k}
    return any(
        hmac.compare_digest(
            hmac.new(k.encode(), raw, hashlib.sha512).hexdigest(), sig or ""
        )
        for k in keys
    )


def verify_with_gateway(p):
    """Server-side verification. Sandbox reads local state; live asks Paystack directly (never trusts the webhook body)."""
    if p.provider == "sandbox": return {"status": p.gateway_status or "pending", "amount": p.amount}
    try: data = _ps("GET", f"/transaction/verify/{p.reference}", provider=p.provider).get("data") or {}
    except Exception: return {"status": "pending", "amount": 0}
    # "abandoned"/"ongoing"/"pending"/etc. mean the customer has not finished yet (e.g. still has to enter the OTP or approve),
    # so they stay pending; the 15-minute timeout in settle() ends payments that are never completed.
    st = {"success": "success", "failed": "failed", "reversed": "failed"}.get(data.get("status"), "pending")
    reason = str(data.get("gateway_response") or "")[:120]
    if st == "success" and data.get("currency") != "GHS": st, reason = "failed", f"Wrong currency ({data.get('currency')})"
    return {"status": st, "amount": (data.get("amount") or 0) / 100, "reason": reason, "gateway_status": data.get("status")}

def _note_final(db, p, reason, gateway_status=None):
    """Remember why a payment ended, so the customer and the operator can see it instead of a bare 'failed'."""
    k = f"{p.reference}:final"
    if not db.scalar(select(PaymentEvent).where(PaymentEvent.event_key == k)):
        db.add(PaymentEvent(event_key=k, payment_id=p.id, payload={"reason": reason or "", "gateway_status": gateway_status}))
def failure_reason(db, p):
    e = db.scalar(select(PaymentEvent).where(PaymentEvent.event_key == f"{p.reference}:final"))
    return (e.payload or {}).get("reason", "") if e else ""
def settle(db, p, key, payload):
    """Idempotent. Voucher only after gateway-verified success and matching amount."""
    if key:
        if db.scalar(select(PaymentEvent).where(PaymentEvent.event_key == key)):
            return p
        db.add(PaymentEvent(event_key=key, payment_id=p.id, payload=payload))
    if p.status != "pending":
        return p
    g = verify_with_gateway(p)
    if g["status"] == "success":
        if abs(g["amount"] - p.package.price) < 0.001:
            p.status = "success"
            if not db.scalar(select(Voucher).where(Voucher.payment_id == p.id)):
                v = create_voucher(db, p.package, p.customer.phone, p.id)
                provision(db, v)
        else:
            p.status = "failed"; db.add(PaymentEvent(event_key=f"{p.reference}:amount-mismatch", payment_id=p.id, payload={"paid": g["amount"], "expected": p.package.price}))
            _note_final(db, p, "Amount paid did not match the package price")
    elif g["status"] in ("failed", "cancelled"): p.status = g["status"]; _note_final(db, p, g.get("reason"), g.get("gateway_status"))
    elif utcnow() - p.created_at > timedelta(minutes=15): p.status = "timeout"
    return p


def redeem(db, code):
    v = db.scalar(select(Voucher).where(Voucher.code == code.strip().upper()))
    if not v:
        return None, "Invalid voucher"
    now = utcnow()
    if v.expires_at and v.expires_at < now:
        v.status = "expired"
    if v.status not in ("active", "used"):
        return None, f"Voucher is {v.status.replace('_', ' ')}"
    if not v.activated_at:
        v.activated_at = now
        v.expires_at = now + timedelta(minutes=v.package.duration_minutes)
        v.status = "used"
    return v, None
