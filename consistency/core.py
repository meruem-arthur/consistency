import datetime as dt
import hashlib
import hmac
import os
import re
import secrets

import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool


def env(k, d=""):
    return os.environ.get(k, d)


def base_mode():
    return env("PAYMENT_MODE", "sandbox").strip().lower()


def router_mode():
    return env("MIKROTIK_MODE", "simulator").strip().lower()


def switch_enabled():
    return env("ALLOW_MODE_SWITCH").strip().lower() in ("1", "true", "yes")


def clean_db_url(u):
    """Tolerate pasted values like psql '...' and force the psycopg2 driver (newer SQLAlchemy defaults to psycopg3)."""
    m = re.search(r"postgres(?:ql)?(?:\+\w+)?://([^\s'\"]+)", u or "")
    if m:
        return "postgresql+psycopg2://" + m.group(1)
    return (u or "").strip() or "sqlite:///./consistency.db"


_url = clean_db_url(env("DATABASE_URL"))
_sq = _url.startswith("sqlite")
engine = create_engine(
    _url,
    **(
        {"connect_args": {"check_same_thread": False}}
        if _sq
        else {"poolclass": NullPool, "pool_pre_ping": True}
    ),
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def utcnow():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    return f"{salt}${h}"


def check_pw(pw, stored):
    salt, _ = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt), stored)


def make_token(sub, role):
    return jwt.encode(
        {"sub": sub, "role": role, "exp": utcnow() + dt.timedelta(hours=8)},
        env("JWT_SECRET", "dev-secret"),
        algorithm="HS256",
    )


def read_token(t):
    return jwt.decode(t, env("JWT_SECRET", "dev-secret"), algorithms=["HS256"])
