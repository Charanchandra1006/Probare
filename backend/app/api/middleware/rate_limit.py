import re
import hashlib
from fastapi import HTTPException
from typing import Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.deps.rate_limiter import (
    RateLimiter,
    get_client_identifier,
    get_client_ip,
    rate_limit_headers,
)
from app.core.config import settings

# Pre-compiled path tiers for automatic global rate limiting across every /api/v1 route.
_EXEMPT_PATHS = frozenset({"/health", "/health/live", "/health/ready", "/docs", "/redoc", "/openapi.json"})
_AUTH_RE = re.compile(r"^/api/v1/auth(?:/|$)")
_ADMIN_RE = re.compile(r"^/api/v1/admin(?:/|$)")
_AI_RE = re.compile(r"(?:^/api/v1/ai(?:/|$)|/nl-search/?$|/rag/[^/]+/advise/?$|/advise/?$)")
_UPLOAD_RE = re.compile(r"(?:/evidence/?$|/rag/documents/?$)")
_BULK_RE = re.compile(r"(?:/bulk(?:/|$)|^/api/v1/sync/push/?$)")
_REPORT_RE = re.compile(r"/reports(?:/|$)")
_WEBHOOK_RE = re.compile(r"^/api/v1/integrations/microsoft/webhooks(?:/|$)")


def resolve_rate_limit_policy(path: str, method: str) -> Tuple[str, int, int]:
    """Return (policy_name, max_requests, window_seconds) for a request path and HTTP method."""
    if _AUTH_RE.search(path):
        return ("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE, 60)
    if _AI_RE.search(path):
        return ("ai", settings.RATE_LIMIT_AI_PER_MINUTE, 60)
    if method in ("POST", "PUT") and _UPLOAD_RE.search(path):
        return ("upload", settings.RATE_LIMIT_UPLOAD_PER_MINUTE, 60)
    if _BULK_RE.search(path):
        return ("bulk", settings.RATE_LIMIT_BULK_PER_MINUTE, 60)
    if _REPORT_RE.search(path):
        return ("report", settings.RATE_LIMIT_REPORT_PER_MINUTE, 60)
    if _WEBHOOK_RE.search(path):
        return ("webhook", settings.RATE_LIMIT_WEBHOOK_PER_MINUTE, 60)
    if _ADMIN_RE.search(path):
        return ("admin", 30, 60)
    return ("global", settings.RATE_LIMIT_GLOBAL_PER_MINUTE, 60)


class GlobalRateLimitMiddleware(BaseHTTPMiddleware):
    """
    Applies tiered rate limiting to every API endpoint automatically and attaches
    standard X-RateLimit-* response headers. Bypassed in testing mode or when disabled.
    """

    async def dispatch(self, request: Request, call_next):
        if (
            getattr(settings, "APPLICATION_ENV", "").lower() == "testing"
            or not getattr(settings, "RATE_LIMIT_ENABLED", True)
        ):
            return await call_next(request)

        path = request.url.path
        if request.method == "OPTIONS" or path in _EXEMPT_PATHS or not path.startswith(settings.API_V1_STR):
            return await call_next(request)

        policy_name, limit, window_s = resolve_rate_limit_policy(path, request.method)
        caller = get_client_identifier(request)
        key = f"qems:rl:mw:{policy_name}:{caller}"

        try:
            if settings.is_production:
                # A fabricated bearer token cannot bypass the coarse peer ceiling.
                peer = hashlib.sha256(get_client_ip(request).encode()).hexdigest()
                result = await RateLimiter.check("qems:rl:peer:" + peer, settings.RATE_LIMIT_GLOBAL_PER_MINUTE, 60)
                if not result.allowed:
                    return JSONResponse({"error": {"code": "RATE_LIMIT_EXCEEDED",
                                                   "request_id": request.state.request_id}},
                                        status_code=429, headers=rate_limit_headers(result, "peer"))
            result = await RateLimiter.check(key, limit, window_s)
        except HTTPException as exc:
            return JSONResponse({"error": {"code": "TRAFFIC_CONTROL_UNAVAILABLE",
                                           "request_id": request.state.request_id}},
                                status_code=503, headers=exc.headers)
        headers = rate_limit_headers(result, policy_name)

        if not result.allowed:
            request_id = getattr(request.state, "request_id", "")
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": f"Too many requests for '{policy_name}' tier. Limit is {limit} requests per {window_s}s.",
                        "retry_after_seconds": result.reset_seconds,
                        "request_id": request_id,
                    }
                },
                headers=headers,
            )

        response = await call_next(request)
        # Actor or endpoint quotas are authoritative on denial, even after token rotation.
        if response.status_code == 429:
            return response
        for header_name, header_val in headers.items():
            response.headers[header_name] = header_val
        return response
