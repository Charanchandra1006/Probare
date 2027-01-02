from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, AnyHttpUrl, computed_field, model_validator
from typing import List, Literal
from ipaddress import ip_address
from urllib.parse import urlsplit
import re

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    PROJECT_NAME: str = "Probare Enterprise Backend"
    API_V1_STR: str = "/api/v1"
    APPLICATION_ENV: Literal["development", "testing", "production"] = "development"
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
    
    SLA_CHECK_INTERVAL_SECONDS: int = Field(60, ge=10, le=86400)

    # Traffic protection, rate limiting, and resilience
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_GLOBAL_PER_MINUTE: int = 120
    RATE_LIMIT_AUTH_PER_MINUTE: int = 20
    RATE_LIMIT_AI_PER_MINUTE: int = 15
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 15
    RATE_LIMIT_BULK_PER_MINUTE: int = 10
    RATE_LIMIT_REPORT_PER_MINUTE: int = 10
    RATE_LIMIT_WEBHOOK_PER_MINUTE: int = 60
    MAX_BODY_SPOOLS: int = 8  # per worker, including requests waiting for the next chunk
    MAX_REQUEST_BODY_BYTES: int = 30 * 1024 * 1024  # 30 MB (covers 25 MB uploads + multipart overhead)
    REQUEST_TIMEOUT_SECONDS: int = 60
    LONG_REQUEST_TIMEOUT_SECONDS: int = 120
    TRUSTED_PROXY_HEADERS: bool = False
    TRUSTED_PROXY_IPS: list[str] = []
    ENABLE_GZIP_COMPRESSION: bool = True
    INSTANCE_ID: str | None = None

    # Database connection pool tuning for multi-replica / load-balanced deployments
    DB_CONNECT_SECONDS: int = Field(5, ge=1, le=30)
    DB_STATEMENT_SECONDS: int = Field(30, ge=1, le=300)
    DB_POOL_SIZE: int = Field(20, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(10, ge=0, le=100)
    DB_POOL_TIMEOUT: int = Field(30, ge=1, le=120)
    DB_POOL_RECYCLE: int = Field(1800, ge=30, le=86400)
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
        if not self.is_production:
            return self

        def require(condition, name):
            if not condition:
                raise ValueError("Missing or invalid production " + name)

        def present(*names):
            for name in names:
                value = getattr(self, name)
                require(value and value.strip() == value, name)

        def https(value):
            return bool(value and re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", value)
                        and urlsplit(value).hostname and urlsplit(value).port != 0)

        require(self.AUTH_PROVIDER in {"clerk", "entra"}, "AUTH_PROVIDER")
        require(self.AI_PROVIDER == "gemini", "AI_PROVIDER")
        require(self.MS_GRAPH_PROVIDER == "graph", "MS_GRAPH_PROVIDER")
        present("AI_API_KEY", "MICROSOFT_CLIENT_ID", "MICROSOFT_TENANT_ID", "MICROSOFT_CLIENT_SECRET")
        from uuid import UUID
        require(str(UUID(self.MICROSOFT_TENANT_ID)) == self.MICROSOFT_TENANT_ID
                and str(UUID(self.MICROSOFT_CLIENT_ID)) == self.MICROSOFT_CLIENT_ID, "Microsoft IDs")
        if self.MS_GRAPH_WEBHOOK_ENABLED:
            require(len((self.MS_GRAPH_WEBHOOK_SECRET or "").strip()) >= 32, "MS_GRAPH_WEBHOOK_SECRET")
        if self.RESEND_API_KEY:
            present("EMAIL_FROM")
        if self.SMTP_HOST:
            present("SMTP_USER", "SMTP_PASSWORD")
            require(self.SMTP_USE_TLS != self.SMTP_USE_SSL, "SMTP transport")
        if self.TEAMS_WEBHOOK_URL:
            require(self.TEAMS_WEBHOOK_URL.startswith("https://"), "TEAMS_WEBHOOK_URL")

        db, cache = urlsplit(self.DATABASE_URL), urlsplit(self.REDIS_URL)
        require(db.scheme == "postgresql+asyncpg" and db.hostname and db.path.strip("/")
                and db.username and db.port != 0, "DATABASE_URL")
        require(cache.scheme in {"redis", "rediss"} and cache.hostname and cache.port != 0, "REDIS_URL")
        require(self.STORAGE_PROVIDER in {"supabase", "minio"}, "STORAGE_PROVIDER")
        present("STORAGE_BUCKET")
        if self.STORAGE_PROVIDER == "supabase":
            require(https(self.SUPABASE_URL), "SUPABASE_URL")
            present("SUPABASE_SERVICE_ROLE_KEY")
            require(not self.SUPABASE_SERVICE_ROLE_KEY.startswith("sb_publishable_"), "Supabase credentials")
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", self.SUPABASE_STORAGE_BUCKET or self.STORAGE_BUCKET),
                    "Supabase bucket")
        else:
            require(https(self.STORAGE_ENDPOINT), "STORAGE_ENDPOINT")
            present("STORAGE_ACCESS_KEY", "STORAGE_SECRET_KEY")
            require("minioadmin" not in (self.STORAGE_ACCESS_KEY, self.STORAGE_SECRET_KEY), "storage credentials")

        require(self.FRONTEND_APP_URL in self.CORS_ORIGINS and all(map(https, self.CORS_ORIGINS)), "CORS_ORIGINS")
        if self.AUTH_PROVIDER == "clerk":
            require(https(self.CLERK_ISSUER_URL) and self.FRONTEND_APP_URL in self.CLERK_AUTHORIZED_PARTIES
                    and set(self.CLERK_AUTHORIZED_PARTIES) <= set(self.CORS_ORIGINS), "Clerk origins")
        else:
            present("ENTRA_API_AUDIENCE", "ENTRA_API_SCOPE", "ENTRA_TOKEN_VERSION")
            require(self.ENTRA_AUTHORIZED_CLIENTS and not self.CLERK_ALLOW_ELECTRON_LOOPBACK, "Entra clients")
        if self.TRUSTED_PROXY_HEADERS:
            require(self.TRUSTED_PROXY_IPS and all(str(ip_address(p)) == p for p in self.TRUSTED_PROXY_IPS),
                    "TRUSTED_PROXY_IPS")
        require(self.RATE_LIMIT_ENABLED and all(getattr(self, key) > 0 for key in type(self).model_fields
                if key.endswith(("_PER_MINUTE", "REQUEST_TIMEOUT_SECONDS"))), "traffic limits")
        require(1 <= self.MAX_BODY_SPOOLS <= 64, "MAX_BODY_SPOOLS")
        require(0 < self.MAX_REQUEST_BODY_BYTES <= 30 * 1024 * 1024, "MAX_REQUEST_BODY_BYTES")
        require(self.DB_POOL_SIZE > 0 and self.DB_MAX_OVERFLOW >= 0 and self.DB_POOL_TIMEOUT > 0, "pool")
        return self

    @property
    def loopback_regex(self):
        if not self.is_production:
            return r"https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        if self.CLERK_ALLOW_ELECTRON_LOOPBACK:
            return r"http://127\.0\.0\.1:(?:102[4-9]|10[3-9]\d|1[1-9]\d{2}|[2-9]\d{3}|[1-5]\d{4}|6[0-4]\d{3}|65[0-4]\d{2}|655[0-2]\d|6553[0-5])$"
        return None


try:
    settings = Settings()
except Exception:
    raise RuntimeError("Invalid application configuration") from None
