"""Sign-up, login, recovery, API tokens and deleting an account."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import Connection, delete, func, insert, select, update

from unsum import db, guard, security
from unsum import tables as t

COOKIE = "unsum_session"
MAX_TOKENS = 10
NEW_ACCOUNTS_A_DAY = 200
NEW_ACCOUNTS_A_DAY_FROM_ONE_PLACE = 20

router = APIRouter()
Conn = Annotated[Connection, Depends(db.connection)]


def _email(value: str) -> str:
    cleaned = value.strip().lower()
    name, at, domain = cleaned.partition("@")
    if not (name and at and "." in domain and " " not in cleaned) or domain.startswith(".") or domain.endswith("."):
        raise ValueError("Enter a full email address, like name@example.com")
    return cleaned


Email = Annotated[str, Field(max_length=254), AfterValidator(_email)]
NewPassword = Annotated[str, Field(min_length=10, max_length=200)]
Password = Annotated[str, Field(max_length=200)]


class Login(BaseModel):
    email: Email
    password: Password


class SignUp(BaseModel):
    email: Email
    password: NewPassword


class Recover(BaseModel):
    email: Email
    code: Annotated[str, Field(max_length=60)]
    password: NewPassword


class ChangePassword(BaseModel):
    current: Password
    password: NewPassword


class Confirm(BaseModel):
    password: Password


class NewToken(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60)]


# ---- who is asking ----


def signed_in(request: Request, conn: Conn) -> Any:
    """The person behind the session cookie. Needed for anything that writes."""
    token = request.cookies.get(COOKIE)
    if token:
        live = (t.sessions.c.token_hash == security.digest(token)) & (t.sessions.c.expires_at > security.now())
        found = conn.execute(select(t.users).join(t.sessions, t.sessions.c.user_id == t.users.c.id).where(live)).first()
        if found:
            return found
    raise HTTPException(401, "Log in to continue")


def reader(request: Request, conn: Conn) -> Any:
    """A session, or an API token. Tokens can only read."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return signed_in(request, conn)
    mine = t.api_tokens.c.token_hash == security.digest(token.strip())
    found = conn.execute(select(t.users).join(t.api_tokens, t.api_tokens.c.user_id == t.users.c.id).where(mine)).first()
    if found is None:
        raise HTTPException(401, "That API token is not valid")
    conn.execute(update(t.api_tokens).where(mine).values(used_at=security.now()))
    return found


User = Annotated[Any, Depends(signed_in)]


def _start_session(request: Request, response: Response, conn: Connection, user_id: int) -> None:
    token = security.new_token()
    lasts = timedelta(days=security.SESSION_DAYS)
    conn.execute(delete(t.sessions).where(t.sessions.c.expires_at < security.now()))
    conn.execute(
        insert(t.sessions).values(token_hash=security.digest(token), user_id=user_id, expires_at=security.now() + lasts)
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lasts.total_seconds()),
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def _refused(status: int, message: str) -> JSONResponse:
    """Returned rather than raised, so the failed attempt recorded in this request is kept."""
    return JSONResponse({"detail": message}, status)


def _visitor(request: Request) -> str:
    return guard.visitor(request.scope, request.app.state.settings.visitor_header)


def _check_password(conn: Connection, user: Any, given: str) -> bool | None:
    """For someone already logged in. None when they have guessed too often."""
    key = f"confirm:{user.id}"
    if security.too_many_attempts(conn, key):
        return None
    if security.password_matches(user.password_hash, given):
        return True
    security.record_attempt(conn, key)
    return False


def _not_confirmed(answer: bool | None, message: str) -> JSONResponse:
    return _refused(429, "Too many attempts. Try again in 15 minutes") if answer is None else _refused(403, message)


# ---- routes ----


@router.post("/signup", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response, conn: Conn) -> Any:
    key = f"signup:{_visitor(request)}"
    if security.too_many_attempts(conn, key):
        return _refused(429, "Too many sign-ups from here. Try again in 15 minutes")
    security.record_attempt(conn, key)
    if conn.scalar(select(t.users.c.id).where(t.users.c.email == body.email)) is not None:
        return _refused(409, "There is already an account with that email. Log in instead")
    here = (f"new-account:{_visitor(request)}", NEW_ACCOUNTS_A_DAY_FROM_ONE_PLACE, security.DAY)
    if not security.within(conn, here, ("new-account", NEW_ACCOUNTS_A_DAY, security.DAY)):
        return _refused(429, "No more accounts can be made today. The sample portfolio is open to everyone")
    code = security.new_recovery_code()
    user_id = conn.execute(
        insert(t.users).values(
            email=body.email,
            password_hash=security.hash_password(body.password),
            recovery_hash=security.hash_password(security.plain_code(code)),
            created_at=security.now(),
        )
    ).inserted_primary_key[0]
    _start_session(request, response, conn, user_id)
    return {"email": body.email, "recovery_code": code}


