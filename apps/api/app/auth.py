"""Email verification and revocable, same-origin browser sessions."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import ssl
from urllib.parse import urlsplit

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from .db import connect

ACCESS_COOKIE = "ix_access"
REFRESH_COOKIE = "ix_refresh"
ISSUER = "intent-exchange"
MAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def require_same_origin(request: Request) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin")
    if origin is None:
        return
    allowed = {item.strip() for item in os.getenv("IX_PUBLIC_ORIGINS", "").split(",") if item.strip()}
    if not allowed:
        url = urlsplit(origin)
        if url.scheme in {"http", "https"} and url.netloc == request.headers.get("host"):
            return
    elif origin in allowed:
        return
    raise HTTPException(403, "Request origin is not allowed")


router = APIRouter(prefix="/api/auth", tags=["Identity"], dependencies=[Depends(require_same_origin)])


def setting(name: str, default: int) -> int:
    value = int(os.getenv(f"IX_{name}", str(default)))
    if value < 1:
        raise RuntimeError(f"IX_{name} must be positive")
    return value


def auth_secret() -> str:
    return os.getenv("IX_AUTH_SECRET", "")


def configured() -> bool:
    return bool(len(auth_secret()) >= 32 and os.getenv("IX_SMTP_HOST") and os.getenv("IX_SMTP_SENDER"))


def secure_cookies() -> bool:
    return os.getenv("IX_COOKIE_SECURE", "true").lower() != "false"


class EmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not MAIL_PATTERN.fullmatch(email) or not email.isascii():
            raise ValueError("Enter a valid email address")
        return email


class VerifyRequest(EmailRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Identity(BaseModel):
    id: str
    email: str
    roles: list[str]


class AuthStatus(BaseModel):
    email_otp: bool


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def otp_digest(challenge: str, email: str, code: str) -> str:
    return hmac.new(
        auth_secret().encode("utf-8"),
        f"otp:{challenge}:{email}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def send_otp(email: str, code: str, lifetime: int) -> None:
    message = EmailMessage()
    message["From"] = os.environ["IX_SMTP_SENDER"]
    message["To"] = email
    message["Subject"] = os.getenv("IX_OTP_EMAIL_SUBJECT", "Your Intent Exchange sign-in code")
    message.set_content(
        os.getenv(
            "IX_OTP_EMAIL_BODY",
            "Your Intent Exchange sign-in code is {code}. It expires in {seconds} seconds.",
        ).format(code=code, seconds=lifetime)
    )
    mode = os.getenv("IX_SMTP_SECURITY", "starttls")
    port = setting("SMTP_PORT", 465 if mode == "ssl" else 587)
    host = os.environ["IX_SMTP_HOST"]
    timeout = setting("SMTP_TIMEOUT_SECONDS", 8)
    context = ssl.create_default_context()
    if mode == "ssl":
        client = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
    elif mode in {"starttls", "plain"}:
        client = smtplib.SMTP(host, port, timeout=timeout)
    else:
        raise RuntimeError("IX_SMTP_SECURITY must be starttls, ssl or plain")
    with client:
        if mode == "starttls":
            client.starttls(context=context)
        username = os.getenv("IX_SMTP_USERNAME")
        if username:
            client.login(username, os.environ["IX_SMTP_PASSWORD"])
        client.send_message(message)


def take_rate_slot(conn, namespace: str, key: str, limit: int, window: int) -> bool:
    bucket = f"{namespace}:{token_digest(key)}"
    row = conn.execute(
        """
        INSERT INTO auth_rate_limits (bucket, count, expires_at)
        VALUES (%s, 1, now() + make_interval(secs => %s))
        ON CONFLICT (bucket) DO UPDATE SET
            count = CASE
                WHEN auth_rate_limits.expires_at <= now() THEN 1
                ELSE LEAST(auth_rate_limits.count, %s) + 1
            END,
            expires_at = CASE
                WHEN auth_rate_limits.expires_at <= now() THEN EXCLUDED.expires_at
                ELSE auth_rate_limits.expires_at
            END
        RETURNING count
        """,
        (bucket, window, limit),
    ).fetchone()
    return row["count"] <= limit


def request_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_error(window: int) -> HTTPException:
    return HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": str(window)})


@router.get("/status", response_model=AuthStatus)
def auth_status():
    return {"email_otp": configured()}


@router.post("/otp/request", status_code=204)
def request_otp(payload: EmailRequest, request: Request) -> Response:
    if not configured():
        raise HTTPException(503, "Email sign-in is awaiting provider configuration")
    lifetime = setting("OTP_LIFETIME_SECONDS", 600)
    window = setting("OTP_RATE_WINDOW_SECONDS", 900)
    challenge = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    row = None
    with connect() as conn:
        ip_ok = take_rate_slot(conn, "otp-request-ip", request_ip(request), setting("OTP_SEND_IP_LIMIT", 20), window)
        if ip_ok:
            email_ok = take_rate_slot(conn, "otp-request-email", payload.email, setting("OTP_SEND_EMAIL_LIMIT", 4), window)
            if email_ok:
                row = conn.execute(
                    """
                    INSERT INTO auth_otps (email, challenge, digest, expires_at)
                    VALUES (%s, %s, %s, now() + make_interval(secs => %s))
                    ON CONFLICT (email) DO UPDATE SET
                        challenge = EXCLUDED.challenge, digest = EXCLUDED.digest,
                        expires_at = EXCLUDED.expires_at, sent_at = now(),
                        attempts = 0, consumed_at = NULL
                    WHERE auth_otps.sent_at <= now() - make_interval(secs => %s)
                    RETURNING challenge
                    """,
                    (payload.email, challenge, otp_digest(challenge, payload.email, code),
                     lifetime, setting("OTP_RESEND_SECONDS", 45)),
                ).fetchone()
    if row is None:
        raise limit_error(window)
    try:
        send_otp(payload.email, code, lifetime)
    except (OSError, smtplib.SMTPException, RuntimeError, KeyError, ValueError):
        with connect() as conn:
            conn.execute("DELETE FROM auth_otps WHERE email = %s AND challenge = %s", (payload.email, challenge))
        raise HTTPException(503, "Sign-in email could not be delivered. Try again later.") from None
    return Response(status_code=204)


def read_identity(conn, user_id: str) -> dict | None:
    return conn.execute(
        """
        SELECT u.id, u.email, ARRAY(SELECT role FROM user_roles WHERE user_id = u.id ORDER BY role) AS roles
        FROM users u WHERE u.id = %s
        """,
        (user_id,),
    ).fetchone()


def new_refresh_token(conn, session_id: str) -> str:
    token = secrets.token_urlsafe(48)
    conn.execute("INSERT INTO auth_refresh_tokens (digest, session_id) VALUES (%s, %s)",
                 (token_digest(token), session_id))
    return token


def set_session_cookies(response: Response, user_id: str, session_id: str,
                        refresh_token: str, expires_at: datetime) -> None:
    now = datetime.now(timezone.utc)
    access_lifetime = setting("ACCESS_LIFETIME_SECONDS", 600)
    access_token = jwt.encode(
        {"sub": user_id, "sid": session_id, "iss": ISSUER, "iat": now,
         "exp": min(expires_at, now + timedelta(seconds=access_lifetime))},
        auth_secret(),
        algorithm="HS256",
    )
    options = {"httponly": True, "secure": secure_cookies(), "samesite": "lax"}
    response.set_cookie(ACCESS_COOKIE, access_token, max_age=access_lifetime, path="/", **options)
    refresh_age = max(0, int((expires_at - now).total_seconds()))
    response.set_cookie(REFRESH_COOKIE, refresh_token, max_age=refresh_age, path="/api/auth", **options)
    response.headers["Cache-Control"] = "no-store"


@router.post("/otp/verify", response_model=Identity)
def verify_otp(payload: VerifyRequest, request: Request, response: Response):
    if not configured():
        raise HTTPException(503, "Email sign-in is awaiting provider configuration")
    now = datetime.now(timezone.utc)
    window = setting("OTP_RATE_WINDOW_SECONDS", 900)
    identity = None
    with connect() as conn:
        ip_ok = take_rate_slot(conn, "otp-verify-ip", request_ip(request),
                               setting("OTP_VERIFY_IP_LIMIT", 40), window)
        row = None
        if ip_ok:
            row = conn.execute(
                """SELECT challenge, digest FROM auth_otps
                   WHERE email = %s AND consumed_at IS NULL AND expires_at > now() AND attempts < %s
                   FOR UPDATE""",
                (payload.email, setting("OTP_ATTEMPT_LIMIT", 5)),
            ).fetchone()
        if row:
            matches = hmac.compare_digest(row["digest"], otp_digest(row["challenge"], payload.email, payload.code))
            if not matches:
                conn.execute("UPDATE auth_otps SET attempts = attempts + 1 WHERE email = %s", (payload.email,))
            else:
                conn.execute("UPDATE auth_otps SET consumed_at = now() WHERE email = %s", (payload.email,))
                user = conn.execute(
                    """
                    INSERT INTO users (id, email) VALUES (%s, %s)
                    ON CONFLICT (email) DO UPDATE SET email = EXCLUDED.email
                    RETURNING id
                    """,
                    (secrets.token_urlsafe(24), payload.email),
                ).fetchone()
                user_id = user["id"]
                conn.execute("INSERT INTO user_roles VALUES (%s, 'member') ON CONFLICT DO NOTHING", (user_id,))
                bootstrap = {address.strip().lower() for address in os.getenv("IX_BOOTSTRAP_STAFF_EMAILS", "").split(",")}
                if payload.email in bootstrap:
                    conn.execute("INSERT INTO user_roles VALUES (%s, 'staff') ON CONFLICT DO NOTHING", (user_id,))
                identity = read_identity(conn, user_id)
                session_id = secrets.token_urlsafe(24)
                expires_at = now + timedelta(seconds=setting("SESSION_LIFETIME_SECONDS", 2_592_000))
                conn.execute("INSERT INTO auth_sessions (id, user_id, expires_at) VALUES (%s, %s, %s)",
                             (session_id, user_id, expires_at))
                refresh_token = new_refresh_token(conn, session_id)
    if not ip_ok:
        raise limit_error(window)
    if identity is None:
        raise HTTPException(401, "Code is invalid or expired")
    set_session_cookies(response, user_id, session_id, refresh_token, expires_at)
    return identity


def current_user(request: Request) -> dict:
    credential = request.cookies.get(ACCESS_COOKIE)
    if not credential or len(auth_secret()) < 32:
        raise HTTPException(401, "Sign in to continue")
    try:
        claims = jwt.decode(credential, auth_secret(), algorithms=["HS256"], issuer=ISSUER,
                            options={"require": ["sub", "sid", "exp", "iat"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Session expired") from None
    with connect() as conn:
        active = conn.execute(
            """SELECT 1 FROM auth_sessions
               WHERE id = %s AND user_id = %s AND revoked_at IS NULL AND expires_at > now()""",
            (claims["sid"], claims["sub"]),
        ).fetchone()
        identity = read_identity(conn, claims["sub"]) if active else None
    if identity is None:
        raise HTTPException(401, "Session expired")
    return identity


def require_role(*roles: str):
    def check(identity: dict = Depends(current_user)) -> dict:
        if not set(identity["roles"]).intersection(roles):
            raise HTTPException(403, "This action requires a different role")
        return identity
    return check


@router.get("/me", response_model=Identity)
def me(response: Response, identity: dict = Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    return identity


@router.post("/refresh", response_model=Identity)
def refresh_session(request: Request, response: Response):
    credential = request.cookies.get(REFRESH_COOKIE)
    if not credential or len(auth_secret()) < 32:
        raise HTTPException(401, "Session expired")
    identity = None
    with connect() as conn:
        digest = token_digest(credential)
        old_token = conn.execute(
            "SELECT session_id, used_at FROM auth_refresh_tokens WHERE digest = %s FOR UPDATE",
            (digest,),
        ).fetchone()
        session = None
        if old_token:
            session = conn.execute(
                """SELECT id, user_id, expires_at FROM auth_sessions
                   WHERE id = %s AND revoked_at IS NULL AND expires_at > now() FOR UPDATE""",
                (old_token["session_id"],),
            ).fetchone()
        if session and old_token["used_at"]:
            conn.execute("UPDATE auth_sessions SET revoked_at = now() WHERE id = %s", (session["id"],))
        elif session:
            conn.execute("UPDATE auth_refresh_tokens SET used_at = now() WHERE digest = %s", (digest,))
            refresh = new_refresh_token(conn, session["id"])
            identity = read_identity(conn, session["user_id"])
    if identity is None:
        raise HTTPException(401, "Session expired")
    set_session_cookies(response, session["user_id"], session["id"], refresh, session["expires_at"])
    return identity


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    credential = request.cookies.get(REFRESH_COOKIE)
    if credential:
        with connect() as conn:
            conn.execute(
                """UPDATE auth_sessions SET revoked_at = now()
                   WHERE id = (SELECT session_id FROM auth_refresh_tokens WHERE digest = %s)
                     AND revoked_at IS NULL""",
                (token_digest(credential),),
            )
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=secure_cookies(), httponly=True)
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", secure=secure_cookies(), httponly=True)
    return response
