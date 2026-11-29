import unittest

from sqlalchemy import create_engine

from app.core.config import Settings


class DeploymentConfigTests(unittest.TestCase):
    def test_postgres_and_railway_urls_use_psycopg2_driver(self):
        postgres_url = "postgres://user:pass@example.com/ishraqa"
        settings = Settings(_env_file=None, database_url=postgres_url)
        self.assertEqual(
            settings.sqlalchemy_database_url,
            "postgresql+psycopg2://user:pass@example.com/ishraqa",
        )
        engine = create_engine(settings.sqlalchemy_database_url)
        try:
            self.assertEqual(engine.dialect.driver, "psycopg2")
        finally:
            engine.dispose()

        postgresql_url = "postgresql://user:pass@example.com/ishraqa"
        settings = Settings(_env_file=None, database_url=postgresql_url)
        self.assertEqual(
            settings.sqlalchemy_database_url,
            "postgresql+psycopg2://user:pass@example.com/ishraqa",
        )

    def test_cors_accepts_allowed_origins_and_legacy_name(self):
        settings = Settings(
            _env_file=None,
            ALLOWED_ORIGINS="https://app.example.com, capacitor://localhost",
        )
        self.assertEqual(
            settings.cors_origin_list,
            ["https://app.example.com", "capacitor://localhost"],
        )

        legacy_settings = Settings(
            _env_file=None,
            CORS_ORIGINS="http://localhost:5173",
        )
        self.assertEqual(legacy_settings.cors_origin_list, ["http://localhost:5173"])

    def test_wildcard_cors_is_not_mixed_with_specific_origins(self):
        settings = Settings(_env_file=None, cors_origins="https://app.example.com,*")
        self.assertEqual(settings.cors_origin_list, ["*"])


if __name__ == "__main__":
    unittest.main()
