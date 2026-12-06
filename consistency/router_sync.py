"""Router-pull mode: the MikroTik fetches /api/router/sync on a schedule and imports the script we return.

Because the router RUNS what we send, every value that goes into the script is validated first:
codes must match the voucher format exactly, the profile name is restricted to a safe charset, and the
uptime is built from an integer. Nothing a customer or admin typed is ever copied into the script.
"""
import re
from datetime import timedelta
from sqlalchemy import select
from .core import env, utcnow
from .models import Voucher, AppSetting

CODE_RE = re.compile(r"^CONS-[A-Z2-9]{4}-[A-Z2-9]{4}$")
PROFILE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
TAG = "consistency"          # users we create are tagged so we never touch the owner's own hotspot users
INTERVAL = 30               # seconds between router check-ins (see setup_script)
MAX_LINES = 500

def uptime(minutes):
    """Minutes -> RouterOS time, e.g. 1440 -> 1d, 90 -> 1h30m."""
    d, rem = divmod(max(1, int(minutes)), 1440); h, m = divmod(rem, 60)
    return "".join(f"{n}{u}" for n, u in ((d, "d"), (h, "h"), (m, "m")) if n)

def profile():
    p = env("ROUTER_HOTSPOT_PROFILE", "default").strip()
    return p if PROFILE_RE.fullmatch(p) else "default"

def build_script(db, now=None):
    now = now or utcnow(); prof = profile()
    live = db.scalars(select(Voucher).where(Voucher.status.in_(("active", "used"))).order_by(Voucher.id)).all()
    add = [v for v in live if (v.expires_at is None or v.expires_at > now) and CODE_RE.fullmatch(v.code or "")]
    recent_end = now - timedelta(days=7)
    gone = [v for v in live if v.expires_at and recent_end < v.expires_at <= now]
    gone += db.scalars(select(Voucher).where(Voucher.status.in_(("revoked", "disabled", "expired")),
                                             Voucher.created_at > now - timedelta(days=60)).order_by(Voucher.id.desc()).limit(MAX_LINES)).all()
    gone = [v for v in {v.id: v for v in gone}.values() if CODE_RE.fullmatch(v.code or "")][:MAX_LINES]
    lines = ["# consistency router sync", f':log info "consistency sync: {len(add)} add, {len(gone)} remove"']
    for v in gone:
        lines.append(f':do {{/ip hotspot active remove [find where user="{v.code}"]; /ip hotspot user remove [find where name="{v.code}" comment="{TAG}"]}} on-error={{}}')
    for v in add:
        lines.append(f':do {{:if ([:len [/ip hotspot user find where name="{v.code}"]]=0) do={{/ip hotspot user add name="{v.code}" password="{v.code}" '
                     f'profile="{prof}" limit-uptime={uptime(v.package.duration_minutes)} comment="{TAG}"}}}} on-error={{}}')
    return "\n".join(lines) + "\n"

def touch(db):
    s = db.get(AppSetting, "router_last_sync"); now = utcnow().isoformat()
    if s: s.value = now
    else: db.add(AppSetting(key="router_last_sync", value=now))

def last_sync(db):
    s = db.get(AppSetting, "router_last_sync")
    try: return __import__("datetime").datetime.fromisoformat(s.value) if s and s.value else None
    except ValueError: return None

def setup_script(base_url):
    """Commands the operator pastes once into the MikroTik terminal. No $variables, so nothing is expanded while pasting."""
    t = env("ROUTER_SYNC_TOKEN")
    return f'''/system script
add name=consistency-sync policy=ftp,read,write,policy,test source={{
:do {{
/tool fetch url="{base_url}/api/router/sync" http-header-field="X-Router-Token: {t}" check-certificate=yes dst-path=consistency-sync.rsc
:delay 2s
/import file-name=consistency-sync.rsc
:do {{/file remove consistency-sync.rsc}} on-error={{}}
}} on-error={{ :log warning "consistency sync failed" }}
}}
/system scheduler
add name=consistency-sync interval={INTERVAL}s on-event=consistency-sync policy=ftp,read,write,policy,test
'''
