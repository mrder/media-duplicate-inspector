"""Benutzerverwaltung (Admin).

Ergänzung gegenüber docs/04: Die Spezifikation nennt die Tabelle `users` und
die Rollen admin/viewer, listet aber keinen eigenen Verwaltungsendpunkt. Ohne
eine Möglichkeit, weitere Benutzer anzulegen, wäre die Rolle "viewer" nie
nutzbar. Diese minimalen Routen sind daher notwendig, um AGENTS.md ("Rechte
für Admin und Viewer") zu erfüllen; siehe PROJEKTSTATUS.md, Abschnitt
Abweichungen.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas import UserOut
from app.security import hash_password, require_admin

router = APIRouter(prefix="/api/v1/users", tags=["users"])


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=256)
    role: str = Field(pattern="^(admin|viewer)$")


class UserRoleUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(admin|viewer)$")
    disabled: bool | None = None


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in db.query(User).order_by(User.created_at.asc()).all()]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> UserOut:
    if db.query(User).filter(User.username == payload.username).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Benutzername bereits vergeben")
    user = User(username=payload.username, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Benutzer nicht gefunden")
    if user.id == admin.id and (payload.role == "viewer" or payload.disabled is True):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Eigene Admin-Rechte können nicht entzogen werden")
    if payload.role is not None:
        user.role = payload.role
    if payload.disabled is not None:
        user.disabled = payload.disabled
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
