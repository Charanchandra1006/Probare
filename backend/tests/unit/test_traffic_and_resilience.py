import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.deps.rate_limiter import RateLimiter, get_client_identifier
from app.api.middleware import RequestContextMiddleware
from app.api.middleware.rate_limit import (
    GlobalRateLimitMiddleware,
    resolve_rate_limit_policy,
)
from app.api.middleware.resilience import (
    PayloadSizeLimitMiddleware,
    RequestTimeoutMiddleware,
)
from app.core.config import settings


def test_resolve_rate_limit_policy_tiers():
    assert resolve_rate_limit_policy("/api/v1/auth/me", "GET")[0] == "auth"
    assert resolve_rate_limit_policy("/api/v1/ai/categorize", "POST")[0] == "ai"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/quality-events/nl-search", "POST")[0] == "ai"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/rag/e1/advise", "POST")[0] == "ai"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/quality-events/e1/evidence", "POST")[0] == "upload"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/rag/documents", "POST")[0] == "upload"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/bulk/assign", "POST")[0] == "bulk"
    assert resolve_rate_limit_policy("/api/v1/sync/push", "POST")[0] == "bulk"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/reports/templates", "GET")[0] == "report"
    assert resolve_rate_limit_policy("/api/v1/integrations/microsoft/webhooks", "POST")[0] == "webhook"
    assert resolve_rate_limit_policy("/api/v1/admin/users", "GET")[0] == "admin"
    assert resolve_rate_limit_policy("/api/v1/projects/p1/quality-events", "GET")[0] == "global"


def test_client_identifier_prefers_hashed_token_over_ip():
    req_auth = SimpleNamespace(
        headers={"authorization": "Bearer eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.sample"},
        client=SimpleNamespace(host="10.0.0.1"),
    )
    req_ip = SimpleNamespace(
        headers={"x-forwarded-for": "203.0.113.5, 10.0.0.2"},
        client=SimpleNamespace(host="10.0.0.1"),
    )
    ident_auth = get_client_identifier(req_auth)
    assert ident_auth.startswith("tok:")
    assert "sample" not in ident_auth
    assert get_client_identifier(req_ip) == "ip:10.0.0.1"  # untrusted peer


@pytest.mark.asyncio
async def test_redis_lua_atomic_rate_limit_path():
    fake_redis = SimpleNamespace(eval=AsyncMock(side_effect=[[1, 60000], [3, 45000]]))
    with patch("fastapi_limiter.FastAPILimiter.redis", fake_redis):
        ok_res = await RateLimiter.check("qems:rl:test:1", times=2, seconds=60)
        assert ok_res.allowed is True
        assert ok_res.remaining == 1
        assert ok_res.reset_seconds == 60

        blocked_res = await RateLimiter.check("qems:rl:test:1", times=2, seconds=60)
        assert blocked_res.allowed is False
        assert blocked_res.remaining == 0
        assert blocked_res.reset_seconds == 45


@pytest.mark.asyncio
async def test_global_rate_limit_middleware_headers_and_429(monkeypatch):
    monkeypatch.setattr(settings, "APPLICATION_ENV", "development")
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_MINUTE", 2)
    RateLimiter._local_buckets.clear()

    test_app = FastAPI()
    test_app.add_middleware(GlobalRateLimitMiddleware)
    test_app.add_middleware(RequestContextMiddleware)

    @test_app.get("/health")
    async def health():
        return {"status": "ok"}

    @test_app.post("/api/v1/ai/ask")
    async def ai_ask():
        return {"ok": True}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("fastapi_limiter.FastAPILimiter.redis", None):
            h = await client.get("/health")
            assert h.status_code == 200
            assert "x-request-id" in h.headers
            assert "x-response-time-ms" in h.headers
            assert "x-served-by" in h.headers

            r1 = await client.post("/api/v1/ai/ask")
            assert r1.status_code == 200
            assert r1.headers["x-ratelimit-limit"] == "2"
            assert r1.headers["x-ratelimit-remaining"] == "1"

            r2 = await client.post("/api/v1/ai/ask")
            assert r2.status_code == 200
            assert r2.headers["x-ratelimit-remaining"] == "0"

            r3 = await client.post("/api/v1/ai/ask")
            assert r3.status_code == 429
            assert r3.headers["retry-after"]
            assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


@pytest.mark.asyncio
async def test_payload_size_limit_middleware_returns_413(monkeypatch):
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 100)

    test_app = FastAPI()
    test_app.add_middleware(PayloadSizeLimitMiddleware)

    @test_app.post("/upload")
    async def upload():
        return {"ok": True}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/upload", content=b"x" * 200, headers={"Content-Length": "200"})
        assert resp.status_code == 413
        assert resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


@pytest.mark.asyncio
async def test_request_timeout_middleware_returns_504(monkeypatch):
    monkeypatch.setattr(settings, "REQUEST_TIMEOUT_SECONDS", 0.05)

    test_app = FastAPI()
    test_app.add_middleware(RequestTimeoutMiddleware)

    @test_app.get("/slow")
    async def slow():
        await asyncio.sleep(0.3)
        return {"ok": True}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/slow")
        assert resp.status_code == 504
        assert resp.json()["error"]["code"] == "REQUEST_TIMEOUT"
