"""Authenticator enrollment and single-use, purpose-bound step-up proofs."""

import base64
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import quote, urlencode

import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .auth import (
    ACCESS_COOKIE,
    ISSUER,
    auth_secret,
    current_user,
    limit_error,
    require_same_origin,
    setting,
    take_rate_slot,
    token_digest,
)
from .db import connect

router = APIRouter(prefix="/api/auth", tags=["Step-up"], dependencies=[Depends(require_same_origin)])


class TOTPCode(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ProofRequest(TOTPCode):
    purpose: str = Field(pattern=r"^[a-z0-9][a-z0-9:_-]{0,63}$")


class TOTPStatus(BaseModel):
    enabled: bool


class TOTPEnrollment(BaseModel):
    secret: str
    uri: str


class ProofResponse(BaseModel):
    proof: str
    expires_in: int


def wrapping_key() -> Fernet:
    configured_key = os.getenv("IX_TOTP_KEY")
    if configured_key:
        return Fernet(configured_key.encode("ascii"))
    derived = hmac.digest(auth_secret().encode("utf-8"), b"intent-exchange:totp-encryption:v1", "sha256")
    return Fernet(base64.urlsafe_b64encode(derived))


def active_session(request: Request) -> str:
    try:
        return jwt.decode(
            request.cookies.get(ACCESS_COOKIE, ""),
            auth_secret(),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["sub", "sid", "exp", "iat"]},
        )["sid"]
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Session expired") from None


def otp_at_step(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    truncated = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return f"{truncated % 1_000_000:06d}"


def valid_step(encrypted: bytes, code: str, last_step: int) -> int | None:
    try:
        secret = wrapping_key().decrypt(bytes(encrypted))
    except (InvalidToken, ValueError):
        raise HTTPException(503, "Authenticator configuration is unavailable") from None
    current = int(time.time()) // 30
    for step in (current, current - 1, current + 1):
        if step > last_step and hmac.compare_digest(code, otp_at_step(secret, step)):
            return step
    return None


@router.get("/totp", response_model=TOTPStatus)
def totp_status(response: Response, identity: dict = Depends(current_user)):
    with connect() as conn:
        enabled = conn.execute(
            "SELECT 1 FROM auth_totp WHERE user_id = %s AND activated_at IS NOT NULL",
            (identity["id"],),
        ).fetchone() is not None
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": enabled}


@router.post("/totp/enroll", response_model=TOTPEnrollment)
def enroll_totp(request: Request, response: Response, identity: dict = Depends(current_user)):
    session_id = active_session(request)
    secret = secrets.token_bytes(20)
    encoded_secret = base64.b32encode(secret).decode("ascii")
    with connect() as conn:
        recent = conn.execute(
            """SELECT 1 FROM auth_sessions
               WHERE id = %s AND revoked_at IS NULL AND expires_at > now()
                 AND created_at > now() - make_interval(secs => %s)""",
            (session_id, setting("TOTP_SETUP_SIGN_IN_MAX_AGE_SECONDS", 600)),
        ).fetchone()
        if not recent:
            raise HTTPException(403, "Sign in again before enrolling an authenticator")
        written = conn.execute(
            """INSERT INTO auth_totp (user_id, encrypted_secret) VALUES (%s, %s)
               ON CONFLICT (user_id) DO UPDATE
                   SET encrypted_secret = EXCLUDED.encrypted_secret, created_at = now()
                   WHERE auth_totp.activated_at IS NULL
               RETURNING user_id""",
            (identity["id"], wrapping_key().encrypt(secret)),
        ).fetchone()
        if not written:
            raise HTTPException(409, "An authenticator is already enrolled")
    issuer = os.getenv("IX_TOTP_ISSUER", "Intent Exchange")
    label = quote(f"{issuer}:{identity['email']}", safe=":")
    query = urlencode({"secret": encoded_secret, "issuer": issuer})
    response.headers["Cache-Control"] = "no-store"
    return {"secret": encoded_secret, "uri": f"otpauth://totp/{label}?{query}"}


def check_totp(conn, user_id: str, code: str, enrolling: bool) -> tuple[bool, int | None]:
    window = setting("TOTP_RATE_WINDOW_SECONDS", 300)
    allowed = take_rate_slot(conn, "totp-check", user_id, setting("TOTP_ATTEMPT_LIMIT", 8), window)
    if not allowed:
        return False, None
    row = conn.execute(
        """SELECT encrypted_secret, last_step, activated_at,
                  created_at > now() - make_interval(secs => %s) AS setup_is_recent
           FROM auth_totp WHERE user_id = %s FOR UPDATE""",
        (setting("TOTP_SETUP_LIFETIME_SECONDS", 600), user_id),
    ).fetchone()
    if not row:
        return True, None
    if enrolling and (row["activated_at"] or not row["setup_is_recent"]):
        return True, None
    if not enrolling and not row["activated_at"]:
        return True, None
    return True, valid_step(row["encrypted_secret"], code, row["last_step"])


@router.post("/totp/confirm", status_code=204)
def confirm_totp(payload: TOTPCode, identity: dict = Depends(current_user)) -> Response:
    user_id = identity["id"]
    with connect() as conn:
        allowed, step = check_totp(conn, user_id, payload.code, enrolling=True)
        if step is not None:
            conn.execute("UPDATE auth_totp SET activated_at = now(), last_step = %s WHERE user_id = %s", (step, user_id))
    if not allowed:
        raise limit_error(setting("TOTP_RATE_WINDOW_SECONDS", 300))
    if step is None:
        raise HTTPException(400, "Code is invalid or setup has expired")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/step-up", response_model=ProofResponse)
def issue_proof(payload: ProofRequest, request: Request, response: Response, identity: dict = Depends(current_user)):
    user_id = identity["id"]
    session_id = active_session(request)
    lifetime = setting("STEP_UP_LIFETIME_SECONDS", 120)
    proof = secrets.token_urlsafe(32)
    with connect() as conn:
        allowed, step = check_totp(conn, user_id, payload.code, enrolling=False)
        if step is not None:
            conn.execute("UPDATE auth_totp SET last_step = %s WHERE user_id = %s", (step, user_id))
            conn.execute(
                """INSERT INTO auth_step_up_proofs (digest, session_id, purpose, expires_at)
                   VALUES (%s, %s, %s, now() + make_interval(secs => %s))""",
                (token_digest(proof), session_id, payload.purpose, lifetime),
            )
    if not allowed:
        raise limit_error(setting("TOTP_RATE_WINDOW_SECONDS", 300))
    if step is None:
        raise HTTPException(403, "An active authenticator and fresh code are required")
    response.headers["Cache-Control"] = "no-store"
    return {"proof": proof, "expires_in": lifetime}


def require_step_up(purpose: str):
    def consume(
        request: Request,
        proof: str | None = Header(default=None, alias="X-Step-Up-Proof"),
        identity: dict = Depends(current_user),
    ) -> dict:
        if not proof or len(proof) > 128:
            raise HTTPException(403, "A step-up proof is required")
        with connect() as conn:
            used = conn.execute(
                """UPDATE auth_step_up_proofs SET used_at = now()
                   WHERE digest = %s AND session_id = %s AND purpose = %s
                     AND used_at IS NULL AND expires_at > now()
                   RETURNING digest""",
                (token_digest(proof), active_session(request), purpose),
            ).fetchone()
        if not used:
            raise HTTPException(403, "Step-up proof is invalid, expired or already used")
        return identity

    return consume
