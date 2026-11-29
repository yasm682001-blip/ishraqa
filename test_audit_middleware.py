import unittest
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token
from app.main import audit_api_mutations
from app.models import AuditLog, UserProfile


class AuditMiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.session_factory() as db:
            db.add(UserProfile(
                id="actor-1",
                full_name="مشرف تجريبي",
                email="audit@example.test",
                password_hash="x",
                role="youth",
                status="active",
            ))
            db.commit()

        app = FastAPI()
        app.middleware("http")(audit_api_mutations)

        def get_test_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db

        @app.post("/api/v1/audit-test/{record_id}")
        def update_record(
            record_id: str,
            _actor: UserProfile = Depends(get_current_user),
        ):
            return {"record_id": record_id}

        self.client = TestClient(app)
        self.token = create_access_token("actor-1")

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def test_successful_mutation_records_actor_entity_and_device_without_body(self):
        with patch("app.main.SessionLocal", self.session_factory):
            response = self.client.post(
                "/api/v1/audit-test/record-42",
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "X-Device-Id": "browser-device-1",
                },
                json={"private_note": "must not be copied to the audit log"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        with self.session_factory() as db:
            event = db.scalar(select(AuditLog))
            self.assertIsNotNone(event)
            self.assertEqual(event.actor_id, "actor-1")
            self.assertEqual(event.entity_type, "/api/v1/audit-test/{record_id}")
            self.assertEqual(event.entity_id, "record-42")
            self.assertEqual(event.device_id, "browser-device-1")
            self.assertIsNone(event.details)
