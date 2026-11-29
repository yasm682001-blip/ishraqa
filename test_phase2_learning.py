import json
import unittest
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import (
    CurriculumCourse,
    CurriculumLesson,
    Domain,
    FieldAttendanceLog,
    MutunProgress,
    OrganizationalUnit,
    PointsLedger,
    SessionMeeting,
    UserProfile,
    YouthLessonMastery,
)
from app.routers import phase2


class PhaseTwoLearningTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(phase2.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.actor = None
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)

        self.group = OrganizationalUnit(
            id=str(uuid4()), name="مجموعة الاختبار", unit_type="group"
        )
        self.domain = Domain(id=str(uuid4()), name="مجال الاختبار", order_index=1)
        self.db.add_all([self.group, self.domain])
        self.db.commit()
        self.educator = self._user("المربي", "educator", self.group.id)
        self.youth = self._user("الشاب", "youth", self.group.id)
        self.other_youth = self._user("شاب خارج النطاق", "youth", str(uuid4()))
        self.db.add_all([self.educator, self.youth, self.other_youth])
        self.db.commit()
        self.group.educator_id = self.educator.id
        self.db.commit()
        self.meeting = SessionMeeting(
            id=str(uuid4()),
            unit_id=self.group.id,
            domain_id=self.domain.id,
            title="لقاء الاختبار",
            meeting_type="weekly",
            meeting_date=date.today(),
            start_time=time(17, 0),
            end_time=time(18, 0),
            supervisor_id=self.educator.id,
        )
        self.db.add(self.meeting)
        self.db.commit()

    def _user(self, name: str, role: str, unit_id: str | None) -> UserProfile:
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

    def test_field_attendance_is_idempotent_and_awards_points_once(self):
        self.actor = self.educator
        payload = {
            "id": str(uuid4()),
            "session_id": self.meeting.id,
            "youth_id": self.youth.id,
            "attendance_status": "present_on_time",
            "mosque_commitment": True,
            "tools_ready": ["المصحف", "الدفتر"],
            "uniform_compliant": True,
            "notes": "وصل مستعدًا",
        }
        first = self.client.post("/api/v1/field-attendance", json=payload)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["tools_ready"], payload["tools_ready"])
        repeated = self.client.post("/api/v1/field-attendance", json=payload)
        self.assertEqual(repeated.status_code, 201, repeated.text)
        self.assertEqual(self.db.query(FieldAttendanceLog).count(), 1)
        self.assertEqual(self.db.query(PointsLedger).filter_by(reference_id=payload["id"]).count(), 1)

        absent = self.client.post("/api/v1/field-attendance", json={
            **payload, "attendance_status": "absent", "notes": None
        })
        self.assertEqual(absent.status_code, 201, absent.text)
        points = self.db.scalar(select(PointsLedger).where(PointsLedger.reference_id == payload["id"]))
        self.assertEqual(points.status, "archived")

    def test_quran_and_mutun_progress_are_available_to_youth_in_scope(self):
        self.actor = self.educator
        quran_payload = {
            "id": str(uuid4()),
            "youth_id": self.youth.id,
            "record_date": date.today().isoformat(),
            "surah_name": "البقرة",
            "from_ayah": 1,
            "to_ayah": 5,
            "juz_number": 1,
            "track_type": "new_hifz",
            "tajweed_score": 8.5,
            "mastery_status": "in_progress",
            "notes": "مراجعة المدود",
        }
        quran = self.client.post("/api/v1/quran", json=quran_payload)
        self.assertEqual(quran.status_code, 201, quran.text)

        mutun_payload = {
            "id": str(uuid4()),
            "youth_id": self.youth.id,
            "record_date": date.today().isoformat(),
            "matn_name": "تحفة الأطفال",
            "chapter_title": "أحكام النون الساكنة",
            "from_line": 1,
            "to_line": 6,
            "memorized": True,
            "understood": True,
            "recitation_passed": False,
        }
        mutun = self.client.post("/api/v1/mutun", json=mutun_payload)
        self.assertEqual(mutun.status_code, 201, mutun.text)
        self.assertEqual(self.db.query(MutunProgress).count(), 1)

        self.actor = self.youth
        self.assertEqual(self.client.get(f"/api/v1/quran?youth_id={self.youth.id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/mutun?youth_id={self.youth.id}").status_code, 200)
        denied = self.client.get(f"/api/v1/quran?youth_id={self.other_youth.id}")
        self.assertEqual(denied.status_code, 403)

    def test_curriculum_guides_are_private_and_lesson_completion_is_approvable(self):
        self.actor = self.educator
        course = self.client.post("/api/v1/curriculum/courses", json={
            "title": "فقه العبادات",
            "track": "fiqh",
            "description": "مبادئ الفقه",
            "educator_guide": {"مدة": "30 دقيقة"},
        })
        self.assertEqual(course.status_code, 201, course.text)
        lesson = self.client.post("/api/v1/curriculum/lessons", json={
            "course_id": course.json()["id"],
            "title": "الطهارة",
            "description": "مدخل للطهارة",
            "daily_benefit": "العناية بالنظافة",
            "educator_guide": {"سؤال_النقاش": "ما أثر الطهارة؟"},
        })
        self.assertEqual(lesson.status_code, 201, lesson.text)
        lesson_id = lesson.json()["id"]

        self.actor = self.youth
        visible_lesson = self.client.get(
            f"/api/v1/curriculum/lessons?course_id={course.json()['id']}"
        )
        self.assertEqual(visible_lesson.status_code, 200, visible_lesson.text)
        self.assertEqual(visible_lesson.json()[0]["educator_guide"], {})
        mastery = self.client.post("/api/v1/curriculum/mastery", json={
            "id": str(uuid4()),
            "lesson_id": lesson_id,
            "youth_id": self.youth.id,
            "attended": True,
            "summary_text": "تعلمت أحكام الطهارة",
            "practical_application": "أحافظ على نظافة موضع الصلاة",
        })
        self.assertEqual(mastery.status_code, 201, mastery.text)
        self.assertFalse(mastery.json()["educator_approved"])

        self.actor = self.educator
        approved = self.client.patch(
            f"/api/v1/curriculum/mastery/{mastery.json()['id']}/approve"
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertTrue(approved.json()["educator_approved"])

    def test_schedule_conflicts_can_be_reviewed_then_explicitly_overridden(self):
        self.actor = self.educator
        start = datetime.now(timezone.utc) + timedelta(days=2)
        payload = {
            "org_unit_id": self.group.id,
            "title": "لقاء المجموعة",
            "event_type": "weekly_meeting",
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(hours=1)).isoformat(),
            "required_tools": ["المصحف", "الدفتر"],
            "is_exam_period": False,
        }
        first = self.client.post("/api/v1/schedule", json=payload)
        self.assertEqual(first.status_code, 201, first.text)
        params = {
            "org_unit_id": self.group.id,
            "start_time": start.isoformat(),
            "end_time": (start + timedelta(minutes=45)).isoformat(),
        }
        conflict = self.client.get("/api/v1/schedule/conflicts", params=params)
        self.assertEqual(conflict.status_code, 200, conflict.text)
        self.assertTrue(conflict.json()["has_conflict"])
        blocked = self.client.post("/api/v1/schedule", json={**payload, "title": "موعد متعارض"})
        self.assertEqual(blocked.status_code, 409, blocked.text)
        override = self.client.post("/api/v1/schedule", json={
            **payload, "title": "موعد معتمد بعد المراجعة", "allow_conflicts": True
        })
        self.assertEqual(override.status_code, 201, override.text)

    def test_schedule_includes_session_meetings_and_detects_their_conflicts(self):
        self.actor = self.educator
        meeting_start = datetime.combine(
            self.meeting.meeting_date, time(17, 15), tzinfo=timezone.utc
        )
        params = {
            "org_unit_id": self.group.id,
            "start_time": meeting_start.isoformat(),
            "end_time": (meeting_start + timedelta(minutes=30)).isoformat(),
        }

        conflicts = self.client.get("/api/v1/schedule/conflicts", params=params)
        self.assertEqual(conflicts.status_code, 200, conflicts.text)
        self.assertTrue(conflicts.json()["has_conflict"])
        self.assertEqual(
            conflicts.json()["conflicting_events"][0]["id"], self.meeting.id
        )

        schedule = self.client.get(
            "/api/v1/schedule",
            params={
                "org_unit_id": self.group.id,
                "from_time": (meeting_start - timedelta(hours=1)).isoformat(),
            },
        )
        self.assertEqual(schedule.status_code, 200, schedule.text)
        self.assertTrue(any(event["id"] == self.meeting.id for event in schedule.json()))


if __name__ == "__main__":
    unittest.main()
