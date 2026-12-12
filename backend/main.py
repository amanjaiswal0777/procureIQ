import asyncio
import hmac
import logging
import os
import time
from collections import defaultdict, deque
from decimal import Decimal

from fastapi import FastAPI, Request, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, Response
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from . import auth, domain, policy, decisions, historical
from .agent import chat
from .config import bridge_secret, provider_configured
from .db import rows

app = FastAPI(title="ProcureIQ Python API", docs_url=None, redoc_url=None, openapi_url=None)
attempts = defaultdict(deque)


def encode(value):
    return jsonable_encoder(value, custom_encoder={Decimal: str})


@app.middleware("http")
async def trust_frontend(request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin", "")
        configured = os.getenv("PROCUREIQ_FRONTEND_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000,http://127.0.0.1:8000")
        allowed = {origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()}
        if os.getenv("RENDER_EXTERNAL_URL"):
            allowed.add(os.environ["RENDER_EXTERNAL_URL"].rstrip("/"))
        supplied = request.headers.get("x-procureiq-secret", "")
        trusted = bool(supplied) and hmac.compare_digest(supplied, bridge_secret())
        if not trusted and origin not in allowed:
            return JSONResponse({"detail": "Invalid origin"}, status_code=403)
        if request.headers.get("content-length", "0").isdigit() and int(request.headers.get("content-length", "0")) > 7500000:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/attachments/{attachment_id}")
def download(attachment_id: str, request: Request):
    import base64
    from urllib.parse import quote
    file = domain.attachment(current(request), attachment_id)
    if not file:
        raise HTTPException(404, "Attachment unavailable")
    return Response(base64.b64decode(file["body"]), media_type="application/pdf", headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(file["name"]), "X-Content-Type-Options": "nosniff"})


@app.exception_handler(PermissionError)
async def forbidden(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=403)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    detail = "Check the supplied fields and try again." if isinstance(exc, ValidationError) else str(exc)
    return JSONResponse({"detail": detail[:200]}, status_code=400)


@app.exception_handler(Exception)
async def failure(request, exc):
    logging.error("Backend request failed (%s)", type(exc).__name__)
    return JSONResponse({"detail": "The backend could not complete this request."}, status_code=503)


def current(request):
    a = auth.actor(request.headers.get("cookie"))
    if not a:
        raise HTTPException(401, "Sign in to continue.")
    return a


def limit(key, maximum=15):
    window = attempts[key]
    timestamp = time.monotonic()
    while window and window[0] < timestamp - 60:
        window.popleft()
    if len(window) >= maximum:
        raise HTTPException(429, "Try again in a minute.")
    window.append(timestamp)
    if len(attempts) > 10000:
        for old in list(attempts):
            if not attempts[old] or attempts[old][-1] < timestamp - 60:
                del attempts[old]


@app.get("/health")
def health():
    provider = "configured (unchecked)" if provider_configured() else "deterministic"
    try:
        result = rows("SELECT EXISTS(SELECT 1 FROM policy_chunk LIMIT 1) indexed")[0]
        return dict(web="ok", backend="Python FastAPI", database="ok", index="lexical ready" if result["indexed"] else "empty", provider=provider)
    except Exception:
        return JSONResponse(dict(web="ok", backend="Python FastAPI", database="unavailable", index="unavailable", provider=provider), status_code=503)


class SignIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


@app.post("/auth/sign-in/email")
def signin(value: SignIn, request: Request):
    portal = request.headers.get("x-procureiq-portal")
    if portal not in ("vendor", "procurement"):
        raise HTTPException(400, "Portal required")
    # The gateway supplies this address; callers cannot choose it through JSON.
    limit("login:" + request.headers.get("x-procureiq-client", "local"))
    limit("email:" + value.email.lower(), 8)
    try:
        token = auth.signin(value.email, value.password, portal)
    except PermissionError:
        raise HTTPException(401, "Invalid ID.")
    response = JSONResponse({"ok": True})
    response.set_cookie(auth.COOKIE, token, max_age=604800, httponly=True, samesite="lax", secure=os.getenv("PROCUREIQ_SECURE_COOKIES") == "1", path="/")
    return response


