import re
from typing import BinaryIO, Dict, Optional
from urllib.parse import quote

import httpx
from loguru import logger

from app.core.config import settings
from .adapter import StorageAdapter


class SupabaseStorageAdapter(StorageAdapter):
    """Async Supabase Storage adapter using the Storage REST API."""

    _verified_buckets: set[tuple[str, str]] = set()

    def __init__(
        self,
        supabase_url: Optional[str] = None,
        service_role_key: Optional[str] = None,
        bucket: Optional[str] = None,
    ):
        raw_url = (supabase_url or settings.SUPABASE_URL or "").strip().rstrip("/")
        raw_key = (service_role_key or settings.SUPABASE_SERVICE_ROLE_KEY or "").strip()
        raw_bucket = (
            bucket
            or settings.SUPABASE_STORAGE_BUCKET
            or settings.STORAGE_BUCKET
            or "qems-evidence"
        ).strip().strip("/")

        if not raw_url or not raw_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be configured for Supabase Storage."
            )
        if raw_key.startswith("sb_publishable_"):
            raise RuntimeError(
                "SUPABASE_SERVICE_ROLE_KEY is a public 'sb_publishable_' key. Use your Supabase Secret key ('sb_secret_...') or legacy 'service_role' key instead."
            )

        self.supabase_url = raw_url
        self.service_key = raw_key
        self.bucket = raw_bucket

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
        }
        if extra:
            headers.update(extra)
        return headers

    def _encode_path(self, object_name: str) -> str:
        clean_name = object_name.lstrip("/")
        return quote(clean_name, safe="/")

    async def _ensure_bucket_exists(self, client: httpx.AsyncClient) -> None:
        cache_key = (self.supabase_url, self.bucket)
        if cache_key in self._verified_buckets:
            return

        bucket_url = f"{self.supabase_url}/storage/v1/bucket/{quote(self.bucket, safe='')}"
        resp = await client.get(bucket_url, headers=self._headers())
        if resp.status_code == 200:
            self._verified_buckets.add(cache_key)
            return

        if resp.status_code in (400, 404):
            logger.info("storage_unavailable")
            create_url = f"{self.supabase_url}/storage/v1/bucket"
            create_resp = await client.post(
                create_url,
                headers=self._headers({"Content-Type": "application/json"}),
                json={
                    "id": self.bucket,
                    "name": self.bucket,
                    "public": False,
                },
            )
            if create_resp.status_code in (200, 201, 409):
                self._verified_buckets.add(cache_key)
                return
            logger.error(
                f"Failed to create Supabase bucket '{self.bucket}' ({create_resp.status_code})"
            )
            create_resp.raise_for_status()

        resp.raise_for_status()

    async def upload_file(
        self,
        file_obj: BinaryIO,
        object_name: str,
        content_type: str,
        metadata: Optional[Dict[str, str]] = None,
    ) -> str:
        clean_name = object_name.lstrip("/")
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)
        payload = file_obj.read()

        encoded_path = self._encode_path(clean_name)
        upload_url = f"{self.supabase_url}/storage/v1/object/{quote(self.bucket, safe='')}/{encoded_path}"

        async with httpx.AsyncClient(timeout=60.0) as client:
            await self._ensure_bucket_exists(client)
            headers = self._headers(
                {
                    "Content-Type": content_type or "application/octet-stream",
                    "x-upsert": "true",
                }
            )
            logger.debug("storage_operation")
            resp = await client.post(upload_url, headers=headers, content=payload)
            if resp.status_code not in (200, 201):
                logger.error("storage_unavailable")
                resp.raise_for_status()

        return clean_name

    async def delete_file(self, object_name: str) -> bool:
        clean_name = object_name.lstrip("/")
        delete_url = f"{self.supabase_url}/storage/v1/object/{quote(self.bucket, safe='')}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            logger.debug("storage_operation")
            resp = await client.request(
                "DELETE",
                delete_url,
                headers=self._headers({"Content-Type": "application/json"}),
                json={"prefixes": [clean_name]},
            )
            if resp.status_code not in (200, 204, 404):
                logger.error("storage_unavailable")
                resp.raise_for_status()

        return True

    async def generate_presigned_url(
        self,
        object_name: str,
        expiration_seconds: int = 3600,
        response_content_disposition: Optional[str] = None,
    ) -> str:
        clean_name = object_name.lstrip("/")
        encoded_path = self._encode_path(clean_name)
        sign_url = f"{self.supabase_url}/storage/v1/object/sign/{quote(self.bucket, safe='')}/{encoded_path}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                sign_url,
                headers=self._headers({"Content-Type": "application/json"}),
                json={"expiresIn": int(expiration_seconds)},
            )
            if resp.status_code != 200:
                logger.error("storage_unavailable")
                resp.raise_for_status()
            data = resp.json()

        signed_path = data.get("signedURL") or data.get("signedUrl") or ""
        if not signed_path:
            raise RuntimeError("Supabase Storage did not return a signedURL")

        if signed_path.startswith("http://") or signed_path.startswith("https://"):
            full_url = signed_path
        elif signed_path.startswith("/storage/v1/"):
            full_url = f"{self.supabase_url}{signed_path}"
        else:
            suffix = signed_path if signed_path.startswith("/") else f"/{signed_path}"
            full_url = f"{self.supabase_url}/storage/v1{suffix}"

        if response_content_disposition and "attachment" in response_content_disposition.lower():
            match = re.search(r'filename="?([^";]+)"?', response_content_disposition)
            sep = "&" if "?" in full_url else "?"
            if match:
                full_url = f"{full_url}{sep}download={quote(match.group(1))}"
            else:
                full_url = f"{full_url}{sep}download="

        return full_url


