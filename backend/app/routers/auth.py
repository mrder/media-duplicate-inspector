from __future__ import annotations

import hmac

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AuditLogEntry, User
from app.schemas import LoginRequest, SetupRequest, UserOut
from app.security import (
    create_session,
    destroy_session,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/setup", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def setup(payload: SetupRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    if db.query(User).count() > 0:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Setup wurde bereits abgeschlossen")

    settings = get_settings()
    if not settings.bootstrap_token_path.exists():
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Kein Setup-Token verfügbar")
    expected = settings.bootstrap_token_path.read_text(encoding="utf-8").strip()
    if not expected or not hmac.compare_digest(payload.token.strip(), expected):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Setup-Token ungültig")

    user = User(username=payload.username, password_hash=hash_password(payload.password), role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    try:
        settings.bootstrap_token_path.unlink()
    except OSError:
        pass
    db.add(AuditLogEntry(user_id=user.id, action="setup_admin_created", detail_json="{}"))
    db.commit()
    create_session(db, response, user)
    return UserOut.model_validate(user)


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> UserOut:
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or user.disabled or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Benutzername oder Passwort falsch")
    create_session(db, response, user)
    return UserOut.model_validate(user)


@router.post("/logout")
def logout(
    response: Response,
    db: Session = Depends(get_db),
    mdi_session: str | None = Cookie(default=None),
) -> dict:
    destroy_session(db, response, mdi_session)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
