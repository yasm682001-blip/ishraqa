import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, can_manage_unit, is_admin, visible_unit_ids
from app.models import (
    DailyWorshipLog,
    OrganizationalUnit,
    ParentStudentLink,
    ReformerCompassLog,
    ScheduleEvent,
    UserProfile,
)
from app.schemas_phase1 import (
    DailyWorshipCreate,
    DailyWorshipOut,
    ReformerCompassCreate,
    ReformerCompassOut,
    ScheduleEventCreate,
    ScheduleEventOut,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
    SyncPushResult,
)

router = APIRouter(prefix="/api/v1/phase1", tags=["phase-one"])
sync_router = APIRouter(prefix="/api/v1/sync", tags=["offline-sync"])
MANAGER_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "educator"}
PRAYER_FIELDS = ("fajr", "dhuhr", "asr", "maghrib", "isha")
WORSHIP_FIELDS = (
    "fajr", "dhuhr", "asr", "maghrib", "isha", "duha", "rawatib",
    "witr_qiyam", "morning_adhkar", "evening_adhkar", "quran_wird",
    "custom_deeds", "private_reflection", "share_with_mentor",
)


def fail(status_code: int, detail: str) -> None:
    raise HTTPException(status_code=status_code, detail=detail)


def scope_user_ids(db: Session, actor: UserProfile) -> set[str] | None:
    if is_admin(actor.role):
        return None
    if actor.role in MANAGER_ROLES:
        units = visible_unit_ids(db, actor) or set()
        if not units:
            return {actor.id}
        return set(db.scalars(
            select(UserProfile.id).where(UserProfile.status == "active", UserProfile.unit_id.in_(units))
        ).all())
    if actor.role == "parent":
        links = db.scalars(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == actor.id,
            ParentStudentLink.status == "active",
        )).all()
        visible_children = set()
        for link in links:
            try:
                visibility = json.loads(link.visibility_settings_json or "{}")
            except json.JSONDecodeError:
                visibility = {}
            if visibility.get("worship") is True:
                visible_children.add(link.student_id)
        return visible_children | {actor.id}
    return {actor.id}


def can_access_user(db: Session, actor: UserProfile, target: UserProfile) -> bool:
    if target.id == actor.id or is_admin(actor.role):
        return True
    if actor.role in {"sector_supervisor", "branch_supervisor", "educator"}:
        return can_manage_unit(db, actor, target.unit_id)
    if actor.role == "parent":
        link = db.scalar(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == actor.id,
            ParentStudentLink.student_id == target.id,
            ParentStudentLink.status == "active",
        ))
        if link is None:
            return False
        try:
            visibility = json.loads(link.visibility_settings_json or "{}")
        except json.JSONDecodeError:
            visibility = {}
        return visibility.get("worship") is True
    return False


def _serialize_worship(row: DailyWorshipLog, *, include_private: bool = True) -> dict[str, Any]:
    result = {field: getattr(row, field) for field in PRAYER_FIELDS}
    result.update({
        "id": row.id,
        "user_id": row.user_id,
        "log_date": row.log_date,
        "duha": row.duha,
        "rawatib": row.rawatib,
        "witr_qiyam": row.witr_qiyam,
        "morning_adhkar": row.morning_adhkar,
        "evening_adhkar": row.evening_adhkar,
        "quran_wird": row.quran_wird,
        "custom_deeds": json.loads(row.custom_deeds_json or "[]"),
        "private_reflection": row.private_reflection if include_private else None,
        "share_with_mentor": row.share_with_mentor,
        "device_id": row.device_id,
        "sync_version": row.sync_version,
        "updated_at": row.updated_at,
    })
    return result


def _worship_values(payload: DailyWorshipCreate) -> dict[str, Any]:
    values = payload.model_dump(exclude={"id", "user_id", "custom_deeds", "device_id"})
    values["custom_deeds_json"] = json.dumps(payload.custom_deeds, ensure_ascii=False)
    values["device_id"] = payload.device_id
    return values


