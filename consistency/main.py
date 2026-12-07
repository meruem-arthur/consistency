import json
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from . import services as S
from .core import *
from .models import *
from . import router_sync as RS


@asynccontextmanager
async def lifespan(_):
    if base_mode() not in ("sandbox", "live"):
        raise RuntimeError(
            f"PAYMENT_MODE must be exactly 'sandbox' or 'live' (got '{env('PAYMENT_MODE')}'). Fix it in the server environment variables and redeploy."
        )
    if router_mode() not in ("simulator", "live", "pull"):
        raise RuntimeError(
            f"MIKROTIK_MODE must be 'simulator', 'live' or 'pull' (got '{env('MIKROTIK_MODE')}'). Fix it in the server environment variables and redeploy."
        )
    if router_mode() == "pull" and len(env("ROUTER_SYNC_TOKEN")) < 24:
        raise RuntimeError(
            "MIKROTIK_MODE=pull needs ROUTER_SYNC_TOKEN: a random secret of at least 24 characters."
        )
    if base_mode() == "live":
        for k in (
            "JWT_SECRET",
            "ADMIN_PASSWORD",
            "PAYSTACK_SECRET_KEY",
            "DATABASE_URL",
        ):
            if not env(k):
                raise RuntimeError(f"{k} must be set in live mode")
    Base.metadata.create_all(engine)
    seed()
    yield


