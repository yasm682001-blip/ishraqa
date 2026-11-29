from datetime import datetime, timedelta, timezone
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, can_manage_unit, is_admin, visible_unit_ids
from app.models import (
    AttendanceRecord,
    CurriculumCourse,
    CurriculumLesson,
    Domain,
    DropoutAlert,
    EducationalStage,
    Evaluation,
    FieldAttendanceLog,
    MutunProgress,
    OrganizationalUnit,
    PointsLedger,
    QuranProgress,
    ScheduleEvent,
    SessionMeeting,
    UserProfile,
    YouthLessonMastery,
)
from app.schemas import (
    AttendanceCreate,
    AttendanceOut,
    BulkAttendanceCreate,
    DropoutAlertOut,
    DropoutAlertUpdate,
    EvaluationCreate,
    EvaluationOut,
    PointsCreate,
    PointsOut,
    SessionMeetingCreate,
    SessionMeetingOut,
    SyncBatch,
    SyncBatchOut,
    SyncResult,
)
from app.schemas_phase2 import (
    ConflictCheckResult,
    CurriculumCourseCreate,
    CurriculumCourseOut,
    CurriculumLessonAttendanceCreate,
    CurriculumLessonAttendanceOut,
    CurriculumLessonCreate,
    CurriculumLessonOut,
    FieldAttendanceCreate,
    FieldAttendanceOut,
    MutunProgressCreate,
    MutunProgressOut,
    QuranProgressCreate,
    QuranProgressOut,
    ScheduleEventCreate,
    ScheduleEventOut,
)
from app.services.dropout_service import scan_dropout_alerts
from app.services.notification_service import notify_points_awarded

router = APIRouter(prefix="/api/v1", tags=["phase-2"])
MANAGER_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "educator"}


def fail(status_code: int, detail: str) -> None:
    raise HTTPException(status_code=status_code, detail=detail)


def ensure_manager(actor: UserProfile) -> None:
    if actor.role not in MANAGER_ROLES:
        fail(403, "لا تملك صلاحية إدارة اللقاءات التربوية")


def get_group(db: Session, unit_id: str) -> OrganizationalUnit:
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None or unit.status != "active" or unit.unit_type != "group":
        fail(422, "يجب اختيار مجموعة تنظيمية فعالة")
    return unit


def ensure_youth_scope(db: Session, actor: UserProfile, user_id: str, unit_id: str | None = None) -> UserProfile:
    youth = db.get(UserProfile, user_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)):
        fail(403, "الشاب خارج نطاق صلاحيتك")
    if unit_id is not None and youth.unit_id != unit_id:
        fail(422, "الشاب ليس ضمن مجموعة اللقاء")
    return youth


def ensure_domain(db: Session, domain_id: str) -> Domain:
    domain = db.get(Domain, domain_id)
    if domain is None:
        fail(422, "المجال التربوي غير موجود")
    return domain


def ensure_meeting_scope(db: Session, actor: UserProfile, meeting: SessionMeeting) -> None:
    if actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, meeting.unit_id):
        fail(403, "اللقاء خارج نطاق صلاحيتك")


def award_attendance_points(db: Session, attendance: AttendanceRecord) -> None:
    points = {"present": 2, "late": 1, "excused": 0, "absent": 0}[attendance.attendance_status]
    entry = db.scalar(select(PointsLedger).where(PointsLedger.reference_id == attendance.id))
    if points == 0:
        if entry is not None:
            entry.status = "archived"
        return
    reason = "نقاط حضور لقاء" if attendance.attendance_status == "present" else "نقاط الالتزام بالحضور بعد التأخر"
    if entry is None:
        db.add(PointsLedger(
            user_id=attendance.user_id,
            points=points,
            track="worship_mosque",
            reason=reason,
            reference_id=attendance.id,
            created_by=attendance.created_by,
        ))
        youth = db.get(UserProfile, attendance.user_id)
        if youth is not None:
            notify_points_awarded(db, youth, points, reason, attendance.created_by)
    else:
        was_active = entry.status == "active"
        entry.points = points
        entry.reason = reason
        entry.status = "active"
        if not was_active:
            youth = db.get(UserProfile, attendance.user_id)
            if youth is not None:
                notify_points_awarded(db, youth, points, reason, attendance.created_by)


def upsert_attendance(
    db: Session,
    actor: UserProfile,
    payload: AttendanceCreate,
) -> tuple[AttendanceRecord, bool]:
    meeting = db.get(SessionMeeting, payload.session_id)
    if meeting is None or meeting.status != "active":
        fail(422, "اللقاء غير موجود أو مؤرشف")
    ensure_meeting_scope(db, actor, meeting)
    ensure_youth_scope(db, actor, payload.user_id, meeting.unit_id)
    record = db.get(AttendanceRecord, payload.id) if payload.id else None
    if record is None:
        record = db.scalar(
            select(AttendanceRecord).where(
                AttendanceRecord.session_id == payload.session_id,
                AttendanceRecord.user_id == payload.user_id,
            )
        )
    created = record is None
    if record is None:
        record = AttendanceRecord(
            id=payload.id or str(uuid.uuid4()),
            session_id=payload.session_id,
            user_id=payload.user_id,
            created_by=actor.id,
        )
        db.add(record)
    elif record.session_id != payload.session_id or record.user_id != payload.user_id:
        fail(409, "معرّف سجل الحضور مرتبط ببيانات مختلفة")
    record.attendance_status = payload.attendance_status
    record.educator_notes = payload.educator_notes
    record.recorded_at = payload.recorded_at or datetime.now(timezone.utc)
    db.flush()
    award_attendance_points(db, record)
    return record, created


