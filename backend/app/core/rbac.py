from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OrganizationalUnit, UnitSupervisorAssignment, UserProfile

ADMIN = "super_admin"
ADMIN_ROLES = {ADMIN, "general_supervisor"}
SUPERVISOR_ROLES = {"sector_supervisor", "branch_supervisor", "educator"}


def is_admin(role: str) -> bool:
    return role in ADMIN_ROLES


def visible_unit_ids(db: Session, user: UserProfile) -> set[str] | None:
    if is_admin(user.role):
        return None
    if user.role not in SUPERVISOR_ROLES:
        return set()
    units = db.scalars(select(OrganizationalUnit).where(OrganizationalUnit.status == "active")).all()
    children: dict[str, list[str]] = {}
    for unit in units:
        if unit.parent_id:
            children.setdefault(unit.parent_id, []).append(unit.id)
    assigned = set(db.scalars(
        select(UnitSupervisorAssignment.unit_id).join(
            OrganizationalUnit, OrganizationalUnit.id == UnitSupervisorAssignment.unit_id
        ).where(
            UnitSupervisorAssignment.user_id == user.id,
            UnitSupervisorAssignment.status == "active",
            OrganizationalUnit.status == "active",
        )
    ).all())
    roots = assigned | ({user.unit_id} if user.unit_id else set())
    visible = set(roots)
    frontier = list(roots)
    while frontier:
        parent = frontier.pop()
        for child in children.get(parent, []):
            if child not in visible:
                visible.add(child)
                frontier.append(child)
    if user.role == "educator":
        visible = {
            unit_id for unit_id in roots
            if (unit := db.get(OrganizationalUnit, unit_id)) is not None and unit.unit_type == "group"
        }
    return visible


def require_roles(*roles: str):
    def check(user: UserProfile) -> UserProfile:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="لا تملك صلاحية تنفيذ هذا الإجراء")
        return user
    return check


def can_manage_unit(db: Session, actor: UserProfile, unit_id: str | None) -> bool:
    if is_admin(actor.role):
        return True
    if unit_id is None:
        return False
    return unit_id in (visible_unit_ids(db, actor) or set())


def ensure_can_manage_user(db: Session, actor: UserProfile, target: UserProfile) -> None:
    if is_admin(actor.role):
        return
    if target.role in ADMIN_ROLES | {"sector_supervisor", "branch_supervisor", "content_editor", "sharia_reviewer"}:
        raise HTTPException(status_code=403, detail="لا تملك صلاحية إدارة هذا الدور")
    if not can_manage_unit(db, actor, target.unit_id):
        raise HTTPException(status_code=403, detail="المستخدم خارج نطاق صلاحيتك")