app = FastAPI(title="CONSISTENCY API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=env("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def admin(authorization: str = Header(None)):
    try:
        return read_token((authorization or "").removeprefix("Bearer "))["sub"]
    except Exception:
        raise HTTPException(401, "Not authorised")


def seed():
    db = SessionLocal()
    if not db.scalar(select(Admin)):
        db.add(
            Admin(
                email=env("ADMIN_EMAIL", "admin@consistency.local"),
                password_hash=hash_pw(env("ADMIN_PASSWORD", "change-me")),
            )
        )
    if not db.scalar(select(Package)):
        for n, m, pr in [
            ("Quick Access", 60, 2),
            ("Everyday", 180, 5),
            ("Half Day", 720, 10),
            ("Full Day", 1440, 15),
            ("Weekly Pass", 10080, 50),
        ]:
            db.add(Package(name=n, duration_minutes=m, price=pr))
    db.commit()
    db.close()


class Login(BaseModel):
    email: str
    password: str


@app.post("/api/admin/login")
def login(b: Login, db=Depends(get_db)):
    a = db.scalar(select(Admin).where(Admin.email == b.email))
    if not a or not check_pw(b.password, a.password_hash):
        raise HTTPException(401, "Invalid credentials")
    db.add(AuditLog(actor=a.email, action="login"))
    return {"token": make_token(a.email, a.role)}


class PkgIn(BaseModel):
    name: str
    price: float = Field(gt=0)
    duration_minutes: int = Field(gt=0)
    description: str = ""
    down_kbps: int | None = None
    up_kbps: int | None = None
    max_devices: int = 1
    active: bool = True


@app.get("/api/packages")
def packages(db=Depends(get_db)):
    return db.scalars(select(Package).where(Package.active)).all()


@app.get("/api/admin/packages")
def all_packages(db=Depends(get_db), _=Depends(admin)):
    return db.scalars(select(Package)).all()


@app.post("/api/admin/packages", status_code=201)
def add_pkg(b: PkgIn, db=Depends(get_db), who=Depends(admin)):
    p = Package(**b.model_dump())
    db.add(p)
    db.add(AuditLog(actor=who, action="package.create", detail=b.name))
    db.flush()
    return p


@app.put("/api/admin/packages/{pid}")
def edit_pkg(pid: int, b: PkgIn, db=Depends(get_db), who=Depends(admin)):
    p = db.get(Package, pid)
    if not p:
        raise HTTPException(404)
    for k, v in b.model_dump().items():
        setattr(p, k, v)
    db.add(AuditLog(actor=who, action="package.update", detail=str(pid)))
    return p


@app.delete("/api/admin/packages/{pid}")
def deactivate_pkg(pid: int, db=Depends(get_db), who=Depends(admin)):
    p = db.get(Package, pid)
    if not p:
        raise HTTPException(404)
    p.active = False
    return {"ok": True}


class PayIn(BaseModel):
    package_id: int
    phone: str = Field(pattern=r"^0\d{9}$")
    network: str | None = Field(None, pattern="^(mtn|vod|atl)$")


@app.post("/api/payments/initiate", status_code=201)
def initiate(b: PayIn, db=Depends(get_db)):
    pkg = db.get(Package, b.package_id)
    if not pkg or not pkg.active:
        raise HTTPException(404, "Package unavailable")
    mode = S.get_mode(db)
    live = mode in ("live", "test")
    prov = {"live": "paystack", "test": "paystack_test"}.get(mode, "sandbox")
    if live and not S.paystack_key(prov):
        raise HTTPException(
            503, "Payments are temporarily unavailable. Please try again later."
        )
    net = b.network or S.momo_provider(b.phone)
    if live and not net:
        raise HTTPException(400, "Please choose your Mobile Money network")
    c = db.scalar(select(Customer).where(Customer.phone == b.phone)) or Customer(
        phone=b.phone
    )
    db.add(c)
    db.flush()
    if (
        db.scalar(
            select(func.count())
            .select_from(Payment)
            .where(
                Payment.customer_id == c.id,
                Payment.status == "pending",
                Payment.created_at > utcnow() - dt.timedelta(minutes=10),
            )
        )
        >= 3
    ):
        raise HTTPException(
            429, "Too many pending payments. Please wait a few minutes."
        )
    p = Payment(
        reference="CNS-" + secrets.token_hex(8).upper(),
        customer_id=c.id,
        package_id=pkg.id,
        amount=pkg.price,
        provider=prov,
    )
    db.add(p)
    db.flush()
    out = {
        "reference": p.reference,
        "amount": p.amount,
        "status": p.status,
        "sandbox": not live,
        "state": "pay_offline",
        "message": "Approve the prompt on your phone.",
    }
    if live:
        r = S.paystack_charge(p, b.phone, net)
        if not r["ok"]:
            p.status = "failed"
            db.commit()
            raise HTTPException(502, r["message"])
        out.update(state=r["state"], message=r["message"])
    return out


class Otp(BaseModel):
    otp: str = Field(min_length=3, max_length=10)


@app.post("/api/payments/{ref}/otp")
def submit_otp(ref: str, b: Otp, db=Depends(get_db)):
    p = db.scalar(select(Payment).where(Payment.reference == ref))
    if not p or not p.provider.startswith("paystack") or p.status != "pending":
        raise HTTPException(404)
    r = S.paystack_otp(ref, b.otp.strip(), p.provider)
    return {"ok": r["ok"], "state": r["state"], "message": r["message"]}


@app.post("/api/payments/webhook")
async def webhook(
    req: Request,
    x_signature: str = Header(""),
    x_paystack_signature: str = Header(""),
    db=Depends(get_db),
):
    raw = await req.body()
    live = S.get_mode(db) in ("live", "test")
    if live:
        if not S.valid_paystack_sig(raw, x_paystack_signature):
            raise HTTPException(401, "Bad signature")
        d = json.loads(raw)
        data = d.get("data") or {}
        ref = data.get("reference")
        key = f"{d.get('event')}:{data.get('id', ref)}"
    else:
        if not S.hmac.compare_digest(S.sign(raw), x_signature):
            raise HTTPException(401, "Bad signature")
        d = json.loads(raw)
        ref = d.get("reference")
        key = f"{ref}:{d.get('event_id', d.get('status'))}"
    p = db.scalar(select(Payment).where(Payment.reference == ref))
    if not p:
        if live:
            return {"ignored": True}
        raise HTTPException(404)
    if not live and d.get("status") in ("success", "failed", "cancelled"):
        p.gateway_status = d["status"]
    S.settle(db, p, key, d)
    return {"status": p.status}


@app.post("/api/payments/sandbox/confirm/{ref}")
def sandbox_confirm(ref: str, db=Depends(get_db)):
    """SANDBOX ONLY: stands in for the customer approving the MoMo prompt. Disabled in live mode."""
    if S.get_mode(db) != "sandbox":
        raise HTTPException(
            404, "Sandbox confirm is disabled: the server is not in sandbox mode"
        )
    p = db.scalar(select(Payment).where(Payment.reference == ref))
    if not p:
        raise HTTPException(404, "Payment not found on the server")
    if p.provider != "sandbox":
        raise HTTPException(400, "Not a sandbox payment")
    p.gateway_status = "success"
    S.settle(db, p, f"{ref}:sandbox-confirm", {"sandbox": True})
    return {"status": p.status}


@app.get("/api/payments/{ref}")
def payment_status(ref: str, db=Depends(get_db)):
    p = db.scalar(select(Payment).where(Payment.reference == ref))
    if not p:
        raise HTTPException(404)
    if p.status == "pending" and p.provider.startswith("paystack"):
        S.settle(db, p, None, {})
    v = (
        db.scalar(select(Voucher).where(Voucher.payment_id == p.id))
        if p.status == "success"
        else None
    )
    return {
        "status": p.status,
        "voucher": v.code if v else None,
        "voucher_status": v.status if v else None,
        "reason": S.failure_reason(db, p)
        if p.status in ("failed", "cancelled")
        else "",
    }


class Redeem(BaseModel):
    code: str


@app.post("/api/vouchers/redeem")
def redeem_voucher(b: Redeem, db=Depends(get_db)):
    v, err = S.redeem(db, b.code)
    if err:
        db.commit()
        raise HTTPException(400, err)
    return {
        "ok": True,
        "expires_at": v.expires_at,
        "package": v.package.name,
        "simulated": v.provisioned_simulated,
    }


@app.get("/api/admin/vouchers")
def vouchers(
    status: str | None = None,
    q: str | None = None,
    db=Depends(get_db),
    _=Depends(admin),
):
    s = select(Voucher)
    if status:
        s = s.where(Voucher.status == status)
    if q:
        s = s.where(Voucher.code.contains(q.upper()) | Voucher.phone.contains(q))
    return db.scalars(s.order_by(Voucher.id.desc())).all()


class Gen(BaseModel):
    package_id: int
    count: int = Field(1, ge=1, le=100)


@app.post("/api/admin/vouchers/generate", status_code=201)
def gen(b: Gen, db=Depends(get_db), who=Depends(admin)):
    pkg = db.get(Package, b.package_id)
    if not pkg:
        raise HTTPException(404)
    out = []
    for _ in range(b.count):
        v = S.create_voucher(db, pkg)
        S.provision(db, v)
        out.append(v)
    db.add(
        AuditLog(actor=who, action="voucher.generate", detail=f"{b.count}x{pkg.name}")
    )
    return out


@app.post("/api/admin/vouchers/{vid}/{action}")
def vstate(vid: int, action: str, db=Depends(get_db), who=Depends(admin)):
    if action not in ("revoke", "disable"):
        raise HTTPException(400)
    v = db.get(Voucher, vid)
    if not v:
        raise HTTPException(404)
    v.status = action + "d" if action == "disable" else "revoked"
    try:
        S.get_driver().remove_user(v.code)
    except Exception:
        pass
    db.add(AuditLog(actor=who, action=f"voucher.{action}", detail=v.code))
    return v


@app.get("/api/admin/overview")
def overview(db=Depends(get_db), _=Depends(admin)):
    cnt = lambda m, *w: db.scalar(select(func.count()).select_from(m).where(*w)) or 0
    return {
        "revenue": db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == "success"
            )
        ),
        "payments": {
            s: cnt(Payment, Payment.status == s)
            for s in ("success", "pending", "failed", "cancelled")
        },
        "vouchers": {
            s: cnt(Voucher, Voucher.status == s)
            for s in ("active", "used", "expired", "revoked")
        },
        "payment_mode": S.get_mode(db),
        "router_mode": router_mode(),
    }


