from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, SUPERVISOR_ROLES, can_manage_unit, visible_unit_ids
from app.models import CareNote, OrganizationalUnit, UnitSupervisorAssignment, UserProfile
from app.schemas import (
    CareNoteCreate,
    CareNoteOut,
    CareNoteUpdate,
    HierarchyAssignmentCreate,
    HierarchyAssignmentOut,
    HierarchySummaryOut,
    HierarchyUnitOut,
)

router = APIRouter(tags=["hierarchy-and-care"])
ASSIGNMENT_ROLES = ADMIN_ROLES | {"sector_supervisor", "branch_supervisor"}


def _hierarchy_users(db: Session, scope: set[str] | None) -> list[UserProfile]:
    query = select(UserProfile).where(UserProfile.status == "active")
    if scope is not None:
        query = query.where(UserProfile.unit_id.in_(scope))
    return db.scalars(query.order_by(UserProfile.full_name)).all()


@router.get("/api/v1/hierarchy", response_model=HierarchySummaryOut)
def get_hierarchy(db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    scope = visible_unit_ids(db, actor)
    unit_query = select(OrganizationalUnit).where(OrganizationalUnit.status == "active")
    if scope is not None:
        unit_query = unit_query.where(OrganizationalUnit.id.in_(scope))
    units = db.scalars(unit_query.order_by(OrganizationalUnit.name)).all()
    unit_by_id = {unit.id: unit for unit in units}
    users = _hierarchy_users(db, scope)
    user_by_id = {user.id: user for user in users}

    assignment_query = (
        select(UnitSupervisorAssignment, UserProfile)
        .join(UserProfile, UserProfile.id == UnitSupervisorAssignment.user_id)
        .where(
            UnitSupervisorAssignment.status == "active",
            OrganizationalUnit.status == "active",
        )
        .join(OrganizationalUnit, OrganizationalUnit.id == UnitSupervisorAssignment.unit_id)
    )
    if scope is not None:
        assignment_query = assignment_query.where(UnitSupervisorAssignment.unit_id.in_(scope))
    assignment_rows = db.execute(assignment_query.order_by(UserProfile.full_name)).all()
    assignments = [
        HierarchyAssignmentOut(
            id=assignment.id,
            unit_id=assignment.unit_id,
            user_id=person.id,
            user_name=person.full_name,
            user_role=person.role,
            created_at=assignment.created_at,
        )
        for assignment, person in assignment_rows
    ]

    children: dict[str, list[str]] = {}
    for unit in units:
        if unit.parent_id in unit_by_id:
            children.setdefault(unit.parent_id, []).append(unit.id)

    hierarchy_units = []
    for unit in units:
        descendant_ids = {unit.id}
        frontier = [unit.id]
        while frontier:
            current = frontier.pop()
            for child_id in children.get(current, []):
                if child_id not in descendant_ids:
                    descendant_ids.add(child_id)
                    frontier.append(child_id)
        descendant_units = [unit_by_id[item] for item in descendant_ids]
        descendant_users = [person for person in users if person.unit_id in descendant_ids]
        supervisor = user_by_id.get(unit.supervisor_id or "")
        educator = user_by_id.get(unit.educator_id or "")
        hierarchy_units.append(HierarchyUnitOut(
            id=unit.id,
            name=unit.name,
            unit_type=unit.unit_type,
            parent_id=unit.parent_id,
            supervisor_id=unit.supervisor_id,
            educator_id=unit.educator_id,
            supervisor_name=supervisor.full_name if supervisor else None,
            educator_name=educator.full_name if educator else None,
            group_count=sum(item.unit_type == "group" for item in descendant_units),
            educator_count=sum(person.role == "educator" for person in descendant_users),
            youth_count=sum(person.role == "youth" for person in descendant_users),
        ))

    own_unit = unit_by_id.get(actor.unit_id or "")
    role_names = {
        "super_admin": "إشراف المنظومة",
        "general_supervisor": "الإشراف العام",
        "sector_supervisor": "إشراف القطاع",
        "branch_supervisor": "إشراف الشعبة",
        "educator": "إشراف المجموعة",
    }
    scope_label = role_names.get(actor.role, "نطاق الإشراف")
    if own_unit:
        scope_label = f"{scope_label} · {own_unit.name}"

    return HierarchySummaryOut(
        scope_label=scope_label,
        groups_total=sum(unit.unit_type == "group" for unit in units),
        educators_total=sum(person.role == "educator" for person in users),
        youth_total=sum(person.role == "youth" for person in users),
        units=hierarchy_units,
        assignments=assignments,
    )


@router.post(
    "/api/v1/hierarchy/assignments",
    response_model=HierarchyAssignmentOut,
    status_code=201,
)
def create_hierarchy_assignment(
    request: Request,
    payload: HierarchyAssignmentCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ASSIGNMENT_ROLES:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إسناد الإشراف")
    unit = db.get(OrganizationalUnit, payload.unit_id)
    person = db.get(UserProfile, payload.user_id)
    if unit is None or unit.status != "active":
        raise HTTPException(status_code=404, detail="الوحدة غير موجودة")
    if not can_manage_unit(db, actor, unit.id):
        raise HTTPException(status_code=403, detail="الوحدة خارج نطاق صلاحيتك")
    if person is None or person.status != "active" or person.role not in SUPERVISOR_ROLES:
        raise HTTPException(status_code=422, detail="يجب اختيار مشرف أو مربي نشط")
    if person.role == "educator" and unit.unit_type != "group":
        raise HTTPException(status_code=422, detail="يمكن إسناد المربي إلى مجموعة فقط")

    assignment = db.scalar(select(UnitSupervisorAssignment).where(
        UnitSupervisorAssignment.unit_id == unit.id,
        UnitSupervisorAssignment.user_id == person.id,
        UnitSupervisorAssignment.status == "active",
    ))
    if assignment is None:
        assignment = UnitSupervisorAssignment(
            id=payload.id,
            unit_id=unit.id,
            user_id=person.id,
            created_by=actor.id,
            device_id=request.headers.get("x-device-id", "")[:120] or None,
        )
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
    return HierarchyAssignmentOut(
        id=assignment.id,
        unit_id=assignment.unit_id,
        user_id=person.id,
        user_name=person.full_name,
        user_role=person.role,
        created_at=assignment.created_at,
    )


@router.delete("/api/v1/hierarchy/assignments/{assignment_id}", status_code=204)
def delete_hierarchy_assignment(
    assignment_id: str,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    assignment = db.get(UnitSupervisorAssignment, assignment_id)
    if assignment is None or assignment.status != "active":
        raise HTTPException(status_code=404, detail="إسناد الإشراف غير موجود")
    if actor.role not in ASSIGNMENT_ROLES or not can_manage_unit(db, actor, assignment.unit_id):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية تعديل هذا الإسناد")
    db.delete(assignment)
    db.commit()
    return Response(status_code=204)


def _note_output(db: Session, note: CareNote) -> CareNoteOut:
    unit = db.get(OrganizationalUnit, note.unit_id)
    youth = db.get(UserProfile, note.youth_id) if note.youth_id else None
    sender = db.get(UserProfile, note.sender_id)
    recipient = db.get(UserProfile, note.recipient_id)
    return CareNoteOut(
        id=note.id,
        unit_id=note.unit_id,
        unit_name=unit.name if unit else "",
        youth_id=note.youth_id,
        youth_name=youth.full_name if youth else None,
        sender_id=note.sender_id,
        sender_name=sender.full_name if sender else "",
        recipient_id=note.recipient_id,
        recipient_name=recipient.full_name if recipient else "",
        category=note.category,
        priority=note.priority,
        title=note.title,
        message=note.message,
        status=note.status,
        resolution_note=note.resolution_note,
        resolved_at=note.resolved_at,
        created_at=note.created_at,
    )


def _direct_supervisor(
    db: Session,
    unit: OrganizationalUnit,
    actor: UserProfile,
) -> UserProfile | None:
    current: OrganizationalUnit | None = unit
    visited: set[str] = set()
    while current and current.id not in visited:
        visited.add(current.id)
        candidates = [current.supervisor_id, current.educator_id]
        candidates.extend(db.scalars(select(UnitSupervisorAssignment.user_id).where(
            UnitSupervisorAssignment.unit_id == current.id,
            UnitSupervisorAssignment.status == "active",
        )).all())
        for user_id in candidates:
            if not user_id or user_id == actor.id:
                continue
            candidate = db.get(UserProfile, user_id)
            if candidate and candidate.status == "active" and candidate.role in SUPERVISOR_ROLES:
                return candidate
        current = db.get(OrganizationalUnit, current.parent_id) if current.parent_id else None
    for role in ("general_supervisor", "super_admin"):
        fallback = db.scalar(select(UserProfile).where(
            UserProfile.role == role,
            UserProfile.status == "active",
            UserProfile.id != actor.id,
        ).order_by(UserProfile.created_at).limit(1))
        if fallback:
            return fallback
    return None


@router.get("/api/v1/care-notes", response_model=list[CareNoteOut])
def list_care_notes(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES | SUPERVISOR_ROLES:
        raise HTTPException(status_code=403, detail="مذكرات المتابعة متاحة لفريق الإشراف فقط")
    query = select(CareNote).where(CareNote.status != "archived")
    scope = visible_unit_ids(db, actor)
    if scope is not None:
        query = query.where(
            or_(
                CareNote.unit_id.in_(scope) if scope else False,
                CareNote.sender_id == actor.id,
                CareNote.recipient_id == actor.id,
            )
        )
    if actor.role not in ADMIN_ROLES:
        query = query.where(or_(CareNote.sender_id == actor.id, CareNote.recipient_id == actor.id))
    notes = db.scalars(query.order_by(CareNote.created_at.desc()).limit(300)).all()
    return [_note_output(db, note) for note in notes]


@router.post("/api/v1/care-notes", response_model=CareNoteOut, status_code=201)
def create_care_note(
    request: Request,
    payload: CareNoteCreate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES | SUPERVISOR_ROLES:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إرسال مذكرة متابعة")
    unit = db.get(OrganizationalUnit, payload.unit_id)
    if unit is None or unit.status != "active" or not can_manage_unit(db, actor, payload.unit_id):
        raise HTTPException(status_code=403, detail="المجموعة خارج نطاق صلاحيتك")
    if unit.unit_type != "group":
        raise HTTPException(status_code=422, detail="تُسجّل مذكرة المتابعة على مستوى المجموعة")
    if actor.role == "educator" and unit.educator_id != actor.id and unit.supervisor_id != actor.id:
        raise HTTPException(status_code=403, detail="يمكن للمربي إرسال مذكرة لمجموعته فقط")
    if payload.youth_id:
        youth = db.get(UserProfile, payload.youth_id)
        if youth is None or youth.role != "youth" or youth.status != "active" or youth.unit_id != unit.id:
            raise HTTPException(status_code=422, detail="الشاب المحدد لا يتبع هذه المجموعة")
    if payload.id:
        existing = db.get(CareNote, payload.id)
        if existing:
            if existing.sender_id != actor.id:
                raise HTTPException(status_code=409, detail="معرّف المذكرة مستخدم مسبقًا")
            return _note_output(db, existing)
    recipient = _direct_supervisor(db, unit, actor)
    if recipient is None:
        raise HTTPException(status_code=409, detail="لا يوجد مسؤول مباشر معيّن لاستقبال التصعيد")
    note = CareNote(
        id=payload.id,
        unit_id=unit.id,
        youth_id=payload.youth_id,
        sender_id=actor.id,
        recipient_id=recipient.id,
        category=payload.category,
        priority=payload.priority,
        title=payload.title,
        message=payload.message,
        status="open",
        created_by=actor.id,
        device_id=request.headers.get("x-device-id", "")[:120] or None,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_output(db, note)


@router.patch("/api/v1/care-notes/{note_id}", response_model=CareNoteOut)
def update_care_note(
    note_id: str,
    payload: CareNoteUpdate,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    note = db.get(CareNote, note_id)
    if note is None or note.status == "archived":
        raise HTTPException(status_code=404, detail="مذكرة المتابعة غير موجودة")
    if actor.id != note.recipient_id and actor.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="تحديث المذكرة متاح للمسؤول المستلم فقط")
    if payload.status == "open" and note.status != "open":
        raise HTTPException(status_code=422, detail="لا يمكن إعادة مذكرة المتابعة إلى الحالة المفتوحة")
    if note.status == "resolved" and payload.status != "resolved":
        raise HTTPException(status_code=409, detail="المذكرة المعالجة لا يمكن إعادة فتحها")
    note.status = payload.status
    if payload.resolution_note is not None:
        note.resolution_note = payload.resolution_note
    if payload.status == "resolved":
        note.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(note)
    return _note_output(db, note)
