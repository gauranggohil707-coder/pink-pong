"""Authentication routes: register, login, logout, refresh, password reset, and profile."""

from datetime import timedelta
import logging
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_current_user,
    verify_csrf,
)
from app.auth.models import PasswordResetToken, RefreshToken, User
from app.auth.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
)
from app.auth.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    parse_utc_iso,
    rate_limiter,
    utc_now,
    utc_now_iso,
    validate_password_strength,
    verify_password,
)
from app.config import settings
from app.database.db import get_db


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    remember_me: bool,
) -> None:
    access_max_age = settings.ACCESS_TOKEN_MINUTES * 60
    refresh_max_age = settings.REFRESH_TOKEN_DAYS * 86400 if remember_me else None

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=access_max_age,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=refresh_max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=refresh_max_age or access_max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    for name in (ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME, CSRF_COOKIE_NAME):
        response.delete_cookie(key=name, path="/", samesite="lax")


def _issue_session_for_user(
    db: Session,
    response: Response,
    user: User,
    remember_me: bool,
) -> None:
    raw_refresh = generate_opaque_token()
    csrf_token = generate_opaque_token()
    access_token = create_access_token(user.id, user.role)

    now = utc_now()
    refresh_days = settings.REFRESH_TOKEN_DAYS if remember_me else 1
    expires_at = (now + timedelta(days=refresh_days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            remember_me=remember_me,
            expires_at=expires_at,
            created_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
    )
    db.commit()
    _set_auth_cookies(response, access_token, raw_refresh, csrf_token, remember_me)


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        business_name=user.business_name,
        role=user.role,  # type: ignore[arg-type]
    )


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    if not rate_limiter.allow(f"register:{_client_ip(request)}", max_requests=20, window_seconds=300):
        raise HTTPException(status_code=429, detail="Too many attempts. Please try again later.")

    pwd_err = validate_password_strength(payload.password, email=payload.email)
    if pwd_err:
        raise HTTPException(status_code=422, detail=pwd_err)

    existing = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        business_name=payload.business_name,
        role=payload.role,
        hashed_password=hash_password(payload.password),
        failed_attempts=0,
        locked_until=None,
        created_at=utc_now_iso(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    _issue_session_for_user(db, response, user, remember_me=True)
    return AuthResponse(user=_to_user_out(user))


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    ip = _client_ip(request)
    if not rate_limiter.allow(f"login:{ip}", max_requests=30, window_seconds=300):
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts. Please wait a few minutes and try again.",
        )

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    now = utc_now()

    if user is not None and user.locked_until is not None:
        locked_until_dt = parse_utc_iso(user.locked_until)
        if now < locked_until_dt:
            raise HTTPException(
                status_code=429,
                detail="Account temporarily locked due to repeated failed logins. Try again later.",
            )
        user.locked_until = None
        user.failed_attempts = 0
        db.commit()

    if user is None or not verify_password(payload.password, user.hashed_password):
        if user is not None:
            user.failed_attempts += 1
            if user.failed_attempts >= settings.LOGIN_MAX_FAILURES:
                user.locked_until = (
                    now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
                ).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user.failed_attempts = 0
    user.locked_until = None
    db.commit()

    _issue_session_for_user(db, response, user, remember_me=payload.remember_me)
    return AuthResponse(user=_to_user_out(user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        token_row = db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
        ).scalar_one_or_none()
        if token_row is not None and token_row.revoked_at is None:
            token_row.revoked_at = utc_now_iso()
            db.commit()

    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully.")


@router.post("/refresh", response_model=AuthResponse)
def refresh_session(
    request: Request,
    response: Response,
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> AuthResponse:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    token_hash = hash_token(raw_refresh)
    token_row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()

    if token_row is None:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    # Reuse detection: if an already-revoked refresh token is presented, revoke all user sessions
    if token_row.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == token_row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utc_now_iso())
        )
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    now = utc_now()
    if now >= parse_utc_iso(token_row.expires_at):
        token_row.revoked_at = utc_now_iso()
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    # Rotate refresh token
    token_row.revoked_at = utc_now_iso()
    db.commit()

    _issue_session_for_user(db, response, user, remember_me=token_row.remember_me)
    return AuthResponse(user=_to_user_out(user))


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not rate_limiter.allow(f"forgot:{_client_ip(request)}", max_requests=10, window_seconds=300):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is not None:
        raw_token = generate_opaque_token()
        now = utc_now()
        expires_at = (
            now + timedelta(minutes=settings.RESET_TOKEN_MINUTES)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=expires_at,
                created_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
        )
        db.commit()

        reset_link = f"{settings.FRONTEND_ORIGIN.rstrip('/')}/reset-password?token={raw_token}"
        print(f"[DEV PASSWORD RESET] {user.email}: {reset_link}")
        logger.info("Generated password reset link for user_id=%s", user.id)

    return MessageResponse(
        message="If an account with that email exists, a password reset link has been generated."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    token_row = db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(payload.token)
        )
    ).scalar_one_or_none()

    if token_row is None or token_row.used_at is not None:
        raise HTTPException(status_code=400, detail="Reset link is invalid or has already been used.")

    now = utc_now()
    if now >= parse_utc_iso(token_row.expires_at):
        raise HTTPException(status_code=400, detail="Reset link has expired. Please request a new one.")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="Reset link is invalid.")

    pwd_err = validate_password_strength(payload.new_password, email=user.email)
    if pwd_err:
        raise HTTPException(status_code=422, detail=pwd_err)

    user.hashed_password = hash_password(payload.new_password)
    user.failed_attempts = 0
    user.locked_until = None
    token_row.used_at = utc_now_iso()

    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utc_now_iso())
    )
    db.commit()

    return MessageResponse(message="Password updated successfully. You can now sign in.")


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return _to_user_out(current_user)
