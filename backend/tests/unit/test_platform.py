import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from tests.api.test_identity import account
import redis.asyncio as redis
from fastapi_limiter import FastAPILimiter
from pydantic import ValidationError

from app.api.deps.rate_limiter import RateLimiter, get_client_ip
from app.core.config import Settings, settings
from app.main import health_ready

MARK = "synthetic-protected-marker"


def production(**changes):
    origin = "https://client.invalid"
    args = dict(
        DATABASE_URL=settings.DATABASE_URL,
        REDIS_URL=settings.REDIS_URL,
        APPLICATION_ENV="production",
        AUTH_PROVIDER="clerk",
        CLERK_ISSUER_URL="https://issuer.invalid",
        CLERK_AUTHORIZED_PARTIES=[origin],
        FRONTEND_APP_URL=origin,
        CORS_ORIGINS=[origin],
        AI_PROVIDER="gemini",
        AI_API_KEY=MARK,
        MS_GRAPH_PROVIDER="graph",
        MICROSOFT_CLIENT_ID="11111111-1111-4111-8111-111111111111",
        MICROSOFT_TENANT_ID="22222222-2222-4222-8222-222222222222",
        MICROSOFT_CLIENT_SECRET=MARK,
        STORAGE_PROVIDER="supabase",
        SUPABASE_URL="https://bucket.invalid",
        SUPABASE_SERVICE_ROLE_KEY=MARK,
    )
    return Settings(_env_file=None, **(args | changes))


@pytest.mark.parametrize(
    "change",
    [
        {"MS_GRAPH_PROVIDER": "other"},
        {"AI_API_KEY": None},
        {"STORAGE_PROVIDER": "auto"},
        {"CORS_ORIGINS": ["*"]},
        {"MICROSOFT_CLIENT_SECRET": None},
        {"APPLICATION_ENV": "prod"},
        {"TRUSTED_PROXY_HEADERS": True},
        {"REDIS_URL": "file:///tmp"},
    ],
)
def test_production(change):
    assert production().is_production
    with pytest.raises(ValidationError) as error:
        production(**change)
    assert MARK not in str(error.value)


def test_peer(monkeypatch):
    request = SimpleNamespace(
        client=SimpleNamespace(host="10.0.0.1"),
        headers={"x-forwarded-for": "192.0.2.5, 203.0.113.9"},
    )
    assert get_client_ip(request) == "10.0.0.1"
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HEADERS", True)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", ["10.0.0.1"])
    assert get_client_ip(request) == "203.0.113.9"
    from starlette.datastructures import Headers

    request.headers = Headers(
        raw=[
            (b"x-forwarded-for", b"192.0.2.5"),
            (b"x-forwarded-for", b"203.0.113.12"),
            (b"x-real-ip", b"192.0.2.6"),
        ]
    )
    assert get_client_ip(request) == "203.0.113.12"
    request.headers = Headers({"x-forwarded-for": "192.0.2.5, invalid"})
    assert get_client_ip(request) == "10.0.0.1"


@pytest.mark.asyncio
async def test_stream(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 8)

    async def chunks():
        yield b"12345678"
        yield b"9"

    origin = settings.CORS_ORIGINS[0]
    response = await client.post(
        "/api/v1/missing",
        content=chunks(),
        headers={"Origin": origin, "X-Request-ID": MARK},
    )
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["x-request-id"] != MARK
    assert MARK not in response.text
    response = await client.post(
        "/api/v1/missing",
        content=b"12345678",
        headers={"Origin": "https://other.invalid"},
    )
    assert (
        response.status_code == 404
        and "access-control-allow-origin" not in response.headers
    )


@pytest.mark.asyncio
async def test_database_fault():
    result = await health_ready(
        SimpleNamespace(execute=AsyncMock(side_effect=RuntimeError(MARK)))
    )
    assert result.status_code == 503 and MARK.encode() not in result.body


@pytest.mark.asyncio
async def test_two_clients(monkeypatch):
    key = "qems:rl:platform:two"
    async with (
        redis.from_url(settings.REDIS_URL) as a,
        redis.from_url(settings.REDIS_URL) as b,
    ):

        async def attempt(client):
            monkeypatch.setattr(FastAPILimiter, "redis", client)
            return await RateLimiter.check(key, 5, 60)

        results = await asyncio.gather(*(attempt(client) for client in [a, b] * 10))
        assert sum(r.allowed for r in results) == 5
        assert 0 < await a.pttl(key) <= 60000


