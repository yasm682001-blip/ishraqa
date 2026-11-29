import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, SUPERVISOR_ROLES, visible_unit_ids
from app.models import OrganizationalUnit, UserProfile, YouthVentingQuestion
from app.schemas import (
    VentingCategory,
    VentingStatus,
    YouthVentingQuestionCreate,
    YouthVentingQuestionOut,
    YouthVentingReply,
)

router = APIRouter(prefix="/api/v1/youth-venting", tags=["youth-venting"])
MANAGER_ROLES = ADMIN_ROLES | SUPERVISOR_ROLES
Responder = aliased(UserProfile)


def _require_manager(actor: UserProfile) -> None:
    if actor.role not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إدارة صندوق الفضفضة")


def _question_query():
    return (
        select(YouthVentingQuestion, UserProfile, OrganizationalUnit, Responder)
        .join(UserProfile, UserProfile.id == YouthVentingQuestion.user_id)
        .join(OrganizationalUnit, OrganizationalUnit.id == YouthVentingQuestion.unit_id)
        .outerjoin(Responder, Responder.id == YouthVentingQuestion.replied_by)
    )


def _to_out(
    question: YouthVentingQuestion,
    student: UserProfile,
    unit: OrganizationalUnit,
    responder: UserProfile | None,
    actor: UserProfile,
) -> YouthVentingQuestionOut:
    if actor.role == "youth":
        display_name = "أنت"
    elif question.is_anonymous:
        display_name = "طالب مجهول من المجموعة"
    else:
        display_name = student.full_name
    return YouthVentingQuestionOut(
        id=question.id,
        client_sync_id=question.client_sync_id,
        unit_id=question.unit_id,
        unit_name=unit.name,
        category=question.category,
        message=question.message,
        is_anonymous=question.is_anonymous,
        sender_display_name=display_name,
        status=question.status,
        reply=question.reply,
        replied_by=question.replied_by,
        replied_by_name=responder.full_name if responder else None,
        replied_at=question.replied_at,
        created_at=question.created_at,
        updated_at=question.updated_at,
    )


def _get_question_row(
    db: Session,
    question_id: str,
) -> tuple[YouthVentingQuestion, UserProfile, OrganizationalUnit, UserProfile | None] | None:
    return db.execute(_question_query().where(YouthVentingQuestion.id == question_id)).one_or_none()


def _ensure_in_scope(db: Session, actor: UserProfile, unit_id: str) -> None:
    scope = visible_unit_ids(db, actor)
    if scope is not None and unit_id not in scope:
        raise HTTPException(status_code=404, detail="الرسالة غير موجودة")


@router.post("/questions", response_model=YouthVentingQuestionOut, status_code=201)
def create_question(
    payload: YouthVentingQuestionCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role != "youth":
        raise HTTPException(status_code=403, detail="هذا الركن مخصص للشباب")
    unit = db.get(OrganizationalUnit, actor.unit_id) if actor.unit_id else None
    if unit is None or unit.status != "active" or unit.unit_type != "group":
        raise HTTPException(status_code=409, detail="يجب إسنادك إلى مجموعة نشطة قبل إرسال الرسالة")

    existing = db.scalar(
        select(YouthVentingQuestion).where(
            YouthVentingQuestion.user_id == actor.id,
            YouthVentingQuestion.client_sync_id == payload.client_sync_id,
        )
    )
    if existing is not None:
        row = _get_question_row(db, existing.id)
        if row is None:
            raise HTTPException(status_code=500, detail="تعذر تحميل الرسالة المحفوظة")
        return _to_out(*row, actor)

    device_id = request.headers.get("x-device-id")
    question = YouthVentingQuestion(
        id=str(uuid.uuid4()),
        user_id=actor.id,
        unit_id=unit.id,
        client_sync_id=payload.client_sync_id,
        category=payload.category,
        message=payload.message.strip(),
        is_anonymous=payload.is_anonymous,
        status="pending",
        created_by=actor.id,
        device_id=device_id[:120] if device_id else None,
    )
    db.add(question)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(YouthVentingQuestion).where(
                YouthVentingQuestion.user_id == actor.id,
                YouthVentingQuestion.client_sync_id == payload.client_sync_id,
            )
        )
        if existing is None:
            raise
        question = existing
    else:
        db.refresh(question)

    row = _get_question_row(db, question.id)
    if row is None:
        raise HTTPException(status_code=500, detail="تعذر تحميل الرسالة بعد حفظها")
    return _to_out(*row, actor)


@router.get("/questions", response_model=list[YouthVentingQuestionOut])
def list_questions(
    status: VentingStatus | None = Query(default=None),
    category: VentingCategory | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = _question_query()
    if actor.role == "youth":
        query = query.where(YouthVentingQuestion.user_id == actor.id)
    elif actor.role in MANAGER_ROLES:
        scope = visible_unit_ids(db, actor)
        if scope is not None:
            if not scope:
                return []
            query = query.where(YouthVentingQuestion.unit_id.in_(scope))
    else:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية عرض هذه الرسائل")

    if status is not None:
        query = query.where(YouthVentingQuestion.status == status)
    if category is not None:
        query = query.where(YouthVentingQuestion.category == category)
    rows = db.execute(
        query.order_by(YouthVentingQuestion.created_at.desc()).limit(limit)
    ).all()
    return [_to_out(*row, actor) for row in rows]


@router.get("/unanswered-count")
def unanswered_count(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    _require_manager(actor)
    query = select(func.count()).select_from(YouthVentingQuestion).where(
        YouthVentingQuestion.status == "pending"
    )
    scope = visible_unit_ids(db, actor)
    if scope is not None:
        if not scope:
            return {"count": 0}
        query = query.where(YouthVentingQuestion.unit_id.in_(scope))
    return {"count": db.scalar(query) or 0}


@router.patch("/questions/{question_id}/reply", response_model=YouthVentingQuestionOut)
def reply_to_question(
    question_id: str,
    payload: YouthVentingReply,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    _require_manager(actor)
    row = _get_question_row(db, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail="الرسالة غير موجودة")
    question = row[0]
    _ensure_in_scope(db, actor, question.unit_id)
    if question.status != "pending":
        raise HTTPException(status_code=409, detail="يمكن الرد على الرسائل التي تنتظر الرد فقط")

    question.reply = payload.message.strip()
    question.status = "answered"
    question.replied_by = actor.id
    question.replied_at = datetime.now(timezone.utc)
    question.updated_at = question.replied_at
    db.commit()
    db.refresh(question)
    updated = _get_question_row(db, question.id)
    if updated is None:
        raise HTTPException(status_code=500, detail="تعذر تحميل الرد بعد حفظه")
    return _to_out(*updated, actor)


@router.patch("/questions/{question_id}/archive", response_model=YouthVentingQuestionOut)
def archive_question(
    question_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    _require_manager(actor)
    row = _get_question_row(db, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail="الرسالة غير موجودة")
    question = row[0]
    _ensure_in_scope(db, actor, question.unit_id)
    if question.status != "archived":
        question.status = "archived"
        question.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(question)
    updated = _get_question_row(db, question.id)
    if updated is None:
        raise HTTPException(status_code=500, detail="تعذر تحميل الرسالة المؤرشفة")
    return _to_out(*updated, actor)
