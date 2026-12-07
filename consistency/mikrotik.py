import httpx

from .core import env


class RouterError(Exception): ...


class SimulatorDriver:
    simulated = True

    def __init__(self):
        self.users = {}

    def create_user(self, code, minutes, pkg):
        self.users[code] = minutes
        return True

    def remove_user(self, code):
        self.users.pop(code, None)

    def test(self):
        return {"ok": True, "simulated": True}


class RouterOSDriver:
    """Real RouterOS v7 REST API (/rest/ip/hotspot/user)."""

    simulated = False

    def __init__(self):
        s = "https" if env("MIKROTIK_USE_SSL", "true") == "true" else "http"
        self.base = f"{s}://{env('MIKROTIK_HOST')}:{env('MIKROTIK_PORT', '443')}/rest"
        self.auth = (env("MIKROTIK_USERNAME"), env("MIKROTIK_PASSWORD"))

    def _req(self, m, path, **kw):
        try:
            r = httpx.request(
                m, self.base + path, auth=self.auth, timeout=8, verify=False, **kw
            )
            r.raise_for_status()
            return r
        except Exception as e:
            raise RouterError(str(e))

    def create_user(self, code, minutes, pkg):
        self._req(
            "PUT",
            "/ip/hotspot/user",
            json={"name": code, "password": code, "limit-uptime": f"{minutes}m"},
        )
        return True

    def remove_user(self, code):
        for u in self._req("GET", "/ip/hotspot/user", params={"name": code}).json():
            self._req("DELETE", f"/ip/hotspot/user/{u['.id']}")

    def test(self):
        self._req("GET", "/system/resource")
        return {"ok": True, "simulated": False}


class PullDriver:
    """Router-pull mode: nothing is pushed. The router fetches /api/router/sync on a schedule and applies vouchers itself."""
    simulated = False
    def create_user(self, code, minutes, pkg): return True
    def remove_user(self, code): return None
    def test(self): return {"ok": True, "simulated": False, "mode": "pull"}

_sim, _pull = SimulatorDriver(), PullDriver()
def get_driver():
    m = env("MIKROTIK_MODE", "simulator").strip().lower()
    return RouterOSDriver() if m == "live" else _pull if m == "pull" else _sim