class _ReportStorage:
    """Create-only report access. Never create buckets or reuse the evidence verification cache."""

    def __init__(self, adapter: SupabaseStorageAdapter):
        self._headers = adapter._headers()
        self._bucket = adapter.bucket
        self._base = adapter.supabase_url + "/storage/v1"
        self.destination = self._base + "/object/" + self._bucket

    async def _verify(self, client, key):
        if not re.fullmatch(r"reports/(?:[A-Za-z0-9_-]+/){3}[0-9a-f]{64}\.(csv|json)", key):
            raise RuntimeError("Invalid report key")
        response = await client.get(self._base + "/bucket/" + self._bucket)
        if response.status_code != 200:
            raise RuntimeError("Report bucket unavailable")
        bucket = response.json()
        if (not isinstance(bucket, dict) or bucket.get("public") is not False
                or bucket.get("id") != self._bucket or bucket.get("name") != self._bucket):
            raise RuntimeError("Unverified report bucket")

    async def upload_file(self, content, object_name, content_type):
        async with httpx.AsyncClient(headers=self._headers, timeout=30, follow_redirects=False,
                                     trust_env=False) as client:
            await self._verify(client, object_name)
            result = await client.post(self.destination + "/" + object_name,
                                       headers={"Content-Type": content_type, "x-upsert": "false"},
                                       content=content.read())
            if (result.status_code not in (200, 201)
                    or result.json().get("Key") != self._bucket + "/" + object_name):
                raise RuntimeError("Report upload failed")
        return object_name

    async def matches(self, object_name, expected):
        """Only reconcile identical bytes from this verified private destination."""
        async with httpx.AsyncClient(headers=self._headers, timeout=15, follow_redirects=False,
                                     trust_env=False) as client:
            await self._verify(client, object_name)
            async with client.stream("GET", self.destination + "/" + object_name) as response:
                if response.status_code != 200:
                    return False
                offset = 0
                async for chunk in response.aiter_bytes(65536):
                    if expected[offset:offset + len(chunk)] != chunk:
                        return False
                    offset += len(chunk)
                return offset == len(expected)

    async def generate_presigned_url(self, object_name, expiration_seconds):
        if expiration_seconds != 60:
            raise RuntimeError("Invalid report lifetime")
        path = "/object/sign/" + self._bucket + "/" + object_name
        async with httpx.AsyncClient(headers=self._headers, timeout=10, follow_redirects=False,
                                     trust_env=False) as client:
            await self._verify(client, object_name)
            response = await client.post(self._base + path, json={"expiresIn": expiration_seconds})
            if response.status_code != 200:
                raise RuntimeError("Report signing failed")
            signed = response.json().get("signedURL")
        # Return only the configured origin and exact requested object, never an arbitrary provider URL.
        target, _, query = signed.partition("?") if isinstance(signed, str) else ("", "", "")
        if (target not in (path, "/storage/v1" + path, self._base + path)
                or not re.fullmatch(r"token=[A-Za-z0-9_.-]+", query)):
            raise RuntimeError("Unverified signed report")
        return self._base + path + "?" + query


def report_storage():
    # MinIO's existing upload and bucket checks cannot prove these properties.
    origin = (settings.SUPABASE_URL or "").strip().rstrip("/")
    bucket = (settings.SUPABASE_STORAGE_BUCKET or settings.STORAGE_BUCKET or "").strip()
    if ((settings.STORAGE_PROVIDER or "").strip().lower() not in ("auto", "supabase")
            or not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", origin)
            or not re.fullmatch(r"[A-Za-z0-9_-]+", bucket)):
        raise RuntimeError("Report storage unavailable")
    return _ReportStorage(SupabaseStorageAdapter(supabase_url=origin, bucket=bucket))
