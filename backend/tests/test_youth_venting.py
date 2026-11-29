import unittest
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import OrganizationalUnit, UserProfile, YouthVentingQuestion
from app.routers import youth_venting


class YouthVentingApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(youth_venting.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.actor: UserProfile | None = None
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)

        self.group = OrganizationalUnit(id="group-a", name="مجموعة أ", unit_type="group")
        self.other_group = OrganizationalUnit(id="group-b", name="مجموعة ب", unit_type="group")
        self.admin = self._user("admin", "super_admin", None)
        self.educator = self._user("educator-a", "educator", "group-a")
        self.other_educator = self._user("educator-b", "educator", "group-b")
        self.youth = self._user("youth-a", "youth", "group-a")
        self.other_youth = self._user("youth-b", "youth", "group-a")
        self.outside_youth = self._user("youth-c", "youth", "group-b")
        self.parent = self._user("parent", "parent", "group-a")
        self.db.add_all([
            self.group, self.other_group, self.admin, self.educator,
            self.other_educator, self.youth, self.other_youth, self.outside_youth,
            self.parent,
        ])
        self.db.commit()

    @staticmethod
    def _user(user_id: str, role: str, unit_id: str | None) -> UserProfile:
        return UserProfile(
            id=user_id,
            full_name=f"اسم {user_id}",
            email=f"{user_id}@example.test",
            password_hash="x",
            role=role,
            unit_id=unit_id,
        )

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def _submit(self, user: UserProfile, client_sync_id: str, anonymous: bool = True):
        self.actor = user
        return self.client.post("/api/v1/youth-venting/questions", json={
            "client_sync_id": client_sync_id,
            "category": "feelings",
            "message": "أحتاج إلى من يسمعني.",
            "is_anonymous": anonymous,
        })

    def test_student_history_is_private_and_client_sync_is_idempotent(self):
        client_sync_id = str(uuid.uuid4())
        first = self._submit(self.youth, client_sync_id)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["status"], "pending")
        self.assertEqual(first.json()["sender_display_name"], "أنت")
        self.assertNotIn("user_id", first.json())

        duplicate = self._submit(self.youth, client_sync_id)
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(duplicate.json()["id"], first.json()["id"])
        self.assertEqual(
            self.db.scalar(select(func.count()).select_from(YouthVentingQuestion)),
            1,
        )

        self.actor = self.other_youth
        other_history = self.client.get("/api/v1/youth-venting/questions")
        self.assertEqual(other_history.status_code, 200)
        self.assertEqual(other_history.json(), [])

        self.actor = self.parent
        parent_history = self.client.get("/api/v1/youth-venting/questions")
        self.assertEqual(parent_history.status_code, 403)

    def test_blank_messages_and_replies_are_rejected_after_trimming(self):
        self.actor = self.youth
        blank_question = self.client.post("/api/v1/youth-venting/questions", json={
            "client_sync_id": str(uuid.uuid4()),
            "category": "feelings",
            "message": "   ",
            "is_anonymous": True,
        })
        self.assertEqual(blank_question.status_code, 422)

        submitted = self._submit(self.youth, str(uuid.uuid4()))
        question_id = submitted.json()["id"]
        self.actor = self.educator
        blank_reply = self.client.patch(
            f"/api/v1/youth-venting/questions/{question_id}/reply",
            json={"message": "   "},
        )
        self.assertEqual(blank_reply.status_code, 422)
        self.assertEqual(
            self.db.get(YouthVentingQuestion, question_id).status,
            "pending",
        )

    def test_scoped_educator_sees_anonymous_identity_masked_and_can_reply(self):
        submitted = self._submit(self.youth, str(uuid.uuid4()))
        question_id = submitted.json()["id"]
        self._submit(self.outside_youth, str(uuid.uuid4()), anonymous=False)

        self.actor = self.educator
        inbox = self.client.get("/api/v1/youth-venting/questions?status=pending")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.json()), 1)
        item = inbox.json()[0]
        self.assertEqual(item["sender_display_name"], "طالب مجهول من المجموعة")
        self.assertNotIn("اسم youth-a", str(item))
        self.assertNotIn("user_id", item)

        count = self.client.get("/api/v1/youth-venting/unanswered-count")
        self.assertEqual(count.json(), {"count": 1})
        reply = self.client.patch(
            f"/api/v1/youth-venting/questions/{question_id}/reply",
            json={"message": "أنا هنا لأسمعك، وسنتابع الأمر معًا."},
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["status"], "answered")
        self.assertEqual(reply.json()["replied_by"], self.educator.id)
        self.assertIsNotNone(reply.json()["replied_at"])

        self.actor = self.youth
        student_history = self.client.get("/api/v1/youth-venting/questions")
        self.assertEqual(student_history.json()[0]["reply"], "أنا هنا لأسمعك، وسنتابع الأمر معًا.")

        self.actor = self.other_educator
        forbidden = self.client.patch(
            f"/api/v1/youth-venting/questions/{question_id}/reply",
            json={"message": "هذا الرد خارج نطاق مجموعتي."},
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_manager_can_filter_and_archive_scoped_questions(self):
        submitted = self._submit(self.youth, str(uuid.uuid4()), anonymous=False)
        question_id = submitted.json()["id"]
        self.actor = self.educator

        archived = self.client.patch(f"/api/v1/youth-venting/questions/{question_id}/archive")
        self.assertEqual(archived.status_code, 200, archived.text)
        self.assertEqual(archived.json()["status"], "archived")
        self.assertEqual(
            self.client.get("/api/v1/youth-venting/questions?status=pending").json(),
            [],
        )
        self.assertEqual(
            len(self.client.get("/api/v1/youth-venting/questions?status=archived&category=feelings").json()),
            1,
        )


if __name__ == "__main__":
    unittest.main()
