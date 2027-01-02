import asyncio
import re

from starlette.responses import JSONResponse

from app.core.config import settings

_LONG_TIMEOUT_RE = re.compile(r"(?:^/api/v1/ai(?:/|$)|/rag/|/evidence|/reports/)")


class PayloadSizeLimitMiddleware:
    """Bound bytes before parsing or dispatch, including chunked and multipart bodies."""

    def __init__(self, app):
        self.app = app
        self.slots = asyncio.BoundedSemaphore(settings.MAX_BODY_SPOOLS)

    async def __call__(self, scope, receive, send):
        from starlette.datastructures import Headers

        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        lengths = headers.getlist("content-length")
        maximum = settings.MAX_REQUEST_BODY_BYTES

        async def reject(status):
            code = "PAYLOAD_TOO_LARGE" if status == 413 else "INVALID_CONTENT_LENGTH"
            message = (
                "Request body exceeds limit."
                if status == 413
                else "Invalid body length."
            )
            response = JSONResponse(
                {
                    "error": {
                        "code": code,
                        "message": message,
                        "max_bytes": maximum,
                        "request_id": scope.get("state", {}).get("request_id"),
                    }
                },
                status_code=status,
            )
            await response(scope, receive, send)

        if lengths:
            if (
                len(lengths) != 1
                or "transfer-encoding" in headers
                or not re.fullmatch("[0-9]{1,19}", lengths[0])
            ):
                return await reject(400)
            if int(lengths[0]) > maximum:
                return await reject(413)

        # Ordinary bodyless reads must not compete with uploads. No spooling
        # occurs until a slot is reserved. Validate undeclared data as usual.
        if (
            scope["method"] in ("GET", "HEAD")
            and (not lengths or lengths == ["0"])
            and "transfer-encoding" not in headers
        ):
            first = await receive()
            if first["type"] == "http.disconnect":
                return
            if not first.get("body") and not first.get("more_body"):

                async def empty():
                    nonlocal first
                    if first is not None:
                        first, value = None, first
                        return value
                    return await receive()

                return await self.app(scope, empty, send)
        else:
            first = None

        if self.slots.locked():
            response = JSONResponse(
                {
                    "error": {
                        "code": "BODY_CAPACITY_EXCEEDED",
                        "message": "Upload capacity busy. Retry shortly.",
                        "request_id": scope.get("state", {}).get("request_id"),
                    }
                },
                status_code=503,
                headers={"Retry-After": "1"},
            )
            return await response(scope, receive, send)
        async with self.slots:
            return await self.spool(
                scope, receive, send, first, lengths, maximum, reject
            )

    async def spool(self, scope, receive, send, first, lengths, maximum, reject):
        from starlette.concurrency import run_in_threadpool
        from tempfile import SpooledTemporaryFile

        # Spool with a small memory threshold. No partial body reaches a handler.
        with SpooledTemporaryFile(max_size=256 * 1024) as body:
            size = 0
            while True:
                message, first = first or await receive(), None
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > maximum:
                    return await reject(413)
                if chunk:
                    await run_in_threadpool(body.write, chunk)
                if not message.get("more_body"):
                    break
            if lengths and size != int(lengths[0]):
                return await reject(400)
            if size:
                await run_in_threadpool(body.seek, 0)
            remaining = size

            async def replay():
                nonlocal remaining
                if remaining < 0:
                    return await receive()
                data = await run_in_threadpool(body.read, 65536) if remaining else b""
                remaining -= len(data)
                more = remaining > 0
                if not more:
                    remaining = -1
                return {"type": "http.request", "body": data, "more_body": more}

            await self.app(scope, replay, send)


class RequestTimeoutMiddleware:
    """Cancel the downstream task, including stalled body reads, on deadline."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        timeout_s = (
            settings.LONG_REQUEST_TIMEOUT_SECONDS
            if _LONG_TIMEOUT_RE.search(scope["path"])
            else settings.REQUEST_TIMEOUT_SECONDS
        )
        started = False

        async def tracked_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        deadline = asyncio.timeout(timeout_s)
        try:
            async with deadline:
                await self.app(scope, receive, tracked_send)
        except TimeoutError:
            if started or not deadline.expired():
                raise
            response = JSONResponse(
                {
                    "error": {
                        "code": "REQUEST_TIMEOUT",
                        "message": "Request timed out.",
                        "request_id": scope.get("state", {}).get("request_id"),
                    }
                },
                status_code=504,
            )
            await response(scope, receive, send)
