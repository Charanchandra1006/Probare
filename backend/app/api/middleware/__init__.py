import os
import socket
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.config import settings
from app.core.logging import logger


def get_instance_id() -> str:
    return (
        getattr(settings, "INSTANCE_ID", None)
        or os.getenv("RENDER_INSTANCE_ID")
        or os.getenv("HOSTNAME")
        or socket.gethostname()
    )


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.scope["path"].rstrip("/") == settings.API_V1_STR + "/integrations/microsoft/webhooks":
            # Uvicorn's access log formats the ASGI scope at response start.
            request.state.graph_challenges = request.query_params.getlist("validationToken")
            request.scope["query_string"] = b""
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        correlation_id = request.headers.get("X-Correlation-ID", request_id)

        request.state.request_id = request_id
        request.state.correlation_id = correlation_id

        start_time = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        response.headers["X-Served-By"] = get_instance_id()

        if duration_ms > 2000 or response.status_code >= 500:
            logger.warning(
                f"{request.method} {request.url.path} -> {response.status_code} ({duration_ms}ms) "
                f"[req={request_id} instance={get_instance_id()}]"
            )

        return response