def _upsert_worship(
    db: Session,
    payload: DailyWorshipCreate,
    actor: UserProfile,
    *,
    forced_id: str | None = None,
) -> tuple[DailyWorshipLog, str]:
    target_id = str(payload.user_id or actor.id)
    target = db.get(UserProfile, target_id)
    if target is None or target.status != "active":
        fail(404, "المستخدم غير موجود")
    if not can_access_user(db, actor, target) or (
        target.id != actor.id and (actor.role not in MANAGER_ROLES or target.role != "youth")
    ):
        fail(403, "لا تملك صلاحية تسجيل عبادة هذا المستخدم")
    row = None
    if forced_id:
        row = db.get(DailyWorshipLog, forced_id)
        if row and row.user_id != target.id:
            fail(409, "معرّف السجل مستخدم لمستخدم آخر")
    row = row or db.scalar(select(DailyWorshipLog).where(
        DailyWorshipLog.user_id == target.id,
        DailyWorshipLog.log_date == payload.log_date,
    ))
    values = _worship_values(payload)
    if row is None:
        row = DailyWorshipLog(
            id=forced_id or (str(payload.id) if payload.id else str(uuid.uuid4())),
            user_id=target.id,
            created_by=actor.id,
            **values,
        )
        db.add(row)
        result_status = "created"
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.sync_version += 1
        row.updated_at = datetime.now(timezone.utc)
        result_status = "updated"
    db.flush()
    return row, result_status


def _unit_scope_for_events(db: Session, actor: UserProfile) -> set[str] | None:
    if is_admin(actor.role):
        return None
    if actor.role in MANAGER_ROLES:
        return visible_unit_ids(db, actor) or set()
    unit_id = actor.unit_id
    if actor.role == "parent":
        links = db.scalars(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == actor.id,
            ParentStudentLink.status == "active",
        )).all()
        linked_units: set[str] = set()
        for link in links:
            try:
                visibility = json.loads(link.visibility_settings_json or "{}")
            except json.JSONDecodeError:
                visibility = {}
            if visibility.get("schedule") is True:
                unit_id = db.scalar(select(UserProfile.unit_id).where(
                    UserProfile.id == link.student_id,
                    UserProfile.unit_id.is_not(None),
                ))
                if unit_id:
                    linked_units.add(unit_id)
        frontier = list(linked_units)
    else:
        frontier = [unit_id] if unit_id else []
    scope = set(frontier)
    while frontier:
        current = frontier.pop()
        unit = db.get(OrganizationalUnit, current)
        if unit and unit.parent_id and unit.parent_id not in scope:
            scope.add(unit.parent_id)
            frontier.append(unit.parent_id)
    return scope


