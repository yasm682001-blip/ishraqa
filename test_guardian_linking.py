import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.models import ParentStudentLink, UserProfile
from app.routers import admin, auth
from app.services.guardian_linking import auto_link_parent_and_youth
from app.services.phone_normalization import normalize_phone


class GuardianLinkingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.actor: UserProfile | None = None
        self.app = FastAPI()
        self.app.include_router(auth.router)
        self.app.include_router(admin.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_phone_normalization_handles_arabic_digits_and_country_prefix(self):
        self.assertEqual(normalize_phone("٠١٠-١٢٣٤-٥٦٧٨"), "201012345678")
        self.assertEqual(normalize_phone("+20 10 1234 5678"), "201012345678")
        self.assertEqual(normalize_phone("0020 10 1234 5678"), "201012345678")
        self.assertIsNone(normalize_phone(" — "))

    def test_registration_waits_for_approval_and_links_matching_parent(self):
        first = self.client.post("/api/auth/register", json={
            "full_name": "مشرف إشراقة",
            "email": "admin@example.com",
            "password": "IshraqaDemo!2026",
        })
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["user"]["role"], "super_admin")
        self.actor = self.db.get(UserProfile, first.json()["user"]["id"])

        parent = UserProfile(
            id="parent-1",
            full_name="ولي الأمر",
            email="parent@example.com",
            password_hash="x",
            phone="+20 10 1234 5678",
            role="parent",
            status="active",
        )
        self.db.add(parent)
        self.db.commit()

        registration = self.client.post("/api/auth/register", json={
            "full_name": "شاب جديد",
            "email": "youth@example.com",
            "password": "IshraqaDemo!2026",
            "guardian_phone": "٠١٠-١٢٣٤-٥٦٧٨",
        })
        self.assertEqual(registration.status_code, 201, registration.text)
        youth = registration.json()["user"]
        self.assertEqual(youth["status"], "pending")
        self.assertEqual(youth["guardian_phone"], "201012345678")
        self.assertEqual(
            self.client.post("/api/auth/login", json={
                "identifier": "youth@example.com",
                "password": "IshraqaDemo!2026",
            }).status_code,
            403,
        )

        pending = self.client.get("/api/v1/admin/pending-users")
        self.assertEqual(pending.status_code, 200, pending.text)
        youth_request = next(entry for entry in pending.json() if entry["id"] == youth["id"])
        self.assertTrue(youth_request["matching_parent_account"])

        approved = self.client.post(f"/api/v1/admin/pending-users/{youth['id']}/approve")
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "active")
        link = self.db.scalar(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == parent.id,
            ParentStudentLink.student_id == youth["id"],
        ))
        self.assertIsNotNone(link)
        self.assertEqual(link.status, "active")
        self.assertEqual(link.visibility_settings_json, (
            '{"attendance": true, "worship": false, "academic": true, '
            '"quran": true, "mutun": true, "compass": true, "brotherhood": true}'
        ))

    def test_approving_parent_links_all_matching_active_youth_without_duplicates(self):
        parent = UserProfile(
            id="parent-2",
            full_name="ولي الأمر",
            email="parent2@example.com",
            password_hash="x",
            phone="0020 (10) 1234-5678",
            role="parent",
            status="active",
        )
        youth = UserProfile(
            id="youth-2",
            full_name="شاب",
            email="youth2@example.com",
            password_hash="x",
            guardian_phone="+20 10 1234 5678",
            role="youth",
            status="active",
            link_code="YOUTH123",
        )
        self.db.add_all([parent, youth])
        self.db.flush()

        self.assertEqual(auto_link_parent_and_youth(self.db, parent), 1)
        self.assertEqual(auto_link_parent_and_youth(self.db, parent), 1)
        self.db.commit()
        count = self.db.scalar(select(func.count()).select_from(ParentStudentLink))
        self.assertEqual(count, 1)

    def test_parent_approval_links_youth_and_contact_update_links_new_matches(self):
        admin_user = UserProfile(
            id="admin-2",
            full_name="مشرف",
            email="admin2@example.com",
            password_hash="x",
            role="super_admin",
        )
        youth = UserProfile(
            id="youth-3",
            full_name="شاب",
            email="youth3@example.com",
            password_hash="x",
            guardian_phone="201012345678",
            role="youth",
            status="active",
            link_code="YOUTH456",
        )
        pending_parent = UserProfile(
            id="parent-3",
            full_name="ولي أمر",
            email="parent3@example.com",
            password_hash="x",
            phone="01012345678",
            role="parent",
            status="pending",
        )
        self.db.add_all([admin_user, youth, pending_parent])
        self.db.commit()
        self.actor = admin_user

        approved = self.client.post(f"/api/v1/admin/pending-users/{pending_parent.id}/approve")
        self.assertEqual(approved.status_code, 200, approved.text)
        link = self.db.scalar(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == pending_parent.id,
            ParentStudentLink.student_id == youth.id,
        ))
        self.assertIsNotNone(link)
        self.assertEqual(link.status, "active")
        self.assertTrue(link.auto_linked)

        unlinked_youth = UserProfile(
            id="youth-4",
            full_name="شاب آخر",
            email="youth4@example.com",
            password_hash="x",
            role="youth",
            status="active",
            link_code="YOUTH789",
        )
        self.db.add(unlinked_youth)
        self.db.commit()
        self.actor = unlinked_youth
        updated = self.client.patch("/api/auth/me", json={"guardian_phone": "٠١٠ ١٢٣٤ ٥٦٧٨"})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["guardian_phone"], "201012345678")
        linked = self.db.scalar(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == pending_parent.id,
            ParentStudentLink.student_id == unlinked_youth.id,
        ))
        self.assertIsNotNone(linked)

    def test_changing_guardian_number_archives_stale_automatic_link(self):
        parent = UserProfile(
            id="parent-6",
            full_name="ولي أمر",
            email="parent6@example.com",
            password_hash="x",
            phone="01012345678",
            role="parent",
            status="active",
        )
        youth = UserProfile(
            id="youth-6",
            full_name="شاب",
            email="youth6@example.com",
            password_hash="x",
            role="youth",
            status="active",
            guardian_phone="01012345678",
            link_code="YOUTH006",
        )
        self.db.add_all([parent, youth])
        self.db.flush()
        auto_link_parent_and_youth(self.db, youth)
        link = self.db.scalar(select(ParentStudentLink).where(
            ParentStudentLink.parent_id == parent.id,
            ParentStudentLink.student_id == youth.id,
        ))
        self.assertTrue(link.auto_linked)

        youth.guardian_phone = "01155556666"
        auto_link_parent_and_youth(self.db, youth)
        self.db.commit()
        self.assertEqual(link.status, "archived")

    def test_only_admins_can_list_or_approve_pending_accounts(self):
        youth = UserProfile(
            id="youth-5",
            full_name="شاب",
            email="youth5@example.com",
            password_hash="x",
            role="youth",
            status="active",
        )
        pending = UserProfile(
            id="pending-5",
            full_name="طلب",
            email="pending5@example.com",
            password_hash="x",
            role="youth",
            status="pending",
        )
        self.db.add_all([youth, pending])
        self.db.commit()
        self.actor = youth
        self.assertEqual(self.client.get("/api/v1/admin/pending-users").status_code, 403)
        self.assertEqual(
            self.client.post(f"/api/v1/admin/pending-users/{pending.id}/approve").status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
