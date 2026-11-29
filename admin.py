import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rbac import ADMIN_ROLES, can_manage_unit, ensure_can_manage_user, is_admin, visible_unit_ids
from app.core.security import hash_password
from app.models import AuditLog, EducationalStage, OrganizationalUnit, UserProfile
from app.schemas import (
    AuditLogOut, PendingUserOut, StageCreate, StageOut, StageUpdate, UnitCreate, UnitOut, UnitUpdate,
    UserCreate, UserOut, UserUpdate,
)
from app.services.guardian_linking import auto_link_parent_and_youth, has_matching_parent_account
from app.services.phone_normalization import normalize_phone

router = APIRouter(prefix="/api", tags=["management"])


def audit(
    db: Session,
    actor: UserProfile,
    action: str,
    table: str,
    target_id: str,
    device_id: str | None = None,
):
    db.add(AuditLog(
        user_id=actor.id,
        action=action,
        target_table=table,
        target_id=target_id,
        created_by=actor.id,
        device_id=device_id[:120] if device_id else None,
    ))


def generate_link_code(db: Session) -> str:
    for _ in range(10):
        code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
        if not db.scalar(select(UserProfile.id).where(UserProfile.link_code == code)):
            return code
    raise HTTPException(status_code=500, detail="تعذر إنشاء رمز ربط فريد")


def validate_supervisor(db: Session, unit_type: str, supervisor_id: str | None) -> None:
    if supervisor_id is None:
        return
    supervisor = db.get(UserProfile, supervisor_id)
    expected_role = {"sector": "sector_supervisor", "branch": "branch_supervisor", "group": "educator"}[unit_type]
    if supervisor is None or supervisor.status != "active" or supervisor.role != expected_role:
        raise HTTPException(status_code=422, detail=f"مشرف الوحدة يجب أن يكون بدور {expected_role}")


def validate_role_unit(role: str, unit: OrganizationalUnit | None) -> None:
    expected_type = {
        "sector_supervisor": "sector",
        "branch_supervisor": "branch",
        "educator": "group",
        "youth": "group",
    }.get(role)
    if unit is not None and expected_type is not None and unit.unit_type != expected_type:
        raise HTTPException(status_code=422, detail=f"يجب تسكين هذا الدور في وحدة من نوع {expected_type}")


