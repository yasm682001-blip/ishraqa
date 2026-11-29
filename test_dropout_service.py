import unittest
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import (
    AttendanceRecord,
    Domain,
    DropoutAlert,
    OrganizationalUnit,
    SessionMeeting,
    UserProfile,
)
from app.services.dropout_service import scan_dropout_alerts


class DropoutServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.unit = OrganizationalUnit(id="group-1", name="مجموعة", unit_type="group")
        self.domain = Domain(id="domain-1", name="التنمية", order_index=1)
        self.youth = UserProfile(
            id="youth-1",
            full_name="شاب",
            email="youth@example.com",
            password_hash="x",
            role="youth",
            unit_id="group-1",
        )
        self.db.add_all([self.unit, self.domain, self.youth])
        self.db.flush()
        self.today = date(2026, 11, 28)
        for offset in range(1, 4):
            meeting = SessionMeeting(
                id=f"meeting-{offset}",
                unit_id=self.unit.id,
                domain_id=self.domain.id,
                title=f"لقاء {offset}",
                meeting_type="weekly",
                meeting_date=self.today - timedelta(days=offset),
                start_time=time(17),
                end_time=time(18),
                supervisor_id=self.youth.id,
            )
            attendance = AttendanceRecord(
                id=f"attendance-{offset}",
                session_id=meeting.id,
                user_id=self.youth.id,
                attendance_status="absent",
            )
            self.db.add_all([meeting, attendance])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_creates_deduplicated_streak_and_rate_alerts_then_resolves(self):
        self.assertEqual(scan_dropout_alerts(self.db, self.today), 2)
        self.db.commit()
        alerts = self.db.scalars(select(DropoutAlert).order_by(DropoutAlert.alert_type)).all()
        self.assertEqual({alert.alert_type for alert in alerts}, {"absence_streak", "low_attendance"})
        self.assertEqual(scan_dropout_alerts(self.db, self.today), 0)

        latest = self.db.get(AttendanceRecord, "attendance-1")
        latest.attendance_status = "present"
        self.db.commit()
        scan_dropout_alerts(self.db, self.today)
        self.db.commit()
        states = {alert.alert_type: alert.status for alert in self.db.scalars(select(DropoutAlert)).all()}
        self.assertEqual(states["absence_streak"], "resolved")
        self.assertEqual(states["low_attendance"], "new")

        self.db.execute(
            select(AttendanceRecord).where(AttendanceRecord.user_id == self.youth.id)
        )
        for record in self.db.scalars(select(AttendanceRecord)).all():
            record.attendance_status = "present"
        scan_dropout_alerts(self.db, self.today)
        self.db.commit()
        states = {alert.alert_type: alert.status for alert in self.db.scalars(select(DropoutAlert)).all()}
        self.assertEqual(set(states.values()), {"resolved"})


if __name__ == "__main__":
    unittest.main()
