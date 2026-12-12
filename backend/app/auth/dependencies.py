"""FastAPI auth, role, and CSRF dependencies."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.security import constant_time_equals, decode_access_token
from app.database.db import get_db


ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Authenticate user from httpOnly JWT access cookie."""
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return user


def require_owner(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user has owner permissions."""
    if current_user.role != "owner":
        raise HTTPException(
            status_code=403,
            detail="Only business owners can modify financial data.",
        )
    return current_user


def verify_csrf(request: Request) -> None:
    """Validate double-submit CSRF cookie and header on state-changing requests."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_token or not header_token or not constant_time_equals(cookie_token, header_token):
        raise HTTPException(status_code=403, detail="CSRF verification failed")
