"""One controlled job per release. Run from the backend directory."""

import asyncio
from functools import cache
import os
import sys

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text


@cache
def head():
    revisions = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    if len(revisions) != 1:
        raise RuntimeError("Expected exactly one migration head")
    return revisions[0]


async def compatible(session):
    return (
        await session.execute(text("SELECT version_num FROM alembic_version"))
    ).scalars().all() == [head()]


def migrate(connection):
    if not connection.scalar(text("SELECT pg_try_advisory_xact_lock(184326732)")):
        raise RuntimeError("Concurrent migration")
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = connection
    command.upgrade(cfg, head())


async def release():
    from app.core.database import engine

    try:
        async with engine.begin() as connection:
            await connection.run_sync(migrate)
            if not await compatible(connection):
                raise RuntimeError("Migration mismatch")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        if (
            "DATABASE_URL" in os.environ
            or os.environ.get("APPLICATION_ENV") != "production"
        ):
            raise RuntimeError("Expected isolated release environment")
        os.environ["DATABASE_URL"] = os.environ.pop("MIGRATION_DATABASE_URL")
        asyncio.run(release())
    except Exception:
        sys.exit("Migration failed. Halt rollout.")