@router.get("/daily-worship", response_model=list[DailyWorshipOut])
def list_daily_worship(
    user_id: str | None = None,
    log_date: date | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    target_id = user_id or actor.id
    target = db.get(UserProfile, target_id)
    if target is None or target.status != "active":
        fail(404, "المستخدم غير موجود")
    if not can_access_user(db, actor, target) or (target.role == "parent" and target.id != actor.id):
        fail(403, "لا تملك صلاحية عرض سجل هذا المستخدم")
    query = select(DailyWorshipLog).where(DailyWorshipLog.user_id == target.id)
    if log_date:
        query = query.where(DailyWorshipLog.log_date == log_date)
    if from_date:
        query = query.where(DailyWorshipLog.log_date >= from_date)
    if to_date:
        query = query.where(DailyWorshipLog.log_date <= to_date)
    rows = db.scalars(query.order_by(DailyWorshipLog.log_date.desc()).limit(90)).all()
    return [_serialize_worship(
        row,
        include_private=(target.id == actor.id or (actor.role in MANAGER_ROLES and row.share_with_mentor)),
    ) for row in rows]


@router.post("/daily-worship", response_model=DailyWorshipOut)
def save_daily_worship(
    payload: DailyWorshipCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    row, _ = _upsert_worship(db, payload, actor)
    db.commit()
    db.refresh(row)
    return _serialize_worship(row)


@router.get("/reformer-compass", response_model=list[ReformerCompassOut])
def list_reformer_compass(
    user_id: str | None = None,
    from_date: date | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    target_id = user_id or actor.id
    target = db.get(UserProfile, target_id)
    if target is None or not can_access_user(db, actor, target) or (
        actor.role == "parent" and target.id != actor.id
    ):
        fail(403, "لا تملك صلاحية عرض سجل البوصلة")
    query = select(ReformerCompassLog).where(ReformerCompassLog.user_id == target.id)
    if from_date:
        query = query.where(ReformerCompassLog.log_date >= from_date)
    return db.scalars(query.order_by(ReformerCompassLog.log_date.desc()).limit(100)).all()


@router.post("/reformer-compass", response_model=ReformerCompassOut)
def create_reformer_compass(
    payload: ReformerCompassCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    target_id = str(payload.user_id or actor.id)
    target = db.get(UserProfile, target_id)
    if target is None or target.status != "active":
        fail(404, "المستخدم غير موجود")
    if not can_access_user(db, actor, target) or (
        target.id != actor.id and (actor.role not in MANAGER_ROLES or target.role != "youth")
    ):
        fail(403, "لا تملك صلاحية إضافة سجل لهذا المستخدم")
    row = ReformerCompassLog(
        id=str(payload.id) if payload.id else str(uuid.uuid4()),
        user_id=target.id,
        log_date=payload.log_date,
        pillar=payload.pillar,
        category=payload.category,
        title=payload.title,
        impact_details=payload.impact_details,
        created_by=actor.id,
        device_id=payload.device_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/schedule-events", response_model=list[ScheduleEventOut])
def list_schedule_events(
    from_time: datetime | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    scope = _unit_scope_for_events(db, actor)
    query = select(ScheduleEvent).where(ScheduleEvent.status == "active")
    if from_time:
        query = query.where(ScheduleEvent.end_time >= from_time)
    if scope is not None:
        query = query.where(ScheduleEvent.org_unit_id.in_(scope)) if scope else query.where(False)
    return db.scalars(query.order_by(ScheduleEvent.start_time).limit(200)).all()


@router.post("/schedule-events", response_model=ScheduleEventOut, status_code=201)
def create_schedule_event(
    payload: ScheduleEventCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "لا تملك صلاحية إضافة موعد")
    unit_id = str(payload.org_unit_id)
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None or unit.status != "active" or not can_manage_unit(db, actor, unit_id):
        fail(403, "الوحدة خارج نطاق صلاحيتك")
    conflict = db.scalar(select(ScheduleEvent).where(
        ScheduleEvent.org_unit_id == unit_id,
        ScheduleEvent.status == "active",
        ScheduleEvent.start_time < payload.end_time,
        ScheduleEvent.end_time > payload.start_time,
    ).limit(1))
    if conflict:
        fail(409, f"يتعارض الموعد مع «{conflict.title}»")
    row = ScheduleEvent(
        org_unit_id=unit_id,
        title=payload.title,
        event_type=payload.event_type,
        start_time=payload.start_time,
        end_time=payload.end_time,
        required_tools_json=json.dumps(payload.required_tools, ensure_ascii=False),
        is_exam_period=payload.is_exam_period,
        device_id=payload.device_id,
        created_by=actor.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/schedule-events/{event_id}", response_model=ScheduleEventOut)
def archive_schedule_event(
    event_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    row = db.get(ScheduleEvent, event_id)
    if row is None:
        fail(404, "الموعد غير موجود")
    if not can_manage_unit(db, actor, row.org_unit_id):
        fail(403, "لا تملك صلاحية إدارة هذا الموعد")
    row.status = "archived"
    row.sync_version += 1
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


@router.get("/dashboard")
def phase1_dashboard(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    today = date.today()
    user_ids = scope_user_ids(db, actor)
    compass_user_ids = {actor.id} if actor.role == "parent" else user_ids
    if user_ids is None:
        compass_query = select(ReformerCompassLog)
        worship_query = select(DailyWorshipLog).where(DailyWorshipLog.log_date == today)
    elif not user_ids:
        worship_query = select(DailyWorshipLog).where(False)
    else:
        worship_query = select(DailyWorshipLog).where(
            DailyWorshipLog.user_id.in_(user_ids),
            DailyWorshipLog.log_date == today,
        )
    if compass_user_ids is None:
        compass_query = select(ReformerCompassLog)
    elif compass_user_ids:
        compass_query = select(ReformerCompassLog).where(ReformerCompassLog.user_id.in_(compass_user_ids))
    else:
        compass_query = select(ReformerCompassLog).where(False)
    compass_rows = db.scalars(compass_query.order_by(ReformerCompassLog.log_date.desc()).limit(100)).all()
    worship_rows = db.scalars(worship_query).all()
    unit_scope = _unit_scope_for_events(db, actor)
    events_query = select(ScheduleEvent).where(
        ScheduleEvent.status == "active",
        ScheduleEvent.start_time >= datetime.now(timezone.utc),
    )
    if unit_scope is not None:
        if unit_scope:
            events_query = events_query.where(ScheduleEvent.org_unit_id.in_(unit_scope))
        else:
            events_query = events_query.where(False)
    events = db.scalars(events_query.order_by(ScheduleEvent.start_time).limit(5)).all()

    prayers_recorded = sum(
        getattr(row, field) in {"mosque", "on_time", "late"}
        for row in worship_rows for field in PRAYER_FIELDS
    )
    prayer_total = len(worship_rows) * len(PRAYER_FIELDS)
    deeds_done = sum(
        sum(bool(getattr(row, field)) for field in ("duha", "rawatib", "witr_qiyam", "morning_adhkar", "evening_adhkar"))
        for row in worship_rows
    )
    worship_total = len(worship_rows) * (len(PRAYER_FIELDS) + 5)
    return {
        "worship": {
            "logged_users": len(worship_rows),
            "prayers_recorded": prayers_recorded,
            "prayer_total": prayer_total,
            "deeds_done": deeds_done,
            "deeds_total": len(worship_rows) * 5,
            "completion_rate": round((prayers_recorded + deeds_done) * 100 / worship_total) if worship_total else 0,
            "today_log": next((_serialize_worship(row) for row in worship_rows if row.user_id == actor.id), None),
        },
        "compass": {
            "self_righteousness": sum(row.pillar == "self_righteousness" for row in compass_rows),
            "reforming_others": sum(row.pillar == "reforming_others" for row in compass_rows),
            "recent": [
                {"id": row.id, "title": row.title, "pillar": row.pillar, "log_date": row.log_date}
                for row in compass_rows[:5]
            ],
        },
        "upcoming_events": [
            {
                "id": event.id,
                "title": event.title,
                "event_type": event.event_type,
                "start_time": event.start_time,
                "end_time": event.end_time,
                "org_unit_id": event.org_unit_id,
                "is_exam_period": event.is_exam_period,
            }
            for event in events
        ],
    }


@sync_router.post("/push", response_model=SyncPushResponse)
def push_sync(
    payload: SyncPushRequest,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    results: list[SyncPushResult] = []
    try:
        for operation in sorted(payload.operations, key=lambda item: item.occurred_at):
            record_id = str(operation.operation_id)
            if operation.entity == "daily_worship_logs":
                if operation.action == "archive":
                    row = db.get(DailyWorshipLog, record_id)
                    if row is None:
                        results.append(SyncPushResult(
                            operation_id=record_id, entity=operation.entity,
                            record_id=record_id, sync_version=0, status="archived",
                        ))
                        continue
                    target = db.get(UserProfile, row.user_id)
                    if target is None or not can_access_user(db, actor, target) or (
                        target.id != actor.id and (actor.role not in MANAGER_ROLES or target.role != "youth")
                    ):
                        fail(403, "لا تملك صلاحية أرشفة هذا السجل")
                    row.status = "archived"
                    row.sync_version += 1
                    row.updated_at = datetime.now(timezone.utc)
                    status_value = "archived"
                else:
                    data = {key: value for key, value in operation.payload.items() if key in {*WORSHIP_FIELDS, "id", "user_id", "log_date", "device_id"}}
                    data.setdefault("id", record_id)
                    if str(data["id"]) != record_id:
                        fail(422, "معرّف العملية ومُعرّف السجل غير متطابقين")
                    worship_payload = DailyWorshipCreate.model_validate(data)
                    row, status_value = _upsert_worship(db, worship_payload, actor, forced_id=record_id)
                db.flush()
                results.append(SyncPushResult(
                    operation_id=record_id, entity=operation.entity, record_id=record_id,
                    sync_version=row.sync_version, status=status_value,
                ))
            else:
                data = operation.payload
                target_id = str(data.get("user_id") or actor.id)
                target = db.get(UserProfile, target_id)
                if target is None or not can_access_user(db, actor, target) or (
                    target.id != actor.id and (actor.role not in MANAGER_ROLES or target.role != "youth")
                ):
                    fail(403, "لا تملك صلاحية مزامنة سجل البوصلة لهذا المستخدم")
                row = db.get(ReformerCompassLog, record_id)
                if row and row.user_id != target.id:
                    fail(409, "معرّف العملية مستخدم لمستخدم آخر")
                if operation.action == "archive":
                    if row:
                        row.status = "archived"
                        row.sync_version += 1
                        row.updated_at = datetime.now(timezone.utc)
                    status_value = "archived"
                    version = row.sync_version if row else 0
                else:
                    parsed = ReformerCompassCreate.model_validate({**data, "id": record_id, "user_id": target_id})
                    if row is None:
                        row = ReformerCompassLog(
                            id=record_id, user_id=target.id, log_date=parsed.log_date,
                            pillar=parsed.pillar, category=parsed.category, title=parsed.title,
                            impact_details=parsed.impact_details, device_id=parsed.device_id,
                            created_by=actor.id,
                        )
                        db.add(row)
                        status_value = "created"
                    else:
                        row.log_date = parsed.log_date
                        row.pillar = parsed.pillar
                        row.category = parsed.category
                        row.title = parsed.title
                        row.impact_details = parsed.impact_details
                        row.device_id = parsed.device_id
                        row.sync_version += 1
                        row.updated_at = datetime.now(timezone.utc)
                        status_value = "updated"
                    db.flush()
                    version = row.sync_version
                results.append(SyncPushResult(
                    operation_id=record_id, entity=operation.entity, record_id=record_id,
                    sync_version=version, status=status_value,
                ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return SyncPushResponse(results=results, processed=len(results))


@sync_router.get("/pull", response_model=SyncPullResponse)
def pull_sync(
    since: datetime | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    cursor = since or datetime.now(timezone.utc) - timedelta(days=30)
    user_ids = scope_user_ids(db, actor)
    compass_user_ids = {actor.id} if actor.role == "parent" else user_ids
    worship_query = select(DailyWorshipLog).where(
        DailyWorshipLog.updated_at > cursor,
        DailyWorshipLog.status == "active",
    )
    compass_query = select(ReformerCompassLog).where(
        ReformerCompassLog.updated_at > cursor,
        ReformerCompassLog.status == "active",
    )
    if user_ids is not None:
        worship_query = worship_query.where(DailyWorshipLog.user_id.in_(user_ids)) if user_ids else worship_query.where(False)
    if compass_user_ids is not None:
        compass_query = compass_query.where(ReformerCompassLog.user_id.in_(compass_user_ids)) if compass_user_ids else compass_query.where(False)
    worship_rows = db.scalars(worship_query.order_by(DailyWorshipLog.updated_at).limit(limit)).all()
    compass_rows = db.scalars(compass_query.order_by(ReformerCompassLog.updated_at).limit(limit)).all()
    event_scope = _unit_scope_for_events(db, actor)
    events_query = select(ScheduleEvent).where(
        ScheduleEvent.status == "active",
        ScheduleEvent.updated_at > cursor,
    )
    if event_scope is not None:
        events_query = events_query.where(ScheduleEvent.org_unit_id.in_(event_scope)) if event_scope else events_query.where(False)
    events = db.scalars(events_query.order_by(ScheduleEvent.updated_at).limit(limit)).all()
    return SyncPullResponse(
        cursor=datetime.now(timezone.utc),
        daily_worship_logs=[
            _serialize_worship(row, include_private=(
                row.user_id == actor.id or (actor.role in MANAGER_ROLES and row.share_with_mentor)
            ))
            for row in worship_rows
        ],
        reformer_compass_logs=compass_rows,
        schedule_events=[
            {
                "id": event.id, "org_unit_id": event.org_unit_id, "title": event.title,
                "event_type": event.event_type, "start_time": event.start_time,
                "end_time": event.end_time, "required_tools_json": event.required_tools_json,
                "is_exam_period": event.is_exam_period, "updated_at": event.updated_at,
                "sync_version": event.sync_version,
            }
            for event in events
        ],
    )
