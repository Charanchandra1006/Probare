import asyncio
import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings

_LONG_TIMEOUT_RE = re.compile(r"(?:^/api/v1/ai(?:/|$)|/rag/|/evidence|/reports/)")


class PayloadSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized HTTP bodies immediately before buffering into memory."""

    async def dispatch(self, request: Request, call_next):
        max_bytes = getattr(settings, "MAX_REQUEST_BODY_BYTES", 30 * 1024 * 1024)
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                size = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "INVALID_CONTENT_LENGTH",
                            "message": "Invalid Content-Length header.",
                        }
                    },
                )
            if size > max_bytes:
                max_mb = round(max_bytes / (1024 * 1024), 1)
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": f"Request payload exceeds the maximum allowed size of {max_mb} MB.",
                            "max_bytes": max_bytes,
                        }
                    },
                )
        return await call_next(request)


class RequestTimeoutMiddleware(BaseHTTPMiddleware):
    """Guard workers against hung or slow requests with configurable per-tier timeouts."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in ("/health", "/health/live", "/health/ready"):
            return await call_next(request)

        timeout_s = (
            getattr(settings, "LONG_REQUEST_TIMEOUT_SECONDS", 120)
            if _LONG_TIMEOUT_RE.search(path)
            else getattr(settings, "REQUEST_TIMEOUT_SECONDS", 60)
        )
        try:
            return await asyncio.wait_for(call_next(request), timeout=timeout_s)
        except asyncio.TimeoutError:
            request_id = getattr(request.state, "request_id", "")
            return JSONResponse(
                status_code=504,
                content={
                    "error": {
                        "code": "REQUEST_TIMEOUT",
                        "message": f"Request timed out after {timeout_s}s.",
                        "request_id": request_id,
                    }
                },
            )
