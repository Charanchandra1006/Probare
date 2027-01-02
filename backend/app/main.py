import os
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
from contextlib import asynccontextmanager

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

    # Start APScheduler jobs only if not in testing mode
    if os.getenv("APPLICATION_ENV") != "testing":
        setup_scheduler()

    yield

    # Shutdown APScheduler
    if os.getenv("APPLICATION_ENV") != "testing":
        shutdown_scheduler()

    if redis is not None:
        await redis.aclose()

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
    import asyncio
    from fastapi.responses import JSONResponse
    checks = {"database": "error", "redis": "error", "storage": "skipped"}
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=3.0)
        from app.release import compatible
        if not await asyncio.wait_for(compatible(db), timeout=3):
            raise RuntimeError("schema")
        checks["database"] = "ok"

        import redis.asyncio as redis_async
        r = redis_async.from_url(settings.REDIS_URL, socket_connect_timeout=2.0, socket_timeout=2.0)
        try:
            await asyncio.wait_for(r.ping(), timeout=2.0)
            checks["redis"] = "ok"
        finally:
            await r.aclose()

        # Check Object Storage connection (Supabase or MinIO), non-fatal
        import httpx
        from app.integrations.storage.factory import is_supabase_storage_configured
        try:
            async with httpx.AsyncClient() as client:
                if is_supabase_storage_configured() and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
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
                    minio_health_url = f"{settings.STORAGE_ENDPOINT}/minio/health/live"
                    resp = await client.get(minio_health_url, timeout=2.0)
                    resp.raise_for_status()
            checks["storage"] = "ok"
        except Exception as e:
            checks["storage"] = "degraded"
            logger.warning("storage_unavailable")
            if settings.is_production:
                raise

        return {"status": "ready", "instance": get_instance_id(), "checks": checks}
    except Exception as e:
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
