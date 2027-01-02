"""Transaction-local claims. Only completed results may survive a commit."""

import hashlib
import json
import uuid

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.integration import IdempotencyRecord as Record


def digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


def operation(tenant, project, actor, action, entity, key, payload):
    scope = [tenant, project, actor, action, entity, key]
    return ("intent:" + digest(scope) if key else None, digest(payload))


async def claim(db, key, request_hash):
    if not key:
        return None
    # A concurrent insert waits for the winner's transaction. Rollback releases
    # the unique key, so a waiter can take ownership without a recovery job.
    stmt = (
        insert(Record)
        .values(
            id=str(uuid.uuid4()),
            idempotency_key=key,
            request_hash=request_hash,
            response_status=0,
            response_body={},
        )
        .on_conflict_do_nothing(index_elements=[Record.idempotency_key])
        .returning(Record.id)
    )
    if await db.scalar(stmt):
        return None
    existing = await db.scalar(select(Record).filter_by(idempotency_key=key))
    if (
        not existing
        or not existing.response_status
        or existing.request_hash != request_hash
    ):
        raise HTTPException(409, "Idempotency conflict")
    return existing


async def complete(db, key, request_hash, status, body):
    if not key:
        return
    stmt = (
        update(Record)
        .filter_by(idempotency_key=key, request_hash=request_hash, response_status=0)
        .values(response_status=status, response_body=body)
        .returning(Record.id)
    )
    if not await db.scalar(stmt):
        raise RuntimeError("Missing operation claim")
