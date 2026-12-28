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
from app.api.v1.api import api_router
from contextlib import asynccontextmanager

setup_logging()

from app.core.scheduler import setup_scheduler, shutdown_scheduler

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize rate limiter (non-fatal if Redis is unreachable)
    import redis.asyncio as redis_async
    from fastapi_limiter import FastAPILimiter
    redis = None
    try:
        redis = redis_async.from_url(settings.REDIS_URL, encoding="utf-8", decode_responses=True)
        await FastAPILimiter.init(redis)
        logger.info("Redis rate limiter initialized.")
    except Exception as e:
        logger.warning(f"Redis unavailable during startup ({e}); continuing without Redis rate limiter.")
        if redis is not None:
            try:
                await redis.aclose()
            except Exception:
                pass
            redis = None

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
app.add_middleware(RequestTimeoutMiddleware)
app.add_middleware(GlobalRateLimitMiddleware)
app.add_middleware(PayloadSizeLimitMiddleware)
if settings.ENABLE_GZIP_COMPRESSION:
    app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)

# CORS configuration (outermost middleware so error responses including 413/429/504 keep CORS headers)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
                    if resp.status_code not in (200, 404):
                        resp.raise_for_status()
                else:
                    minio_health_url = f"{settings.STORAGE_ENDPOINT}/minio/health/live"
                    resp = await client.get(minio_health_url, timeout=2.0)
                    resp.raise_for_status()
            checks["storage"] = "ok"
        except Exception as e:
            checks["storage"] = "degraded"
            logger.warning(f"Object storage health check failed (non-fatal): {e}")

        return {"status": "ready", "instance": get_instance_id(), "checks": checks}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "instance": get_instance_id(),
                "checks": checks,
                "message": "Dependency connection failed",
                "details": str(e),
            },
        )
