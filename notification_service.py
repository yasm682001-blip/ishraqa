from app.models import DropoutAlert, Notification, OrganizationalUnit, UserProfile
from sqlalchemy import select
from sqlalchemy.orm import Session


def notify_user(
    db: Session,
    user_id: str,
    title: str,
    message: str,
    notification_type: str,
    action_url: str | None = None,
    created_by: str | None = None,
) -> None:
    db.add(Notification(
        user_id=user_id,
        title=title,
        message=message[:500],
        type=notification_type,
        action_url=action_url,
        created_by=created_by,
    ))


def notify_points_awarded(
    db: Session,
    youth: UserProfile,
    points: int,
    reason: str,
    created_by: str | None = None,
) -> None:
    if points <= 0 or youth.role != "youth":
        return
    notify_user(
        db,
        youth.id,
        "نقاط تحفيزية جديدة",
        f"أُضيفت لك {points} نقطة: {reason}",
        "points_awarded",
        "/leaderboard",
        created_by,
    )


def notify_dropout_alert(
    db: Session,
    student: UserProfile,
    alert: DropoutAlert,
) -> None:
    group = db.get(OrganizationalUnit, student.unit_id) if student.unit_id else None
    if group is None:
        return
    branch = db.get(OrganizationalUnit, group.parent_id) if group.parent_id else None
    recipients: set[str] = set()
    group_educator_added = False
    if group.supervisor_id:
        supervisor = db.get(UserProfile, group.supervisor_id)
        if supervisor and supervisor.role == "educator" and supervisor.status == "active":
            recipients.add(supervisor.id)
            group_educator_added = True
    if not group_educator_added:
        educators = db.scalars(
            select(UserProfile).where(
                UserProfile.unit_id == group.id,
                UserProfile.role == "educator",
                UserProfile.status == "active",
            )
        ).all()
        recipients.update(user.id for user in educators)
    branch_supervisor_added = False
    if branch and branch.supervisor_id:
        supervisor = db.get(UserProfile, branch.supervisor_id)
        if supervisor and supervisor.role == "branch_supervisor" and supervisor.status == "active":
            recipients.add(supervisor.id)
            branch_supervisor_added = True
    if branch and not branch_supervisor_added:
        branch_supervisors = db.scalars(
            select(UserProfile).where(
                UserProfile.unit_id == branch.id,
                UserProfile.role == "branch_supervisor",
                UserProfile.status == "active",
            )
        ).all()
        recipients.update(user.id for user in branch_supervisors)
    active_recipients = db.scalars(
        select(UserProfile).where(
            UserProfile.id.in_(recipients),
            UserProfile.status == "active",
        )
    ).all() if recipients else []
    for recipient in active_recipients:
        notify_user(
            db,
            recipient.id,
            "تنبيه متابعة شاب",
            f"{student.full_name}: {alert.reason}",
            "dropout_alert",
            "/dashboard",
            alert.created_by,
        )
