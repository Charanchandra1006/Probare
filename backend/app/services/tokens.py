"""One configured trust domain. No routing from unverified claims or key URLs."""
import asyncio
from dataclasses import dataclass
from functools import lru_cache
import json
import re
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException

from app.core.config import settings


@dataclass(frozen=True)
class Contract:
    provider: str
    issuer: str
    parties: tuple[str, ...]
    audience: str | None
    directory: str | None = None
    version: str | None = None
    scope: str | None = None
    desktop: bool = False


def origin(value, local=False):
    url = urlsplit(value)
    if not url.hostname or not re.fullmatch(r"[a-z0-9.-]+", url.hostname):
        return False
    scheme = "http" if local and url.hostname in ("localhost", "127.0.0.1") else "https"
    port = f":{url.port}" if url.port else ""
    return value == f"{scheme}://{url.hostname}{port}"


def contract():
    try:
        if settings.AUTH_PROVIDER == "clerk":
            issuer = settings.CLERK_ISSUER_URL
            parties = tuple(settings.CLERK_AUTHORIZED_PARTIES)
            audience = settings.CLERK_AUDIENCE
            desktop = settings.CLERK_ALLOW_ELECTRON_LOOPBACK
            if (issuer and len(issuer) <= 255 and origin(issuer) and (parties or desktop)
                    and all(origin(p, True) for p in parties)
                    and (audience is None or re.fullmatch(r"[^\s*]+", audience))):
                return Contract("clerk", issuer, parties, audience, desktop=desktop)
        if settings.AUTH_PROVIDER == "entra":
            tid, version = settings.MICROSOFT_TENANT_ID, settings.ENTRA_TOKEN_VERSION
            parties = tuple(settings.ENTRA_AUTHORIZED_CLIENTS)
            audience, scope = settings.ENTRA_API_AUDIENCE, settings.ENTRA_API_SCOPE
            if (tid and str(UUID(tid)) == tid and version in ("1.0", "2.0") and parties
                    and all(str(UUID(p)) == p for p in parties)
                    and scope and re.fullmatch(r"[\w.-]+", scope) and audience
                    and (str(UUID(audience)) == audience if version == "2.0" or "://" not in audience
                         else re.fullmatch(r"(api|https)://[^\s*]+", audience))):
                issuer = (f"https://sts.windows.net/{tid}/" if version == "1.0"
                          else f"https://login.microsoftonline.com/{tid}/v2.0")
                return Contract("entra", issuer, parties, audience, tid, version, scope)
    except ValueError:
        pass
    raise HTTPException(503, "Sign-in configuration incomplete. Contact your administrator.")


async def document(url):
    async with httpx.AsyncClient(timeout=3, trust_env=False, follow_redirects=False) as client:
        async with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
            response.raise_for_status()
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > 262144:
                    raise ValueError()
            return json.loads(raw)


async def fetch_keys(cfg):
    if cfg.provider == "clerk":
        uri = cfg.issuer + "/.well-known/jwks.json"
    else:
        suffix = "/v2.0" if cfg.version == "2.0" else ""
        root = "https://login.microsoftonline.com/"
        metadata = await document(root + cfg.directory + suffix + "/.well-known/openid-configuration")
        uri = metadata["jwks_uri"]
        if metadata["issuer"] != cfg.issuer or not uri.startswith(root):
            raise ValueError()
    keys = {}
    for item in (await document(uri))["keys"]:
        if (item.get("use", "sig") != "sig" or item.get("kty") != "RSA"
                or item.get("alg", "RS256") != "RS256"):
            continue
        if "issuer" in item and item["issuer"].replace("{tenantid}", cfg.directory or "") != cfg.issuer:
            continue
        kid = item["kid"]
        if not isinstance(kid, str) or kid in keys or "d" in item:
            raise ValueError()
        key = jwt.PyJWK.from_dict(item, algorithm="RS256").key
        if key.key_size < 2048:
            raise ValueError()
        keys[kid] = key
    if not keys:
        raise ValueError()
    return keys


class SigningKeys:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.keys = {}
        self.expires = self.retry = 0

    async def get(self, cfg, kid):
        async with self.lock:
            now = time.monotonic()
            if now < self.expires and kid in self.keys:
                return self.keys[kid]
            if now >= self.retry:
                try:
                    self.keys = await asyncio.wait_for(fetch_keys(cfg), 5)
                    self.expires = now + 3600
                except Exception:
                    raise HTTPException(503, "Sign-in keys unavailable. Retry shortly.") from None
                finally:
                    self.retry = time.monotonic() + 5
            if self.expires <= now:
                raise HTTPException(503, "Sign-in keys unavailable. Retry shortly.")
            if kid not in self.keys:
                raise jwt.InvalidTokenError()
            return self.keys[kid]


@lru_cache(maxsize=4)
def cache(cfg):
    return SigningKeys()


def check(valid):
    if not valid:
        raise jwt.InvalidTokenError()


async def verify(token, cfg):
    try:
        check(0 < len(token) <= 16384)
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        check(header.get("alg") == "RS256" and header.get("typ") == "JWT" and "crit" not in header)
        check(isinstance(kid, str) and 0 < len(kid) <= 255)
        key = await cache(cfg).get(cfg, kid)
        data = jwt.decode(token, key, algorithms=["RS256"], issuer=cfg.issuer, audience=cfg.audience,
                          options={"require": ["iss", "sub", "exp", "iat", "nbf"], "strict_aud": True},
                          leeway=15)
        check(data["iss"] == cfg.issuer and isinstance(data["sub"], str)
              and re.fullmatch(r"[^\s\x00-\x1f]{1,255}", data["sub"]))
        check(all(type(data[k]) is int for k in ("exp", "iat", "nbf")))
        check(data["exp"] > max(data["iat"], data["nbf"]))
        check(data.get("aud") == cfg.audience and (cfg.audience or "aud" not in data))
        if cfg.provider == "clerk":
            party = data.get("azp")
            local = isinstance(party, str) and re.fullmatch(r"http://127\.0\.0\.1:([1-9]\d{3,4})", party)
            check(party in cfg.parties or (cfg.desktop and local and 1024 <= int(local[1]) <= 65535))
            check(type(data.get("v")) is int and data["v"] == 2
                  and data.get("sts", "active") == "active" and "act" not in data)
            check(re.fullmatch(r"user_[A-Za-z0-9_-]+", data["sub"]) and isinstance(data.get("sid"), str)
                  and re.fullmatch(r"sess_[a-zA-Z0-9]+", data["sid"]))
        else:
            check(data.get("tid") == cfg.directory and data.get("ver") == cfg.version)
            check(data.get("appid" if cfg.version == "1.0" else "azp") in cfg.parties)
            check(isinstance(data.get("scp"), str) and cfg.scope in data["scp"].split()
                  and data.get("idtyp", "user") == "user")
        return data
    except (jwt.PyJWTError, TypeError, ValueError, OverflowError, RecursionError):
        raise HTTPException(401, "Invalid credentials. Sign in again.",
                            headers={"WWW-Authenticate": "Bearer"}) from None
