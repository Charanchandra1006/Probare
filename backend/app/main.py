import os
import time
import httpx
import asyncio
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.core.database import get_db
from app.api.errors import QEMSAPIException, qems_exception_handler, global_exception_handler, business_error_handler, validation_exception_handler
from app.api.middleware.security_headers import SecurityHeadersMiddleware
from app.api.middleware.rate_limit import GlobalRateLimitMiddleware
from app.api.middleware.resilience import PayloadSizeLimitMiddleware, RequestTimeoutMiddleware
from app.api.middleware import RequestContextMiddleware, get_instance_id
from app.domain.exceptions import QEMSBusinessError
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from app.api.errors import public_http_error
from app.api.v1.api import api_router
from contextlib import aclosing, asynccontextmanager

setup_logging()

from app.core.scheduler import setup_scheduler, shutdown_scheduler

@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("MIGRATION_DATABASE_URL"):
        raise RuntimeError("Migration credentials forbidden on API workers")
    if settings.is_production:
        from app.services.tokens import contract
        from app.release import compatible
        from app.core.database import AsyncSessionLocal
        contract()
        try:
            async with AsyncSessionLocal() as session:
                if not await compatible(session):
                    raise RuntimeError()
        except Exception:
            raise RuntimeError("Schema unavailable or incompatible") from None
    # Initialize rate limiter (non-fatal if Redis is unreachable)
    import redis.asyncio as redis_async
    from fastapi_limiter import FastAPILimiter
    redis = None
    try:
        redis = redis_async.from_url(settings.REDIS_URL, encoding="utf-8", decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
        await FastAPILimiter.init(redis)
        logger.info("Redis rate limiter initialized.")
    except Exception as e:
        logger.warning("redis_startup_failed")
        if redis is not None:
            try:
                await redis.aclose()
            except Exception:
                pass
            redis = None
        if settings.is_production:
            raise RuntimeError("Traffic control unavailable") from None

    from app.core.database import engine
    started = False
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as http:
            app.state.health_http = http
            app.state.health_redis = redis
            app.state.bucket_until = 0
            app.state.bucket_lock = asyncio.Lock()
            try:
                if os.getenv("APPLICATION_ENV") != "testing":
                    setup_scheduler(redis)
                    started = True
                yield
            finally:
                if started:
                    await shutdown_scheduler()
                app.state.health_http = app.state.health_redis = None
    finally:
        try:
            if redis is not None:
                await redis.aclose()
        finally:
            await engine.dispose()

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

# Inner-to-outer middleware stack (added BEFORE CORSMiddleware so CORS stays outermost)
app.add_middleware(PayloadSizeLimitMiddleware)
app.add_middleware(GlobalRateLimitMiddleware)
app.add_middleware(RequestTimeoutMiddleware)
if settings.ENABLE_GZIP_COMPRESSION:
    app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)

# CORS configuration (outermost middleware so error responses including 413/429/504 keep CORS headers)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.loopback_regex,
    allow_credentials=True,
    allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Cache-Control",
                   "X-Request-ID", "X-Correlation-ID", "If-Match", "Pragma"],
    expose_headers=[
        "X-Request-ID",
        "X-Correlation-ID",
        "X-Response-Time-Ms",
        "X-Served-By",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "X-RateLimit-Policy",
        "Retry-After",
    ],
)

# Exception handlers
app.add_exception_handler(HTTPException, public_http_error)
app.add_exception_handler(QEMSAPIException, qems_exception_handler)
app.add_exception_handler(QEMSBusinessError, business_error_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, global_exception_handler)

# Include v1 router
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/health")
async def health_check():
    return {"status": "ok", "instance": get_instance_id()}

@app.get("/health/live")
async def health_live():
    return {"status": "alive", "instance": get_instance_id()}

@app.get("/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)):
    from fastapi.responses import JSONResponse
    checks = {"database": "error", "redis": "error", "storage": "skipped"}
    try:
        # Leave one second of the platform's five-second budget for cleanup and transport.
        async with asyncio.timeout(4):
            from app.release import compatible
            async with db.begin():
                await db.execute(text("SELECT 1"))
                if not await compatible(db):
                    raise RuntimeError("schema")
            checks["database"] = "ok"

            import redis.asyncio as redis_async
            shared = getattr(app.state, "health_redis", None)
            if shared is None:
                client = redis_async.from_url(
                    settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
                )
                async with aclosing(client):
                    await client.ping()
            else:
                await shared.ping()
            checks["redis"] = "ok"

            checks["storage"] = "degraded"
            try:
                await check_storage()
                checks["storage"] = "ok"
            except Exception:
                logger.warning("storage_unavailable")
                if settings.is_production:
                    raise
    except Exception:
        if checks["storage"] != "degraded" or settings.is_production:
            logger.error("dependency_unavailable")
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error",
                    "instance": get_instance_id(),
                    "checks": checks,
                    "message": "Dependency connection failed",
                },
            )
        logger.warning("storage_unavailable")

    return {"status": "ready", "instance": get_instance_id(), "checks": checks}


async def probe_bucket(client):
    from app.integrations.storage.factory import is_supabase_storage_configured
    if is_supabase_storage_configured():
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            raise RuntimeError("Storage configuration unavailable")
        bucket = (settings.SUPABASE_STORAGE_BUCKET or settings.STORAGE_BUCKET or "qems-evidence").strip()
        sb_url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/bucket/{bucket}"
        resp = await client.get(
            sb_url,
            headers={
                "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            },
            timeout=2.0,
        )
        resp.raise_for_status()
        if resp.json().get("public") is not False:
            raise RuntimeError("Unverified private bucket")
    else:
        from app.integrations.storage.minio_adapter import MinIOStorageAdapter
        adapter = MinIOStorageAdapter()
        async with adapter._get_client() as s3:
            await s3.head_bucket(Bucket=adapter.bucket)


async def check_storage():
    client = getattr(app.state, "health_http", None)
    if client is None:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as temporary:
            await probe_bucket(temporary)
        return
    async with app.state.bucket_lock:
        if time.monotonic() >= app.state.bucket_until:
            await probe_bucket(client)
            app.state.bucket_until = time.monotonic() + 30