def upsert_meeting(
    db: Session,
    actor: UserProfile,
    payload: SessionMeetingCreate,
) -> tuple[SessionMeeting, bool]:
    ensure_manager(actor)
    unit = get_group(db, payload.unit_id)
    if not can_manage_unit(db, actor, unit.id):
        fail(403, "المجموعة خارج نطاق صلاحيتك")
    ensure_domain(db, payload.domain_id)
    if payload.start_time >= payload.end_time:
        fail(422, "وقت نهاية اللقاء يجب أن يكون بعد وقت بدايته")
    supervisor_id = payload.supervisor_id or actor.id
    if not is_admin(actor.role) and supervisor_id != actor.id:
        fail(403, "لا يمكن إسناد اللقاء إلى مشرف آخر")
    supervisor = db.get(UserProfile, supervisor_id)
    if supervisor is None or supervisor.status != "active" or supervisor.role not in MANAGER_ROLES:
        fail(422, "المشرف المسؤول غير صالح")
    record = db.get(SessionMeeting, payload.id) if payload.id else None
    created = record is None
    if record is None:
        record = SessionMeeting(id=payload.id or str(uuid.uuid4()), created_by=actor.id)
        db.add(record)
    elif record.unit_id != payload.unit_id and not can_manage_unit(db, actor, record.unit_id):
        fail(403, "اللقاء الحالي خارج نطاق صلاحيتك")
    for key, value in payload.model_dump(exclude={"id"}).items():
        setattr(record, key, value)
    record.supervisor_id = supervisor_id
    db.flush()
    return record, created


def upsert_evaluation(
    db: Session,
    actor: UserProfile,
    payload: EvaluationCreate,
) -> tuple[Evaluation, bool]:
    ensure_manager(actor)
    youth = ensure_youth_scope(db, actor, payload.user_id)
    ensure_domain(db, payload.domain_id)
    if youth.unit_id is None or not can_manage_unit(db, actor, youth.unit_id):
        fail(403, "الشاب خارج نطاق صلاحيتك")
    record = db.get(Evaluation, payload.id) if payload.id else None
    created = record is None
    if record is None:
        record = Evaluation(id=payload.id or str(uuid.uuid4()), evaluator_id=actor.id, created_by=actor.id)
        db.add(record)
    elif record.evaluator_id != actor.id and not is_admin(actor.role):
        fail(403, "لا تملك صلاحية تعديل هذا التقييم")
    for key, value in payload.model_dump(exclude={"id"}).items():
        if value is not None or key not in {"notes", "strengths", "improvements"}:
            setattr(record, key, value)
    record.evaluator_id = actor.id if not is_admin(actor.role) else (record.evaluator_id or actor.id)
    record.evaluated_at = payload.evaluated_at or datetime.now(timezone.utc)
    db.flush()
    return record, created


def upsert_points(
    db: Session,
    actor: UserProfile,
    payload: PointsCreate,
) -> tuple[PointsLedger, bool]:
    ensure_manager(actor)
    ensure_youth_scope(db, actor, payload.user_id)
    record = db.get(PointsLedger, payload.id) if payload.id else None
    if record is None and payload.reference_id:
        record = db.scalar(select(PointsLedger).where(PointsLedger.reference_id == payload.reference_id))
    created = record is None
    if record is None:
        record = PointsLedger(id=payload.id or str(uuid.uuid4()), created_by=actor.id)
        db.add(record)
    elif record.user_id != payload.user_id and not is_admin(actor.role):
        fail(403, "لا تملك صلاحية تعديل حركة النقاط")
    for key, value in payload.model_dump(exclude={"id"}).items():
        setattr(record, key, value)
    db.flush()
    if created and record.points > 0:
        youth = db.get(UserProfile, record.user_id)
        if youth is not None:
            notify_points_awarded(db, youth, record.points, record.reason, actor.id)
    return record, created


@router.get("/domains")
def list_domains(db: Session = Depends(get_db), _actor: UserProfile = Depends(get_current_user)):
    return [
        {"id": domain.id, "name": domain.name, "order_index": domain.order_index}
        for domain in db.scalars(select(Domain).order_by(Domain.order_index)).all()
    ]


