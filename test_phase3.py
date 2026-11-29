import unittest
import uuid
from datetime import date, time, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import (
    AttendanceRecord,
    Domain,
    DropoutAlert,
    EducationalResource,
    EducationalStage,
    Evaluation,
    OrganizationalUnit,
    PointsLedger,
    SessionMeeting,
    UserProfile,
    WeeklyStudyPlan,
    ZadCompletion,
    ZadDailyItem,
)
from app.routers import phase2, phase3, reports


class PhaseThreeApiTests(unittest.TestCase):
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
        self.app.include_router(phase3.router)
        self.app.include_router(reports.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.actor = None
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)
        self.uploaded_keys: list[str] = []

        self.sector = OrganizationalUnit(id="sector-1", name="قطاع", unit_type="sector")
        self.branch = OrganizationalUnit(id="branch-1", name="شعبة", unit_type="branch", parent_id="sector-1")
        self.group = OrganizationalUnit(id="group-1", name="مجموعة أ", unit_type="group", parent_id="branch-1")
        self.other_group = OrganizationalUnit(id="group-2", name="مجموعة ب", unit_type="group", parent_id="branch-1")
        self.stage = EducationalStage(id="stage-1", name="المرحلة الأولى", order_index=1)
        self.domain = Domain(id="domain-1", name="الإيماني والشرعي", order_index=1)
        self.admin = self._user("admin", "super_admin", None, None)
        self.editor = self._user("editor", "content_editor", None, None)
        self.reviewer = self._user("reviewer", "sharia_reviewer", None, None)
        self.educator = self._user("educator", "educator", "group-1", None)
        self.youth = self._user("youth", "youth", "group-1", "stage-1")
        self.other_youth = self._user("other-youth", "youth", "group-2", "stage-1")
        self.db.add_all([
            self.sector, self.branch, self.group, self.other_group, self.stage, self.domain,
            self.admin, self.editor, self.reviewer, self.educator, self.youth, self.other_youth,
        ])
        self.db.commit()

    @staticmethod
    def _user(user_id: str, role: str, unit_id: str | None, stage_id: str | None) -> UserProfile:
        return UserProfile(
            id=user_id,
            full_name=user_id,
            email=f"{user_id}@example.test",
            password_hash="x",
            role=role,
            unit_id=unit_id,
            stage_id=stage_id,
        )

    def tearDown(self):
        for storage_key in self.uploaded_keys:
            (phase3.UPLOAD_ROOT / storage_key).unlink(missing_ok=True)
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def _create_zad(self, content_type: str = "educational_benefit") -> str:
        self.actor = self.editor
        response = self.client.post("/api/v1/zad/items", json={
            "target_date": date.today().isoformat(),
            "domain_id": self.domain.id,
            "stage_id": self.stage.id,
            "content_type": content_type,
            "title": "عنوان تربوي",
            "main_text": "نص موثق",
            "explanation": "تفسير",
            "practical_application": "تطبيق",
            "verified_source": "المصدر",
            "hadith_grade": None,
            "points_reward": 3,
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def _approve_zad(self, item_id: str):
        self.actor = self.editor
        response = self.client.post(f"/api/v1/zad/items/{item_id}/submit")
        self.assertEqual(response.status_code, 200, response.text)
        self.actor = self.reviewer
        response = self.client.post(f"/api/v1/zad/items/{item_id}/review", json={
            "decision": "approved",
            "notes": "تم التحقق من المصدر",
        })
        self.assertEqual(response.status_code, 200, response.text)

    def test_approval_workflow_hides_drafts_and_locks_approved_ayah(self):
        item_id = self._create_zad("ayah")
        self.actor = self.youth
        self.assertEqual(self.client.get("/api/v1/zad/items").json(), [])

        self.actor = self.editor
        submitted = self.client.post(f"/api/v1/zad/items/{item_id}/submit")
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(
            self.client.post(f"/api/v1/zad/items/{item_id}/review", json={"decision": "approved"}).status_code,
            403,
        )
        self.actor = self.reviewer
        self.assertEqual(
            self.client.post("/api/v1/zad/items", json={
                "target_date": date.today().isoformat(),
                "domain_id": self.domain.id,
                "content_type": "educational_benefit",
                "title": "غير مسموح",
                "main_text": "نص",
            }).status_code,
            403,
        )
        pending = self.client.get("/api/v1/zad/items")
        self.assertEqual([item["id"] for item in pending.json()], [item_id])
        self.actor = self.youth
        self.assertEqual(self.client.get("/api/v1/zad/items").json(), [])

        self.actor = self.reviewer
        approved = self.client.post(f"/api/v1/zad/items/{item_id}/review", json={"decision": "approved"})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.actor = self.youth
        self.assertEqual(len(self.client.get("/api/v1/zad/items").json()), 1)

        self.actor = self.editor
        locked = self.client.patch(f"/api/v1/zad/items/{item_id}", json={"main_text": "نص معدل"})
        self.assertEqual(locked.status_code, 409)
        metadata = self.client.patch(f"/api/v1/zad/items/{item_id}", json={"title": "عنوان منقح"})
        self.assertEqual(metadata.status_code, 200, metadata.text)
        self.assertEqual(metadata.json()["main_text"], "نص موثق")

    def test_zad_completion_sync_is_idempotent_and_private(self):
        item_id = self._create_zad()
        self._approve_zad(item_id)
        operation_id = str(uuid.uuid4())
        payload = {
            "id": operation_id,
            "user_id": self.youth.id,
            "zad_item_id": item_id,
            "reflection_answer": "تأمل",
            "share_with_educator": True,
            "challenge_note": None,
            "is_favorite": True,
            "is_completed": True,
        }
        operation = {
            "entity": "zad_completion",
            "operation_id": operation_id,
            "occurred_at": "2026-11-28T10:00:00Z",
            "payload": payload,
        }
        self.actor = self.youth
        for _ in range(2):
            response = self.client.post("/api/v1/sync/batch", json={"operations": [operation]})
            self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.scalar(select(func.count(ZadCompletion.id))), 1)
        self.assertEqual(self.db.scalar(select(func.count(PointsLedger.id))), 1)
        self.actor = self.educator
        visible = self.client.get("/api/v1/zad/completions")
        self.assertEqual(visible.status_code, 200)
        self.assertEqual(len(visible.json()), 1)
        self.actor = self.other_youth
        self.assertEqual(self.client.get("/api/v1/zad/completions").json(), [])

    def test_phase_three_youth_workflows_and_scope_controls(self):
        self.actor = self.youth
        compass = self.client.post("/api/v1/reformers-compass", json={
            "id": "compass-1",
            "user_id": self.youth.id,
            "log_date": date.today().isoformat(),
            "pillar": "reforming_others",
            "category": "helping_peer",
            "title": "مساندة زميل",
            "impact_details": "مراجعة الدروس مع زميل",
        })
        self.assertEqual(compass.status_code, 201, compass.text)

        profile = self.client.post("/api/v1/academic-profiles", json={
            "id": "profile-1",
            "user_id": self.youth.id,
            "academic_stage": "secondary",
            "major": "علمي علوم",
            "goal_for_season": "التفوق الدراسي",
            "exam_mode_active": True,
        })
        self.assertEqual(profile.status_code, 201, profile.text)
        self.assertEqual(profile.json()["goal_for_season"], "التفوق الدراسي")

        exam = self.client.post("/api/v1/exam-results", json={
            "id": "exam-1",
            "user_id": self.youth.id,
            "subject": "الرياضيات",
            "exam_name": "اختبار شهري",
            "score": 90,
            "max_score": 100,
            "exam_date": date.today().isoformat(),
        })
        self.assertEqual(exam.status_code, 201, exam.text)

        plan = self.client.post("/api/v1/weekly-study-plans", json={
            "id": "plan-1",
            "user_id": self.youth.id,
            "week_start": date.today().isoformat(),
            "plan_json": '{"الرياضيات":{"planned_hours":4,"actual_hours":2}}',
            "exam_mode_active": True,
        })
        self.assertEqual(plan.status_code, 201, plan.text)
        self.actor = self.educator
        same_group_update = self.client.patch("/api/v1/weekly-study-plans/plan-1", json={
            "plan_json": '{"الرياضيات":{"planned_hours":4,"actual_hours":3}}',
        })
        self.assertEqual(same_group_update.status_code, 200, same_group_update.text)
        self.db.add(WeeklyStudyPlan(
            id="plan-other-group",
            user_id=self.other_youth.id,
            week_start=date.today(),
            plan_json="{}",
        ))
        self.db.commit()
        cross_group_update = self.client.patch("/api/v1/weekly-study-plans/plan-other-group", json={
            "plan_json": '{"الرياضيات":{"planned_hours":4,"actual_hours":3}}',
        })
        self.assertEqual(cross_group_update.status_code, 403, cross_group_update.text)

        self.actor = self.youth
        task = self.client.post("/api/v1/admin-roles-tasks", json={
            "id": "task-1",
            "youth_id": self.youth.id,
            "assigned_by": self.educator.id,
            "role_title": "مسؤول متابعة",
            "task_description": "متابعة حضور المجموعة",
            "due_date": date.today().isoformat(),
        })
        self.assertEqual(task.status_code, 403)
        self.actor = self.educator
        task = self.client.post("/api/v1/admin-roles-tasks", json={
            "id": "task-1",
            "youth_id": self.youth.id,
            "assigned_by": self.educator.id,
            "role_title": "مسؤول متابعة",
            "task_description": "متابعة حضور المجموعة",
            "due_date": date.today().isoformat(),
        })
        self.assertEqual(task.status_code, 201, task.text)
        self.actor = self.youth
        task_update = self.client.patch("/api/v1/admin-roles-tasks/task-1", json={
            "completion_status": "completed",
        })
        self.assertEqual(task_update.status_code, 200, task_update.text)
        self.assertEqual(task_update.json()["completion_status"], "completed")

        growth = self.client.post("/api/v1/youth-growth-records", json={
            "id": "growth-1",
            "youth_id": self.youth.id,
            "track": "personal_skills",
            "title": "تنظيم الوقت",
            "details": "التزم بخطة أسبوعية",
            "achieved_on": date.today().isoformat(),
        })
        self.assertEqual(growth.status_code, 201, growth.text)

        self.actor = self.admin
        followup = self.client.post("/api/v1/educator-followup", json={
            "id": "followup-1",
            "educator_id": self.educator.id,
            "supervisor_id": self.admin.id,
            "session_date": date.today().isoformat(),
            "self_balance_notes": "متابعة جيدة",
            "group_challenges": "تفاوت التحصيل",
            "training_needs": "دعم دراسي",
            "action_plan": "جلسة أسبوعية",
            "confidentiality_level": "supervisor",
        })
        self.assertEqual(followup.status_code, 201, followup.text)
        self.actor = self.educator
        self.assertEqual(self.client.get("/api/v1/educator-followup").json(), [])

        self.actor = self.educator
        verified = self.client.post("/api/v1/reformers-compass/compass-1/verify")
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(
            self.db.scalar(select(func.count(PointsLedger.id)).where(
                PointsLedger.reference_id == "reformer-compass:compass-1",
            )),
            1,
        )
        self.client.post("/api/v1/reformers-compass/compass-1/verify")
        self.assertEqual(
            self.db.scalar(select(func.count(PointsLedger.id)).where(
                PointsLedger.reference_id == "reformer-compass:compass-1",
            )),
            1,
        )

        self.actor = self.other_youth
        denied = self.client.get("/api/v1/academic-profiles", params={"user_id": self.youth.id})
        self.assertEqual(denied.status_code, 403)

    def test_resource_upload_approval_and_download_access(self):
        self.actor = self.editor
        uploaded = self.client.post(
            "/api/v1/resources/upload",
            files={"file": ("sample.pdf", b"%PDF-1.4\nvalid fixture", "application/pdf")},
        )
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        storage_key = uploaded.json()["storage_key"]
        self.uploaded_keys.append(storage_key)
        created = self.client.post("/api/v1/resources", json={
            "title": "دليل تربوي",
            "description": "وصف",
            "domain_id": self.domain.id,
            "stage_id": self.stage.id,
            "resource_type": "pdf",
            "external_url": None,
            "storage_key": storage_key,
            "author": "إشراقة",
        })
        self.assertEqual(created.status_code, 201, created.text)
        resource_id = created.json()["id"]
        self.assertEqual(self.client.post(f"/api/v1/resources/{resource_id}/submit").status_code, 200)
        self.actor = self.youth
        self.assertEqual(self.client.get("/api/v1/resources").json(), [])
        self.assertEqual(self.client.get(f"/api/v1/resources/files/{storage_key}").status_code, 404)

        self.actor = self.reviewer
        reviewed = self.client.post(f"/api/v1/resources/{resource_id}/review", json={"decision": "approved"})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.actor = self.youth
        download = self.client.get(f"/api/v1/resources/files/{storage_key}")
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.content.startswith(b"%PDF-"))

    def test_reports_are_scoped_and_export_xlsx_and_arabic_pdf(self):
        item_id = self._create_zad()
        self._approve_zad(item_id)
        meeting = SessionMeeting(
            id="meeting-1",
            unit_id=self.group.id,
            domain_id=self.domain.id,
            title="لقاء اليوم",
            meeting_type="weekly",
            meeting_date=date.today(),
            start_time=time(17),
            end_time=time(18),
            supervisor_id=self.educator.id,
        )
        second_meeting = SessionMeeting(
            id="meeting-2",
            unit_id=self.group.id,
            domain_id=self.domain.id,
            title="لقاء آخر",
            meeting_type="weekly",
            meeting_date=date.today(),
            start_time=time(19),
            end_time=time(20),
            supervisor_id=self.educator.id,
        )
        self.db.add_all([meeting, second_meeting])
        self.db.flush()
        self.db.add_all([
            AttendanceRecord(id="att-1", session_id=meeting.id, user_id=self.youth.id, attendance_status="present"),
            AttendanceRecord(id="att-2", session_id=second_meeting.id, user_id=self.youth.id, attendance_status="absent"),
            Evaluation(
                id="eval-1", user_id=self.youth.id, evaluator_id=self.educator.id, domain_id=self.domain.id,
                period="weekly", score=8, evaluated_at=datetime_now(),
            ),
            ZadCompletion(
                id="completion-1", user_id=self.youth.id, zad_item_id=item_id, is_completed=True,
                completed_at=datetime_now(), share_with_educator=True,
            ),
            DropoutAlert(
                id="alert-1", user_id=self.youth.id, alert_type="low_attendance",
                reason="حضور منخفض", status="new",
            ),
        ])
        self.db.commit()

        self.actor = self.educator
        params = {
            "unit_id": self.group.id,
            "from_date": date.today().isoformat(),
            "to_date": date.today().isoformat(),
        }
        summary = self.client.get("/api/v1/reports/summary", params=params)
        self.assertEqual(summary.status_code, 200, summary.text)
        row = summary.json()[0]
        self.assertEqual(row["attendance_rate"], 50.0)
        self.assertEqual(row["zad_completion_rate"], 100.0)
        self.assertEqual(row["average_evaluation"], 8.0)
        self.assertEqual(row["dropout_alerts"], 1)

        spreadsheet = self.client.get("/api/v1/reports/export", params={**params, "format": "xlsx"})
        self.assertEqual(spreadsheet.status_code, 200)
        self.assertTrue(spreadsheet.content.startswith(b"PK"))
        pdf = self.client.get("/api/v1/reports/export", params={**params, "format": "pdf"})
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        self.actor = self.youth
        denied = self.client.get("/api/v1/reports/summary")
        self.assertEqual(denied.status_code, 403)
        forbidden_scope = self.client.get("/api/v1/reports/summary", params={"unit_id": self.other_group.id})
        self.assertEqual(forbidden_scope.status_code, 403)


def datetime_now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


if __name__ == "__main__":
    unittest.main()
