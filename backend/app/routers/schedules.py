from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Root, Schedule, User
from app.schemas import ScheduleCreateRequest, ScheduleOut, ScheduleUpdate
from app.security import get_current_user, require_admin

router = APIRouter(prefix="/api/v1/schedules", tags=["schedules"])


def _schedule_to_out(db: Session, schedule: Schedule) -> ScheduleOut:
    root = db.get(Root, schedule.root_id)
    return ScheduleOut(
        id=schedule.id,
        root_id=schedule.root_id,
        root_label=root.label if root else "?",
        profile=schedule.profile,
        time_of_day=schedule.time_of_day,
        weekdays=json.loads(schedule.weekdays_json or "[]"),
        enabled=schedule.enabled,
        last_triggered_at=schedule.last_triggered_at,
        last_error=schedule.last_error,
        created_at=schedule.created_at,
        updated_at=schedule.updated_at,
    )


@router.get("", response_model=list[ScheduleOut])
def list_schedules(db: Session = Depends(get_db), _user: User = Depends(get_current_user)) -> list[ScheduleOut]:
    schedules = db.query(Schedule).order_by(Schedule.created_at.asc()).all()
    return [_schedule_to_out(db, s) for s in schedules]


@router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreateRequest, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> ScheduleOut:
    root = db.get(Root, payload.root_id)
    if root is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Unbekannte Root-ID")
    schedule = Schedule(
        root_id=payload.root_id,
        profile=payload.profile,
        time_of_day=payload.time_of_day,
        weekdays_json=json.dumps(payload.weekdays, ensure_ascii=False),
        enabled=payload.enabled,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return _schedule_to_out(db, schedule)


@router.patch("/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: str,
    payload: ScheduleUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> ScheduleOut:
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Zeitplan nicht gefunden")
    if payload.profile is not None:
        schedule.profile = payload.profile
    if payload.time_of_day is not None:
        schedule.time_of_day = payload.time_of_day
    if payload.weekdays is not None:
        schedule.weekdays_json = json.dumps(payload.weekdays, ensure_ascii=False)
    if payload.enabled is not None:
        schedule.enabled = payload.enabled
    db.commit()
    db.refresh(schedule)
    return _schedule_to_out(db, schedule)


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_schedule(
    schedule_id: str, db: Session = Depends(get_db), _admin: User = Depends(require_admin)
) -> None:
    schedule = db.get(Schedule, schedule_id)
    if schedule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Zeitplan nicht gefunden")
    db.delete(schedule)
    db.commit()
