"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""

    app_name: str = "TailorMatch API"
    app_version: str = "0.1.0"
    debug: bool = False

    # Database
    database_url: str = "sqlite:////home/team/shared/backend/tailormatch.db"

    # File uploads
    upload_dir: str = "/home/team/shared/backend/uploads"
    max_upload_size_mb: int = 10

    # Auth
    secret_key: str = "change-me-in-production-tailormatch-secret-key"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    # Anthropic Claude API
    anthropic_api_key: str = ""

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    starter_price_id: str = ""
    professional_price_id: str = ""
    enterprise_price_id: str = ""

    # CORS
    cors_origins: list[str] = ["*"]

    # Server
    host: str = "0.0.0.0"
    port: int = 3001

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()