import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ParentStudentLink, UserProfile
from app.services.phone_normalization import normalize_phone


_DEFAULT_VISIBILITY = {
    "attendance": True,
    "worship": False,
    "academic": True,
    "quran": True,
    "mutun": True,
    "compass": True,
    "brotherhood": True,
}


def has_matching_parent_account(db: Session, user: UserProfile) -> bool:
    if user.role != "youth":
        return False
    guardian_phone = normalize_phone(user.guardian_phone)
    if not guardian_phone:
        return False
    matches = db.scalars(
        select(UserProfile).where(
            UserProfile.role == "parent",
            UserProfile.status == "active",
        )
    ).all()
    return sum(normalize_phone(parent.phone) == guardian_phone for parent in matches) == 1


def _ensure_link(
    db: Session,
    parent: UserProfile,
    student: UserProfile,
    actor_id: str | None,
) -> None:
    link = db.scalar(
        select(ParentStudentLink).where(
            ParentStudentLink.parent_id == parent.id,
            ParentStudentLink.student_id == student.id,
        )
    )
    if link is not None:
        if link.status == "archived":
            return
        if link.status == "pending":
            link.status = "active"
            link.relationship = "ولي أمر"
            link.auto_linked = True
            if not link.visibility_settings_json or link.visibility_settings_json == "{}":
                link.visibility_settings_json = json.dumps(_DEFAULT_VISIBILITY, ensure_ascii=False)
        return
    db.add(ParentStudentLink(
        id=str(uuid.uuid4()),
        parent_id=parent.id,
        student_id=student.id,
        link_code=student.link_code or "",
        relationship="ولي أمر",
        visibility_settings_json=json.dumps(_DEFAULT_VISIBILITY, ensure_ascii=False),
        status="active",
        auto_linked=True,
        created_by=actor_id or parent.id,
    ))


def _archive_stale_auto_links(
    db: Session,
    parent_id: str | None = None,
    student_id: str | None = None,
    expected_counterpart_ids: set[str] | None = None,
) -> None:
    query = select(ParentStudentLink).where(
        ParentStudentLink.auto_linked.is_(True),
        ParentStudentLink.status == "active",
    )
    if parent_id is not None:
        query = query.where(ParentStudentLink.parent_id == parent_id)
        counterpart_field = "student_id"
    else:
        query = query.where(ParentStudentLink.student_id == student_id)
        counterpart_field = "parent_id"
    for link in db.scalars(query).all():
        if expected_counterpart_ids is None or getattr(link, counterpart_field) not in expected_counterpart_ids:
            link.status = "archived"


def auto_link_parent_and_youth(
    db: Session,
    user: UserProfile,
    actor_id: str | None = None,
) -> int:
    if user.status != "active":
        return 0

    pairs: list[tuple[UserProfile, UserProfile]] = []
    if user.role == "youth":
        guardian_phone = normalize_phone(user.guardian_phone)
        matches: list[UserProfile] = []
        if guardian_phone:
            parents = db.scalars(
                select(UserProfile).where(
                    UserProfile.role == "parent",
                    UserProfile.status == "active",
                )
            ).all()
            matches = [parent for parent in parents if normalize_phone(parent.phone) == guardian_phone]
        unique_match = matches[0] if len(matches) == 1 else None
        _archive_stale_auto_links(
            db,
            student_id=user.id,
            expected_counterpart_ids={unique_match.id} if unique_match else set(),
        )
        if unique_match:
            pairs.append((unique_match, user))
    elif user.role == "parent":
        phone = normalize_phone(user.phone)
        students: list[UserProfile] = []
        if phone:
            students = db.scalars(
                select(UserProfile).where(
                    UserProfile.role == "youth",
                    UserProfile.status == "active",
                    UserProfile.guardian_phone.is_not(None),
                )
            ).all()
        matching_students = [
            student for student in students
            if normalize_phone(student.guardian_phone) == phone
        ]
        matching_ids = {student.id for student in matching_students}
        _archive_stale_auto_links(db, parent_id=user.id, expected_counterpart_ids=matching_ids)
        pairs.extend((user, student) for student in matching_students)
    else:
        return 0

    for parent, student in pairs:
        _ensure_link(db, parent, student, actor_id)
    return len(pairs)
