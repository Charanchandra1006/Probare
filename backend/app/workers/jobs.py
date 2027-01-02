"""PostgreSQL owns claims. Redis only reduces polling contention."""

import asyncio
from datetime import timedelta
import io
import random
import uuid

from fastapi import HTTPException
from sqlalchemy import func, or_, select

from app.core.logging import logger as metrics
from app.models.integration import BulkOperationJob, ReportRun

MAX_ATTEMPTS = 5


def fail(row):
    row.status = "failed"
    row.completed_at = func.now()
    row.claim_token = row.claim_after = None
    if isinstance(row, ReportRun):
        row.error_detail = "Report unavailable"


async def claim(db, model, identifier=None):
    query = (
        select(model)
        .where(
            model.status.in_(("pending", "running")),
            model.attempts.is_not(None),
            or_(model.claim_after.is_(None), model.claim_after <= func.now()),
        )
        .order_by(func.coalesce(model.claim_after, model.created_at), model.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if identifier is not None:
        query = query.where(model.id == identifier)
    row = await db.scalar(query)
    if not row:
        return None
    if row.attempts >= MAX_ATTEMPTS:
        fail(row)
        await db.commit()
        return None
    row.status = "running"
    row.started_at = row.started_at or func.now()
    row.attempts += 1
    row.claim_after = func.now() + timedelta(seconds=120)
    row.claim_token = str(uuid.uuid4())
    ticket = row.id, row.claim_token
    await db.commit()
    return ticket


async def owned(db, model, ticket):
    return await db.scalar(
        select(model)
        .filter_by(id=ticket[0], status="running", claim_token=ticket[1])
        .where(model.claim_after > func.clock_timestamp())
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def report(db, row, ticket):
    from app.services.reporting_service import ReportingService, report_storage

    service = ReportingService(db)
    project = (row.scope or {}).get("project")
    template, role = await service._authorize(row, project, row.triggered_by)
    storage = report_storage()
    path, data, mime, count = await service._render(
        row, template, role, storage.destination
    )
    # Release locks and the connection for remote I/O. A private orphan is
    # never published without a second permission, content and token check.
    await db.commit()
    try:
        key = await storage.upload_file(
            io.BytesIO(data), object_name=path, content_type=mime
        )
    except Exception:
        if not await storage.matches(path, data):
            raise
        metrics.bind(queue="reports", reconciled=1).info("worker")
        key = path
    if key != path:
        raise RuntimeError("Invalid artifact")
    row = await owned(db, ReportRun, ticket)
    if row is None:
        return None
    template, role = await service._authorize(row, project, row.triggered_by)
    current, *_ = await service._render(row, template, role, storage.destination)
    if current != path:
        raise RuntimeError("Report changed")
    row.storage_key, row.row_count = path, count
    row.status, row.completed_at = "completed", func.now()
    return row


async def execute(sessions, model, ticket):
    from app.api.v1.routers.bulk import get_bulk_service

    try:
        async with asyncio.timeout(90), sessions() as db:
            row = await owned(db, model, ticket)
            if row is None:
                metrics.bind(
                    queue="bulk" if model is BulkOperationJob else "reports", stale=1
                ).info("worker")
                return False
            if model is BulkOperationJob:
                await get_bulk_service(db).process_batch(row)
            elif model is ReportRun:
                row = await report(db, row, ticket)
                if row is None:
                    metrics.bind(queue="reports", stale=1).info("worker")
                    return False
            else:
                raise ValueError("Unknown job")
            row.claim_token = None
            row.claim_after = (
                func.clock_timestamp() if row.status == "pending" else None
            )
            await db.commit()
            return True
    except Exception as error:
        # Never mutate an abandoned claim or undo an ambiguous successful commit.
        async with sessions() as db:
            row = await owned(db, model, ticket)
            if row is None:
                metrics.bind(
                    queue="bulk" if model is BulkOperationJob else "reports", stale=1
                ).info("worker")
                return False
            if isinstance(error, HTTPException) or row.attempts >= MAX_ATTEMPTS:
                fail(row)
            else:
                row.status = "pending"
                row.claim_token = None
                delay = 5 * 2 ** (row.attempts - 1) + random.uniform(0, 5)
                row.claim_after = func.now() + timedelta(seconds=delay)
            await db.commit()
            return False


async def run_one(sessions, model, identifier=None):
    async with sessions() as db:
        ticket = await claim(db, model, identifier)
    return ticket is not None and await execute(sessions, model, ticket)
