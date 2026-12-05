import os, json
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
if os.path.exists("test.db"): os.remove("test.db")
import pytest
from fastapi.testclient import TestClient
from consistency.main import app
from consistency import services as S, mikrotik
from consistency.core import SessionLocal, utcnow
from consistency.models import Voucher
from datetime import timedelta

@pytest.fixture(scope="module")
def c():
    with TestClient(app) as c: yield c
@pytest.fixture(scope="module")
def H(c):
    t = c.post("/api/admin/login", json={"email": "admin@consistency.local", "password": "change-me"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}
def buy(c, pid=1):
    return c.post("/api/payments/initiate", json={"package_id": pid, "phone": "0241234567"}).json()

def test_login_and_unauthorised(c, H):
    assert c.post("/api/admin/login", json={"email": "admin@consistency.local", "password": "x"}).status_code == 401
    assert c.get("/api/admin/vouchers").status_code == 401
    assert c.get("/api/admin/overview", headers=H).status_code == 200
def test_package_crud(c, H):
    assert len(c.get("/api/packages").json()) == 5
    r = c.post("/api/admin/packages", headers=H, json={"name": "T", "price": 3, "duration_minutes": 30}); assert r.status_code == 201
    pid = r.json()["id"]
    assert c.put(f"/api/admin/packages/{pid}", headers=H, json={"name": "T", "price": 4, "duration_minutes": 30}).json()["price"] == 4
    c.delete(f"/api/admin/packages/{pid}", headers=H)
    assert all(p["id"] != pid for p in c.get("/api/packages").json())
def test_no_voucher_without_payment(c):
    p = buy(c); assert c.get(f"/api/payments/{p['reference']}").json()["voucher"] is None
def test_forged_webhook_rejected(c):
    p = buy(c); body = json.dumps({"reference": p["reference"], "status": "success"}).encode()
    assert c.post("/api/payments/webhook", content=body, headers={"X-Signature": "bad"}).status_code == 401
    assert c.get(f"/api/payments/{p['reference']}").json()["status"] == "pending"
def test_purchase_flow_and_duplicate_webhook(c):
    p = buy(c); ref = p["reference"]
    body = json.dumps({"reference": ref, "status": "success", "event_id": "e1"}).encode()
    h = {"X-Signature": S.sign(body)}
    r1 = c.post("/api/payments/webhook", content=body, headers=h); r2 = c.post("/api/payments/webhook", content=body, headers=h)
    assert r1.json()["status"] == r2.json()["status"] == "success"
    s = c.get(f"/api/payments/{ref}").json(); assert s["voucher"].startswith("CONS-")
    c.post(f"/api/payments/sandbox/confirm/{ref}")
    with SessionLocal() as db: assert db.query(Voucher).filter(Voucher.code == s['voucher']).count() == 1
    r = c.post("/api/vouchers/redeem", json={"code": s["voucher"]}); assert r.status_code == 200 and r.json()["simulated"] is True
def test_unique_vouchers(c, H):
    codes = [v["code"] for v in c.post("/api/admin/vouchers/generate", headers=H, json={"package_id": 1, "count": 50}).json()]
    assert len(set(codes)) == 50
def test_revoke_and_expiry(c, H):
    v = c.post("/api/admin/vouchers/generate", headers=H, json={"package_id": 1}).json()[0]
    c.post(f"/api/admin/vouchers/{v['id']}/revoke", headers=H)
    assert c.post("/api/vouchers/redeem", json={"code": v["code"]}).status_code == 400
    v2 = c.post("/api/admin/vouchers/generate", headers=H, json={"package_id": 1}).json()[0]
    c.post("/api/vouchers/redeem", json={"code": v2["code"]})
    with SessionLocal() as db:
        x = db.get(Voucher, v2["id"]); x.expires_at = utcnow() - timedelta(minutes=1); db.commit()
    assert c.post("/api/vouchers/redeem", json={"code": v2["code"]}).status_code == 400
def test_router_failure_marks_provisioning_failed(c, H, monkeypatch):
    class Bad(mikrotik.SimulatorDriver):
        def create_user(self, *a): raise mikrotik.RouterError("down")
    monkeypatch.setattr(S, "get_driver", lambda: Bad())
    v = c.post("/api/admin/vouchers/generate", headers=H, json={"package_id": 1}).json()[0]
    assert v["status"] == "provisioning_failed"
def test_simulator_is_labelled():
    assert mikrotik.SimulatorDriver().test()["simulated"] is True
def test_reporting_endpoints(c, H):
    assert len(c.get("/api/admin/analytics", headers=H).json()["daily"]) == 7
    assert c.get("/api/admin/payments", headers=H).status_code == 200 and c.get("/api/admin/customers", headers=H).status_code == 200
    rid = c.post("/api/admin/routers", headers=H, json={"name": "Main"}).json()["id"]
    assert c.post(f"/api/admin/routers/{rid}/test", headers=H).json()["simulated"] is True
    assert c.get("/api/admin/analytics").status_code == 401

def test_live_paystack_flow(c, monkeypatch):
    import hmac, hashlib
    monkeypatch.setenv("PAYMENT_MODE", "live"); monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(S, "paystack_charge", lambda p, ph, net: {"ok": True, "state": "pay_offline", "message": "Approve"})
    sig = lambda b: hmac.new(b"sk_test_x", b, hashlib.sha512).hexdigest()
    def start(): return c.post("/api/payments/initiate", json={"package_id": 1, "phone": "0551234567"}).json()
    p = start(); assert p["sandbox"] is False
    body = json.dumps({"event": "charge.success", "data": {"reference": p["reference"], "id": 1}}).encode()
    assert c.post("/api/payments/webhook", content=body, headers={"x-paystack-signature": "bad"}).status_code == 401
    monkeypatch.setattr(S, "_ps", lambda *a, **k: {"status": True, "data": {"status": "success", "amount": 100, "currency": "GHS"}})  # underpaid
    c.post("/api/payments/webhook", content=body, headers={"x-paystack-signature": sig(body)})
    s = c.get(f"/api/payments/{p['reference']}").json(); assert s["status"] == "failed" and s["voucher"] is None
    p2 = start()
    b2 = json.dumps({"event": "charge.success", "data": {"reference": p2["reference"], "id": 2}}).encode()
    monkeypatch.setattr(S, "_ps", lambda *a, **k: {"status": True, "data": {"status": "success", "amount": 200, "currency": "GHS"}})
    for _ in range(2): c.post("/api/payments/webhook", content=b2, headers={"x-paystack-signature": sig(b2)})
    assert c.get(f"/api/payments/{p2['reference']}").json()["voucher"].startswith("CONS-")
def test_momo_network_detection():
    assert [S.momo_provider(x) for x in ("0241234567", "0201234567", "0261234567", "0301234567")] == ["mtn", "vod", "atl", None]

def test_db_url_cleaner():
    from consistency.core import clean_db_url
    tail = "u:p@ep-x-pooler.neon.tech/db?sslmode=require"; want = "postgresql+psycopg2://" + tail
    for raw in (f"postgresql://{tail}", f"psql 'postgresql://{tail}'", f'"postgres://{tail}"', f"postgresql+psycopg://{tail}", want):
        assert clean_db_url(raw) == want
    assert clean_db_url("").startswith("sqlite")
    from sqlalchemy import create_engine; create_engine(want)  # driver import must succeed

# ---- payment removal, mode switch, startup safeguard ----
import itertools
_ph = itertools.count(1000000)
def buy_new(c):  # fresh phone number each time so the 3-pending-per-phone limit never interferes
    return c.post("/api/payments/initiate", json={"package_id": 1, "phone": f"024{next(_ph)}"}).json()

def test_remove_pending_but_never_paid(c, H):
    p = buy_new(c); ref = p["reference"]
    listed = {x["reference"]: x for x in c.get("/api/admin/payments", headers=H).json()}
    assert listed[ref]["deletable"] is True
    assert c.delete(f"/api/admin/payments/{ref}").status_code == 401
    assert c.delete(f"/api/admin/payments/{ref}", headers=H).status_code == 200
    assert c.get(f"/api/payments/{ref}").status_code == 404
    paid = buy_new(c); c.post(f"/api/payments/sandbox/confirm/{paid['reference']}")
    assert c.get(f"/api/payments/{paid['reference']}").json()["voucher"]
    r = c.delete(f"/api/admin/payments/{paid['reference']}", headers=H)
    assert r.status_code == 409 and "Paid" in r.json()["detail"]
    assert c.get(f"/api/payments/{paid['reference']}").json()["status"] == "success"

def test_clear_unpaid_keeps_paid(c, H):
    paid = buy_new(c); c.post(f"/api/payments/sandbox/confirm/{paid['reference']}")
    open_refs = [buy_new(c)["reference"] for _ in range(2)]
    assert c.post("/api/admin/payments/clear-unpaid").status_code == 401
    assert c.post("/api/admin/payments/clear-unpaid", headers=H).json()["removed"] >= 2
    assert all(c.get(f"/api/payments/{r}").status_code == 404 for r in open_refs)
    assert c.get(f"/api/payments/{paid['reference']}").json()["status"] == "success"

def test_bad_payment_mode_stops_startup(monkeypatch):
    for bad in ("test", "testing allowed", "Live ", "sandbox-ish"):
        monkeypatch.setenv("PAYMENT_MODE", bad)
        if bad.strip().lower() == "live": continue  # case/space-insensitive 'live' is valid (then needs live env vars)
        with pytest.raises(RuntimeError, match="PAYMENT_MODE"):
            with TestClient(app): pass

def test_test_provider_never_uses_a_live_key(monkeypatch):
    monkeypatch.delenv("PAYSTACK_TEST_SECRET_KEY", raising=False)
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_live_real")
    assert S.paystack_key("paystack_test") == "" and S.paystack_key("paystack") == "sk_live_real"
    monkeypatch.setenv("PAYSTACK_TEST_SECRET_KEY", "sk_live_oops"); assert S.paystack_key("paystack_test") == ""
    monkeypatch.setenv("PAYSTACK_TEST_SECRET_KEY", "sk_test_ok"); assert S.paystack_key("paystack_test") == "sk_test_ok"

def test_mode_switch(c, H, monkeypatch):
    from consistency.models import AppSetting
    try:
        assert c.get("/api/admin/settings").status_code == 401
        s = c.get("/api/admin/settings", headers=H).json(); assert s["mode"] == "sandbox" and s["switch_enabled"] is False
        assert c.put("/api/admin/settings/mode", headers=H, json={"mode": "test"}).status_code == 403   # switch off
        monkeypatch.setenv("ALLOW_MODE_SWITCH", "true")
        assert c.put("/api/admin/settings/mode", headers=H, json={"mode": "sandbox"}).status_code == 422  # can't pick sandbox
        assert c.put("/api/admin/settings/mode", headers=H, json={"mode": "test"}).status_code == 400    # no test key yet
        monkeypatch.setenv("PAYSTACK_TEST_SECRET_KEY", "sk_test_abc")
        assert c.put("/api/admin/settings/mode", headers=H, json={"mode": "test"}).status_code == 200
        assert c.get("/api/admin/settings", headers=H).json()["mode"] == "test"
        monkeypatch.setattr(S, "paystack_charge", lambda p, ph, net: {"ok": True, "state": "pay_offline", "message": "Approve"})
        p = buy_new(c); assert p["sandbox"] is False                      # real Paystack flow, no free-voucher button
        assert c.post(f"/api/payments/sandbox/confirm/{p['reference']}").status_code == 404
        assert c.delete(f"/api/admin/payments/{p['reference']}", headers=H).status_code == 409   # fresh gateway payment is protected
        assert c.put("/api/admin/settings/mode", headers=H, json={"mode": "live"}).status_code == 400  # no live key/secrets
        monkeypatch.delenv("ALLOW_MODE_SWITCH")                        # switch off again -> falls back to PAYMENT_MODE
        assert c.get("/api/admin/settings", headers=H).json()["mode"] == "sandbox"
    finally:
        with SessionLocal() as db:
            row = db.get(AppSetting, "payment_mode")
            if row: db.delete(row); db.commit()

def test_paystack_customer_email_is_valid(monkeypatch):
    import re
    seen = {}
    monkeypatch.setattr(S, "_ps", lambda m, path, provider="paystack", **kw: seen.update(kw["json"]) or {"status": True, "data": {"status": "pay_offline"}})
    class P: amount = 15; reference = "CNS-X"; provider = "paystack_test"
    for env_domain in ("", "https://shop.example.org/"):
        monkeypatch.setenv("PAYSTACK_EMAIL_DOMAIN", env_domain); monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
        S.paystack_charge(P, "0244139665", "mtn")
        assert re.fullmatch(r"0244139665@[a-z0-9.-]+\.[a-z]{2,}", seen["email"]), seen["email"]
    assert seen["email"] == "0244139665@shop.example.org" and ".wifi" not in seen["email"]

def test_unfinished_paystack_payment_is_not_marked_failed(c, H, monkeypatch):
    """Paystack reports 'abandoned' while the customer still has to enter the OTP / approve: must stay pending, then settle on success."""
    monkeypatch.setenv("PAYMENT_MODE", "live"); monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(S, "paystack_charge", lambda p, ph, net: {"ok": True, "state": "send_otp", "message": "Enter OTP"})
    r = buy_new(c); ref = r["reference"]; assert r["state"] == "send_otp"
    pkg_price = c.get("/api/packages").json()[0]["price"]
    for waiting in ("abandoned", "ongoing", "pending", "processing"):
        monkeypatch.setattr(S, "_ps", lambda m, path, provider="paystack", w=waiting, **kw: {"status": True, "data": {"status": w, "currency": "GHS", "amount": 0}})
        s = c.get(f"/api/payments/{ref}").json(); assert s["status"] == "pending" and s["voucher"] is None, (waiting, s)
    monkeypatch.setattr(S, "_ps", lambda m, path, provider="paystack", **kw: {"status": True, "data": {"status": "success", "currency": "GHS", "amount": int(round(pkg_price * 100))}})
    s = c.get(f"/api/payments/{ref}").json(); assert s["status"] == "success" and s["voucher"]
    # a genuine failure is still final
    r2 = buy_new(c); monkeypatch.setattr(S, "_ps", lambda m, path, provider="paystack", **kw: {"status": True, "data": {"status": "failed", "currency": "GHS", "amount": 0}})
    assert c.get(f"/api/payments/{r2['reference']}").json()["status"] == "failed"

def test_failure_reason_is_recorded_and_returned(c, monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "live"); monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(S, "paystack_charge", lambda p, ph, net: {"ok": True, "state": "pay_offline", "message": "Approve"})
    ref = buy_new(c)["reference"]
    monkeypatch.setattr(S, "_ps", lambda m, path, provider="paystack", **kw: {"status": True, "data": {"status": "failed", "gateway_response": "Insufficient funds", "currency": "GHS", "amount": 0}})
    s = c.get(f"/api/payments/{ref}").json(); assert s["status"] == "failed" and s["reason"] == "Insufficient funds"
    assert c.get(f"/api/payments/{ref}").json()["reason"] == "Insufficient funds"   # stable on later checks

def test_wrong_otp_lets_the_customer_retry(c, monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "live"); monkeypatch.setenv("PAYSTACK_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(S, "paystack_charge", lambda p, ph, net: {"ok": True, "state": "send_otp", "message": "Enter the code"})
    ref = buy_new(c)["reference"]
    sent = []
    def fake_otp(r, otp, provider="paystack"):
        sent.append(otp)
        return {"ok": False, "state": "error", "message": "Invalid OTP"} if otp != "123456" else {"ok": True, "state": "pay_offline", "message": "Approve"}
    monkeypatch.setattr(S, "paystack_otp", fake_otp)
    bad = c.post(f"/api/payments/{ref}/otp", json={"otp": "000000"}).json(); assert bad["ok"] is False and bad["message"] == "Invalid OTP"
    good = c.post(f"/api/payments/{ref}/otp", json={"otp": " 123456 "}).json(); assert good["ok"] is True and sent[-1] == "123456"
