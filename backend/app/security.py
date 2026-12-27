from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Cookie, Depends, HTTPException, Request, Response, status
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import SessionToken, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SESSION_COOKIE = "mdi_session"
CSRF_COOKIE = "mdi_csrf"
SESSION_LIFETIME = timedelta(hours=12)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return pwd_context.verify(password, password_hash)
    except ValueError:
        return False


def _hash_token(raw_token: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.session_secret.encode("utf-8"), raw_token.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def create_session(db: Session, response: Response, user: User) -> None:
    settings = get_settings()
    raw_token = secrets.token_urlsafe(48)
    csrf_secret = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + SESSION_LIFETIME
    db.add(
        SessionToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            csrf_secret=csrf_secret,
            expires_at=expires_at,
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_secret,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
    )


def destroy_session(db: Session, response: Response, raw_token: str | None) -> None:
    if raw_token:
        token_hash = _hash_token(raw_token)
        db.query(SessionToken).filter(SessionToken.token_hash == token_hash).delete()
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
    mdi_session: str | None = Cookie(default=None),
) -> tuple[User, SessionToken]:
    if not mdi_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Nicht angemeldet")
    token_hash = _hash_token(mdi_session)
    session_row = db.query(SessionToken).filter(SessionToken.token_hash == token_hash).first()
    if session_row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Sitzung ungültig")
    if session_row.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        db.delete(session_row)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Sitzung abgelaufen")
    user = db.get(User, session_row.user_id)
    if user is None or user.disabled:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Benutzer gesperrt")

    if request.method not in SAFE_METHODS:
        csrf_header = request.headers.get("x-csrf-token")
        if not csrf_header or not hmac.compare_digest(csrf_header, session_row.csrf_secret):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="CSRF-Token fehlt oder ungültig")

    return user, session_row


def get_current_user(current: tuple[User, SessionToken] = Depends(get_current_session)) -> User:
    return current[0]


def require_role(*roles: str):
    def _dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung")
        return user

    return _dependency


require_admin = require_role("admin")
require_any_role = require_role("admin", "viewer")
