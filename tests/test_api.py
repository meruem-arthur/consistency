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
