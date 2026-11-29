import json
import unittest
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import (
    DailyWorshipLog,
    OrganizationalUnit,
    ParentStudentLink,
    ScheduleEvent,
    UserProfile,
)
from app.routers import phase1


class PhaseOneApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(phase1.router)
        self.app.include_router(phase1.sync_router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.actor = None
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)

        self.group_id = str(uuid4())
        self.other_group_id = str(uuid4())
        self.educator = self._user("مربي إشراقة", "educator", self.group_id)
        self.youth = self._user("شاب المجموعة", "youth", self.group_id)
        self.other_youth = self._user("شاب آخر", "youth", self.other_group_id)
        self.parent = self._user("ولي الأمر", "parent", None)
        self.db.add_all([
            OrganizationalUnit(id=self.group_id, name="مجموعة الفاروق", unit_type="group"),
            OrganizationalUnit(id=self.other_group_id, name="مجموعة أخرى", unit_type="group"),
            self.educator, self.youth, self.other_youth, self.parent,
        ])
        self.db.commit()

    @staticmethod
    def _user(name: str, role: str, unit_id: str | None) -> UserProfile:
        return UserProfile(
            id=str(uuid4()),
            full_name=name,
            username=f"user-{uuid4().hex[:8]}",
            email=f"{uuid4().hex}@example.com",
            password_hash="unused",
            role=role,
            unit_id=unit_id,
        )

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_daily_worship_upsert_and_private_reflection(self):
        self.actor = self.youth
        payload = {
            "user_id": self.youth.id,
            "log_date": date.today().isoformat(),
            "fajr": "mosque",
            "dhuhr": "on_time",
            "custom_deeds": ["مساعدة الأسرة"],
            "private_reflection": "تأمل خاص",
        }
        first = self.client.post("/api/v1/phase1/daily-worship", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        record_id = first.json()["id"]
        second = self.client.post("/api/v1/phase1/daily-worship", json={**payload, "isha": "late"})
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["id"], record_id)
        self.assertEqual(second.json()["isha"], "late")

        self.actor = self.educator
        shared = self.client.get(f"/api/v1/phase1/daily-worship?user_id={self.youth.id}")
        self.assertEqual(shared.status_code, 200, shared.text)
        self.assertIsNone(shared.json()[0]["private_reflection"])

    def test_sync_push_is_idempotent_and_restricted_to_visible_youth(self):
        operation_id = str(uuid4())
        operation = {
            "entity": "daily_worship_logs",
            "operation_id": operation_id,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "payload": {
                "id": operation_id,
                "user_id": self.youth.id,
                "log_date": date.today().isoformat(),
                "fajr": "mosque",
                "share_with_mentor": True,
            },
        }
        self.actor = self.educator
        first = self.client.post("/api/v1/sync/push", json={"operations": [operation]})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["results"][0]["status"], "created")
        repeated = self.client.post("/api/v1/sync/push", json={"operations": [operation]})
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["results"][0]["status"], "updated")
        saved = self.db.scalar(select(DailyWorshipLog).where(DailyWorshipLog.id == operation_id))
        self.assertEqual(saved.sync_version, 2)

        unauthorized = {
            **operation,
            "operation_id": str(uuid4()),
            "payload": {
                **operation["payload"],
                "id": str(uuid4()),
                "user_id": self.other_youth.id,
            },
        }
        unauthorized["payload"]["id"] = unauthorized["operation_id"]
        response = self.client.post("/api/v1/sync/push", json={"operations": [unauthorized]})
        self.assertEqual(response.status_code, 403, response.text)

    def test_pull_scopes_records_and_parent_visibility(self):
        row = DailyWorshipLog(
            user_id=self.youth.id,
            log_date=date.today(),
            fajr="mosque",
            private_reflection="خاص",
            share_with_mentor=True,
        )
        other_row = DailyWorshipLog(
            user_id=self.other_youth.id,
            log_date=date.today(),
            fajr="on_time",
        )
        self.db.add_all([row, other_row])
        self.db.commit()

        self.actor = self.youth
        pulled = self.client.get("/api/v1/sync/pull?since=2020-01-01T00:00:00Z")
        self.assertEqual(pulled.status_code, 200, pulled.text)
        self.assertEqual([entry["user_id"] for entry in pulled.json()["daily_worship_logs"]], [self.youth.id])

        link = ParentStudentLink(
            parent_id=self.parent.id,
            student_id=self.youth.id,
            link_code="LINK1234",
            relationship="أب",
            status="active",
            visibility_settings_json=json.dumps({"worship": False}),
        )
        self.db.add(link)
        self.db.commit()
        self.actor = self.parent
        hidden = self.client.get(f"/api/v1/phase1/daily-worship?user_id={self.youth.id}")
        self.assertEqual(hidden.status_code, 403)
        link.visibility_settings_json = json.dumps({"worship": True})
        self.db.commit()
        visible = self.client.get(f"/api/v1/phase1/daily-worship?user_id={self.youth.id}")
        self.assertEqual(visible.status_code, 200, visible.text)
        self.assertIsNone(visible.json()[0]["private_reflection"])
        blocked_write = self.client.post("/api/v1/phase1/daily-worship", json={
            "user_id": self.youth.id,
            "log_date": date.today().isoformat(),
            "fajr": "missed",
        })
        self.assertEqual(blocked_write.status_code, 403, blocked_write.text)
        blocked_compass = self.client.get(f"/api/v1/phase1/reformer-compass?user_id={self.youth.id}")
        self.assertEqual(blocked_compass.status_code, 403, blocked_compass.text)
        blocked_archive = self.client.post("/api/v1/sync/push", json={"operations": [{
            "entity": "daily_worship_logs",
            "operation_id": row.id,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "action": "archive",
            "payload": {},
        }]})
        self.assertEqual(blocked_archive.status_code, 403, blocked_archive.text)

    def test_schedule_overlap_is_rejected(self):
        self.actor = self.educator
        start = datetime.now(timezone.utc) + timedelta(days=1)
        base = {
            "org_unit_id": self.group_id,
            "title": "لقاء المجموعة",
            "event_type": "weekly_meeting",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=2)).isoformat(),
            "required_tools": ["المصحف"],
        }
        created = self.client.post("/api/v1/phase1/schedule-events", json=base)
        self.assertEqual(created.status_code, 201, created.text)
        conflict = self.client.post("/api/v1/phase1/schedule-events", json={
            **base,
            "title": "موعد متعارض",
            "start_time": (start + timedelta(minutes=30)).isoformat(),
            "end_time": (start + timedelta(hours=3)).isoformat(),
        })
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(self.db.query(ScheduleEvent).count(), 1)


if __name__ == "__main__":
    unittest.main()