# ---- admin reporting & routers ----
from .mikrotik import get_driver as _drv
from collections import defaultdict
import datetime as _dt


@app.get("/api/admin/payments")
def payments(db=Depends(get_db), _=Depends(admin)):
    return [
        {
            "reference": p.reference,
            "phone": p.customer.phone,
            "package": p.package.name,
            "amount": p.amount,
            "provider": p.provider,
            "status": p.status,
            "created_at": p.created_at,
            "deletable": S.deletable(p),
        }
        for p in db.scalars(select(Payment).order_by(Payment.id.desc()).limit(200))
    ]


def _remove_payment(db, p):
    if db.scalar(select(Voucher).where(Voucher.payment_id == p.id)):
        return False
    db.execute(delete(PaymentEvent).where(PaymentEvent.payment_id == p.id))
    db.delete(p)
    return True


@app.delete("/api/admin/payments/{reference}")
def delete_payment(reference: str, db=Depends(get_db), who=Depends(admin)):
    p = db.scalar(select(Payment).where(Payment.reference == reference))
    if not p:
        raise HTTPException(404, "Payment not found")
    if p.status == "success":
        raise HTTPException(409, "Paid transactions can't be removed.")
    if not S.deletable(p):
        raise HTTPException(
            409,
            "This payment is less than 15 minutes old and the customer may still be approving it. Try again later.",
        )
    if not _remove_payment(db, p):
        raise HTTPException(409, "This payment has a voucher and can't be removed.")
    db.add(AuditLog(actor=who, action="payment.delete", detail=reference))
    return {"ok": True}


@app.post("/api/admin/payments/clear-unpaid")
def clear_unpaid(db=Depends(get_db), who=Depends(admin)):
    n = sum(
        1
        for p in db.scalars(select(Payment).where(Payment.status != "success")).all()
        if S.deletable(p) and _remove_payment(db, p)
    )
    db.add(AuditLog(actor=who, action="payment.clear_unpaid", detail=str(n)))
    return {"removed": n}


@app.get("/api/admin/settings")
def get_settings(db=Depends(get_db), _=Depends(admin)):
    return {
        "mode": S.get_mode(db),
        "base_mode": base_mode(),
        "switch_enabled": switch_enabled(),
        "options": S.mode_options(),
    }


