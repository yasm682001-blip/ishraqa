import csv
import io
import json
import secrets
import string
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, can_manage_unit, ensure_can_manage_user, is_admin, visible_unit_ids
from app.core.security import hash_password
from app.models import (
    AttendanceRecord,
    AuditLog,
    Badge,
    CertificateIssued,
    BrotherhoodInteraction,
    Domain,
    EducationalStage,
    Evaluation,
    Notification,
    OrganizationalUnit,
    ParentMessage,
    ParentStudentLink,
    PointsLedger,
    QuranProgress,
    MutunProgress,
    AcademicProfile,
    ExamResult,
    WeeklyStudyPlan,
    ReformerCompassLog,
    RewardItem,
    RewardRedemption,
    ShariaQABank,
    SessionMeeting,
    UserProfile,
    UserBadge,
    ZadCompletion,
    ZadDailyItem,
)
from app.schemas_phase4 import (
    ArchiveEntryOut,
    BulkImportResult,
    BulkImportUser,
    CertificateCreate,
    CertificateOut,
    CertificateVerification,
    NotificationOut,
    ParentLinkCreate,
    ParentLinkOut,
    ParentLinkRequestOut,
    ParentLinkUpdate,
    ParentMessageCreate,
    ParentMessageOut,
    StudentSummary,
    BadgeProgressOut,
    BrotherhoodCompanionOut,
    BrotherhoodInteractionCreate,
    BrotherhoodInteractionOut,
    BrotherhoodInteractionUpdate,
    GamificationSummaryOut,
    RewardItemCreate,
    RewardItemOut,
    RewardRedemptionCreate,
    RewardRedemptionOut,
    RewardRedemptionReview,
    ShariaQuestionCreate,
    ShariaQuestionOut,
    ShariaQuestionReview,
)
from app.services.notification_service import notify_user

router = APIRouter(prefix="/api/v1", tags=["phase-4"])
MANAGER_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "educator"}
BADGE_TRACK_ALIASES = {
    "ثبات وعبادة": "worship_mosque",
    "انضباط وأدوات": "academic_admin",
    "علم وتفوق": "quran_sciences",
    "إصلاح وأخوة": "brotherhood_compass",
}


def fail(status_code: int, detail: str) -> None:
    raise HTTPException(status_code=status_code, detail=detail)


def ensure_active_student(db: Session, student_id: str) -> UserProfile:
    student = db.get(UserProfile, student_id)
    if student is None or student.role != "youth" or student.status != "active":
        fail(404, "الشاب غير موجود أو غير فعال")
    return student


def ensure_parent_link(db: Session, parent_id: str, student_id: str) -> ParentStudentLink:
    link = db.scalar(
        select(ParentStudentLink).where(
            ParentStudentLink.parent_id == parent_id,
            ParentStudentLink.student_id == student_id,
            ParentStudentLink.status == "active",
        )
    )
    if link is None:
        fail(403, "لا يوجد ربط معتمد بين ولي الأمر والشاب")
    return link


def parent_visibility_settings(
    db: Session,
    actor: UserProfile,
    student_id: str,
) -> dict[str, object] | None:
    if actor.role != "parent":
        return None
    link = ensure_parent_link(db, actor.id, student_id)
    try:
        visibility = json.loads(link.visibility_settings_json or "{}")
    except json.JSONDecodeError:
        fail(500, "إعدادات خصوصية ربط الأسرة غير صالحة")
    if not isinstance(visibility, dict):
        fail(500, "إعدادات خصوصية ربط الأسرة غير صالحة")
    return visibility


def parent_can_view_track(visibility: dict[str, object] | None, track: str) -> bool:
    if visibility is None:
        return True
    track = BADGE_TRACK_ALIASES.get(track, track)
    settings = {
        "worship_mosque": ("worship",),
        "quran_sciences": ("quran",),
        "academic_admin": ("academic",),
        "brotherhood_compass": ("brotherhood", "compass"),
        "general": ("points",),
    }
    return all(visibility.get(field, True) is not False for field in settings.get(track, ("points",)))


def ensure_student_scope(db: Session, actor: UserProfile, student_id: str, allow_self: bool = True) -> UserProfile:
    student = ensure_active_student(db, student_id)
    if actor.role == "parent":
        ensure_parent_link(db, actor.id, student.id)
        return student
    if allow_self and actor.role == "youth" and actor.id == student.id:
        return student
    if actor.role in MANAGER_ROLES and can_manage_unit(db, actor, student.unit_id):
        return student
    fail(403, "الشاب خارج نطاق صلاحيتك")


def make_link_code(db: Session) -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        if not db.scalar(select(UserProfile.id).where(UserProfile.link_code == code)):
            return code
    fail(500, "تعذر إنشاء رمز ربط فريد")


