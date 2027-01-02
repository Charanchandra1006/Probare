"""CI-only harness for an ephemeral GitHub Ubuntu runner. Accept no service URLs."""

import asyncio
import contextlib
import os
from pathlib import Path
import secrets
import sys
import threading
from http.server import ThreadingHTTPServer

import asyncpg
import pytest
import redis

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline as lab


async def provision(name, password):
    conn = await asyncpg.connect(
        host="127.0.0.1",
        port=55432,
        user="postgres",
        database="postgres",
        password="ci-ephemeral",
        ssl=False,
    )
    try:
        lab.require(
            await conn.fetchval(
                "SELECT 1 FROM pg_database WHERE datname='probare_ci_guard'"
            )
            == 1,
            "wrong cluster",
        )
        await conn.execute(f"CREATE ROLE {name} LOGIN PASSWORD '{password}'")
        await conn.execute(f"CREATE DATABASE {name} OWNER {name}")
    finally:
        await conn.close()


def run():
    lab.require(
        os.getenv("GITHUB_ACTIONS") == "true"
        and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
        and Path.cwd() == lab.ROOT / "backend"
        and not Path(".env").exists(),
        "CI runner required",
    )
    name, password = "ci_" + secrets.token_hex(8), secrets.token_hex(24)
    os.environ.clear()
    os.environ.update(PATH=os.defpath, HOME="/tmp")
    cache = "redis://127.0.0.1:56379/0"
    with redis.Redis.from_url(cache, socket_timeout=3) as client:
        lab.require(client.ping() and client.dbsize() == 0, "dirty Redis")
    asyncio.run(provision(name, password))
    dsn = f"postgresql+asyncpg://{name}:{password}@127.0.0.1:55432/{name}"
    with ThreadingHTTPServer((lab.HOST, 0), lab.LocalStorage) as storage:
        threading.Thread(target=storage.serve_forever, daemon=True).start()
        os.environ.update(
            DATABASE_URL=dsn,
            TEST_DATABASE_URL=dsn,
            REDIS_URL=cache,
            APPLICATION_ENV="testing",
            AUTH_PROVIDER="development",
            AI_PROVIDER="mock",
            MS_GRAPH_PROVIDER="mock",
            STORAGE_PROVIDER="minio",
            AWS_EC2_METADATA_DISABLED="true",
            STORAGE_ACCESS_KEY="fixture",
            STORAGE_SECRET_KEY="fixture",
            STORAGE_ENDPOINT=f"http://127.0.0.1:{storage.server_port}",
        )
        lab.network_guard({55432, 56379, storage.server_port})
        sys.path.insert(0, str(Path.cwd()))
        from app.core.database import engine
        from sqlalchemy.engine import make_url
        from app.core.config import settings

        lab.require(
            engine.url == make_url(dsn) and settings.REDIS_URL == cache, "wrong engine"
        )
        lab.install_storage_stub()
        results = lab.Results()
        with (
            open(os.devnull, "w") as sink,
            contextlib.redirect_stdout(sink),
            contextlib.redirect_stderr(sink),
        ):
            status = pytest.main(
                ["tests", "-q", "--tb=no", "--disable-warnings"], plugins=[results]
            )
        storage.shutdown()
        print(results.counts, [failure[0] for failure in results.failures])
        return int(status) or int(bool(results.failures))


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception:
        sys.exit("Isolated backend checks failed")
