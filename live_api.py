"""Endpoint HTTP untuk rekaman live (Starlette). Dipasang di server.py lewat st.App(routes=...)."""
import json
import os

from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

import db
import live

_HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live_recorder.html")
_NOSTORE = {"Cache-Control": "no-store"}


def _email(request):
    """Email dari token Bearer; None bila token tidak sah atau akun sudah dinonaktifkan."""
    h = request.headers.get("authorization", "")
    email = live.verify_token(h[7:] if h.lower().startswith("bearer ") else "")
    if not email:
        return None
    u = db.get_user(email)
    return email if (u and u["status"] == "active") or (u is None and email == "local") else None


async def recorder(request):
    with open(_HTML, encoding="utf-8") as f:
        return HTMLResponse(f.read(), headers=_NOSTORE)


async def chunk(request):
    email = _email(request)
    if not email:
        return JSONResponse({"error": "unauthorized"}, 401, headers=_NOSTORE)
    q = request.query_params
    try:
        seq, dur = int(q.get("seq", "-1")), float(q.get("dur") or 0)
    except ValueError:
        return JSONResponse({"error": "parameter salah"}, 400)
    data = await request.body()
    code, msg = await run_in_threadpool(live.store_chunk, email, q.get("sid", ""), seq, dur, data,
                                        request.headers.get("content-type"))
    return JSONResponse({"ok": code == 200, "msg": msg}, code, headers=_NOSTORE)


async def stop(request):
    email = _email(request)
    if not email:
        return JSONResponse({"error": "unauthorized"}, 401, headers=_NOSTORE)
    try:
        body = json.loads(await request.body() or b"{}")
        total = int(body.get("total", 0))
    except (ValueError, TypeError):
        return JSONResponse({"error": "body salah"}, 400)
    code, msg = await run_in_threadpool(live.stop_session, email, str(body.get("sid", "")), total,
                                        bool(body.get("final_pass", True)))
    return JSONResponse({"ok": code == 200, "msg": msg}, code, headers=_NOSTORE)


async def status(request):
    email = _email(request)
    if not email:
        return JSONResponse({"error": "unauthorized"}, 401, headers=_NOSTORE)
    view = await run_in_threadpool(live.status_view, email, request.query_params.get("sid", ""))
    if view is None:
        return JSONResponse({"error": "forbidden"}, 403, headers=_NOSTORE)
    return JSONResponse(view, headers=_NOSTORE)


def routes():
    return [Route("/live-api/recorder", recorder), Route("/live-api/chunk", chunk, methods=["POST"]),
            Route("/live-api/stop", stop, methods=["POST"]), Route("/live-api/status", status)]