@router.post("/parent/links", response_model=ParentLinkOut, status_code=201)
def request_parent_link(
    payload: ParentLinkCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "parent":
        fail(403, "بوابة الربط متاحة لولي الأمر فقط")
    student = db.scalar(
        select(UserProfile).where(
            UserProfile.link_code == payload.link_code,
            UserProfile.role == "youth",
            UserProfile.status == "active",
        )
    )
    if student is None:
        fail(404, "رمز الربط غير صالح")
    link = db.scalar(
        select(ParentStudentLink).where(
            ParentStudentLink.parent_id == actor.id,
            ParentStudentLink.student_id == student.id,
        )
    )
    should_notify = link is None or link.status != "pending"
    if link is None:
        link = ParentStudentLink(
            id=payload.id or str(uuid.uuid4()),
            parent_id=actor.id,
            student_id=student.id,
            link_code=payload.link_code,
            relationship=payload.relationship,
            status="pending",
            created_by=actor.id,
        )
        db.add(link)
    elif link.status != "active":
        link.link_code = payload.link_code
        link.relationship = payload.relationship
        link.status = "pending"
    db.flush()
    if should_notify:
        notify_user(
            db, student.id, "طلب ربط ولي أمر",
            "يرجى مراجعة طلب ربط ولي الأمر والموافقة عليه.",
            "parent_link", "/parent/link-requests", actor.id,
        )
    db.commit()
    db.refresh(link)
    return link


@router.get("/parent/links", response_model=list[ParentLinkOut])
def list_parent_links(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "parent":
        fail(403, "هذه القائمة متاحة لولي الأمر فقط")
    return db.scalars(
        select(ParentStudentLink)
        .where(ParentStudentLink.parent_id == actor.id, ParentStudentLink.status != "archived")
        .order_by(ParentStudentLink.created_at.desc())
    ).all()


@router.get("/parent/link-requests", response_model=list[ParentLinkRequestOut])
def list_student_link_requests(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "youth":
        fail(403, "طلبات الربط متاحة للشاب المعني فقط")
    rows = db.execute(
        select(ParentStudentLink, UserProfile)
        .join(UserProfile, UserProfile.id == ParentStudentLink.parent_id)
        .where(
            ParentStudentLink.student_id == actor.id,
            ParentStudentLink.status.in_(("pending", "active")),
            UserProfile.status == "active",
        )
        .order_by(ParentStudentLink.created_at.desc())
    ).all()
    return [
        {**ParentLinkOut.model_validate(link).model_dump(), "parent_name": parent.full_name}
        for link, parent in rows
    ]


@router.get("/parent/students")
def list_linked_students(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "parent":
        fail(403, "بوابة ولي الأمر متاحة لولي الأمر فقط")
    rows = db.execute(
        select(ParentStudentLink, UserProfile)
        .join(UserProfile, UserProfile.id == ParentStudentLink.student_id)
        .where(
            ParentStudentLink.parent_id == actor.id,
            ParentStudentLink.status == "active",
            UserProfile.status == "active",
        )
        .order_by(UserProfile.full_name)
    ).all()
    return [
        {
            "id": student.id,
            "full_name": student.full_name,
            "stage_id": student.stage_id,
            "unit_id": student.unit_id,
            "link_id": link.id,
            "relationship": link.relationship,
        }
        for link, student in rows
    ]


@router.patch("/parent/links/{link_id}", response_model=ParentLinkOut)
def update_parent_link(
    link_id: str,
    payload: ParentLinkUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    link = db.get(ParentStudentLink, link_id)
    if link is None or link.status == "archived":
        fail(404, "طلب الربط غير موجود")
    if actor.role == "parent":
        if actor.id != link.parent_id or payload.status != "archived":
            fail(403, "لا يمكن لولي الأمر اعتماد طلب الربط")
    elif actor.role == "youth":
        if actor.id != link.student_id or payload.status != "active":
            fail(403, "لا يمكن اعتماد هذا الطلب")
    elif actor.role in MANAGER_ROLES:
        ensure_student_scope(db, actor, link.student_id, allow_self=False)
    else:
        fail(403, "لا تملك صلاحية إدارة طلب الربط")
    link.status = payload.status
    db.flush()
    if payload.status == "active":
        notify_user(
            db, link.parent_id, "تم اعتماد ربط الابن",
            "أصبح بإمكانك متابعة بيانات الشاب من بوابة ولي الأمر.",
            "parent_link", "/parent", actor.id,
        )
    db.commit()
    db.refresh(link)
    return link


@router.get("/parent/students/{student_id}/summary", response_model=StudentSummary)
def parent_student_summary(
    student_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "parent":
        fail(403, "هذا الملخص متاح لولي الأمر فقط")
    student = ensure_student_scope(db, actor, student_id, allow_self=False)
    visibility = parent_visibility_settings(db, actor, student.id)
    if visibility is None:
        fail(500, "تعذر تحميل إعدادات خصوصية ربط الأسرة")

    def visible(field: str) -> bool:
        return visibility.get(field, True) is not False

    attendance_rows = db.execute(
        select(AttendanceRecord, SessionMeeting)
        .join(SessionMeeting, SessionMeeting.id == AttendanceRecord.session_id)
        .where(
            AttendanceRecord.user_id == student.id,
            AttendanceRecord.status == "active",
            SessionMeeting.status == "active",
        )
        .order_by(SessionMeeting.meeting_date.desc(), SessionMeeting.start_time.desc())
    ).all()
    attendance_count = len(attendance_rows)
    attended_count = sum(record.attendance_status in {"present", "late"} for record, _ in attendance_rows)
    attendance = [
        {
            "id": record.id,
            "title": meeting.title,
            "meeting_date": meeting.meeting_date,
            "attendance_status": record.attendance_status,
        }
        for record, meeting in attendance_rows
    ]
    if not visible("attendance"):
        attendance = []
        attendance_count = 0
        attended_count = 0
    evaluations = db.scalars(
        select(Evaluation)
        .where(Evaluation.user_id == student.id, Evaluation.status == "active")
        .order_by(Evaluation.evaluated_at.desc())
    ).all() if visible("academic") else []
    evaluation_data = [
        {
            "id": item.id,
            "domain_id": item.domain_id,
            "period": item.period,
            "score": item.score,
            "notes": item.notes,
            "strengths": item.strengths,
            "improvements": item.improvements,
            "evaluated_at": item.evaluated_at,
        }
        for item in evaluations
    ]
    point_rows = db.scalars(
        select(PointsLedger)
        .where(PointsLedger.user_id == student.id, PointsLedger.status == "active")
        .order_by(PointsLedger.created_at.desc())
    ).all()
    visible_point_rows = [
        item for item in point_rows
        if parent_can_view_track(visibility, item.track)
    ]
    completions = db.scalars(
        select(ZadCompletion).where(
            ZadCompletion.user_id == student.id,
            ZadCompletion.status == "active",
            ZadCompletion.is_completed.is_(True),
        )
    ).all() if visible("zad") else []

    available_items = db.scalar(
        select(func.count()).select_from(ZadDailyItem).where(
            ZadDailyItem.status.in_(["approved", "scheduled"]),
            ZadDailyItem.target_date <= date.today(),
            (ZadDailyItem.stage_id.is_(None) | (ZadDailyItem.stage_id == student.stage_id)),
        )
    ) or 0 if visible("zad") else 0
    certificates = db.scalars(
        select(CertificateIssued)
        .where(CertificateIssued.user_id == student.id, CertificateIssued.status == "active")
        .order_by(CertificateIssued.created_at.desc())
    ).all() if visible("certificates") else []
    academic_profile = None
    if visible("academic"):
        profile = db.scalar(select(AcademicProfile).where(AcademicProfile.user_id == student.id))
        exam_results = db.scalars(
            select(ExamResult)
            .where(ExamResult.user_id == student.id, ExamResult.status == "active")
            .order_by(ExamResult.exam_date.desc())
        ).all()
        if profile is not None:
            academic_profile = {
                "academic_stage": profile.academic_stage,
                "major": profile.major,
                "goal_for_season": profile.goal_for_season,
                "exam_mode_active": profile.exam_mode_active,
                "average_exam_score": round(
                    sum(item.score / item.max_score * 100 for item in exam_results) / len(exam_results), 1
                ) if exam_results else None,
            }
    quran_progress = []
    if visible("quran"):
        quran_progress = [
            {"surah_name": item.surah_name, "mastery_status": item.mastery_status, "record_date": item.record_date}
            for item in db.scalars(
                select(QuranProgress)
                .where(QuranProgress.youth_id == student.id, QuranProgress.status == "active")
                .order_by(QuranProgress.record_date.desc())
                .limit(20)
            ).all()
        ]
    mutun_progress = []
    if visible("mutun"):
        mutun_progress = [
            {
                "matn_name": item.matn_name,
                "memorized": item.memorized,
                "understood": item.understood,
                "recitation_passed": item.recitation_passed,
                "record_date": item.record_date,
            }
            for item in db.scalars(
                select(MutunProgress)
                .where(MutunProgress.youth_id == student.id, MutunProgress.status == "active")
                .order_by(MutunProgress.record_date.desc())
                .limit(20)
            ).all()
        ]
    reformer_compass = []
    if visible("compass"):
        reformer_compass = [
            {"title": item.title, "category": item.category, "log_date": item.log_date}
            for item in db.scalars(
                select(ReformerCompassLog)
                .where(ReformerCompassLog.user_id == student.id, ReformerCompassLog.status == "active")
                .order_by(ReformerCompassLog.log_date.desc())
                .limit(20)
            ).all()
        ]
    brotherhood_count = 0
    if visible("brotherhood"):
        brotherhood_count = int(db.scalar(
            select(func.count(BrotherhoodInteraction.id)).where(
                ((BrotherhoodInteraction.sender_id == student.id) | (BrotherhoodInteraction.receiver_id == student.id)),
                BrotherhoodInteraction.status == "active",
            )
        ) or 0)
    return StudentSummary(
        id=student.id,
        full_name=student.full_name,
        stage_id=student.stage_id,
        unit_id=student.unit_id,
        attendance_rate=round(100 * attended_count / attendance_count, 1) if attendance_count else 0,
        points_total=sum(item.points for item in visible_point_rows),
        average_evaluation=round(sum(item.score for item in evaluations) / len(evaluations), 2) if evaluations else None,
        zad_completed=len(completions),
        zad_total=available_items,
        attendance=attendance,
        evaluations=evaluation_data,
        points=[
            {
                "id": item.id,
                "points": item.points,
                "track": item.track,
                "reason": item.reason,
                "created_at": item.created_at,
            }
            for item in visible_point_rows
        ],
        certificates=certificates,
        academic_profile=academic_profile,
        quran_progress=quran_progress,
        mutun_progress=mutun_progress,
        reformer_compass=reformer_compass,
        brotherhood_count=brotherhood_count,
    )


@router.get("/parent/students/{student_id}/links", response_model=list[ParentLinkOut])
def list_student_parent_links(
    student_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "لا تملك صلاحية عرض أولياء الأمر")
    ensure_student_scope(db, actor, student_id, allow_self=False)
    return db.scalars(
        select(ParentStudentLink).where(
            ParentStudentLink.student_id == student_id,
            ParentStudentLink.status == "active",
        )
    ).all()


def message_access(db: Session, actor: UserProfile, student_id: str, parent_id: str | None = None) -> tuple[UserProfile, UserProfile | None]:
    student = ensure_active_student(db, student_id)
    if actor.role == "parent":
        ensure_parent_link(db, actor.id, student.id)
        if parent_id is not None and parent_id != actor.id:
            fail(403, "المحادثة خارج نطاق ولي الأمر")
        return student, actor
    if actor.role != "educator" or not can_manage_unit(db, actor, student.unit_id):
        fail(403, "محادثات ولي الأمر متاحة لولي الأمر والمربي المسؤول فقط")
    parent = db.get(UserProfile, parent_id) if parent_id else None
    if parent_id:
        link = db.scalar(
            select(ParentStudentLink).where(
                ParentStudentLink.parent_id == parent_id,
                ParentStudentLink.student_id == student.id,
                ParentStudentLink.status == "active",
            )
        )
        if parent is None or parent.role != "parent" or parent.status != "active" or link is None:
            fail(403, "ولي الأمر غير مرتبط بالشاب")
    return student, parent


@router.get("/parent/messages", response_model=list[ParentMessageOut])
def list_parent_messages(
    student_id: str = Query(min_length=1),
    parent_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    message_access(db, actor, student_id, parent_id)
    query = select(ParentMessage).where(
        ParentMessage.student_id == student_id,
        ParentMessage.status == "active",
    )
    if actor.role == "parent":
        query = query.where(ParentMessage.parent_id == actor.id)
    elif actor.role == "educator":
        query = query.where(ParentMessage.educator_id == actor.id)
    elif parent_id:
        query = query.where(ParentMessage.parent_id == parent_id)
    messages = db.scalars(query.order_by(ParentMessage.created_at)).all()
    for message in messages:
        if message.sender_id != actor.id and not message.is_read:
            message.is_read = True
    db.commit()
    return messages


@router.post("/parent/messages", response_model=ParentMessageOut, status_code=201)
def send_parent_message(
    payload: ParentMessageCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in {"parent", "educator"}:
        fail(403, "إرسال الرسائل متاح لولي الأمر ومربي المجموعة")
    if actor.role == "parent" and payload.is_absence_request:
        pass
    elif payload.is_absence_request:
        fail(403, "الاستئذان المسبق متاح لولي الأمر فقط")
    student, parent = message_access(db, actor, payload.student_id, payload.parent_id)
    if actor.role == "parent":
        parent = actor
        unit = db.get(OrganizationalUnit, student.unit_id) if student.unit_id else None
        educator_id = unit.supervisor_id if unit else None
        educator = db.get(UserProfile, educator_id) if educator_id else None
        if educator is None or educator.role != "educator" or educator.status != "active":
            educator = db.scalar(
                select(UserProfile).where(
                    UserProfile.unit_id == student.unit_id,
                    UserProfile.role == "educator",
                    UserProfile.status == "active",
                )
            )
        if educator is None:
            fail(422, "لا يوجد مربي مكلّف بالمجموعة لاستلام الرسالة")
        educator_id = educator.id
        recipient_id = educator_id
    else:
        if parent is None:
            fail(422, "اختر ولي الأمر المرتبط بالشاب")
        educator_id = actor.id
        recipient_id = parent.id
    if payload.is_absence_request and payload.absence_date is None:
        fail(422, "حدد تاريخ الاستئذان")
    if not payload.is_absence_request and payload.absence_date is not None:
        fail(422, "لا يمكن تحديد تاريخ غياب دون طلب استئذان")
    if not payload.message.strip():
        fail(422, "اكتب نص الرسالة")
    if payload.id:
        existing = db.get(ParentMessage, payload.id)
        if existing is not None:
            if (
                existing.sender_id == actor.id
                and existing.student_id == student.id
                and existing.parent_id == parent.id
                and existing.message == payload.message.strip()
                and existing.is_absence_request == payload.is_absence_request
                and existing.absence_date == payload.absence_date
            ):
                return existing
            fail(409, "معرّف الرسالة مرتبط برسالة أخرى")
    message = ParentMessage(
        id=payload.id,
        parent_id=parent.id,
        educator_id=educator_id,
        student_id=student.id,
        sender_id=actor.id,
        message=payload.message.strip(),
        is_absence_request=payload.is_absence_request,
        absence_date=payload.absence_date,
        is_read=False,
        created_by=actor.id,
    )
    db.add(message)
    notify_user(
        db,
        recipient_id,
        "رسالة تربوية جديدة",
        f"وصلتك رسالة بخصوص {student.full_name}: {payload.message[:250]}",
        "parent_message",
        "/parent-messages" if actor.role == "parent" else "/parent",
        actor.id,
    )
    db.commit()
    db.refresh(message)
    return message


@router.post("/parent/messages/{message_id}/read", response_model=ParentMessageOut)
def mark_parent_message_read(
    message_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    message = db.get(ParentMessage, message_id)
    if message is None or message.status != "active":
        fail(404, "الرسالة غير موجودة")
    if actor.id == message.sender_id:
        fail(409, "لا يمكن تسجيل قراءة رسالة أرسلتها")
    if actor.id not in {message.parent_id, message.educator_id}:
        fail(403, "الرسالة خارج نطاق صلاحيتك")
    ensure_student_scope(db, actor, message.student_id, allow_self=False)
    message.is_read = True
    db.commit()
    db.refresh(message)
    return message


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    return db.scalars(
        select(Notification)
        .where(Notification.user_id == actor.id, Notification.status == "active")
        .order_by(Notification.created_at.desc())
        .limit(limit)
    ).all()


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    notifications = db.scalars(
        select(Notification).where(Notification.user_id == actor.id, Notification.status == "active", Notification.is_read.is_(False))
    ).all()
    for notification in notifications:
        notification.is_read = True
    db.commit()
    return {"updated": len(notifications)}


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    notification = db.get(Notification, notification_id)
    if notification is None or notification.status != "active":
        fail(404, "الإشعار غير موجود")
    if notification.user_id != actor.id:
        fail(403, "الإشعار لا يخص حسابك")
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


@router.get("/certificates", response_model=list[CertificateOut])
def list_certificates(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(CertificateIssued).where(CertificateIssued.status == "active")
    if actor.role == "parent":
        if user_id is not None:
            ensure_student_scope(db, actor, user_id, allow_self=False)
            visibility = parent_visibility_settings(db, actor, user_id)
            if visibility is not None and visibility.get("certificates", True) is False:
                return []
            query = query.where(CertificateIssued.user_id == user_id)
        else:
            links = db.scalars(
                select(ParentStudentLink).where(
                    ParentStudentLink.parent_id == actor.id,
                    ParentStudentLink.status == "active",
                )
            ).all()
            visible_student_ids = []
            for link in links:
                student = db.get(UserProfile, link.student_id)
                if student is None or student.status != "active":
                    continue
                visibility = parent_visibility_settings(db, actor, student.id)
                if visibility is None or visibility.get("certificates", True) is not False:
                    visible_student_ids.append(student.id)
            query = query.where(CertificateIssued.user_id.in_(visible_student_ids))
    elif actor.role == "youth":
        if user_id is not None and user_id != actor.id:
            fail(403, "لا تملك صلاحية عرض شهادات هذا الشاب")
        query = query.where(CertificateIssued.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        if user_id is not None:
            ensure_student_scope(db, actor, user_id, allow_self=False)
            query = query.where(CertificateIssued.user_id == user_id)
        elif not is_admin(actor.role):
            unit_ids = sorted(visible_unit_ids(db, actor) or set())
            query = query.join(UserProfile, CertificateIssued.user_id == UserProfile.id).where(UserProfile.unit_id.in_(unit_ids))
    else:
        fail(403, "لا تملك صلاحية عرض الشهادات")
    return db.scalars(query.order_by(CertificateIssued.created_at.desc())).all()


@router.post("/certificates", response_model=CertificateOut, status_code=201)
def issue_certificate(
    payload: CertificateCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "إصدار الشهادات متاح للمشرفين والمربين")
    student = ensure_student_scope(db, actor, payload.user_id, allow_self=False)
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        code = "ISH-" + "".join(secrets.choice(alphabet) for _ in range(12))
        if not db.scalar(select(CertificateIssued.id).where(CertificateIssued.verification_code == code)):
            break
    else:
        fail(500, "تعذر إنشاء رمز تحقق فريد")
    certificate = CertificateIssued(
        user_id=student.id,
        title=payload.title,
        reason=payload.reason,
        issued_by=actor.id,
        verification_code=code,
        created_by=actor.id,
    )
    db.add(certificate)
    db.commit()
    db.refresh(certificate)
    return certificate


@router.get("/certificates/verify/{verification_code}", response_model=CertificateVerification)
def verify_certificate(verification_code: str, db: Session = Depends(get_db)):
    certificate = db.scalar(
        select(CertificateIssued).where(
            CertificateIssued.verification_code == verification_code,
            CertificateIssued.status == "active",
        )
    )
    if certificate is None:
        return CertificateVerification(valid=False, student_name=None, title=None, reason=None, issued_at=None)
    student = db.get(UserProfile, certificate.user_id)
    return CertificateVerification(
        valid=student is not None and student.status == "active",
        student_name=student.full_name if student and student.status == "active" else None,
        title=certificate.title,
        reason=certificate.reason,
        issued_at=certificate.created_at,
    )


@router.post("/users/bulk-import", response_model=BulkImportResult, status_code=201)
def bulk_import_users(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "استيراد الشباب متاح للمشرفين والمربين")
    filename = (file.filename or "").lower()
    content = file.file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        fail(413, "حجم الملف يتجاوز 10 ميغابايت")
    required_headers = {"full_name", "email", "password", "unit_id"}
    try:
        if filename.endswith(".csv"):
            text = content.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            headers = {str(item).strip().lower() for item in (reader.fieldnames or [])}
            rows = [
                {str(key).strip().lower(): value for key, value in row.items() if key is not None}
                for row in reader
            ]
        elif filename.endswith(".xlsx"):
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = workbook.active
            values = sheet.iter_rows(values_only=True)
            headers_row = next(values, None)
            headers = {str(item).strip().lower() for item in headers_row or [] if item is not None}
            fieldnames = [str(item).strip().lower() if item is not None else "" for item in headers_row or []]
            rows = [
                {fieldnames[index]: value for index, value in enumerate(row) if index < len(fieldnames) and fieldnames[index]}
                for row in values
            ]
            workbook.close()
        else:
            fail(415, "يرجى رفع ملف CSV أو Excel بصيغة XLSX")
    except (UnicodeDecodeError, csv.Error, OSError, ValueError, InvalidFileException) as error:
        raise HTTPException(status_code=422, detail="تعذر قراءة الملف؛ استخدم قالب الاستيراد بصيغة UTF-8") from error
    if not required_headers.issubset(headers):
        fail(422, "الأعمدة المطلوبة: full_name, email, password, unit_id")
    if not rows or len(rows) > 5000:
        fail(422, "يجب أن يحتوي الملف على صف واحد على الأقل وبحد أقصى 5000 صف")
    parsed: list[BulkImportUser] = []
    errors: list[dict[str, object]] = []
    seen_emails: set[str] = set()
    for row_number, row in enumerate(rows, start=2):
        if all(value is None or str(value).strip() == "" for value in row.values()):
            continue
        try:
            clean = {key: value for key, value in row.items() if value is not None and str(value).strip() != ""}
            if "phone" in clean and not isinstance(clean["phone"], str):
                clean["phone"] = str(clean["phone"])
            entry = BulkImportUser.model_validate(clean)
            email = str(entry.email).lower()
            if email in seen_emails or db.scalar(select(UserProfile.id).where(func.lower(UserProfile.email) == email)):
                raise ValueError("البريد الإلكتروني مكرر")
            seen_emails.add(email)
            unit = db.get(OrganizationalUnit, entry.unit_id)
            if unit is None or unit.status != "active" or unit.unit_type != "group":
                raise ValueError("unit_id يجب أن يشير إلى مجموعة فعالة")
            if not can_manage_unit(db, actor, unit.id):
                raise ValueError("المجموعة خارج نطاق صلاحيتك")
            if entry.stage_id:
                stage = db.get(EducationalStage, entry.stage_id)
                if stage is None or stage.status != "active":
                    raise ValueError("stage_id لا يشير إلى مرحلة فعالة")
            parsed.append(entry)
        except ValidationError as error:
            errors.append({
                "row": row_number,
                "message": "; ".join(item["msg"] for item in error.errors(include_input=False)),
            })
        except ValueError as error:
            errors.append({"row": row_number, "message": str(error)})
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    if not parsed:
        fail(422, "لا توجد صفوف صالحة للاستيراد")
    created: list[UserProfile] = []
    try:
        for entry in parsed:
            user = UserProfile(
                full_name=entry.full_name.strip(),
                email=str(entry.email).lower(),
                username=f"{str(entry.email).split('@', 1)[0].lower()[:69]}-{secrets.token_hex(3)}",
                phone=entry.phone,
                password_hash=hash_password(entry.password),
                role="youth",
                unit_id=entry.unit_id,
                stage_id=entry.stage_id,
                birth_date=entry.birth_date,
                link_code=make_link_code(db),
                created_by=actor.id,
            )
            db.add(user)
            db.flush()
            created.append(user)
            db.add(AuditLog(
                user_id=actor.id,
                action="bulk_import",
                target_table="user_profiles",
                target_id=user.id,
                created_by=actor.id,
                device_id=request.headers.get("x-device-id", "")[:120] or None,
            ))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="تعارض في بيانات الاستيراد؛ لم يتم إضافة أي سجل") from error
    return BulkImportResult(
        imported=len(created),
        users=[
            {"id": user.id, "full_name": user.full_name, "email": user.email, "link_code": user.link_code}
            for user in created
        ],
    )


@router.get("/users/bulk-import/template.csv")
def bulk_import_template(
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "القالب متاح للمشرفين والمربين")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["full_name", "email", "password", "phone", "birth_date", "unit_id", "stage_id"])
    writer.writerow(["اسم الشاب", "student@example.com", "كلمةمرورآمنة123", "", "2010-01-31", "معرف-المجموعة", "معرف-المرحلة"])
    content = b"\xef\xbb\xbf" + output.getvalue().encode("utf-8")
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ishraqa-youth-template.csv"'},
    )


ARCHIVE_MODELS = {
    "users": (UserProfile, "full_name"),
    "units": (OrganizationalUnit, "name"),
    "stages": (EducationalStage, "name"),
    "sessions": (SessionMeeting, "title"),
    "attendance": (AttendanceRecord, "id"),
    "evaluations": (Evaluation, "id"),
    "points": (PointsLedger, "reason"),
    "zad-completions": (ZadCompletion, "id"),
    "parent-links": (ParentStudentLink, "relationship"),
    "parent-messages": (ParentMessage, "message"),
    "notifications": (Notification, "title"),
    "certificates": (CertificateIssued, "title"),
}


@router.get("/archive/{entity}", response_model=list[ArchiveEntryOut])
def list_archived(
    entity: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if not is_admin(actor.role):
        fail(403, "الأرشيف متاح للمشرف العام فقط")
    model_info = ARCHIVE_MODELS.get(entity)
    if model_info is None:
        fail(404, "نوع السجل غير مدعوم في الأرشيف")
    model, label_field = model_info
    records = db.scalars(
        select(model).where(model.status == "archived").order_by(model.created_at.desc()).limit(500)
    ).all()
    return [
        ArchiveEntryOut(
            entity=entity,
            id=record.id,
            title=str(getattr(record, label_field) or f"{entity}:{record.id[:8]}")[:180],
            status=record.status,
            created_at=record.created_at,
        )
        for record in records
    ]


@router.post("/archive/{entity}/{record_id}/restore", response_model=ArchiveEntryOut)
def restore_archived(
    entity: str,
    record_id: str,
    request: Request,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if not is_admin(actor.role):
        fail(403, "استعادة السجلات للمشرف العام فقط")
    model_info = ARCHIVE_MODELS.get(entity)
    if model_info is None:
        fail(404, "نوع السجل غير مدعوم في الأرشيف")
    model, label_field = model_info
    record = db.get(model, record_id)
    if record is None or record.status != "archived":
        fail(404, "السجل المؤرشف غير موجود")
    record.status = "active"
    db.add(AuditLog(
        user_id=actor.id,
        action="restore",
        target_table=model.__tablename__,
        target_id=record.id,
        created_by=actor.id,
        device_id=request.headers.get("x-device-id", "")[:120] or None,
    ))
    db.commit()
    db.refresh(record)
    return ArchiveEntryOut(
        entity=entity,
        id=record.id,
        title=str(getattr(record, label_field) or f"{entity}:{record.id[:8]}")[:180],
        status=record.status,
        created_at=record.created_at,
    )


POINT_TRACKS = ("worship_mosque", "quran_sciences", "academic_admin", "brotherhood_compass", "general")


def _point_track_totals(db: Session, user_id: str) -> dict[str, int]:
    totals = {track: 0 for track in POINT_TRACKS}
    for track, points in db.execute(
        select(PointsLedger.track, func.sum(PointsLedger.points))
        .where(PointsLedger.user_id == user_id, PointsLedger.status == "active")
        .group_by(PointsLedger.track)
    ):
        normalized = BADGE_TRACK_ALIASES.get(track, track)
        if normalized not in totals:
            normalized = "general"
        totals[normalized] += int(points or 0)
    return totals


@router.get("/brotherhood/companions", response_model=list[BrotherhoodCompanionOut])
def list_brotherhood_companions(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(UserProfile).where(
        UserProfile.status == "active",
        UserProfile.role.in_(("youth", "educator")),
    )
    if actor.role == "youth":
        if actor.unit_id is None:
            return []
        query = query.where(UserProfile.unit_id == actor.unit_id, UserProfile.id != actor.id)
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        if unit_ids is not None:
            if not unit_ids:
                return []
            query = query.where(UserProfile.unit_id.in_(unit_ids))
        query = query.where(UserProfile.id != actor.id)
    else:
        fail(403, "رفقاء الصحبة متاحون لأفراد المجموعة ومربيها")
    return [
        BrotherhoodCompanionOut(id=person.id, full_name=person.full_name, role=person.role, unit_id=person.unit_id)
        for person in db.scalars(query.order_by(UserProfile.full_name)).all()
    ]


@router.get("/brotherhood/interactions", response_model=list[BrotherhoodInteractionOut])
def list_brotherhood_interactions(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    sender = aliased(UserProfile)
    receiver = aliased(UserProfile)
    query = (
        select(BrotherhoodInteraction)
        .join(sender, sender.id == BrotherhoodInteraction.sender_id)
        .join(receiver, receiver.id == BrotherhoodInteraction.receiver_id)
        .where(BrotherhoodInteraction.status == "active")
    )
    if actor.role == "youth":
        query = query.where(
            (BrotherhoodInteraction.sender_id == actor.id)
            | (BrotherhoodInteraction.receiver_id == actor.id)
        )
    elif actor.role in MANAGER_ROLES:
        unit_ids = visible_unit_ids(db, actor)
        if unit_ids is not None:
            if not unit_ids:
                return []
            query = query.where(sender.unit_id.in_(unit_ids), receiver.unit_id.in_(unit_ids))
    else:
        fail(403, "لا تملك صلاحية عرض سجل الأخوة")
    return db.scalars(query.order_by(BrotherhoodInteraction.created_at.desc()).limit(500)).all()


@router.post("/brotherhood/interactions", response_model=BrotherhoodInteractionOut, status_code=201)
def create_brotherhood_interaction(
    payload: BrotherhoodInteractionCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    recipient = db.get(UserProfile, payload.receiver_id)
    if recipient is None or recipient.status != "active" or recipient.role not in {"youth", "educator"}:
        fail(404, "الرفيق أو المربي غير موجود")
    if recipient.id == actor.id:
        fail(422, "اختر رفيقًا آخر لإرسال بطاقة الود")
    if actor.role == "youth":
        if actor.unit_id is None or recipient.unit_id != actor.unit_id:
            fail(403, "يمكنك التواصل مع رفقاء مجموعتك فقط")
    elif actor.role in MANAGER_ROLES:
        if not can_manage_unit(db, actor, recipient.unit_id):
            fail(403, "المستلم خارج نطاق صلاحيتك")
    else:
        fail(403, "إرسال بطاقات الأخوة متاح للشباب والمربين والمشرفين")

    record_id = payload.id or str(uuid.uuid4())
    record = db.get(BrotherhoodInteraction, record_id)
    if record is not None:
        if record.sender_id != actor.id or record.receiver_id != recipient.id:
            fail(409, "معرّف البطاقة مرتبط بعملية أخرى")
        return record
    record = BrotherhoodInteraction(
        id=record_id,
        sender_id=actor.id,
        receiver_id=recipient.id,
        interaction_type=payload.interaction_type,
        message=payload.message,
        created_by=actor.id,
    )
    db.add(record)
    notify_user(
        db,
        recipient.id,
        "رسالة أخوية جديدة",
        payload.message[:240],
        "brotherhood",
        "/brotherhood",
        actor.id,
    )
    db.commit()
    db.refresh(record)
    return record


@router.patch(
    "/brotherhood/interactions/{interaction_id}",
    response_model=BrotherhoodInteractionOut,
)
def update_brotherhood_interaction(
    interaction_id: str,
    payload: BrotherhoodInteractionUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    record = db.get(BrotherhoodInteraction, interaction_id)
    if record is None or record.status != "active":
        fail(404, "سجل الأخوة غير موجود")
    recipient = db.get(UserProfile, record.receiver_id)
    if recipient is None:
        fail(404, "المستلم غير موجود")
    if record.receiver_id != actor.id and not (
        actor.role in MANAGER_ROLES and can_manage_unit(db, actor, recipient.unit_id)
    ):
        fail(403, "متابعة الطلب متاحة للمستلم أو المربي المسؤول")
    if record.interaction_type != "support_request" and payload.is_resolved:
        fail(422, "حالة التلبية مخصصة لطلبات المساندة")
    if payload.is_resolved and not record.is_resolved:
        record.is_resolved = True
        if record.interaction_type == "support_request":
            impact_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"brotherhood-support:{record.id}"))
            if db.get(ReformerCompassLog, impact_id) is None:
                db.add(ReformerCompassLog(
                    id=impact_id,
                    user_id=actor.id,
                    log_date=date.today(),
                    pillar="reforming_others",
                    category="helping_peer",
                    title="مساندة أخوية",
                    impact_details=record.message[:500],
                    created_by=actor.id,
                ))
            notify_user(
                db,
                record.sender_id,
                "تمت تلبية طلب المساندة",
                "وقف رفيقك بجانبك ووُثّق أثر المساندة.",
                "brotherhood",
                "/brotherhood",
                actor.id,
            )
    elif not payload.is_resolved and record.is_resolved and record.sender_id != actor.id:
        fail(403, "إعادة فتح الطلب متاحة لصاحبه فقط")
    else:
        record.is_resolved = payload.is_resolved
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


@router.get("/gamification/summary", response_model=GamificationSummaryOut)
def gamification_summary(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    target_id = user_id or actor.id
    ensure_student_scope(db, actor, target_id)
    totals = _point_track_totals(db, target_id)
    visibility = parent_visibility_settings(db, actor, target_id)
    for track in totals:
        if not parent_can_view_track(visibility, track):
            totals[track] = 0
    total_points = sum(totals.values())
    awarded = {
        badge.badge_id: badge.awarded_at
        for badge in db.scalars(select(UserBadge).where(UserBadge.user_id == target_id)).all()
    }
    badges = db.scalars(select(Badge).where(Badge.status == "active").order_by(Badge.track, Badge.threshold_points)).all()
    progress = []
    for badge in badges:
        track = BADGE_TRACK_ALIASES.get(badge.track, badge.track)
        if not parent_can_view_track(visibility, track):
            continue
        track_points = totals.get(track, 0)
        awarded_at = awarded.get(badge.id)
        progress.append(BadgeProgressOut(
            id=badge.id,
            name=badge.name,
            track=badge.track,
            description=badge.description,
            icon=badge.icon,
            threshold_points=badge.threshold_points,
            track_points=track_points,
            earned=awarded_at is not None or track_points >= badge.threshold_points,
            awarded_at=awarded_at,
        ))
    return GamificationSummaryOut(
        user_id=target_id,
        total_points=total_points,
        track_points=totals,
        badges=progress,
    )


@router.get("/rewards", response_model=list[RewardItemOut])
def list_rewards(
    db: Session = Depends(get_db),
    _actor: UserProfile = Depends(get_current_user),
):
    return db.scalars(
        select(RewardItem)
        .where(RewardItem.status == "active")
        .order_by(RewardItem.point_cost, RewardItem.title)
    ).all()


@router.post("/rewards", response_model=RewardItemOut, status_code=201)
def create_reward(
    payload: RewardItemCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES:
        fail(403, "إدارة متجر المكافآت متاحة للمشرف العام فقط")
    if db.scalar(select(RewardItem.id).where(RewardItem.title == payload.title)):
        fail(409, "اسم المكافأة مستخدم بالفعل")
    reward = RewardItem(**payload.model_dump(), created_by=actor.id)
    db.add(reward)
    db.commit()
    db.refresh(reward)
    return reward


def _redemption_out(db: Session, record: RewardRedemption) -> RewardRedemptionOut:
    reward = db.get(RewardItem, record.reward_id)
    if reward is None:
        fail(409, "المكافأة المرتبطة بالطلب غير موجودة")
    return RewardRedemptionOut(
        id=record.id,
        user_id=record.user_id,
        reward_id=record.reward_id,
        reward_title=reward.title,
        point_cost=record.point_cost,
        status=record.status,
        request_note=record.request_note,
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
        review_notes=record.review_notes,
        created_at=record.created_at,
    )


def _reserved_points(db: Session, user_id: str, exclude_id: str | None = None) -> int:
    query = select(func.coalesce(func.sum(RewardRedemption.point_cost), 0)).where(
        RewardRedemption.user_id == user_id,
        RewardRedemption.status == "pending",
    )
    if exclude_id:
        query = query.where(RewardRedemption.id != exclude_id)
    return int(db.scalar(query) or 0)


@router.get("/rewards/redemptions", response_model=list[RewardRedemptionOut])
def list_reward_redemptions(
    user_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role == "youth":
        if user_id and user_id != actor.id:
            fail(403, "طلبات المكافآت خاصة بحسابك")
        query = select(RewardRedemption).where(RewardRedemption.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        if user_id:
            ensure_student_scope(db, actor, user_id, allow_self=False)
            query = select(RewardRedemption).where(RewardRedemption.user_id == user_id)
        else:
            student = aliased(UserProfile)
            query = select(RewardRedemption).join(student, student.id == RewardRedemption.user_id)
            unit_ids = visible_unit_ids(db, actor)
            if unit_ids is not None:
                if not unit_ids:
                    return []
                query = query.where(student.unit_id.in_(unit_ids))
    else:
        fail(403, "لا تملك صلاحية عرض طلبات المكافآت")
    rows = db.scalars(
        query
        .order_by(RewardRedemption.created_at.desc())
    ).all()
    return [_redemption_out(db, row) for row in rows]


@router.post("/rewards/redemptions", response_model=RewardRedemptionOut, status_code=201)
def request_reward_redemption(
    payload: RewardRedemptionCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "youth":
        fail(403, "طلب استبدال النقاط متاح للشاب نفسه")
    reward = db.get(RewardItem, payload.reward_id)
    if reward is None or reward.status != "active":
        fail(404, "المكافأة غير متاحة")
    record_id = payload.id or str(uuid.uuid4())
    existing = db.get(RewardRedemption, record_id)
    if existing is not None:
        if existing.user_id != actor.id or existing.reward_id != reward.id:
            fail(409, "معرّف الطلب مرتبط بعملية أخرى")
        return _redemption_out(db, existing)
    if reward.stock_remaining is not None and reward.stock_remaining <= 0:
        fail(409, "نفد رصيد هذه المكافأة")
    balance = int(db.scalar(select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
        PointsLedger.user_id == actor.id,
        PointsLedger.status == "active",
    )) or 0)
    if balance - _reserved_points(db, actor.id) < reward.point_cost:
        fail(409, "رصيد النقاط غير كافٍ بعد احتساب الطلبات المعلقة")
    record = RewardRedemption(
        id=record_id,
        user_id=actor.id,
        reward_id=reward.id,
        point_cost=reward.point_cost,
        request_note=payload.request_note,
        created_by=actor.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _redemption_out(db, record)


@router.patch("/rewards/redemptions/{redemption_id}", response_model=RewardRedemptionOut)
def review_reward_redemption(
    redemption_id: str,
    payload: RewardRedemptionReview,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES:
        fail(403, "اعتماد المكافآت متاح للمربي أو المشرف")
    record = db.get(RewardRedemption, redemption_id)
    if record is None:
        fail(404, "طلب الاستبدال غير موجود")
    ensure_student_scope(db, actor, record.user_id, allow_self=False)
    if record.status in {"approved", "rejected"}:
        if record.status != payload.status:
            fail(409, "تمت مراجعة هذا الطلب من قبل")
        return _redemption_out(db, record)
    reward = db.get(RewardItem, record.reward_id)
    if reward is None:
        fail(409, "المكافأة المرتبطة بالطلب غير موجودة")
    if payload.status == "approved":
        if reward.stock_remaining is not None and reward.stock_remaining <= 0:
            fail(409, "نفد رصيد هذه المكافأة")
        balance = int(db.scalar(select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
            PointsLedger.user_id == record.user_id,
            PointsLedger.status == "active",
        )) or 0)
        available = balance - _reserved_points(db, record.user_id, exclude_id=record.id)
        if available < record.point_cost:
            fail(409, "لا يكفي رصيد النقاط لاعتماد الطلب")
        reference_id = f"reward-redemption:{record.id}"
        if db.scalar(select(PointsLedger.id).where(PointsLedger.reference_id == reference_id)) is None:
            db.add(PointsLedger(
                user_id=record.user_id,
                points=-record.point_cost,
                track="general",
                reason=f"استبدال نقاط: {reward.title}"[:240],
                reference_id=reference_id,
                created_by=actor.id,
            ))
        if reward.stock_remaining is not None:
            reward.stock_remaining -= 1
        notify_user(
            db,
            record.user_id,
            "تم اعتماد مكافأتك",
            f"تم اعتماد استبدال النقاط بمكافأة: {reward.title}.",
            "reward",
            "/rewards",
            actor.id,
        )
    record.status = payload.status
    record.reviewed_by = actor.id
    record.reviewed_at = datetime.now(timezone.utc)
    record.review_notes = payload.review_notes
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return _redemption_out(db, record)


@router.get("/sharia-qa", response_model=list[ShariaQuestionOut])
def list_sharia_questions(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(ShariaQABank).where(ShariaQABank.status == "active")
    if actor.role in ADMIN_ROLES | {"sharia_reviewer"}:
        pass
    elif actor.role == "youth":
        query = query.where(
            (ShariaQABank.review_status == "approved")
            | (ShariaQABank.submitted_by == actor.id)
        )
    elif actor.role in MANAGER_ROLES:
        submitter = aliased(UserProfile)
        query = query.join(submitter, submitter.id == ShariaQABank.submitted_by)
        unit_ids = visible_unit_ids(db, actor)
        if unit_ids is not None:
            if not unit_ids:
                return []
            query = query.where(submitter.unit_id.in_(unit_ids))
    else:
        fail(403, "لا تملك صلاحية عرض بنك الأسئلة")
    return db.scalars(query.order_by(ShariaQABank.created_at.desc()).limit(500)).all()


@router.post("/sharia-qa", response_model=ShariaQuestionOut, status_code=201)
def create_sharia_question(
    payload: ShariaQuestionCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in MANAGER_ROLES | {"youth"}:
        fail(403, "طرح الأسئلة متاح للشباب والمربين")
    if payload.domain_id and db.get(Domain, payload.domain_id) is None:
        fail(422, "المجال المحدد غير موجود")
    if payload.stage_id and db.get(EducationalStage, payload.stage_id) is None:
        fail(422, "المرحلة المحددة غير موجودة")
    record_id = payload.id or str(uuid.uuid4())
    existing = db.get(ShariaQABank, record_id)
    if existing is not None:
        if existing.submitted_by != actor.id:
            fail(409, "معرّف السؤال مرتبط بحساب آخر")
        return existing
    record = ShariaQABank(
        id=record_id,
        question=payload.question,
        domain_id=payload.domain_id,
        stage_id=payload.stage_id,
        submitted_by=actor.id,
        review_status="pending_review",
        created_by=actor.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/sharia-qa/{question_id}/review", response_model=ShariaQuestionOut)
def review_sharia_question(
    question_id: str,
    payload: ShariaQuestionReview,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES | {"sharia_reviewer"}:
        fail(403, "مراجعة الأسئلة متاحة للمراجع الشرعي")
    record = db.get(ShariaQABank, question_id)
    if record is None or record.status != "active":
        fail(404, "السؤال غير موجود")
    if payload.review_status == "approved" and not payload.answer:
        fail(422, "أضف إجابة موثقة قبل اعتماد السؤال")
    record.answer = payload.answer
    record.review_status = payload.review_status
    record.review_notes = payload.review_notes
    record.reviewed_by = actor.id
    record.updated_at = datetime.now(timezone.utc)
    notify_user(
        db,
        record.submitted_by,
        "تمت مراجعة سؤالك",
        "أصبحت إجابة السؤال متاحة في بنك الأسئلة."
        if payload.review_status == "approved"
        else "تم تحديث حالة السؤال؛ راجع الملاحظات عند الاتصال.",
        "sharia_qa",
        "/sharia-qa",
        actor.id,
    )
    db.commit()
    db.refresh(record)
    return record