@app.get("/auth/session")
def session(request: Request):
    return auth.actor(request.headers.get("cookie"))


@app.post("/auth/sign-out")
def signout(request: Request):
    auth.signout(request.headers.get("cookie"))
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.COOKIE, path="/")
    return response


@app.post("/auth/register-vendor")
def register(value: dict, request: Request):
    limit("register:" + request.headers.get("x-procureiq-client", "local"), 5)
    domain.register_vendor(value)
    return {"ok": True}


OPERATIONS = {
    "board": domain.board, "rfq": domain.rfq, "lines": domain.lines,
    "createRfq": domain.create_rfq, "updateRfq": domain.update_rfq, "transition": domain.transition, "vendorState": domain.vendor_state,
    "reviewVendor": domain.review_vendor, "draft": domain.draft, "saveDraft": domain.save_draft,
    "submit": domain.submit, "ownQuotes": domain.own_quotes, "attachment": domain.attachment,
    "view": domain.view, "search": policy.search, "evidence": policy.evidence,
    "activeSources": policy.active_sources, "ruleSources": policy.rule_sources,
    "queue": decisions.queue, "runs": decisions.runs, "approve": decisions.approve,
    "award": decisions.award, "getOrder": decisions.get_order, "createOrder": decisions.create_order,
    "historical": historical.historical, "history": historical.history, "matching": historical.matching,
}
# Never accept connection objects, locks or SQL over the API.
ARG_LIMITS = {"board": 1, "rfq": 1, "lines": 2, "createRfq": 2, "updateRfq": 2, "transition": 4,
    "vendorState": 0, "reviewVendor": 2, "draft": 1, "saveDraft": 4, "submit": 2,
    "ownQuotes": 0, "attachment": 1, "view": 2, "search": 4, "evidence": 1,
    "activeSources": 0, "ruleSources": 0, "queue": 1, "runs": 1, "approve": 5,
    "award": 4, "getOrder": 1, "createOrder": 1, "historical": 1, "history": 2, "matching": 0}


class Call(BaseModel):
    args: list = Field(default_factory=list, max_length=5)


@app.post("/api/{operation}")
def operation(operation: str, call: Call, request: Request):
    a = current(request)
    if operation == "quoteTotals":
        if len(call.args) != 2:
            raise HTTPException(400, "Invalid arguments")
        rfq_id, price = call.args
        auth.authorize(a, "vendor")
        price = domain.Quotation.model_validate(price).model_dump(mode="json")
        result = domain.calculate(domain.lines(a, rfq_id), price)
    elif operation == "reviewFacts":
        if not 1 <= len(call.args) <= 2:
            raise HTTPException(400, "Invalid arguments")
        r, bids, computed = policy.review_facts(a, *call.args)
        for bid in bids:
            bid["requiredApprovals"] = policy.approval_band(bid["total"]) if bid["commercial"]["currency"] == "INR" else []
        result = dict(r=r, bids=bids, computed=computed, requirements=domain.lines(a, r["id"]))
    else:
        if operation not in OPERATIONS or len(call.args) > ARG_LIMITS[operation]:
            raise HTTPException(404, "Operation unavailable")
        try:
            result = OPERATIONS[operation](a, *call.args)
        except TypeError:
            raise HTTPException(400, "Invalid arguments")
    return JSONResponse(encode(result))


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=3000)


@app.post("/agent/chat")
async def agent_chat(value: Chat, request: Request):
    a = await run_in_threadpool(current, request)
    auth.authorize(a, "buyer", "approver")
    limit("chat:" + a["id"], 6)
    try:
        async with asyncio.timeout(100):
            return await chat(a, value.message)
    except TimeoutError:
        raise HTTPException(504, "The agent timed out. Try a narrower question.")


@app.get("/{frontend_path:path}")
def frontend(frontend_path: str):
    root = Path(__file__).resolve().parent.parent / "dist"
    candidate = (root / frontend_path).resolve()
    if not candidate.is_relative_to(root.resolve()) or frontend_path.startswith(("api/", "auth/", "agent/")):
        raise HTTPException(404)
    target = candidate if candidate.is_file() else root / "index.html"
    if not target.is_file():
        raise HTTPException(404, "Build the React frontend with npm run build.")
    return FileResponse(target)
