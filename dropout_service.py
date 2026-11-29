from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models import AttendanceRecord, DropoutAlert, OrganizationalUnit, SessionMeeting, UserProfile
from app.services.notification_service import notify_dropout_alert

STREAK_THRESHOLD = 3
RATE_THRESHOLD = 60.0
WINDOW_DAYS = 30


def scan_dropout_alerts(db: Session, today: date | None = None) -> int:
    current_day = today or datetime.now(timezone.utc).date()
    window_start = current_day - timedelta(days=WINDOW_DAYS)
    youth = db.scalars(
        select(UserProfile).where(
            UserProfile.role == "youth",
            UserProfile.status == "active",
            UserProfile.unit_id.is_not(None),
        )
    ).all()
    created = 0

    for person in youth:
        unit = db.get(OrganizationalUnit, person.unit_id)
        if unit is None or unit.status != "active":
            continue
        meeting_rows = db.execute(
            select(SessionMeeting, AttendanceRecord)
            .outerjoin(
                AttendanceRecord,
                and_(
                    AttendanceRecord.session_id == SessionMeeting.id,
                    AttendanceRecord.user_id == person.id,
                    AttendanceRecord.status == "active",
                ),
            )
            .where(
                SessionMeeting.unit_id == person.unit_id,
                SessionMeeting.status == "active",
                SessionMeeting.meeting_date >= window_start,
                SessionMeeting.meeting_date <= current_day,
            )
            .order_by(SessionMeeting.meeting_date.desc(), SessionMeeting.start_time.desc())
        ).all()
        statuses = [
            attendance.attendance_status if attendance is not None else None
            for _, attendance in meeting_rows
        ]
        consecutive_absences = 0
        for attendance_status in statuses:
            if attendance_status == "absent":
                consecutive_absences += 1
            else:
                break
        recorded_statuses = [attendance_status for attendance_status in statuses if attendance_status is not None]

        attendance_rate = (
            100.0 * sum(status in {"present", "late"} for status in recorded_statuses) / len(recorded_statuses)
            if recorded_statuses else None
        )
        conditions = {
            "absence_streak": consecutive_absences >= STREAK_THRESHOLD,
            "low_attendance": attendance_rate is not None and attendance_rate < RATE_THRESHOLD,
        }
        reasons = {
            "absence_streak": f"غياب متتالٍ عن {consecutive_absences} لقاءات بدون عذر",
            "low_attendance": (
                f"نسبة الحضور خلال 30 يومًا {attendance_rate:.0f}%"
                if attendance_rate is not None else "لا تتوفر سجلات حضور كافية"
            ),
        }
        for alert_type, triggered in conditions.items():
            active_alert = db.scalar(
                select(DropoutAlert).where(
                    DropoutAlert.user_id == person.id,
                    DropoutAlert.alert_type == alert_type,
                    DropoutAlert.status.in_(["new", "contacted"]),
                )
            )
            if triggered:
                if active_alert is None:
                    alert = DropoutAlert(
                        user_id=person.id,
                        alert_type=alert_type,
                        reason=reasons[alert_type],
                        attendance_rate=attendance_rate,
                        consecutive_absences=consecutive_absences,
                        status="new",
                    )
                    db.add(alert)
                    db.flush()
                    notify_dropout_alert(db, person, alert)
                    created += 1
                else:
                    active_alert.reason = reasons[alert_type]
                    active_alert.attendance_rate = attendance_rate
                    active_alert.consecutive_absences = consecutive_absences
            elif active_alert is not None:
                active_alert.status = "resolved"

    db.flush()
    return created
