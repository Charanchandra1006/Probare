from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyHttpUrl, computed_field, model_validator
from typing import List, Union

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "Probare Enterprise Backend"
    API_V1_STR: str = "/api/v1"
    APPLICATION_ENV: str = "development"
    AUTH_PROVIDER: str = "entra"
    
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "https://probare.onrender.com",
        "https://probare.vercel.app",
        "https://probare-website.vercel.app",
    ]
    
    DATABASE_URL: str
    REDIS_URL: str
    
    STORAGE_PROVIDER: str = "auto"  # "auto" | "supabase" | "minio"
    STORAGE_ENDPOINT: str = "http://localhost:9000"
    STORAGE_ACCESS_KEY: str = "minioadmin"
    STORAGE_SECRET_KEY: str = "minioadmin"
    STORAGE_BUCKET: str = "qems-evidence"

    # Supabase Storage configuration
    SUPABASE_URL: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_STORAGE_BUCKET: str | None = None

    MICROSOFT_CLIENT_ID: str | None = None
    MICROSOFT_TENANT_ID: str | None = None
    MICROSOFT_CLIENT_SECRET: str | None = None
    MICROSOFT_REDIRECT_URI: str | None = None
    MICROSOFT_SENDER_EMAIL: str | None = None

    CLERK_PUBLISHABLE_KEY: str | None = None
    CLERK_SECRET_KEY: str | None = None
    CLERK_ISSUER_URL: str | None = None
    CLERK_AUTHORIZED_PARTIES: list[str] = []
    CLERK_ALLOW_ELECTRON_LOOPBACK: bool = False
    CLERK_AUDIENCE: str | None = None
    ENTRA_TOKEN_VERSION: str | None = None
    ENTRA_AUTHORIZED_CLIENTS: list[str] = []
    ENTRA_API_SCOPE: str | None = None
    ENTRA_API_AUDIENCE: str | None = None

    AI_PROVIDER: str = "gemini"
    AI_API_KEY: str | None = None

    # Email Delivery (Resend HTTPS API and/or SMTP e.g. Gmail App Password)
    RESEND_API_KEY: str | None = None
    EMAIL_FROM: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    FRONTEND_APP_URL: str = "https://probare-website.vercel.app"
    
    MS_GRAPH_PROVIDER: str = "mock"
    MS_GRAPH_WEBHOOK_ENABLED: bool = False
    MS_GRAPH_WEBHOOK_SECRET: str | None = None
    TEAMS_WEBHOOK_URL: str | None = None
    
    SLA_CHECK_INTERVAL_SECONDS: int = 60

    # Traffic protection, rate limiting, and resilience
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_GLOBAL_PER_MINUTE: int = 120
    RATE_LIMIT_AUTH_PER_MINUTE: int = 20
    RATE_LIMIT_AI_PER_MINUTE: int = 15
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 15
    RATE_LIMIT_BULK_PER_MINUTE: int = 10
    RATE_LIMIT_REPORT_PER_MINUTE: int = 10
    RATE_LIMIT_WEBHOOK_PER_MINUTE: int = 60
    MAX_REQUEST_BODY_BYTES: int = 30 * 1024 * 1024  # 30 MB (covers 25 MB uploads + multipart overhead)
    REQUEST_TIMEOUT_SECONDS: int = 60
    LONG_REQUEST_TIMEOUT_SECONDS: int = 120
    TRUSTED_PROXY_HEADERS: bool = True
    ENABLE_GZIP_COMPRESSION: bool = True
    INSTANCE_ID: str | None = None

    # Database connection pool tuning for multi-replica / load-balanced deployments
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_PRE_PING: bool = True

    @computed_field
    @property
    def is_production(self) -> bool:
        return self.APPLICATION_ENV == "production"

    @model_validator(mode='after')
    def validate_production_mock(self):
        if self.APPLICATION_ENV == "production" and self.AI_PROVIDER.lower() == "mock":
            raise ValueError("Mock AI Provider is not allowed in production")
        if self.APPLICATION_ENV == "production" and self.MS_GRAPH_PROVIDER.lower() == "mock":
            raise ValueError("Mock MS Graph Provider is not allowed in production")
        if self.APPLICATION_ENV == "production" and self.AUTH_PROVIDER.lower() not in ["entra", "clerk"]:
            raise ValueError("Production environment requires Entra or Clerk authentication.")
        return self

settings = Settings()
