try:
    from consistency.main import app  # Vercel entrypoint
except (
    Exception
) as _e:  # TEMPORARY diagnostics: shows why the app failed to start (secrets redacted)
    import os, sys, traceback, importlib

    _msg = (
        "CONSISTENCY failed to start\n\n"
        + "".join(traceback.format_exception_only(type(_e), _e))
        + "\n"
        + "".join(traceback.format_tb(_e.__traceback__)[-4:])
    )
    _msg += f"\nPython {sys.version.split()[0]}\n"
    for _m in ("fastapi", "sqlalchemy", "psycopg2", "httpx", "jwt", "pydantic"):
        try:
            importlib.import_module(_m)
            _msg += f"{_m}: ok\n"
        except Exception as _x:
            _msg += f"{_m}: MISSING ({_x})\n"
    for _k, _v in os.environ.items():
        if len(_v) >= 6 and any(
            t in _k for t in ("PASSWORD", "SECRET", "KEY", "DATABASE", "TOKEN")
        ):
            _msg = _msg.replace(_v, "***")

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [(b"content-type", b"text/plain; charset=utf-8")],
            }
        )
        await send({"type": "http.response.body", "body": _msg.encode()})
