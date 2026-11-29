from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "إشراقة - ISHRAQA"
    database_url: str = "sqlite:///./ishraqa.db"
    secret_key: str = "change-this-secret-before-production"
    access_token_expire_minutes: int = 60 * 12
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,capacitor://localhost,https://localhost,http://localhost",
        validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS"),
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        return ["*"] if "*" in origins else origins

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            url = f"postgresql://{url[len('postgres://'):]}"
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
        if url.startswith("postgresql+psycopg://"):
            return url.replace("postgresql+psycopg://", "postgresql+psycopg2://", 1)
        return url


settings = Settings()
