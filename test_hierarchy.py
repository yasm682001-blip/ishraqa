import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import CareNote, OrganizationalUnit, UnitSupervisorAssignment, UserProfile
from app.routers import hierarchy


class HierarchyApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.app = FastAPI()
        self.app.include_router(hierarchy.router)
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
            id="group-1", name="المجموعة الأولى", unit_type="group",
            parent_id="branch-1", supervisor_id="educator", educator_id="educator",
        )
        self.other_group = OrganizationalUnit(
            id="group-2", name="المجموعة الثانية", unit_type="group", parent_id="branch-1",
        )
        self.other_branch = OrganizationalUnit(
            id="branch-2", name="شعبة أخرى", unit_type="branch", parent_id="sector-1",
        )
        self.assigned_group = OrganizationalUnit(
            id="group-3", name="مجموعة مسندة", unit_type="group", parent_id="branch-2",
        )
        self.users = {
            "admin": self._user("admin", "super_admin", None),
            "branch": self._user("branch-supervisor", "branch_supervisor", "branch-1"),
            "other_branch": self._user("other-branch-supervisor", "branch_supervisor", "branch-2"),
            "educator": self._user("educator", "educator", "group-1"),
            "youth": self._user("youth-1", "youth", "group-1"),
            "other_youth": self._user("youth-2", "youth", "group-2"),
            "assigned_youth": self._user("youth-3", "youth", "group-3"),
        }
        self.db.add_all([
            self.sector, self.branch, self.group, self.other_group, self.other_branch,
            self.assigned_group, *self.users.values(),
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

    def test_assignment_extends_scope_and_hierarchy_rolls_up_counts(self):
        self.actor = self.users["branch"]
        before = self.client.get("/api/v1/hierarchy")
        self.assertEqual({unit["id"] for unit in before.json()["units"]}, {"branch-1", "group-1", "group-2"})

        self.actor = self.users["admin"]
        response = self.client.post(
            "/api/v1/hierarchy/assignments",
            headers={"X-Device-Id": "device-hierarchy"},
            json={"id": "assignment-1", "unit_id": "group-3", "user_id": "branch-supervisor"},
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["id"], "assignment-1")
        self.assertEqual(self.db.get(UnitSupervisorAssignment, "assignment-1").device_id, "device-hierarchy")

        self.actor = self.users["branch"]
        hierarchy_response = self.client.get("/api/v1/hierarchy")
        self.assertEqual(hierarchy_response.status_code, 200, hierarchy_response.text)
        result = hierarchy_response.json()
        self.assertEqual({unit["id"] for unit in result["units"]}, {"branch-1", "group-1", "group-2", "group-3"})
        branch_summary = next(unit for unit in result["units"] if unit["id"] == "branch-1")
        self.assertEqual(branch_summary["group_count"], 2)
        self.assertEqual(branch_summary["youth_count"], 2)
        self.assertEqual(len(result["assignments"]), 1)

        removed = self.client.delete("/api/v1/hierarchy/assignments/assignment-1")
        self.assertEqual(removed.status_code, 204)
        self.actor = self.users["admin"]
        reassigned = self.client.post(
            "/api/v1/hierarchy/assignments",
            json={"id": "assignment-2", "unit_id": "group-3", "user_id": "branch-supervisor"},
        )
        self.assertEqual(reassigned.status_code, 201, reassigned.text)

    def test_care_note_escalates_to_direct_supervisor_and_only_recipient_resolves(self):
        self.actor = self.users["educator"]
        created = self.client.post(
            "/api/v1/care-notes",
            headers={"X-Device-Id": "device-care"},
            json={
                "id": "care-1",
                "unit_id": "group-1",
                "youth_id": "youth-1",
                "category": "academic_decline",
                "priority": "high",
                "title": "طلب مساندة دراسية",
                "message": "يرجى ترتيب متابعة هادئة مع الشاب.",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["recipient_id"], "branch-supervisor")
        self.assertEqual(self.db.get(CareNote, "care-1").device_id, "device-care")

        self.actor = self.users["other_branch"]
        private_inbox = self.client.get("/api/v1/care-notes")
        self.assertEqual(private_inbox.status_code, 200)
        self.assertEqual(private_inbox.json(), [])

        self.actor = self.users["educator"]
        denied = self.client.patch(
            "/api/v1/care-notes/care-1",
            json={"status": "resolved", "resolution_note": "لا ينبغي قبول هذا التحديث"},
        )
        self.assertEqual(denied.status_code, 403)
        self.actor = self.users["branch"]
        inbox = self.client.get("/api/v1/care-notes")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual([note["id"] for note in inbox.json()], ["care-1"])
        updated = self.client.patch(
            "/api/v1/care-notes/care-1",
            json={"status": "resolved", "resolution_note": "تم التواصل وترتيب المتابعة."},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["status"], "resolved")

    def test_care_note_cannot_target_youth_outside_the_selected_group(self):
        self.actor = self.users["educator"]
        response = self.client.post(
            "/api/v1/care-notes",
            json={
                "unit_id": "group-1",
                "youth_id": "youth-2",
                "category": "other",
                "title": "متابعة",
                "message": "ملاحظة",
            },
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
