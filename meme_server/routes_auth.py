"""Accounts, sessions and API keys."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from .auth import Auth
from .db import Forbidden, Invalid, NotFound
from .deps import COOKIE, bearer, current, need_full
from .guard import is_https, set_session_cookie

router = APIRouter(prefix="/api/v1", tags=["Account"])


class RegisterIn(BaseModel):
    email: str
    password: str
    name: str = ""


class LoginIn(BaseModel):
    email: str
    password: str


class MePatch(BaseModel):
    name: str | None = None
    password: str | None = None
    current_password: str | None = None


class KeyIn(BaseModel):
    name: str = ""
    scope: Literal["full", "read"] = "full"


def _auth(request: Request) -> Auth:
    return request.app.state.auth


def _session(request: Request, response: Response, user: dict[str, Any]) -> dict[str, Any]:
    label = request.headers.get("user-agent", "")[:60]
    raw, _ = _auth(request).issue(user["id"], "session", label)
    set_session_cookie(response, raw, is_https(request))
    return {"token": raw, "user": Auth.user_out(user)}


@router.get("/auth/state")
def auth_state(request: Request) -> dict[str, bool]:
    a = _auth(request)
    return {
        "has_owner": a.has_owner(),
        "registration_open": a.registration_open(),
        "signed_in": a.check(bearer(request) or request.cookies.get(COOKIE)) is not None,
    }


@router.post("/auth/register")
def register(body: RegisterIn, request: Request, response: Response) -> dict[str, Any]:
    return _session(request, response, _auth(request).register(body.email, body.password, body.name))


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response) -> dict[str, Any]:
    ip = request.client.host if request.client else ""
    return _session(request, response, _auth(request).login(body.email, body.password, ip))


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    c = current(request)
    if not c.is_key:
        _auth(request).revoke(c.uid, c.token["id"], "session")
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/logout-all")
def logout_all(request: Request, response: Response) -> dict[str, bool]:
    _auth(request).revoke_all(need_full(request).uid)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def get_me(request: Request) -> dict[str, Any]:
    return Auth.user_out(current(request).user)


@router.patch("/me")
def patch_me(body: MePatch, request: Request) -> dict[str, Any]:
    c = need_full(request)
    a = _auth(request)
    if body.password is not None:
        if c.is_key:
            raise Forbidden("Sign in with your password to change it.")
        if not body.current_password:
            raise Invalid("Enter your current password.")
        a.change_password(c.uid, body.current_password, body.password, c.token["id"])
    if body.name is not None:
        a.rename(c.uid, body.name)
    return Auth.user_out(a.get_user(c.uid))


@router.get("/keys")
def list_keys(request: Request) -> list[dict[str, Any]]:
    return [Auth.key_out(t) for t in _auth(request).keys(current(request).uid)]


@router.post("/keys")
def create_key(body: KeyIn, request: Request) -> dict[str, Any]:
    raw, row = _auth(request).issue(need_full(request).uid, "key", body.name, body.scope)
    return {"key": Auth.key_out(row), "token": raw}


@router.delete("/keys/{key_id}")
def delete_key(key_id: int, request: Request) -> dict[str, bool]:
    if not _auth(request).revoke(need_full(request).uid, key_id, "key"):
        raise NotFound("No such key.")
    return {"ok": True}
