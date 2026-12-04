import secrets, hmac, hashlib, json, httpx
from datetime import timedelta
from sqlalchemy import select
from .core import env, utcnow
from .models import *
from .mikrotik import get_driver, RouterError

ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
def new_code(db):
    for _ in range(20):
        c = "CONS-" + "".join(secrets.choice(ALPHA) for _ in range(4)) + "-" + "".join(secrets.choice(ALPHA) for _ in range(4))
        if not db.scalar(select(Voucher).where(Voucher.code == c)): return c
    raise RuntimeError("code generation failed")

def provision(db, v):
    try:
        d = get_driver(); d.create_user(v.code, v.package.duration_minutes, v.package)
        v.provisioned_simulated = d.simulated; v.status = "active"
    except RouterError:
        v.status = "provisioning_failed"
def create_voucher(db, pkg, phone=None, payment_id=None):
    v = Voucher(code=new_code(db), package_id=pkg.id, phone=phone, payment_id=payment_id, package=pkg)
    db.add(v); db.flush(); return v

def sign(body: bytes): return hmac.new(env("WEBHOOK_SECRET", "dev-webhook").encode(), body, hashlib.sha256).hexdigest()

PAYSTACK = "https://api.paystack.co"
def momo_provider(phone):
    p = phone[:3]
    return "mtn" if p in ("024","025","053","054","055","059") else "vod" if p in ("020","050") else "atl" if p in ("026","027","056","057") else None
def _ps(method, path, **kw):
    return httpx.request(method, PAYSTACK + path, headers={"Authorization": "Bearer " + env("PAYSTACK_SECRET_KEY")}, timeout=20, **kw).json()
def _res(d):
    data = d.get("data") or {}
    return {"ok": bool(d.get("status")) and data.get("status") != "failed", "state": data.get("status", "error"),
            "message": data.get("display_text") or d.get("message") or "Approve the prompt on your phone."}
def paystack_charge(p, phone, network):
    try:
        return _res(_ps("POST", "/charge", json={"email": f"{phone}@consistency.wifi", "amount": int(round(p.amount * 100)), "currency": "GHS",
                    "reference": p.reference, "mobile_money": {"phone": phone, "provider": network}}))
    except Exception: return {"ok": False, "state": "error", "message": "Payment service unreachable. Please try again."}
def paystack_otp(ref, otp):
    try: return _res(_ps("POST", "/charge/submit_otp", json={"otp": otp, "reference": ref}))
    except Exception: return {"ok": False, "state": "error", "message": "Payment service unreachable. Please try again."}
def valid_paystack_sig(raw, sig):
    return hmac.compare_digest(hmac.new(env("PAYSTACK_SECRET_KEY").encode(), raw, hashlib.sha512).hexdigest(), sig or "")

def verify_with_gateway(p):
    """Server-side verification. Sandbox reads local state; live asks Paystack directly (never trusts the webhook body)."""
    if env("PAYMENT_MODE", "sandbox") == "sandbox": return {"status": p.gateway_status or "pending", "amount": p.amount}
    try: data = _ps("GET", f"/transaction/verify/{p.reference}").get("data") or {}
    except Exception: return {"status": "pending", "amount": 0}
    st = {"success": "success", "failed": "failed", "abandoned": "failed", "reversed": "failed"}.get(data.get("status"), "pending")
    if st == "success" and data.get("currency") != "GHS": st = "failed"
    return {"status": st, "amount": (data.get("amount") or 0) / 100}

def settle(db, p, key, payload):
    """Idempotent. Voucher only after gateway-verified success and matching amount."""
    if key:
        if db.scalar(select(PaymentEvent).where(PaymentEvent.event_key == key)): return p
        db.add(PaymentEvent(event_key=key, payment_id=p.id, payload=payload))
    if p.status != "pending": return p
    g = verify_with_gateway(p)
    if g["status"] == "success":
        if abs(g["amount"] - p.package.price) < 0.001:
            p.status = "success"
            if not db.scalar(select(Voucher).where(Voucher.payment_id == p.id)):
                v = create_voucher(db, p.package, p.customer.phone, p.id); provision(db, v)
        else:
            p.status = "failed"; db.add(PaymentEvent(event_key=f"{p.reference}:amount-mismatch", payment_id=p.id, payload={"paid": g["amount"], "expected": p.package.price}))
    elif g["status"] in ("failed", "cancelled"): p.status = g["status"]
    elif utcnow() - p.created_at > timedelta(minutes=15): p.status = "timeout"
    return p

def redeem(db, code):
    v = db.scalar(select(Voucher).where(Voucher.code == code.strip().upper()))
    if not v: return None, "Invalid voucher"
    now = utcnow()
    if v.expires_at and v.expires_at < now: v.status = "expired"
    if v.status not in ("active", "used"): return None, f"Voucher is {v.status.replace('_',' ')}"
    if not v.activated_at:
        v.activated_at = now; v.expires_at = now + timedelta(minutes=v.package.duration_minutes); v.status = "used"
    return v, None
