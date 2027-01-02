import asyncio
import hashlib
import math
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.core.config import settings

# Atomic Redis fixed-window Lua script:
# Increments key, sets PEXPIRE on first write, returns {count, pttl_ms}.
_REDIS_RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
local pttl = redis.call('PTTL', KEYS[1])
if pttl < 0 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
  pttl = tonumber(ARGV[1])
end
return {current, pttl}
"""

_MAX_LOCAL_KEYS = 5000


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
    window_seconds: int


def get_client_ip(request: Request) -> str:
    from ipaddress import ip_address

    peer = request.client.host if request.client else "unknown"
    if not settings.TRUSTED_PROXY_HEADERS or peer not in settings.TRUSTED_PROXY_IPS:
        return peer
    # ASGI may preserve repeated headers as separate fields. Always inspect the
    # proxy-appended right edge, never the first client-supplied header alone.
    headers = request.headers
    fields = (headers.getlist("x-forwarded-for") if hasattr(headers, "getlist")
              else [headers.get("x-forwarded-for", "")])
    chain = ",".join(fields).split(",", 16)
    if len(chain) > 16:
        return peer
    try:
        for value in reversed(chain):
            if peer not in settings.TRUSTED_PROXY_IPS:
                break
            if "%" in value:
                return request.client.host
            peer = str(ip_address(value.strip()))
    except ValueError:
        return request.client.host
    return peer


def get_client_identifier(request: Request) -> str:
    """
    Identify caller by hashed bearer token when authenticated (prevents NAT starvation
    in shared enterprise offices), falling back to client IP.
    """
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer ") and len(auth_header) > 16:
        token_digest = hashlib.sha256(auth_header[7:].strip().encode("utf-8")).hexdigest()[:16]
        return f"tok:{token_digest}"
    peer = get_client_ip(request)
    if settings.is_production:
        peer = hashlib.sha256(peer.encode()).hexdigest()
    return f"ip:{peer}"


def rate_limit_headers(result: RateLimitResult, policy_name: str = "") -> Dict[str, str]:
    headers = {
        "X-RateLimit-Limit": str(result.limit),
        "X-RateLimit-Remaining": str(max(0, result.remaining)),
        "X-RateLimit-Reset": str(max(1, result.reset_seconds)),
    }
    if policy_name:
        headers["X-RateLimit-Policy"] = f"{policy_name}; {result.limit}; w={result.window_seconds}"
    if not result.allowed:
        headers["Retry-After"] = str(max(1, result.reset_seconds))
    return headers


class RateLimiter:
    """
    Distributed rate limiter backed by atomic Redis Lua script (via FastAPILimiter.redis),
    with a bounded development-only fallback. Production fails closed on Redis faults.
    Bypassed automatically when APPLICATION_ENV == 'testing' or RATE_LIMIT_ENABLED is False.
    """

    _local_buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def __init__(self, times: int, seconds: int, key_prefix: str = "route"):
        self.times = max(1, int(times))
        self.seconds = max(1, int(seconds))
        self.key_prefix = key_prefix

    @classmethod
    def _prune_local_buckets(cls, now: float) -> None:
        if len(cls._local_buckets) < _MAX_LOCAL_KEYS:
            return
        stale_keys = [k for k, dq in cls._local_buckets.items() if not dq or dq[-1] <= now - 300]
        for k in stale_keys:
            cls._local_buckets.pop(k, None)
        # If still oversized, evict oldest entries
        while len(cls._local_buckets) >= _MAX_LOCAL_KEYS:
            oldest_key = next(iter(cls._local_buckets))
            cls._local_buckets.pop(oldest_key, None)

    @classmethod
    def _check_local(cls, key: str, times: int, seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - seconds
        if key not in cls._local_buckets:
            cls._prune_local_buckets(now)
        bucket = cls._local_buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= times:
            reset_s = max(1, int(math.ceil(seconds - (now - bucket[0]))))
            return RateLimitResult(
                allowed=False,
                limit=times,
                remaining=0,
                reset_seconds=reset_s,
                window_seconds=seconds,
            )

        bucket.append(now)
        reset_s = max(1, int(math.ceil(seconds - (now - bucket[0]))))
        return RateLimitResult(
            allowed=True,
            limit=times,
            remaining=max(0, times - len(bucket)),
            reset_seconds=reset_s,
            window_seconds=seconds,
        )

    @classmethod
    async def check(cls, key: str, times: int, seconds: int) -> RateLimitResult:
        try:
            from fastapi_limiter import FastAPILimiter

            redis_client = getattr(FastAPILimiter, "redis", None)
        except Exception:
            redis_client = None

        if redis_client is not None:
            try:
                window_ms = seconds * 1000
                raw_res = await asyncio.wait_for(redis_client.eval(_REDIS_RATE_LIMIT_LUA, 1, key, window_ms), 2)
                count = int(raw_res[0])
                pttl_ms = int(raw_res[1])
                reset_s = max(1, int(math.ceil(pttl_ms / 1000.0)))
                allowed = count <= times
                return RateLimitResult(
                    allowed=allowed,
                    limit=times,
                    remaining=max(0, times - count),
                    reset_seconds=reset_s,
                    window_seconds=seconds,
                )
            except Exception:
                # Fall through cleanly to bounded local sliding window
                pass

        if settings.is_production:
            raise HTTPException(503, "Traffic control unavailable", headers={"Retry-After": "5"})
        return cls._check_local(key, times, seconds)

    def _client_key(self, request: Request) -> str:
        route_path = getattr(request.scope.get("route"), "path", "unknown")
        caller = get_client_identifier(request)
        return f"qems:rl:{self.key_prefix}:{route_path}:{caller}"

    async def __call__(self, request: Request):
        if (
            getattr(settings, "APPLICATION_ENV", "").lower() == "testing"
            or not getattr(settings, "RATE_LIMIT_ENABLED", True)
        ):
            return

        key = self._client_key(request)
        result = await self.check(key, self.times, self.seconds)
        if not result.allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers=rate_limit_headers(result, self.key_prefix),
            )