@router.get("/stages", response_model=list[StageOut])
def list_stages(db: Session = Depends(get_db), _user: UserProfile = Depends(get_current_user)):
    return db.scalars(select(EducationalStage).where(EducationalStage.status == "active").order_by(EducationalStage.order_index)).all()


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="سجل التدقيق متاح للإدارة العليا فقط")
    rows = db.execute(
        select(AuditLog, UserProfile.full_name)
        .outerjoin(UserProfile, AuditLog.user_id == UserProfile.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
    return [
        AuditLogOut(
            id=log.id,
            actor_id=log.user_id,
            actor_name=actor_name,
            action=log.action,
            entity_type=log.target_table,
            entity_id=log.target_id,
            device_id=log.device_id,
            created_at=log.created_at,
        )
        for log, actor_name in rows
    ]


@router.get("/stages/{stage_id}", response_model=StageOut)
def get_stage(stage_id: str, db: Session = Depends(get_db), _user: UserProfile = Depends(get_current_user)):
    stage = db.get(EducationalStage, stage_id)
    if stage is None or stage.status != "active":
        raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
    return stage


@router.post("/stages", response_model=StageOut, status_code=201)
def create_stage(request: Request, payload: StageCreate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    if not is_admin(actor.role):
        raise HTTPException(status_code=403, detail="للمشرف العام فقط")
    stage = EducationalStage(**payload.model_dump(), created_by=actor.id)
    db.add(stage)
    db.flush()
    audit(db, actor, "create", "educational_stages", stage.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(stage)
    return stage


@router.patch("/stages/{stage_id}", response_model=StageOut)
def update_stage(stage_id: str, request: Request, payload: StageUpdate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    if not is_admin(actor.role):
        raise HTTPException(status_code=403, detail="للمشرف العام فقط")
    stage = db.get(EducationalStage, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(stage, key, value)
    audit(db, actor, "update", "educational_stages", stage.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(stage)
    return stage


@router.delete("/stages/{stage_id}", response_model=StageOut)
def archive_stage(stage_id: str, request: Request, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    if not is_admin(actor.role):
        raise HTTPException(status_code=403, detail="للمشرف العام فقط")
    stage = db.get(EducationalStage, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="المرحلة غير موجودة")
    stage.status = "archived"
    audit(db, actor, "archive", "educational_stages", stage.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(stage)
    return stage


@router.get("/units", response_model=list[UnitOut])
def list_units(db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    query = select(OrganizationalUnit).where(OrganizationalUnit.status == "active").order_by(OrganizationalUnit.name)
    scope = visible_unit_ids(db, actor)
    if scope is not None:
        query = query.where(OrganizationalUnit.id.in_(scope))
    return db.scalars(query).all()


@router.get("/units/{unit_id}", response_model=UnitOut)
def get_unit(unit_id: str, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None or unit.status != "active":
        raise HTTPException(status_code=404, detail="الوحدة غير موجودة")
    scope = visible_unit_ids(db, actor)
    if scope is not None and unit.id not in scope:
        raise HTTPException(status_code=403, detail="الوحدة خارج نطاق صلاحيتك")
    return unit


@router.post("/units", response_model=UnitOut, status_code=201)
def create_unit(request: Request, payload: UnitCreate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    if actor.role not in ADMIN_ROLES | {"sector_supervisor", "branch_supervisor"}:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إنشاء وحدة")
    if payload.unit_type == "sector":
        if not is_admin(actor.role):
            raise HTTPException(status_code=403, detail="إنشاء القطاعات للمشرف العام فقط")
        if payload.parent_id is not None:
            raise HTTPException(status_code=422, detail="القطاع لا يمكن أن يكون له وحدة أب")
    else:
        parent = db.get(OrganizationalUnit, payload.parent_id) if payload.parent_id else None
        expected_parent = "sector" if payload.unit_type == "branch" else "branch"
        if parent is None or parent.status != "active" or parent.unit_type != expected_parent:
            raise HTTPException(status_code=422, detail=f"الوحدة الأب يجب أن تكون من نوع {expected_parent}")
        if not can_manage_unit(db, actor, parent.id):
            raise HTTPException(status_code=403, detail="لا تملك صلاحية إضافة وحدات ضمن هذا النطاق")
    validate_supervisor(db, payload.unit_type, payload.supervisor_id or payload.educator_id)
    unit = OrganizationalUnit(**payload.model_dump(), created_by=actor.id)
    db.add(unit)
    db.flush()
    audit(db, actor, "create", "organizational_units", unit.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(unit)
    return unit


@router.patch("/units/{unit_id}", response_model=UnitOut)
def update_unit(unit_id: str, request: Request, payload: UnitUpdate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="الوحدة غير موجودة")
    if not can_manage_unit(db, actor, unit.id):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إدارة هذه الوحدة")
    changes = payload.model_dump(exclude_unset=True)
    if "parent_id" in changes:
        if unit.unit_type == "sector":
            if changes["parent_id"] is not None:
                raise HTTPException(status_code=422, detail="القطاع لا يمكن أن يكون له وحدة أب")
        else:
            parent_id = changes["parent_id"]
            parent = db.get(OrganizationalUnit, parent_id) if parent_id else None
            expected = "sector" if unit.unit_type == "branch" else "branch"
            if parent is None or parent.unit_type != expected or parent.id == unit.id or not can_manage_unit(db, actor, parent.id):
                raise HTTPException(status_code=422, detail="الوحدة الأب غير صالحة")
    if "supervisor_id" in changes or "educator_id" in changes:
        validate_supervisor(db, unit.unit_type, changes.get("supervisor_id", unit.supervisor_id) or changes.get("educator_id", unit.educator_id))
    for key, value in changes.items():
        setattr(unit, key, value)
    audit(db, actor, "update", "organizational_units", unit.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(unit)
    return unit


@router.delete("/units/{unit_id}", response_model=UnitOut)
def archive_unit(unit_id: str, request: Request, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    unit = db.get(OrganizationalUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="الوحدة غير موجودة")
    if not can_manage_unit(db, actor, unit.id):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إدارة هذه الوحدة")
    unit.status = "archived"
    audit(db, actor, "archive", "organizational_units", unit.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(unit)
    return unit


@router.get("/users", response_model=list[UserOut])
def list_users(
    role: str | None = Query(default=None),
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    query = select(UserProfile).where(UserProfile.status == "active").order_by(UserProfile.full_name)
    scope = visible_unit_ids(db, actor)
    if scope is not None:
        if actor.role in {"sector_supervisor", "branch_supervisor", "educator"}:
            query = query.where(UserProfile.unit_id.in_(scope))
        else:
            query = query.where(UserProfile.id == actor.id)
    if role:
        query = query.where(UserProfile.role == role)
    return db.scalars(query).all()


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: str, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    target = db.get(UserProfile, user_id)
    if target is None or target.status != "active":
        raise HTTPException(status_code=404, detail="المستخدم غير موجود")
    if target.id != actor.id:
        ensure_can_manage_user(db, actor, target)
    return target


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(request: Request, payload: UserCreate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    role = payload.role or "youth"
    if not is_admin(actor.role):
        if role not in {"youth", "educator"} or not can_manage_unit(db, actor, payload.unit_id):
            raise HTTPException(status_code=403, detail="لا تملك صلاحية إنشاء هذا المستخدم")
    if db.scalar(select(UserProfile.id).where(UserProfile.email == payload.email.lower())):
        raise HTTPException(status_code=409, detail="البريد الإلكتروني مستخدم")
    username = (payload.username or f"{payload.email.split('@', 1)[0]}-{secrets.token_hex(3)}").lower()
    if db.scalar(select(UserProfile.id).where(UserProfile.username == username)):
        raise HTTPException(status_code=409, detail="اسم المستخدم مستخدم")
    unit = db.get(OrganizationalUnit, payload.unit_id) if payload.unit_id else None
    if payload.unit_id:
        if unit is None or unit.status != "active" or not can_manage_unit(db, actor, unit.id):
            raise HTTPException(status_code=403, detail="الوحدة غير موجودة أو خارج نطاق صلاحيتك")
    validate_role_unit(role, unit)
    if payload.stage_id and db.get(EducationalStage, payload.stage_id) is None:
        raise HTTPException(status_code=422, detail="المرحلة التربوية غير موجودة")
    password_hash = payload.password_hash if payload.password_hash is not None else hash_password(payload.password or "")
    user = UserProfile(
        id=payload.id,
        full_name=payload.full_name, email=payload.email.lower(), username=username,
        phone=normalize_phone(payload.phone), guardian_phone=normalize_phone(payload.guardian_phone),
        password_hash=password_hash, role=role, unit_id=payload.unit_id,
        stage_id=payload.stage_id, stage=payload.stage, birth_date=payload.birth_date, avatar_url=payload.avatar_url,
        link_code=generate_link_code(db) if role == "youth" else None, created_by=actor.id,
    )
    db.add(user)
    db.flush()
    auto_link_parent_and_youth(db, user, actor.id)
    audit(db, actor, "create", "user_profiles", user.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, request: Request, payload: UserUpdate, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    target = db.get(UserProfile, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="المستخدم غير موجود")
    ensure_can_manage_user(db, actor, target)
    changes = payload.model_dump(exclude_unset=True)
    if "phone" in changes:
        changes["phone"] = normalize_phone(changes["phone"])
    if "guardian_phone" in changes:
        changes["guardian_phone"] = normalize_phone(changes["guardian_phone"])
    if "username" in changes and changes["username"] is not None:
        username = changes["username"].lower()
        duplicate = db.scalar(select(UserProfile.id).where(UserProfile.username == username, UserProfile.id != target.id))
        if duplicate:
            raise HTTPException(status_code=409, detail="اسم المستخدم مستخدم")
        changes["username"] = username
    if not is_admin(actor.role) and "role" in changes and changes["role"] not in {"youth", "educator"}:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية تعيين هذا الدور")
    if "unit_id" in changes and changes["unit_id"] is not None:
        unit = db.get(OrganizationalUnit, changes["unit_id"])
        if unit is None or unit.status != "active" or not can_manage_unit(db, actor, unit.id):
            raise HTTPException(status_code=403, detail="الوحدة غير موجودة أو خارج نطاق صلاحيتك")
    effective_unit_id = changes.get("unit_id", target.unit_id)
    effective_unit = db.get(OrganizationalUnit, effective_unit_id) if effective_unit_id else None
    validate_role_unit(changes.get("role", target.role), effective_unit)
    if "stage_id" in changes and changes["stage_id"] is not None:
        if db.get(EducationalStage, changes["stage_id"]) is None:
            raise HTTPException(status_code=422, detail="المرحلة التربوية غير موجودة")
    for key, value in changes.items():
        setattr(target, key, value)
    auto_link_parent_and_youth(db, target, actor.id)
    audit(db, actor, "update", "user_profiles", target.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(target)
    return target


@router.get("/v1/admin/pending-users", response_model=list[PendingUserOut])
def list_pending_users(
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="طلبات الانضمام متاحة للإدارة العليا فقط")
    users = db.scalars(
        select(UserProfile)
        .where(UserProfile.status == "pending")
        .order_by(UserProfile.created_at)
    ).all()
    return [
        PendingUserOut(
            **UserOut.model_validate(user).model_dump(),
            matching_parent_account=has_matching_parent_account(db, user),
        )
        for user in users
    ]


@router.post("/v1/admin/pending-users/{user_id}/approve", response_model=UserOut)
def approve_pending_user(
    user_id: str,
    request: Request,
    db: Session = Depends(get_db),
    actor: UserProfile = Depends(get_current_user),
):
    if actor.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="اعتماد طلبات الانضمام متاح للإدارة العليا فقط")
    user = db.get(UserProfile, user_id)
    if user is None or user.status != "pending":
        raise HTTPException(status_code=404, detail="طلب الانضمام غير موجود أو تمت مراجعته")
    if user.role not in {"youth", "parent"}:
        raise HTTPException(status_code=409, detail="لا يمكن اعتماد هذا النوع من الحسابات")
    user.status = "active"
    auto_link_parent_and_youth(db, user, actor.id)
    audit(db, actor, "approve", "user_profiles", user.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}", response_model=UserOut)
def archive_user(user_id: str, request: Request, db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    target = db.get(UserProfile, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="المستخدم غير موجود")
    if target.id == actor.id:
        raise HTTPException(status_code=409, detail="لا يمكن أرشفة حسابك الحالي")
    ensure_can_manage_user(db, actor, target)
    target.status = "archived"
    audit(db, actor, "archive", "user_profiles", target.id, request.headers.get("x-device-id"))
    db.commit()
    db.refresh(target)
    return target


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), actor: UserProfile = Depends(get_current_user)):
    query = select(UserProfile).where(UserProfile.status == "active")
    scope = visible_unit_ids(db, actor)
    if scope is not None:
        query = query.where(UserProfile.unit_id.in_(scope)) if scope else query.where(UserProfile.id == actor.id)
    users = db.scalars(query).all()
    visible_ids = scope
    unit_query = select(OrganizationalUnit).where(OrganizationalUnit.status == "active")
    if visible_ids is not None:
        unit_query = unit_query.where(OrganizationalUnit.id.in_(visible_ids))
    units = db.scalars(unit_query).all()
    return {
        "users_total": len(users),
        "youth_total": sum(person.role == "youth" for person in users),
        "educators_total": sum(person.role == "educator" for person in users),
        "units_total": len(units),
        "stages_total": db.query(EducationalStage).filter(EducationalStage.status == "active").count(),
    }
