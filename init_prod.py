import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import or_, select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import UserProfile
from app.services.phone_normalization import normalize_phone


BACKEND_DIR = Path(__file__).resolve().parent.parent


def _validate_secret_key() -> None:
    secret_key = settings.secret_key
    placeholders = ("change-this", "replace-with", "local-development", "your-secret")
    if len(secret_key) < 32 or any(marker in secret_key.lower() for marker in placeholders):
        raise RuntimeError("Set SECRET_KEY to a random value of at least 32 characters.")


def _migrate_database() -> None:
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "app" / "migrations"))
    command.upgrade(alembic_config, "head")


def _create_initial_admin() -> None:
    with SessionLocal() as db:
        existing_admin = db.scalar(
            select(UserProfile.id).where(UserProfile.role == "super_admin").limit(1)
        )
        if existing_admin is not None:
            print("The primary administrator already exists; no account was changed.")
            return

        password = os.getenv("ADMIN_PASSWORD", "")
        password_bytes = password.encode("utf-8")
        if len(password_bytes) < 16 or len(password_bytes) > 72:
            raise RuntimeError(
                "For initial administrator creation, ADMIN_PASSWORD must be 16-72 UTF-8 bytes."
            )

        email = os.getenv("ADMIN_EMAIL", "admin@example.com").strip().lower()
        try:
            email = str(TypeAdapter(EmailStr).validate_python(email))
        except ValidationError as error:
            raise RuntimeError("ADMIN_EMAIL must be a valid email address.") from error
        username = os.getenv("ADMIN_USERNAME", "admin").strip()
        name = os.getenv("ADMIN_NAME", "مشرف إشراقة").strip()
        if not name or len(name) > 160:
            raise RuntimeError("ADMIN_NAME must contain 1-160 characters.")
        if len(username) < 3 or len(username) > 80:
            raise RuntimeError("ADMIN_USERNAME must contain 3-80 characters.")
        collision = db.scalar(
            select(UserProfile.id).where(
                or_(UserProfile.email == email, UserProfile.username == username)
            ).limit(1)
        )
        if collision is not None:
            raise RuntimeError(
                "ADMIN_EMAIL or ADMIN_USERNAME is already assigned to a non-administrator account."
            )

        admin = UserProfile(
            full_name=name,
            email=email,
            username=username,
            phone=normalize_phone(os.getenv("ADMIN_PHONE")),
            password_hash=hash_password(password),
            role="super_admin",
            status="active",
        )
        db.add(admin)
        db.commit()
        print(f"Created the primary administrator account ({email}).")


def main() -> None:
    _validate_secret_key()
    _migrate_database()
    _create_initial_admin()


if __name__ == "__main__":
    main()
