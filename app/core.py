import os, hashlib, hmac, secrets, datetime as dt
import jwt
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import sessionmaker, DeclarativeBase

def env(k, d=""): return os.environ.get(k, d)
_url = env("DATABASE_URL", "sqlite:///./consistency.db").replace("postgres://", "postgresql://", 1)
_sq = _url.startswith("sqlite")
engine = create_engine(_url, **({"connect_args": {"check_same_thread": False}} if _sq else {"poolclass": NullPool, "pool_pre_ping": True}))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
class Base(DeclarativeBase): pass
def utcnow(): return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    return f"{salt}${h}"
def check_pw(pw, stored):
    salt, _ = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt), stored)
def make_token(sub, role):
    return jwt.encode({"sub": sub, "role": role, "exp": utcnow() + dt.timedelta(hours=8)}, env("JWT_SECRET", "dev-secret"), algorithm="HS256")
def read_token(t): return jwt.decode(t, env("JWT_SECRET", "dev-secret"), algorithms=["HS256"])