@pytest.mark.asyncio
async def test_multipart_boundary(client, monkeypatch):
    import httpx

    payload = httpx.Request(
        "POST", "http://test", files={"file": ("sample.txt", b"fixture")}
    )
    body = payload.read()
    headers = {"Content-Type": payload.headers["content-type"]}
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", len(body))
    assert (
        await client.post("/api/v1/missing", content=body, headers=headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/missing", content=body + b"x", headers=headers)
    ).status_code == 413


@pytest.mark.asyncio
async def test_production_boot(client, monkeypatch, TestingSessionLocal):
    from app.main import app, lifespan
    from app.release import compatible
    from app.core import database
    import httpx

    config = production()
    for name in Settings.model_fields:
        monkeypatch.setattr(settings, name, getattr(config, name))
    monkeypatch.setattr(database, "AsyncSessionLocal", TestingSessionLocal)
    monkeypatch.setattr(FastAPILimiter, "redis", None)
    async with TestingSessionLocal() as session:
        assert await compatible(session)
    # Scheduler remains stopped under the guarded test process.
    monkeypatch.setenv("APPLICATION_ENV", "testing")
    async with lifespan(app):
        with monkeypatch.context() as m:
            m.setattr(
                httpx.AsyncClient, "get", AsyncMock(side_effect=RuntimeError(MARK))
            )
            result = await client.request("GET", "/health/ready")
            assert result.status_code == 503 and MARK not in result.text
            assert result.json()["checks"]["storage"] == "degraded"
            m.setattr(
                httpx.AsyncClient,
                "get",
                AsyncMock(
                    return_value=httpx.Response(
                        200,
                        request=httpx.Request("GET", "https://bucket.invalid"),
                        json={"public": False},
                    )
                ),
            )
            assert (await client.request("GET", "/health/ready")).status_code == 200
        response = await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer " + MARK}
        )
        assert response.status_code == 401 and MARK not in response.text
        monkeypatch.setattr(
            FastAPILimiter,
            "redis",
            SimpleNamespace(eval=AsyncMock(side_effect=RuntimeError(MARK))),
        )
        # This shared app was constructed with lab origins before the lifespan override.
        origin = next(
            m.kwargs["allow_origins"][0]
            for m in app.user_middleware
            if "allow_origins" in m.kwargs
        )
        response = await client.get("/api/v1/auth/me", headers={"Origin": origin})
        assert response.status_code == 503 and MARK not in response.text
        assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.asyncio
async def test_provider_faults(monkeypatch):
    import httpx
    import io
    from app.core.logging import logger
    from app.services.rag_service import generate_embeddings
    from app.integrations.microsoft.graph_api_provider import GraphAPIProvider

    output = io.StringIO()
    sink = logger.add(output, serialize=True)
    try:
        for name in (
            "AI_API_KEY",
            "MICROSOFT_CLIENT_ID",
            "MICROSOFT_CLIENT_SECRET",
            "MICROSOFT_TENANT_ID",
        ):
            monkeypatch.setattr(settings, name, MARK)
        monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
        post = AsyncMock(side_effect=httpx.ConnectError(MARK))
        monkeypatch.setattr(httpx.AsyncClient, "post", post)
        await generate_embeddings([MARK])
        assert post.await_count and all(
            MARK not in c.args[0] and c.kwargs["headers"]["x-goog-api-key"] == MARK
            for c in post.await_args_list
        )
        with pytest.raises(httpx.RequestError):
            await GraphAPIProvider().get_app_token()
        logger.bind(payload=MARK).error(MARK)
        assert MARK not in output.getvalue()
    finally:
        logger.remove(sink)


@pytest.mark.asyncio
async def test_slow_stream_cancelled(client, monkeypatch):
    monkeypatch.setattr(settings, "REQUEST_TIMEOUT_SECONDS", 0.1)
    cancelled = asyncio.Event()

    async def chunks():
        try:
            yield b"x"
            await asyncio.sleep(2)
        finally:
            cancelled.set()

    response = await client.post("/api/v1/missing", content=chunks())
    assert response.status_code == 504 and cancelled.is_set()


def test_origin_and_desktop():
    import re

    assert production().loopback_regex is None
    pattern = production(CLERK_ALLOW_ELECTRON_LOOPBACK=True).loopback_regex
    assert re.fullmatch(pattern, "http://127.0.0.1:51504")
    for denied in (
        "null",
        "http://localhost:51504",
        "http://127.0.0.1:80",
        "http://127.0.0.1:65536",
        "https://other.invalid",
    ):
        assert not re.fullmatch(pattern, denied)