class ModeIn(BaseModel):
    mode: str = Field(pattern="^(live|test)$")


@app.put("/api/admin/settings/mode")
def set_mode(b: ModeIn, db=Depends(get_db), who=Depends(admin)):
    if not switch_enabled():
        raise HTTPException(
            403,
            "Mode switching is off. Add ALLOW_MODE_SWITCH=true in the server environment to enable it.",
        )
    o = S.mode_options()[b.mode]
    if not o["available"]:
        raise HTTPException(400, o["problem"])
    s = db.get(AppSetting, "payment_mode")
    if s:
        s.value = b.mode
    else:
        db.add(AppSetting(key="payment_mode", value=b.mode))
    db.add(AuditLog(actor=who, action="settings.mode", detail=b.mode))
    return {"mode": b.mode}


@app.get("/api/admin/analytics")
def analytics(days: int = 7, db=Depends(get_db), _=Depends(admin)):
    today = utcnow().date()
    daily = {today - _dt.timedelta(d): 0.0 for d in range(days - 1, -1, -1)}
    by_pkg = defaultdict(float)
    for p in db.scalars(select(Payment).where(Payment.status == "success")):
        by_pkg[p.package.name] += p.amount
        if p.created_at.date() in daily:
            daily[p.created_at.date()] += p.amount
    return {
        "daily": [{"day": d.strftime("%a"), "revenue": v} for d, v in daily.items()],
        "today": daily.get(today, 0),
        "by_package": [{"name": k, "revenue": v} for k, v in by_pkg.items()],
    }


@app.get("/api/admin/customers")
def customers(db=Depends(get_db), _=Depends(admin)):
    out = []
    for c in db.scalars(select(Customer).order_by(Customer.id.desc())):
        ps = db.scalars(
            select(Payment).where(
                Payment.customer_id == c.id, Payment.status == "success"
            )
        ).all()
        out.append(
            {
                "phone": c.phone,
                "purchases": len(ps),
                "spent": sum(p.amount for p in ps),
                "joined": c.created_at,
            }
        )
    return out


class RouterIn(BaseModel):
    name: str
    host: str = ""


@app.get("/api/admin/routers")
def routers(db=Depends(get_db), _=Depends(admin)):
    ls = RS.last_sync(db) if router_mode() == "pull" else None
    age = int((utcnow() - ls).total_seconds()) if ls else None
    return [
        {
            "id": r.id,
            "name": r.name,
            "host": r.host,
            "mode": router_mode(),
            "age_seconds": age,
        }
        for r in db.scalars(select(Router))
    ]


@app.post("/api/admin/routers", status_code=201)
def add_router(b: RouterIn, db=Depends(get_db), who=Depends(admin)):
    r = Router(name=b.name, host=b.host)
    db.add(r)
    db.add(AuditLog(actor=who, action="router.add", detail=b.name))
    db.flush()
    return {"id": r.id}


@app.post("/api/admin/routers/{rid}/test")
def test_router(rid: int, db=Depends(get_db), _=Depends(admin)):
    if router_mode() == "pull":
        ls = RS.last_sync(db)
        age = int((utcnow() - ls).total_seconds()) if ls else None
        ok = age is not None and age < 120
        return {
            "ok": ok,
            "simulated": False,
            "mode": "pull",
            "age_seconds": age,
            **(
                {}
                if ok
                else {
                    "error": "The router has not checked in during the last 2 minutes"
                    if ls
                    else "The router has not checked in yet. Paste the setup script into the router."
                }
            ),
        }
    try:
        return _drv().test()
    except Exception as e:
        return {"ok": False, "simulated": False, "error": str(e)}


# ---- router-pull sync (used by the MikroTik itself) ----
@app.get("/api/router/sync", response_class=PlainTextResponse)
def router_sync(req: Request, db=Depends(get_db)):
    tok = env("ROUTER_SYNC_TOKEN")
    if router_mode() != "pull" or not tok:
        raise HTTPException(404)
    if not hmac.compare_digest(
        req.headers.get("x-router-token", "").encode(), tok.encode()
    ):
        raise HTTPException(401, "Bad token")
    RS.touch(db)
    return PlainTextResponse(RS.build_script(db))


@app.get("/api/admin/router/setup")
def router_setup(req: Request, db=Depends(get_db), who=Depends(admin)):
    ready = router_mode() == "pull" and len(env("ROUTER_SYNC_TOKEN")) >= 24
    base = env("PUBLIC_URL").strip().rstrip("/") or "https://" + (
        req.headers.get("x-forwarded-host") or req.headers.get("host", "")
    )
    if ready:
        db.add(AuditLog(actor=who, action="router.setup_view", detail=""))
    return {
        "mode": router_mode(),
        "ready": ready,
        "script": RS.setup_script(base) if ready else "",
        "interval_seconds": RS.INTERVAL,
    }