@router.get("/sessions", response_model=list[SessionMeetingOut])
def list_sessions(
    unit_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(SessionMeeting).where(SessionMeeting.status == "active").order_by(
        SessionMeeting.meeting_date.desc(), SessionMeeting.start_time.desc()
    )
    if unit_id:
        if not can_manage_unit(db, actor, unit_id):
            fail(403, "المجموعة خارج نطاق صلاحيتك")
        query = query.where(SessionMeeting.unit_id == unit_id)
    elif actor.role == "youth":
        query = query.where(SessionMeeting.unit_id == actor.unit_id) if actor.unit_id else query.where(False)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.where(SessionMeeting.unit_id.in_(unit_ids))
    return db.scalars(query).all()


@router.post("/sessions", response_model=SessionMeetingOut, status_code=201)
def create_session(
    payload: SessionMeetingCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    meeting, _ = upsert_meeting(db, actor, payload)
    db.commit()
    db.refresh(meeting)
    return meeting


@router.patch("/sessions/{session_id}", response_model=SessionMeetingOut)
def update_session(
    session_id: str,
    payload: SessionMeetingCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    current = db.get(SessionMeeting, session_id)
    if current is None or current.status != "active":
        fail(404, "اللقاء غير موجود")
    ensure_meeting_scope(db, actor, current)
    if payload.id is not None and payload.id != session_id:
        fail(422, "معرّف اللقاء لا يتطابق مع المسار")
    meeting, _ = upsert_meeting(db, actor, payload.model_copy(update={"id": session_id}))
    db.commit()
    db.refresh(meeting)
    return meeting


@router.delete("/sessions/{session_id}", response_model=SessionMeetingOut)
def archive_session(
    session_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    meeting = db.get(SessionMeeting, session_id)
    if meeting is None:
        fail(404, "اللقاء غير موجود")
    ensure_meeting_scope(db, actor, meeting)
    meeting.status = "archived"
    db.commit()
    db.refresh(meeting)
    return meeting


@router.get("/attendance", response_model=list[AttendanceOut])
def list_attendance(
    session_id: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(AttendanceRecord).where(AttendanceRecord.status == "active").order_by(AttendanceRecord.recorded_at.desc())
    if session_id:
        meeting = db.get(SessionMeeting, session_id)
        if meeting is None:
            fail(404, "اللقاء غير موجود")
        ensure_meeting_scope(db, actor, meeting)
        query = query.where(AttendanceRecord.session_id == session_id)
    if user_id:
        ensure_youth_scope(db, actor, user_id)
        query = query.where(AttendanceRecord.user_id == user_id)
    if session_id is None and user_id is None and actor.role == "youth":
        query = query.where(AttendanceRecord.user_id == actor.id)
    elif session_id is None and user_id is None and not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.join(SessionMeeting, AttendanceRecord.session_id == SessionMeeting.id).where(
            SessionMeeting.unit_id.in_(unit_ids)
        )
    return db.scalars(query).all()


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def create_attendance(
    payload: AttendanceCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record, _ = upsert_attendance(db, actor, payload)
    scan_dropout_alerts(db)
    db.commit()
    db.refresh(record)
    return record


@router.post("/sessions/{session_id}/attendance/bulk", response_model=list[AttendanceOut])
def bulk_attendance(
    session_id: str,
    payload: BulkAttendanceCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    records = []
    for item in payload.records:
        if item.session_id != session_id:
            fail(422, "كل سجلات الحضور يجب أن تخص اللقاء المحدد")
        record, _ = upsert_attendance(db, actor, item)
        records.append(record)
    scan_dropout_alerts(db)
    db.commit()
    for record in records:
        db.refresh(record)
    return records


@router.get("/evaluations", response_model=list[EvaluationOut])
def list_evaluations(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(Evaluation).where(Evaluation.status == "active").order_by(Evaluation.evaluated_at.desc())
    if user_id:
        ensure_youth_scope(db, actor, user_id)
        query = query.where(Evaluation.user_id == user_id)
    elif actor.role == "youth":
        query = query.where(Evaluation.user_id == actor.id)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.join(UserProfile, Evaluation.user_id == UserProfile.id).where(UserProfile.unit_id.in_(unit_ids))
    return db.scalars(query).all()


@router.post("/evaluations", response_model=EvaluationOut, status_code=201)
def create_evaluation(
    payload: EvaluationCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record, _ = upsert_evaluation(db, actor, payload)
    db.commit()
    db.refresh(record)
    return record


@router.get("/points", response_model=list[PointsOut])
def list_points(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(PointsLedger).where(PointsLedger.status == "active").order_by(PointsLedger.created_at.desc())
    if user_id:
        ensure_youth_scope(db, actor, user_id)
        query = query.where(PointsLedger.user_id == user_id)
    elif actor.role == "youth":
        query = query.where(PointsLedger.user_id == actor.id)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.join(UserProfile, PointsLedger.user_id == UserProfile.id).where(UserProfile.unit_id.in_(unit_ids))
    return db.scalars(query).all()


@router.post("/points", response_model=PointsOut, status_code=201)
def create_points(
    payload: PointsCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record, _ = upsert_points(db, actor, payload)
    db.commit()
    db.refresh(record)
    return record


@router.get("/leaderboard")
def leaderboard(
    unit_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = (
        select(UserProfile.id, UserProfile.full_name, UserProfile.unit_id, func.coalesce(func.sum(PointsLedger.points), 0).label("points"))
        .outerjoin(PointsLedger, (PointsLedger.user_id == UserProfile.id) & (PointsLedger.status == "active"))
        .where(UserProfile.role == "youth", UserProfile.status == "active")
        .group_by(UserProfile.id)
        .order_by(func.coalesce(func.sum(PointsLedger.points), 0).desc(), UserProfile.full_name)
    )
    if unit_id:
        if not can_manage_unit(db, actor, unit_id):
            fail(403, "المجموعة خارج نطاق صلاحيتك")
        query = query.where(UserProfile.unit_id == unit_id)
    elif actor.role == "youth":
        query = query.where(UserProfile.unit_id == actor.unit_id) if actor.unit_id else query.where(False)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.where(UserProfile.unit_id.in_(unit_ids))
    return [
        {"user_id": row.id, "full_name": row.full_name, "unit_id": row.unit_id, "points": int(row.points)}
        for row in db.execute(query).all()
    ]


@router.get("/dropout-alerts", response_model=list[DropoutAlertOut])
def list_dropout_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_manager(actor)
    query = select(DropoutAlert).join(UserProfile, DropoutAlert.user_id == UserProfile.id).where(
        DropoutAlert.status.in_(["new", "contacted"])
    ).order_by(DropoutAlert.created_at.desc())
    if not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.where(UserProfile.unit_id.in_(unit_ids))
    if status_filter:
        query = query.where(DropoutAlert.status == status_filter)
    return db.scalars(query).all()


@router.patch("/dropout-alerts/{alert_id}", response_model=DropoutAlertOut)
def update_dropout_alert(
    alert_id: str,
    payload: DropoutAlertUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_manager(actor)
    alert = db.get(DropoutAlert, alert_id)
    if alert is None:
        fail(404, "التنبيه غير موجود")
    youth = db.get(UserProfile, alert.user_id)
    if youth is None or (not is_admin(actor.role) and not can_manage_unit(db, actor, youth.unit_id)):
        fail(403, "التنبيه خارج نطاق صلاحيتك")
    alert.status = payload.status
    alert.contact_notes = payload.contact_notes
    alert.contacted_at = datetime.now(timezone.utc) if payload.status == "contacted" else alert.contacted_at
    db.commit()
    db.refresh(alert)
    return alert


@router.post("/sync/batch", response_model=SyncBatchOut)
def sync_batch(
    payload: SyncBatch,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    results: list[SyncResult] = []
    sorted_operations = sorted(
        payload.operations,
        key=lambda operation: (
            operation.occurred_at.replace(tzinfo=timezone.utc).timestamp()
            if operation.occurred_at.tzinfo is None else operation.occurred_at.timestamp(),
            operation.operation_id,
        ),
    )
    for operation in sorted_operations:
        body = dict(operation.payload)
        if body.get("id") not in (None, operation.operation_id):
            fail(422, "معرّف العملية لا يطابق معرّف السجل")
        body["id"] = operation.operation_id
        if operation.entity == "session":
            record, created = upsert_meeting(db, actor, SessionMeetingCreate.model_validate(body))
        elif operation.entity == "attendance":
            record, created = upsert_attendance(db, actor, AttendanceCreate.model_validate(body))
        elif operation.entity == "evaluation":
            record, created = upsert_evaluation(db, actor, EvaluationCreate.model_validate(body))
        elif operation.entity == "points":
            record, created = upsert_points(db, actor, PointsCreate.model_validate(body))
        else:
            from app.routers.phase3 import upsert_zad_completion
            from app.schemas_phase3 import ZadCompletionCreate

            record, created = upsert_zad_completion(db, actor, ZadCompletionCreate.model_validate(body))
        results.append(
            SyncResult(
                operation_id=operation.operation_id,
                entity=operation.entity,
                record_id=record.id,
                status="created" if created else "updated",
            )
        )
    scan_dropout_alerts(db)
    db.commit()
    return SyncBatchOut(results=results, processed=len(results))


# ===== Phase 2: Field Attendance =====

@router.post("/field-attendance", response_model=FieldAttendanceOut, status_code=201)
def create_field_attendance(
    payload: FieldAttendanceCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """Educator field quick check-in - camp mode attendance"""
    ensure_manager(actor)

    from app.models import SessionMeeting
    meeting = db.get(SessionMeeting, payload.session_id)
    if meeting is None or meeting.status != "active":
        fail(422, "اللقاء غير موجود أو مؤرشف")
    ensure_meeting_scope(db, actor, meeting)

    youth = db.get(UserProfile, payload.youth_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (
        actor.role not in MANAGER_ROLES
        or not can_manage_unit(db, actor, youth.unit_id)
        or youth.unit_id != meeting.unit_id
    ):
        fail(403, "الشاب خارج نطاق صلاحيتك")

    existing = db.get(FieldAttendanceLog, str(payload.id)) if payload.id else None
    if existing is not None and (
        existing.session_id != payload.session_id or existing.youth_id != payload.youth_id
    ):
        fail(409, "معرّف سجل الحضور مرتبط ببيانات مختلفة")
    if existing is None:
        existing = db.scalar(select(FieldAttendanceLog).where(
            FieldAttendanceLog.session_id == payload.session_id,
            FieldAttendanceLog.youth_id == payload.youth_id,
        ))
    if existing is None:
        record = FieldAttendanceLog(
            id=payload.id or str(uuid.uuid4()),
            session_id=payload.session_id,
            youth_id=payload.youth_id,
            educator_id=actor.id,
            attendance_status=payload.attendance_status,
            mosque_commitment=payload.mosque_commitment,
            tools_ready=json.dumps(payload.tools_ready, ensure_ascii=False),
            uniform_compliant=payload.uniform_compliant,
            notes=payload.notes,
            created_by=actor.id,
        )
        db.add(record)
    else:
        existing.attendance_status = payload.attendance_status
        existing.mosque_commitment = payload.mosque_commitment
        existing.tools_ready = json.dumps(payload.tools_ready, ensure_ascii=False)
        existing.uniform_compliant = payload.uniform_compliant
        existing.notes = payload.notes
        existing.educator_id = actor.id
        existing.sync_version += 1
        existing.updated_at = datetime.now(timezone.utc)
        record = existing

    db.flush()

    points_map = {
        "present_on_time": 2,
        "present_late": 1,
        "excused": 0,
        "absent": 0,
    }
    points = points_map.get(payload.attendance_status, 0)

    points_entry = db.scalar(select(PointsLedger).where(PointsLedger.reference_id == record.id))
    if points > 0:
        if points_entry is None:
            db.add(
                PointsLedger(
                    user_id=youth.id,
                    points=points,
                    track="worship_mosque",
                    reason=f"نقاط حضور ميداني: {payload.attendance_status}",
                    reference_id=record.id,
                    created_by=actor.id,
                )
            )
            notify_points_awarded(
                db, youth, points, f"نقاط حضور ميداني: {payload.attendance_status}", actor.id
            )
        else:
            was_active = points_entry.status == "active"
            points_entry.points = points
            points_entry.reason = f"نقاط حضور ميداني: {payload.attendance_status}"
            points_entry.status = "active"
            if not was_active:
                notify_points_awarded(db, youth, points, points_entry.reason, actor.id)
    elif points_entry is not None:
        points_entry.status = "archived"

    db.commit()
    db.refresh(record)
    return field_attendance_out(db, record)


# ===== Phase 2: Quran Progress =====

@router.post("/quran", response_model=QuranProgressOut, status_code=201)
@router.post("/quran-progress", response_model=QuranProgressOut, status_code=201)
def create_quran_progress(
    payload: QuranProgressCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """Register Quran hifz/revision progress for a youth"""
    ensure_manager(actor)

    youth = db.get(UserProfile, payload.youth_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)):
        fail(403, "الشاب Outside Range صلاحيتك")

    existing = db.get(QuranProgress, str(payload.id)) if payload.id else None
    if existing is not None and existing.youth_id != str(payload.youth_id):
        fail(409, "معرّف سجل القرآن مرتبط بشاب آخر")
    if existing is None:
        existing = db.scalar(
        select(QuranProgress).where(
            QuranProgress.youth_id == payload.youth_id,
            QuranProgress.record_date == payload.record_date,
            QuranProgress.surah_name == payload.surah_name,
            QuranProgress.from_ayah == payload.from_ayah,
            QuranProgress.track_type == payload.track_type,
            QuranProgress.status == "active",
        )
        )
    created = existing is None

    if existing is None:
        record = QuranProgress(
            id=payload.id or str(uuid.uuid4()),
            youth_id=payload.youth_id,
            educator_id=actor.id if not is_admin(actor.role) else (existing.educator_id if existing else actor.id),
            record_date=payload.record_date,
            surah_name=payload.surah_name,
            from_ayah=payload.from_ayah,
            to_ayah=payload.to_ayah,
            juz_number=payload.juz_number,
            track_type=payload.track_type,
            tajweed_score=payload.tajweed_score,
            mastery_status=payload.mastery_status,
            notes=payload.notes,
            created_by=actor.id,
        )
        db.add(record)
    else:
        existing.surah_name = payload.surah_name or existing.surah_name
        existing.from_ayah = payload.from_ayah if payload.from_ayah else existing.from_ayah
        existing.to_ayah = payload.to_ayah if payload.to_ayah else existing.to_ayah
        existing.juz_number = payload.juz_number if payload.juz_number else existing.juz_number
        existing.track_type = payload.track_type if payload.track_type else existing.track_type
        existing.tajweed_score = payload.tajweed_score if payload.tajweed_score is not None else existing.tajweed_score
        existing.mastery_status = payload.mastery_status if payload.mastery_status else existing.mastery_status
        existing.notes = payload.notes if payload.notes is not None else existing.notes
        existing.educator_id = actor.id
        existing.status = "active"
        existing.sync_version += 1
        existing.updated_at = datetime.now(timezone.utc)
        record = existing

    db.flush()
    db.commit()

    result = QuranProgressOut(
        id=record.id,
        youth_id=record.youth_id,
        educator_id=record.educator_id,
        record_date=record.record_date,
        surah_name=record.surah_name,
        from_ayah=record.from_ayah,
        to_ayah=record.to_ayah,
        juz_number=record.juz_number,
        track_type=record.track_type,
        tajweed_score=record.tajweed_score,
        mastery_status=record.mastery_status,
        notes=record.notes,
        status=record.status,
        sync_version=record.sync_version,
    )

    return result

@router.get("/quran", response_model=list[QuranProgressOut])
@router.get("/quran-progress/{youth_id}", response_model=list[QuranProgressOut])
def list_quran_progress(
    youth_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """List Quran progress for a youth"""
    youth = db.get(UserProfile, youth_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (
        actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)
    ):
        fail(403, "الشاب خارج نطاق صلاحيتك")

    records = db.scalars(
        select(QuranProgress).where(
            QuranProgress.youth_id == youth_id,
            QuranProgress.status == "active",
        ).order_by(QuranProgress.record_date.desc(), QuranProgress.created_at.desc())
    ).all()

    result = []
    for r in records:
        result.append(QuranProgressOut(
            id=r.id,
            youth_id=r.youth_id,
            educator_id=r.educator_id,
            record_date=r.record_date,
            surah_name=r.surah_name,
            from_ayah=r.from_ayah,
            to_ayah=r.to_ayah,
            juz_number=r.juz_number,
            track_type=r.track_type,
            tajweed_score=r.tajweed_score,
            mastery_status=r.mastery_status,
            notes=r.notes,
        ))

    return result


# ===== Phase 2: Mutun Progress =====

@router.post("/mutun", response_model=MutunProgressOut, status_code=201)
@router.post("/mutun-progress", response_model=MutunProgressOut, status_code=201)
def create_mutun_progress(
    payload: MutunProgressCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """Register mutun (scientific text) progress for a youth"""
    ensure_manager(actor)

    youth = db.get(UserProfile, payload.youth_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)):
        fail(403, "الشاب Outside Range صلاحيتك")

    existing = db.get(MutunProgress, str(payload.id)) if payload.id else None
    if existing is not None and existing.youth_id != str(payload.youth_id):
        fail(409, "معرّف سجل المتن مرتبط بشاب آخر")
    if existing is None:
        existing = db.scalar(select(MutunProgress).where(
            MutunProgress.youth_id == payload.youth_id,
            MutunProgress.record_date == payload.record_date,
            MutunProgress.matn_name == payload.matn_name,
            MutunProgress.chapter_title == payload.chapter_title,
            MutunProgress.from_line == payload.from_line,
            MutunProgress.to_line == payload.to_line,
            MutunProgress.status == "active",
        ))
    created = existing is None

    if existing is None:
        record = MutunProgress(
            id=payload.id or str(uuid.uuid4()),
            youth_id=payload.youth_id,
            educator_id=actor.id,
            record_date=payload.record_date,
            matn_name=payload.matn_name,
            chapter_title=payload.chapter_title,
            from_line=payload.from_line,
            to_line=payload.to_line,
            memorized=payload.memorized,
            understood=payload.understood,
            recitation_passed=payload.recitation_passed,
            notes=payload.notes,
            created_by=actor.id,
        )
        db.add(record)
    else:
        existing.chapter_title = payload.chapter_title if payload.chapter_title is not None else existing.chapter_title
        existing.record_date = payload.record_date
        existing.from_line = payload.from_line if payload.from_line is not None else existing.from_line
        existing.to_line = payload.to_line if payload.to_line is not None else existing.to_line
        existing.memorized = payload.memorized if payload.memorized is not None else existing.memorized
        existing.understood = payload.understood if payload.understood is not None else existing.understood
        existing.recitation_passed = payload.recitation_passed if payload.recitation_passed is not None else existing.recitation_passed
        existing.notes = payload.notes if payload.notes is not None else existing.notes
        existing.educator_id = actor.id
        existing.status = "active"
        existing.sync_version += 1
        existing.updated_at = datetime.now(timezone.utc)
        record = existing

    db.flush()
    db.commit()

    result = MutunProgressOut(
        id=record.id,
        youth_id=record.youth_id,
        educator_id=record.educator_id,
        record_date=record.record_date,
        matn_name=record.matn_name,
        chapter_title=record.chapter_title,
        from_line=record.from_line,
        to_line=record.to_line,
        memorized=record.memorized,
        understood=record.understood,
        recitation_passed=record.recitation_passed,
        notes=record.notes,
        status=record.status,
        sync_version=record.sync_version,
    )

    return result

@router.get("/mutun", response_model=list[MutunProgressOut])
@router.get("/mutun-progress/{youth_id}", response_model=list[MutunProgressOut])
def list_mutun_progress(
    youth_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    """List mutun progress for a youth"""
    youth = db.get(UserProfile, youth_id)
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(422, "الشاب غير موجود أو غير فعال")
    if actor.id != youth.id and (
        actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)
    ):
        fail(403, "الشاب خارج نطاق صلاحيتك")

    records = db.scalars(
        select(MutunProgress).where(
            MutunProgress.youth_id == youth_id,
            MutunProgress.status == "active",
        ).order_by(MutunProgress.record_date.desc(), MutunProgress.created_at.desc())
    ).all()

    result = []
    for r in records:
        result.append(MutunProgressOut(
            id=r.id,
            youth_id=r.youth_id,
            educator_id=r.educator_id,
            record_date=r.record_date,
            matn_name=r.matn_name,
            chapter_title=r.chapter_title,
            from_line=r.from_line,
            to_line=r.to_line,
            memorized=r.memorized,
            understood=r.understood,
            recitation_passed=r.recitation_passed,
            notes=r.notes,
        ))

    return result
@router.get("/field-attendance", response_model=list[FieldAttendanceOut])
def list_field_attendance(
    session_id: str | None = None,
    youth_id: str | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(FieldAttendanceLog).where(FieldAttendanceLog.status == "active")
    if session_id:
        meeting = db.get(SessionMeeting, session_id)
        if meeting is None or meeting.status != "active":
            fail(404, "اللقاء غير موجود")
        ensure_meeting_scope(db, actor, meeting)
        query = query.where(FieldAttendanceLog.session_id == session_id)
    elif actor.role == "youth":
        query = query.where(FieldAttendanceLog.youth_id == actor.id)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.join(SessionMeeting, SessionMeeting.id == FieldAttendanceLog.session_id).where(
            SessionMeeting.unit_id.in_(unit_ids)
        ) if unit_ids else query.where(False)
    if youth_id:
        ensure_youth_scope(db, actor, youth_id)
        query = query.where(FieldAttendanceLog.youth_id == youth_id)
    records = db.scalars(query.order_by(FieldAttendanceLog.created_at.desc()).limit(500)).all()
    return [field_attendance_out(db, record) for record in records]


def field_attendance_out(db: Session, record: FieldAttendanceLog) -> FieldAttendanceOut:
    try:
        tools_ready = json.loads(record.tools_ready or "[]")
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=500, detail="بيانات الأدوات المسجلة تالفة") from error
    return FieldAttendanceOut(
        id=record.id,
        session_id=record.session_id,
        youth_id=record.youth_id,
        educator_id=record.educator_id,
        attendance_status=record.attendance_status,
        mosque_commitment=record.mosque_commitment,
        tools_ready=tools_ready,
        uniform_compliant=record.uniform_compliant,
        notes=record.notes,
        recorded_at=record.created_at,
        youth_full_name=db.scalar(select(UserProfile.full_name).where(UserProfile.id == record.youth_id)),
        status=record.status,
        sync_version=record.sync_version,
    )


def _json_object(value: str | None, label: str) -> dict[str, object]:
    try:
        decoded = json.loads(value or "{}")
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=500, detail=f"تعذر قراءة {label} المحفوظ") from error
    if not isinstance(decoded, dict):
        raise HTTPException(status_code=500, detail=f"صيغة {label} المحفوظ غير صالحة")
    return decoded


def _course_out(course: CurriculumCourse, actor: UserProfile) -> CurriculumCourseOut:
    guide = _json_object(course.educator_guide_json, "دليل المربي")
    return CurriculumCourseOut(
        id=course.id,
        title=course.title,
        track=course.track,
        description=course.description,
        stage_id=course.stage_id,
        educator_guide=guide if actor.role in MANAGER_ROLES else {},
        order_index=course.order_index,
        status=course.status,
        created_at=course.created_at,
        updated_at=course.updated_at,
    )


def _lesson_out(lesson: CurriculumLesson, actor: UserProfile) -> CurriculumLessonOut:
    guide = _json_object(lesson.educator_guide_json, "دليل المربي")
    return CurriculumLessonOut(
        id=lesson.id,
        course_id=lesson.course_id,
        title=lesson.title,
        description=lesson.description,
        daily_benefit=lesson.daily_benefit,
        content=lesson.content,
        educator_guide=guide if actor.role in MANAGER_ROLES else {},
        order_index=lesson.order_index,
        status=lesson.status,
        created_at=lesson.created_at,
        updated_at=lesson.updated_at,
    )


@router.get("/curriculum/courses", response_model=list[CurriculumCourseOut])
def list_curriculum_courses(
    track: str | None = None,
    stage_id: str | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(CurriculumCourse).where(CurriculumCourse.status == "active")
    if track:
        query = query.where(CurriculumCourse.track == track)
    if stage_id:
        query = query.where(
            (CurriculumCourse.stage_id == stage_id) | CurriculumCourse.stage_id.is_(None)
        )
    courses = db.scalars(query.order_by(CurriculumCourse.order_index, CurriculumCourse.title)).all()
    return [_course_out(course, actor) for course in courses]


@router.post("/curriculum/courses", response_model=CurriculumCourseOut, status_code=201)
def save_curriculum_course(
    payload: CurriculumCourseCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_manager(actor)
    if payload.stage_id and db.get(EducationalStage, payload.stage_id) is None:
        fail(422, "المرحلة التربوية غير موجودة")
    record = db.get(CurriculumCourse, payload.id) if payload.id else None
    is_new = record is None
    if record is None:
        record = CurriculumCourse(id=payload.id or str(uuid.uuid4()), created_by=actor.id)
        db.add(record)
    for key, value in payload.model_dump(exclude={"id", "educator_guide"}).items():
        setattr(record, key, value)
    record.educator_guide_json = json.dumps(payload.educator_guide, ensure_ascii=False)
    record.status = "active"
    if not is_new:
        record.sync_version += 1
        record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return _course_out(record, actor)


@router.get("/curriculum/lessons", response_model=list[CurriculumLessonOut])
def list_curriculum_lessons(
    course_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    course = db.get(CurriculumCourse, course_id)
    if course is None or course.status != "active":
        fail(404, "المقرر غير موجود")
    lessons = db.scalars(select(CurriculumLesson).where(
        CurriculumLesson.course_id == course_id,
        CurriculumLesson.status == "active",
    ).order_by(CurriculumLesson.order_index, CurriculumLesson.title)).all()
    return [_lesson_out(lesson, actor) for lesson in lessons]


@router.post("/curriculum/lessons", response_model=CurriculumLessonOut, status_code=201)
def save_curriculum_lesson(
    payload: CurriculumLessonCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_manager(actor)
    course = db.get(CurriculumCourse, payload.course_id)
    if course is None or course.status != "active":
        fail(422, "المقرر غير موجود أو مؤرشف")
    record = db.get(CurriculumLesson, payload.id) if payload.id else None
    if record is not None and record.course_id != payload.course_id:
        fail(409, "معرّف الدرس مرتبط بمقرر آخر")
    is_new = record is None
    if record is None:
        record = CurriculumLesson(id=payload.id or str(uuid.uuid4()), created_by=actor.id)
        db.add(record)
    for key, value in payload.model_dump(exclude={"id", "educator_guide"}).items():
        setattr(record, key, value)
    record.educator_guide_json = json.dumps(payload.educator_guide, ensure_ascii=False)
    record.status = "active"
    if not is_new:
        record.sync_version += 1
        record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return _lesson_out(record, actor)


def _ensure_lesson_youth_scope(db: Session, actor: UserProfile, lesson_id: str, youth_id: str) -> CurriculumLesson:
    lesson = db.get(CurriculumLesson, lesson_id)
    youth = db.get(UserProfile, youth_id)
    if lesson is None or lesson.status != "active":
        fail(404, "الدرس غير موجود")
    if youth is None or youth.role != "youth" or youth.status != "active":
        fail(404, "الشاب غير موجود")
    if actor.id != youth.id and (
        actor.role not in MANAGER_ROLES or not can_manage_unit(db, actor, youth.unit_id)
    ):
        fail(403, "الشاب خارج نطاق صلاحيتك")
    return lesson


@router.get("/curriculum/lessons/{lesson_id}/mastery", response_model=list[CurriculumLessonAttendanceOut])
def list_lesson_mastery(
    lesson_id: str,
    youth_id: str | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    lesson = db.get(CurriculumLesson, lesson_id)
    if lesson is None or lesson.status != "active":
        fail(404, "الدرس غير موجود")
    query = select(YouthLessonMastery).where(
        YouthLessonMastery.lesson_id == lesson_id,
        YouthLessonMastery.status == "active",
    )
    if youth_id:
        _ensure_lesson_youth_scope(db, actor, lesson_id, youth_id)
        query = query.where(YouthLessonMastery.youth_id == youth_id)
    elif actor.role == "youth":
        query = query.where(YouthLessonMastery.youth_id == actor.id)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.join(UserProfile, UserProfile.id == YouthLessonMastery.youth_id).where(
            UserProfile.unit_id.in_(unit_ids)
        ) if unit_ids else query.where(False)
    return db.scalars(query.order_by(YouthLessonMastery.updated_at.desc()).limit(500)).all()


@router.post("/curriculum/mastery", response_model=CurriculumLessonAttendanceOut, status_code=201)
def save_lesson_mastery(
    payload: CurriculumLessonAttendanceCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    _ensure_lesson_youth_scope(db, actor, payload.lesson_id, payload.youth_id)
    record = db.get(YouthLessonMastery, payload.id) if payload.id else None
    if record is not None and (
        record.lesson_id != payload.lesson_id or record.youth_id != payload.youth_id
    ):
        fail(409, "معرّف متابعة الدرس مرتبط ببيانات أخرى")
    if record is None:
        record = db.scalar(select(YouthLessonMastery).where(
            YouthLessonMastery.lesson_id == payload.lesson_id,
            YouthLessonMastery.youth_id == payload.youth_id,
        ))
    is_new = record is None
    if record is None:
        record = YouthLessonMastery(
            id=payload.id or str(uuid.uuid4()),
            lesson_id=payload.lesson_id,
            youth_id=payload.youth_id,
            created_by=actor.id,
        )
        db.add(record)
    if actor.role == "youth":
        record.educator_approved = False
    record.attended = payload.attended
    record.summary_text = payload.summary_text
    record.practical_application = payload.practical_application
    record.status = "active"
    if not is_new:
        record.sync_version += 1
        record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


@router.patch("/curriculum/mastery/{mastery_id}/approve", response_model=CurriculumLessonAttendanceOut)
def approve_lesson_mastery(
    mastery_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    ensure_manager(actor)
    record = db.get(YouthLessonMastery, mastery_id)
    if record is None or record.status != "active":
        fail(404, "متابعة الدرس غير موجودة")
    _ensure_lesson_youth_scope(db, actor, record.lesson_id, record.youth_id)
    record.educator_approved = True
    record.sync_version += 1
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


def _schedule_conflicts(
    db: Session,
    unit_id: str,
    start_time: datetime,
    end_time: datetime,
    exclude_id: str | None = None,
) -> list[ScheduleEvent | ScheduleEventOut]:
    query = select(ScheduleEvent).where(
        ScheduleEvent.org_unit_id == unit_id,
        ScheduleEvent.status == "active",
        ScheduleEvent.start_time < end_time,
        ScheduleEvent.end_time > start_time,
    )
    if exclude_id:
        query = query.where(ScheduleEvent.id != exclude_id)
    events = db.scalars(query.order_by(ScheduleEvent.start_time).limit(50)).all()
    start_utc = _as_utc(start_time)
    end_utc = _as_utc(end_time)
    meeting_rows = db.scalars(select(SessionMeeting).where(
        SessionMeeting.unit_id == unit_id,
        SessionMeeting.status == "active",
        SessionMeeting.meeting_date >= start_utc.date() - timedelta(days=1),
        SessionMeeting.meeting_date <= end_utc.date() + timedelta(days=1),
    )).all()
    meeting_conflicts = []
    for meeting in meeting_rows:
        meeting_start = _as_utc(datetime.combine(meeting.meeting_date, meeting.start_time))
        meeting_end = _as_utc(datetime.combine(meeting.meeting_date, meeting.end_time))
        if meeting_start < end_utc and meeting_end > start_utc:
            meeting_conflicts.append(_meeting_as_schedule(meeting))
    return sorted([*events, *meeting_conflicts], key=lambda event: _as_utc(event.start_time))[:50]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _meeting_as_schedule(meeting: SessionMeeting) -> ScheduleEventOut:
    return ScheduleEventOut(
        id=meeting.id,
        org_unit_id=meeting.unit_id,
        title=meeting.title,
        event_type=meeting.meeting_type,
        start_time=_as_utc(datetime.combine(meeting.meeting_date, meeting.start_time)),
        end_time=_as_utc(datetime.combine(meeting.meeting_date, meeting.end_time)),
        required_tools_json="[]",
        is_exam_period=False,
        status=meeting.status,
        sync_version=meeting.sync_version,
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
    )


@router.get("/schedule/conflicts", response_model=ConflictCheckResult)
def check_schedule_conflicts(
    org_unit_id: str,
    start_time: datetime,
    end_time: datetime,
    exclude_id: str | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if end_time <= start_time:
        fail(422, "وقت انتهاء الموعد يجب أن يكون بعد وقت بدايته")
    if not can_manage_unit(db, actor, org_unit_id) and actor.unit_id != org_unit_id:
        fail(403, "الوحدة خارج نطاق صلاحيتك")
    conflicts = _schedule_conflicts(db, org_unit_id, start_time, end_time, exclude_id)
    return ConflictCheckResult(
        has_conflict=bool(conflicts),
        conflicting_events=conflicts,
        message="يوجد تعارض في هذا التوقيت" if conflicts else "لا يوجد تعارض في التوقيت المحدد",
    )


@router.get("/schedule", response_model=list[ScheduleEventOut])
def list_schedule(
    org_unit_id: str | None = None,
    from_time: datetime | None = None,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(ScheduleEvent).where(ScheduleEvent.status == "active")
    if org_unit_id:
        if not can_manage_unit(db, actor, org_unit_id) and actor.unit_id != org_unit_id:
            fail(403, "الوحدة خارج نطاق صلاحيتك")
        query = query.where(ScheduleEvent.org_unit_id == org_unit_id)
    elif actor.role == "youth":
        query = query.where(ScheduleEvent.org_unit_id == actor.unit_id) if actor.unit_id else query.where(False)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        query = query.where(ScheduleEvent.org_unit_id.in_(unit_ids)) if unit_ids else query.where(False)
    if from_time:
        query = query.where(ScheduleEvent.end_time >= from_time)
    events = db.scalars(query.order_by(ScheduleEvent.start_time).limit(500)).all()
    meeting_query = select(SessionMeeting).where(SessionMeeting.status == "active")
    if org_unit_id:
        meeting_query = meeting_query.where(SessionMeeting.unit_id == org_unit_id)
    elif actor.role == "youth":
        meeting_query = meeting_query.where(SessionMeeting.unit_id == actor.unit_id) if actor.unit_id else meeting_query.where(False)
    elif not is_admin(actor.role):
        unit_ids = sorted(visible_unit_ids(db, actor) or set())
        meeting_query = meeting_query.where(SessionMeeting.unit_id.in_(unit_ids)) if unit_ids else meeting_query.where(False)
    if from_time:
        meeting_query = meeting_query.where(SessionMeeting.meeting_date >= _as_utc(from_time).date())
    meetings = db.scalars(meeting_query.order_by(SessionMeeting.meeting_date, SessionMeeting.start_time).limit(500)).all()
    return sorted(
        [*events, *[_meeting_as_schedule(meeting) for meeting in meetings]],
        key=lambda event: _as_utc(event.start_time),
    )[:500]


def _save_schedule_event(
    db: Session,
    actor: UserProfile,
    payload: ScheduleEventCreate,
    record_id: str | None = None,
) -> ScheduleEvent:
    ensure_manager(actor)
    unit_id = payload.org_unit_id
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None or unit.status != "active" or not can_manage_unit(db, actor, unit_id):
        fail(403, "الوحدة خارج نطاق صلاحيتك")
    record = db.get(ScheduleEvent, record_id or payload.id) if record_id or payload.id else None
    if record is not None and record.org_unit_id != unit_id:
        fail(403, "لا يمكن نقل الموعد بين وحدات خارج نطاق صلاحيتك")
    conflicts = _schedule_conflicts(
        db, unit_id, payload.start_time, payload.end_time, record.id if record else None
    )
    if conflicts and not payload.allow_conflicts:
        conflict_titles = "، ".join(event.title for event in conflicts[:3])
        fail(409, f"يتعارض الموعد مع: {conflict_titles}. راجع قائمة التعارضات قبل المتابعة.")
    if record is None:
        record = ScheduleEvent(id=payload.id or str(uuid.uuid4()), created_by=actor.id)
        db.add(record)
    else:
        record.sync_version += 1
        record.updated_at = datetime.now(timezone.utc)
    record.org_unit_id = unit_id
    record.title = payload.title
    record.event_type = payload.event_type
    record.start_time = payload.start_time
    record.end_time = payload.end_time
    record.required_tools_json = json.dumps(payload.required_tools, ensure_ascii=False)
    record.is_exam_period = payload.is_exam_period
    record.device_id = payload.device_id
    record.status = "active"
    return record


@router.post("/schedule", response_model=ScheduleEventOut, status_code=201)
def create_schedule_event(
    payload: ScheduleEventCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record = _save_schedule_event(db, actor, payload)
    db.commit()
    db.refresh(record)
    return record


@router.patch("/schedule/{event_id}", response_model=ScheduleEventOut)
def update_schedule_event(
    event_id: str,
    payload: ScheduleEventCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    current = db.get(ScheduleEvent, event_id)
    if current is None or current.status != "active":
        fail(404, "الموعد غير موجود")
    record = _save_schedule_event(db, actor, payload, event_id)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/schedule/{event_id}", response_model=ScheduleEventOut)
def archive_schedule_event(
    event_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record = db.get(ScheduleEvent, event_id)
    if record is None or record.status != "active":
        fail(404, "الموعد غير موجود")
    if not can_manage_unit(db, actor, record.org_unit_id):
        fail(403, "لا تملك صلاحية إدارة هذا الموعد")
    record.status = "archived"
    record.sync_version += 1
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record
