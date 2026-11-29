import csv
import io
import unittest
from datetime import date, time, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import (
    AcademicProfile,
    AuditLog,
    AttendanceRecord,
    Badge,
    BrotherhoodInteraction,
    CertificateIssued,
    Domain,
    EducationalStage,
    Evaluation,
    Notification,
    OrganizationalUnit,
    ParentMessage,
    ParentStudentLink,
    PointsLedger,
    ReformerCompassLog,
    RewardItem,
    RewardRedemption,
    ShariaQABank,
    SessionMeeting,
    UserProfile,
    UserBadge,
)
from app.routers import admin, phase2, phase4
from app.services.dropout_service import scan_dropout_alerts


class PhaseFourApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(admin.router)
        self.app.include_router(phase2.router)
        self.app.include_router(phase4.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.actor = None
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)

        self.sector = OrganizationalUnit(id="sector-1", name="القطاع", unit_type="sector")
        self.branch = OrganizationalUnit(
            id="branch-1", name="الشعبة", unit_type="branch",
            parent_id="sector-1", supervisor_id="branch-supervisor",
        )
        self.group = OrganizationalUnit(
            id="group-1", name="المجموعة", unit_type="group",
            parent_id="branch-1", supervisor_id="educator",
        )
        self.other_group = OrganizationalUnit(
            id="group-2", name="مجموعة أخرى", unit_type="group", parent_id="branch-1",
        )
        self.stage = EducationalStage(id="stage-1", name="المرحلة", order_index=1)
        self.domain = Domain(id="domain-1", name="التنمية", order_index=1)
        self.users = {
            "admin": self._user("admin", "super_admin", None, None),
            "sector": self._user("sector-supervisor", "sector_supervisor", "sector-1", None),
            "branch": self._user("branch-supervisor", "branch_supervisor", "branch-1", None),
            "educator": self._user("educator", "educator", "group-1", None),
            "editor": self._user("editor", "content_editor", None, None),
            "reviewer": self._user("reviewer", "sharia_reviewer", None, None),
            "youth": self._user("youth-1", "youth", "group-1", "stage-1", "YOUTH123"),
            "other_youth": self._user("youth-2", "youth", "group-2", "stage-1", "OTHER123"),
            "parent": self._user("parent-1", "parent", None, None),
            "other_parent": self._user("parent-2", "parent", None, None),
        }
        self.db.add_all([
            self.sector, self.branch, self.group, self.other_group, self.stage, self.domain,
            *self.users.values(),
        ])
        self.db.commit()

    @staticmethod
    def _user(
        user_id: str,
        role: str,
        unit_id: str | None,
        stage_id: str | None,
        link_code: str | None = None,
    ) -> UserProfile:
        return UserProfile(
            id=user_id,
            full_name=f"اسم {user_id}",
            email=f"{user_id}@example.com",
            password_hash="x",
            role=role,
            unit_id=unit_id,
            stage_id=stage_id,
            link_code=link_code,
        )

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_parent_link_requires_youth_approval_and_scopes_child_summary(self):
        self.actor = self.users["parent"]
        response = self.client.post("/api/v1/parent/links", json={
            "id": "parent-link-request-1",
            "link_code": "YOUTH123",
            "relationship": "أم",
        })
        self.assertEqual(response.status_code, 201, response.text)
        link_id = response.json()["id"]
        self.assertEqual(link_id, "parent-link-request-1")
        self.assertEqual(response.json()["status"], "pending")
        self.assertEqual(
            self.client.get(f"/api/v1/parent/students/{self.users['youth'].id}/summary").status_code,
            403,
        )
        self.actor = self.users["youth"]
        pending = self.client.get("/api/v1/parent/link-requests")
        self.assertEqual(pending.status_code, 200)
        self.assertEqual(pending.json()[0]["id"], link_id)
        approved = self.client.patch(f"/api/v1/parent/links/{link_id}", json={"status": "active"})
        self.assertEqual(approved.status_code, 200, approved.text)

        self.db.add(Evaluation(
            id="evaluation-1", user_id=self.users["youth"].id,
            evaluator_id=self.users["educator"].id, domain_id=self.domain.id,
            period="weekly", score=8,
        ))
        self.db.add(PointsLedger(
            id="points-1", user_id=self.users["youth"].id, points=5, reason="تميز",
        ))
        self.db.commit()
        self.actor = self.users["parent"]
        summary = self.client.get(f"/api/v1/parent/students/{self.users['youth'].id}/summary")
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["points_total"], 5)
        self.assertEqual(summary.json()["average_evaluation"], 8.0)
        self.assertEqual(summary.json()["full_name"], self.users["youth"].full_name)
        link = self.db.get(ParentStudentLink, link_id)
        link.visibility_settings_json = '{"academic":false,"quran":false,"mutun":false,"compass":false,"brotherhood":false,"points":false,"certificates":false,"zad":false}'
        self.db.add(AcademicProfile(
            id="private-academic-profile",
            user_id=self.users["youth"].id,
            academic_stage="secondary",
            major="علمي علوم",
        ))
        self.db.add(CertificateIssued(
            id="private-certificate",
            user_id=self.users["youth"].id,
            title="إنجاز",
            reason="سبب تجريبي",
            issued_by=self.users["educator"].id,
            verification_code="ISH-PRIVATE-1",
        ))
        self.db.commit()
        private_summary = self.client.get(f"/api/v1/parent/students/{self.users['youth'].id}/summary")
        self.assertEqual(private_summary.status_code, 200, private_summary.text)
        self.assertIsNone(private_summary.json()["academic_profile"])
        self.assertIsNone(private_summary.json()["average_evaluation"])
        self.assertEqual(private_summary.json()["evaluations"], [])
        self.assertEqual(private_summary.json()["points_total"], 0)
        self.assertEqual(private_summary.json()["points"], [])
        self.assertEqual(private_summary.json()["zad_completed"], 0)
        self.assertEqual(private_summary.json()["certificates"], [])
        private_gamification = self.client.get(
            "/api/v1/gamification/summary",
            params={"user_id": self.users["youth"].id},
        )
        self.assertEqual(private_gamification.status_code, 200, private_gamification.text)
        self.assertEqual(private_gamification.json()["total_points"], 0)
        self.assertEqual(
            self.client.get(
                "/api/v1/certificates",
                params={"user_id": self.users["youth"].id},
            ).json(),
            [],
        )
        link.visibility_settings_json = '{"academic":false,"quran":false,"mutun":false,"compass":false,"brotherhood":false,"points":true,"certificates":false,"zad":false}'
        self.db.add(PointsLedger(
            id="points-private-quran",
            user_id=self.users["youth"].id,
            points=7,
            track="علم وتفوق",
            reason="نقاط القرآن",
        ))
        self.db.commit()
        track_limited = self.client.get(
            f"/api/v1/parent/students/{self.users['youth'].id}/summary"
        )
        self.assertEqual(track_limited.status_code, 200, track_limited.text)
        self.assertEqual(track_limited.json()["points_total"], 5)
        self.assertEqual(
            [point["id"] for point in track_limited.json()["points"]],
            ["points-1"],
        )
        track_limited_gamification = self.client.get(
            "/api/v1/gamification/summary",
            params={"user_id": self.users["youth"].id},
        )
        self.assertEqual(track_limited_gamification.json()["total_points"], 5)
        self.assertEqual(track_limited_gamification.json()["track_points"]["quran_sciences"], 0)
        self.assertEqual(private_summary.json()["quran_progress"], [])
        self.assertEqual(private_summary.json()["mutun_progress"], [])
        self.assertEqual(private_summary.json()["reformer_compass"], [])
        self.assertEqual(private_summary.json()["brotherhood_count"], 0)
        self.assertEqual(
            self.client.get(f"/api/v1/parent/students/{self.users['other_youth'].id}/summary").status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/users").status_code, 200)
        self.assertEqual(
            [row["id"] for row in self.client.get("/api/users").json()],
            [self.users["parent"].id],
        )

    def test_audit_log_feed_is_restricted_and_omits_private_details(self):
        self.db.add(AuditLog(
            id="audit-1",
            user_id=self.users["educator"].id,
            action="PATCH /api/v1/academic-profiles/{profile_id}",
            target_table="/api/v1/academic-profiles/{profile_id}",
            target_id="profile-1",
            details="ملاحظة متابعة سرية",
            device_id="device-1",
        ))
        self.db.commit()
        self.actor = self.users["branch"]
        self.assertEqual(self.client.get("/api/audit-logs").status_code, 403)
        self.actor = self.users["admin"]
        response = self.client.get("/api/audit-logs")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()[0]["actor_id"], self.users["educator"].id)
        self.assertEqual(response.json()[0]["device_id"], "device-1")
        self.assertNotIn("details", response.json()[0])
        created = self.client.post(
            "/api/stages",
            headers={"X-Device-Id": "admin-device-1"},
            json={"name": "مرحلة تدقيق", "order_index": 9},
        )
        self.assertEqual(created.status_code, 201, created.text)
        event = self.db.scalar(
            select(AuditLog).where(AuditLog.target_id == created.json()["id"])
        )
        self.assertIsNotNone(event)
        self.assertEqual(event.device_id, "admin-device-1")

    def test_parent_messages_notify_recipients_and_protect_notifications(self):
        link = ParentStudentLink(
            id="link-1",
            parent_id=self.users["parent"].id,
            student_id=self.users["youth"].id,
            link_code="YOUTH123",
            relationship="أب",
            status="active",
        )
        self.db.add(link)
        self.db.commit()

        self.actor = self.users["parent"]
        sent = self.client.post("/api/v1/parent/messages", json={
            "student_id": self.users["youth"].id,
            "message": "نرجو الاستئذان من لقاء الغد",
            "is_absence_request": True,
            "absence_date": date.today().isoformat(),
        })
        self.assertEqual(sent.status_code, 201, sent.text)
        self.assertTrue(sent.json()["is_absence_request"])
        message_id = sent.json()["id"]
        self.actor = self.users["educator"]
        notifications = self.client.get("/api/v1/notifications")
        self.assertEqual(notifications.status_code, 200)
        self.assertEqual(notifications.json()[0]["type"], "parent_message")
        thread = self.client.get(
            "/api/v1/parent/messages",
            params={"student_id": self.users["youth"].id, "parent_id": self.users["parent"].id},
        )
        self.assertEqual(thread.status_code, 200, thread.text)
        self.assertTrue(thread.json()[0]["is_read"])
        response = self.client.post("/api/v1/parent/messages", json={
            "student_id": self.users["youth"].id,
            "parent_id": self.users["parent"].id,
            "message": "تم استلام الاستئذان",
        })
        self.assertEqual(response.status_code, 201, response.text)
        reply_id = response.json()["id"]
        self.actor = self.users["parent"]
        own_notifications = self.client.get("/api/v1/notifications").json()
        self.assertEqual(own_notifications[0]["type"], "parent_message")
        self.db.get(ParentStudentLink, "link-1").status = "archived"
        self.db.commit()
        self.assertEqual(
            self.client.post(f"/api/v1/parent/messages/{reply_id}/read").status_code,
            403,
        )
        self.actor = self.users["other_parent"]
        self.assertEqual(
            self.client.post(f"/api/v1/parent/messages/{message_id}/read").status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/v1/parent/links").status_code, 200)
        self.assertEqual(
            self.client.get(
                "/api/v1/parent/messages",
                params={"student_id": self.users["youth"].id},
            ).status_code,
            403,
        )
        self.actor = self.users["branch"]
        self.assertEqual(
            self.client.get(
                "/api/v1/parent/messages",
                params={"student_id": self.users["youth"].id},
            ).status_code,
            403,
        )

    def test_points_dropout_and_certificate_notifications(self):
        self.actor = self.users["educator"]
        points = self.client.post("/api/v1/points", json={
            "user_id": self.users["youth"].id,
            "points": 4,
            "reason": "مبادرة مميزة",
        })
        self.assertEqual(points.status_code, 201, points.text)
        self.actor = self.users["youth"]
        own = self.client.get("/api/v1/notifications")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json()[0]["type"], "points_awarded")
        self.actor = self.users["other_youth"]
        self.assertEqual(self.client.get("/api/v1/notifications").json(), [])

        today = date.today()
        for offset in range(1, 4):
            meeting = SessionMeeting(
                id=f"absent-meeting-{offset}",
                unit_id=self.group.id,
                domain_id=self.domain.id,
                title=f"لقاء غياب {offset}",
                meeting_type="weekly",
                meeting_date=today - timedelta(days=offset),
                start_time=time(17),
                end_time=time(18),
                supervisor_id=self.users["educator"].id,
            )
            self.db.add(meeting)
            self.db.add(AttendanceRecord(
                id=f"absent-{offset}",
                session_id=meeting.id,
                user_id=self.users["youth"].id,
                attendance_status="absent",
            ))
        self.db.commit()
        scan_dropout_alerts(self.db, today)
        self.db.commit()
        types = self.db.scalars(select(Notification.type)).all()
        self.assertGreaterEqual(types.count("dropout_alert"), 2)

        self.actor = self.users["educator"]
        issued = self.client.post("/api/v1/certificates", json={
            "user_id": self.users["youth"].id,
            "title": "شهادة تميز",
            "reason": "المبادرة والالتزام",
        })
        self.assertEqual(issued.status_code, 201, issued.text)
        code = issued.json()["verification_code"]
        verified = self.client.get(f"/api/v1/certificates/verify/{code}")
        self.assertEqual(verified.status_code, 200)
        self.assertTrue(verified.json()["valid"])
        self.actor = self.users["youth"]
        self.assertEqual(len(self.client.get("/api/v1/certificates").json()), 1)
        self.actor = self.users["other_parent"]
        self.assertEqual(
            self.client.get("/api/v1/certificates", params={"user_id": self.users["youth"].id}).status_code,
            403,
        )
        self.actor = self.users["editor"]
        self.assertEqual(
            self.client.post("/api/v1/certificates", json={
                "user_id": self.users["youth"].id,
                "title": "غير مسموح",
                "reason": "صلاحية غير مناسبة",
            }).status_code,
            403,
        )

    def test_brotherhood_support_rewards_and_sharia_review(self):
        youth = self.users["youth"]
        educator = self.users["educator"]
        self.db.add_all([
            PointsLedger(
                id="track-points-1", user_id=youth.id, points=20, reason="تفوق",
                track="academic_admin", created_by=educator.id,
            ),
            Badge(
                id="academic-badge-1", name="همة دراسية", track="academic_admin",
                description="تقدم دراسي", threshold_points=10,
            ),
            RewardItem(
                id="reward-1", title="كتاب", description="كتاب تربوي", category="كتاب",
                point_cost=10, stock_remaining=2,
            ),
        ])
        self.db.commit()

        self.actor = youth
        out_of_group = self.client.post("/api/v1/brotherhood/interactions", json={
            "id": "out-of-group-card",
            "receiver_id": self.users["other_youth"].id,
            "interaction_type": "dua",
            "message": "دعاء طيب",
        })
        self.assertEqual(out_of_group.status_code, 403)
        support = self.client.post("/api/v1/brotherhood/interactions", json={
            "id": "support-request-1",
            "receiver_id": educator.id,
            "interaction_type": "support_request",
            "message": "أحتاج إلى مساندة في فترة الامتحانات.",
        })
        self.assertEqual(support.status_code, 201, support.text)
        redemption = self.client.post("/api/v1/rewards/redemptions", json={
            "id": "redemption-1",
            "reward_id": "reward-1",
            "request_note": "كتاب للمذاكرة",
        })
        self.assertEqual(redemption.status_code, 201, redemption.text)

        self.actor = educator
        resolved = self.client.patch("/api/v1/brotherhood/interactions/support-request-1", json={
            "is_resolved": True,
        })
        self.assertEqual(resolved.status_code, 200, resolved.text)
        self.assertEqual(
            self.db.scalar(select(func.count(ReformerCompassLog.id)).where(
                ReformerCompassLog.user_id == educator.id,
                ReformerCompassLog.title == "مساندة أخوية",
            )),
            1,
        )
        approved = self.client.patch("/api/v1/rewards/redemptions/redemption-1", json={
            "status": "approved",
            "review_notes": "اعتماد تجريبي",
        })
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(
            self.client.patch("/api/v1/rewards/redemptions/redemption-1", json={
                "status": "approved",
            }).status_code,
            200,
        )
        self.assertEqual(
            self.db.scalar(select(func.count(PointsLedger.id)).where(
                PointsLedger.reference_id == "reward-redemption:redemption-1",
            )),
            1,
        )

        self.actor = youth
        summary = self.client.get("/api/v1/gamification/summary")
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["track_points"]["academic_admin"], 20)
        self.assertEqual(summary.json()["total_points"], 10)
        self.assertTrue(next(
            badge for badge in summary.json()["badges"] if badge["name"] == "همة دراسية"
        )["earned"])
        question = self.client.post("/api/v1/sharia-qa", json={
            "id": "qa-question-1",
            "question": "كيف أوازن بين الدراسة والراحة؟",
            "domain_id": self.domain.id,
        })
        self.assertEqual(question.status_code, 201, question.text)
        self.assertEqual([item["id"] for item in self.client.get("/api/v1/sharia-qa").json()], ["qa-question-1"])
        self.actor = self.users["reviewer"]
        reviewed = self.client.post("/api/v1/sharia-qa/qa-question-1/review", json={
            "review_status": "approved",
            "answer": "نظّم وقتك وخذ قدرًا كافيًا من الراحة.",
        })
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.actor = youth
        published = self.client.get("/api/v1/sharia-qa")
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(published.json()[0]["review_status"], "approved")

    def test_bulk_import_is_validated_scoped_and_atomic(self):
        self.actor = self.users["admin"]
        data = (
            "full_name,email,password,phone,birth_date,unit_id,stage_id\n"
            "شاب جديد,new@example.com,SafePass123,,2010-03-04,group-1,stage-1\n"
        ).encode("utf-8-sig")
        response = self.client.post(
            "/api/v1/users/bulk-import",
            files={"file": ("students.csv", data, "text/csv")},
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["imported"], 1)
        self.assertEqual(len(response.json()["users"][0]["link_code"]), 8)

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["full_name", "email", "password", "unit_id", "stage_id"])
        sheet.append(["شاب من Excel", "excel@example.com", "SafePass456", "group-1", "stage-1"])
        xlsx = io.BytesIO()
        workbook.save(xlsx)
        excel_response = self.client.post(
            "/api/v1/users/bulk-import",
            files={"file": ("students.xlsx", xlsx.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        self.assertEqual(excel_response.status_code, 201, excel_response.text)
        self.assertEqual(excel_response.json()["imported"], 1)

        invalid = (
            "full_name,email,password,unit_id\n"
            "آخر صالح,second@example.com,SafePass123,group-1\n"
            "مكرر,new@example.com,SafePass123,group-1\n"
        ).encode("utf-8-sig")
        rejected = self.client.post(
            "/api/v1/users/bulk-import",
            files={"file": ("students.csv", invalid, "text/csv")},
        )
        self.assertEqual(rejected.status_code, 422)
        self.assertIsInstance(rejected.json()["detail"], dict)
        self.assertIsNone(self.db.scalar(select(UserProfile.id).where(UserProfile.email == "second@example.com")))

        self.actor = self.users["educator"]
        out_of_scope = (
            "full_name,email,password,unit_id\n"
            "خارج النطاق,other@example.com,SafePass123,group-2\n"
        ).encode("utf-8-sig")
        denied = self.client.post(
            "/api/v1/users/bulk-import",
            files={"file": ("students.csv", out_of_scope, "text/csv")},
        )
        self.assertEqual(denied.status_code, 422)

    def test_archive_is_super_admin_only_and_restores_active_status(self):
        youth = self.users["youth"]
        youth.status = "archived"
        self.db.commit()
        self.actor = self.users["branch"]
        self.assertEqual(self.client.get("/api/v1/archive/users").status_code, 403)
        self.actor = self.users["admin"]
        archived = self.client.get("/api/v1/archive/users")
        self.assertEqual(archived.status_code, 200)
        self.assertIn(youth.id, [entry["id"] for entry in archived.json()])
        restored = self.client.post(f"/api/v1/archive/users/{youth.id}/restore")
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(restored.json()["status"], "active")

    def test_all_eight_roles_have_explicit_parent_portal_boundaries(self):
        for role_name in ("admin", "sector", "branch", "educator", "editor", "reviewer", "youth", "parent"):
            self.actor = self.users[role_name]
            self.assertEqual(self.client.get("/api/v1/notifications").status_code, 200, role_name)
            response = self.client.get("/api/v1/parent/students")
            self.assertEqual(response.status_code, 200 if role_name == "parent" else 403, role_name)
            archive = self.client.get("/api/v1/archive/users")
            self.assertEqual(archive.status_code, 200 if role_name == "admin" else 403, role_name)
        self.actor = self.users["parent"]
        self.assertEqual(self.client.get("/api/v1/parent/links").status_code, 200)
        self.actor = self.users["youth"]
        self.assertEqual(self.client.get("/api/v1/parent/link-requests").status_code, 200)


if __name__ == "__main__":
    unittest.main()