@pytest.mark.asyncio
async def test_safe_request_telemetry(client):
    import io
    import json
    from app.core.logging import logger

    output = io.StringIO()
    sink = logger.add(output, serialize=True)
    try:
        response = await client.get(
            "/health/live?private=" + MARK, headers={"X-Correlation-ID": MARK}
        )
        assert MARK not in output.getvalue()
        events = [json.loads(line)["record"] for line in output.getvalue().splitlines()]
        fields = next(e["extra"] for e in events if e["message"] == "request")
        assert fields["route"] == "/health/live"
        assert fields["request_id"] == response.headers["x-request-id"]
        assert (
            fields["status"] == 200
            and fields["duration_ms"] >= 0
            and fields["pool_size"] > 0
        )
    finally:
        logger.remove(sink)


@pytest.mark.asyncio
async def test_spool_budget(monkeypatch):
    import httpx
    from fastapi import FastAPI, UploadFile
    from app.api.middleware.resilience import PayloadSizeLimitMiddleware
    from app.api.middleware import RequestContextMiddleware

    monkeypatch.setattr(settings, "MAX_BODY_SPOOLS", 1)
    app = FastAPI()
    app.add_middleware(PayloadSizeLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
    occupied = asyncio.Event()
    release = asyncio.Event()

    @app.post("/upload")
    async def upload(file: UploadFile):
        return file.size

    async def slow():
        yield b"x" * (300 * 1024)
        occupied.set()
        await release.wait()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as ac:
        waiting = asyncio.create_task(ac.post("/upload", content=slow()))
        try:
            await asyncio.wait_for(occupied.wait(), 5)
            busy = await ac.post("/upload", content=b"abc")
            assert busy.status_code == 503 and busy.headers["Retry-After"] == "1"
            assert busy.json()["error"]["request_id"] == busy.headers["x-request-id"]
        finally:
            release.set()
            await waiting
        size = 25 * 1024 * 1024
        full = await ac.post("/upload", files={"file": ("synthetic.bin", b"x" * size)})
        assert full.status_code == 200 and full.json() == size


@pytest.mark.asyncio
async def test_public_exceptions(monkeypatch):
    import io
    import httpx
    from fastapi import HTTPException
    from app.main import app
    from app.api.deps.auth import get_current_user
    from app.domain.exceptions import ConcurrentModificationError, QEMSBusinessError
    from app.core.logging import logger

    output = io.StringIO()
    sink = logger.add(output, serialize=True)
    monkeypatch.setattr(settings, "APPLICATION_ENV", "testing")
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as ac:
            for error, status in [
                (HTTPException(400, MARK, headers={"x-private": MARK}), 400),
                (HTTPException(502, {"body": MARK}), 502),
                (QEMSBusinessError(MARK, MARK, private=MARK), 400),
                (ConcurrentModificationError(MARK, "QualityEvent", 2, 3), 409),
            ]:

                async def fail():
                    raise error

                monkeypatch.setitem(app.dependency_overrides, get_current_user, fail)
                result = await ac.get("/api/v1/auth/me")
                assert result.status_code == status and MARK not in result.text
                assert "x-private" not in result.headers
                assert result.headers["x-request-id"] in output.getvalue()
                if status == 409:
                    details = result.json()["error"]["details"]
                    assert (
                        details["expected_version"] == 2
                        and details["actual_version"] == 3
                    )
            assert MARK not in output.getvalue()
    finally:
        logger.remove(sink)


@pytest.mark.asyncio
async def test_rotating_actor(
    client, db_session, distributed_limits, monkeypatch, account
):
    from tests.api.test_identity import apply, claims, bearer, ME
    from app.services.tokens import cache

    # The identity fixture owns the synthetic JWKS, isolated tenant and reviewed mapping.
    async def bind(identity):
        await apply(db_session, identity)
        monkeypatch.setattr(settings, "APPLICATION_ENV", "production")
        monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_PER_MINUTE", 1)
        first = bearer(claims(identity[2]) | {"sid": "sess_one"})
        second = bearer(claims(identity[2]) | {"sid": "sess_two"})
        assert first != second
        first["X-Forwarded-For"] = "203.0.113.10"
        second["X-Forwarded-For"] = "203.0.113.11"
        assert (await client.get(ME, headers=first)).status_code == 200
        denied = await client.get(ME, headers=second)
        assert denied.status_code == 429
        assert denied.headers["x-ratelimit-policy"].startswith("actor-auth;")
        assert denied.headers["x-ratelimit-remaining"] == "0"
        assert 1 <= int(denied.headers["retry-after"]) <= 60

    try:
        await bind(account)
    finally:
        cache.cache_clear()