@router.post("/login")
def log_in(body: Login, request: Request, response: Response, conn: Conn) -> Any:
    keys = (f"login:{body.email}", f"login-from:{_visitor(request)}")
    if any(security.too_many_attempts(conn, k) for k in keys):
        return _refused(429, "Too many attempts. Try again in 15 minutes")
    user = conn.execute(select(t.users).where(t.users.c.email == body.email)).first()
    if not security.password_matches(user.password_hash if user else None, body.password):
        for k in keys:
            security.record_attempt(conn, k)
        return _refused(401, "That email and password do not match an account")
    _start_session(request, response, conn, user.id)
    return {"email": user.email}


@router.post("/recover")
def recover(body: Recover, request: Request, response: Response, conn: Conn) -> Any:
    """Sets a new password with the code given at sign-up. The code is replaced, and every session and token ends,
    because whoever got in may have made a token for themselves."""
    keys = (f"recover:{body.email}", f"recover-from:{_visitor(request)}")
    if any(security.too_many_attempts(conn, k) for k in keys):
        return _refused(429, "Too many attempts. Try again in 15 minutes")
    user = conn.execute(select(t.users).where(t.users.c.email == body.email)).first()
    if not security.password_matches(user.recovery_hash if user else None, security.plain_code(body.code)):
        for k in keys:
            security.record_attempt(conn, k)
        return _refused(401, "That email and recovery code do not match an account")
    code = security.new_recovery_code()
    conn.execute(
        update(t.users)
        .where(t.users.c.id == user.id)
        .values(
            password_hash=security.hash_password(body.password),
            recovery_hash=security.hash_password(security.plain_code(code)),
        )
    )
    conn.execute(delete(t.sessions).where(t.sessions.c.user_id == user.id))
    conn.execute(delete(t.api_tokens).where(t.api_tokens.c.user_id == user.id))
    _start_session(request, response, conn, user.id)
    return {"email": user.email, "recovery_code": code}


@router.post("/logout", status_code=204)
def log_out(request: Request, conn: Conn) -> Response:
    if token := request.cookies.get(COOKIE):
        conn.execute(delete(t.sessions).where(t.sessions.c.token_hash == security.digest(token)))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/me")
def me(user: User) -> dict[str, Any]:
    return {
        "email": user.email,
        "default_volatility": user.default_volatility,
        "default_rate": user.default_rate,
        "has_tiingo_key": user.tiingo_key is not None,
    }


@router.post("/password", status_code=204)
def change_password(body: ChangePassword, request: Request, user: User, conn: Conn) -> Response:
    if not (right := _check_password(conn, user, body.current)):
        return _not_confirmed(right, "Your current password is not right")
    conn.execute(
        update(t.users).where(t.users.c.id == user.id).values(password_hash=security.hash_password(body.password))
    )
    here = security.digest(request.cookies[COOKIE])
    conn.execute(delete(t.sessions).where(t.sessions.c.user_id == user.id, t.sessions.c.token_hash != here))
    return Response(status_code=204)


@router.post("/recovery-code")
def replace_recovery_code(body: Confirm, user: User, conn: Conn) -> Any:
    if not (right := _check_password(conn, user, body.password)):
        return _not_confirmed(right, "That password is not right")
    code = security.new_recovery_code()
    stored = security.hash_password(security.plain_code(code))
    conn.execute(update(t.users).where(t.users.c.id == user.id).values(recovery_hash=stored))
    return {"recovery_code": code}


@router.post("/delete", status_code=204)
def delete_account(body: Confirm, user: User, conn: Conn) -> Response:
    """Removes the person and everything they imported."""
    if not (right := _check_password(conn, user, body.password)):
        return _not_confirmed(right, "That password is not right")
    conn.execute(delete(t.users).where(t.users.c.id == user.id))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/tokens")
def tokens(user: User, conn: Conn) -> list[dict[str, Any]]:
    c = t.api_tokens.c
    found = conn.execute(
        select(c.id, c.name, c.hint, c.created_at, c.used_at).where(c.user_id == user.id).order_by(c.id)
    )
    return [dict(r._mapping) for r in found]


@router.post("/tokens", status_code=201)
def new_token(body: NewToken, user: User, conn: Conn) -> dict[str, Any]:
    mine = t.api_tokens.c.user_id == user.id
    if (conn.scalar(select(func.count()).select_from(t.api_tokens).where(mine)) or 0) >= MAX_TOKENS:
        raise HTTPException(409, f"You can have {MAX_TOKENS} tokens. Delete one first")
    token = security.TOKEN_PREFIX + security.new_token()
    made = conn.execute(
        insert(t.api_tokens).values(
            user_id=user.id,
            name=body.name.strip(),
            token_hash=security.digest(token),
            hint=token[-4:],
            created_at=security.now(),
        )
    )
    return {"id": made.inserted_primary_key[0], "name": body.name.strip(), "token": token}


@router.delete("/tokens/{token_id}", status_code=204)
def delete_token(token_id: int, user: User, conn: Conn) -> Response:
    mine = (t.api_tokens.c.id == token_id) & (t.api_tokens.c.user_id == user.id)
    if conn.execute(delete(t.api_tokens).where(mine)).rowcount == 0:
        raise HTTPException(404, "There is no such token")
    return Response(status_code=204)
