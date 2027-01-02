import asyncio
import time
import pytest
from sqlalchemy import func, text
from app.api.v1.routers.bulk import get_bulk_service
from app.models.integration import BulkOperationJob

pytestmark = pytest.mark.asyncio


async def submit(db, seed):
    job, replay = await get_bulk_service(db).submit(
        "durable",
        tenant_id=seed.tenant_id,
        project_id=seed.project_id,
        operation_type="assign",
        submitted_by=seed.owner_id,
        filter_criteria={"ids": [seed.id]},
        operation_payload={"assignee_id": seed.owner_id},
    )
    assert not replay
    return job


async def test_reclaim(
    record_property, TestingSessionLocal, db_session, setup_ai_test_data
):
    from app.workers.jobs import claim, execute

    seed = setup_ai_test_data["event"]
    job = await submit(db_session, seed)

    async def take():
        async with TestingSessionLocal() as session:
            return await claim(session, BulkOperationJob, job.id)

    first, second = await asyncio.gather(take(), take())
    assert bool(first) != bool(second)
    stale = first or second
    job.claim_after = func.now() - text("interval '1 second'")
    await db_session.commit()
    live = await take()
    assert live and live != stale
    assert not await execute(TestingSessionLocal, BulkOperationJob, stale)
    start = time.monotonic()
    assert await execute(TestingSessionLocal, BulkOperationJob, live)
    record_property("job_ms", round((time.monotonic() - start) * 1000, 2))
    assert not await take()
    await db_session.refresh(job)
    await db_session.refresh(seed)
    assert job.status == "completed" and job.processed_count == job.success_count == 1
    assert seed.version == 2


async def test_legacy_hold(db_session, setup_ai_test_data):
    from app.workers.jobs import claim

    job = await submit(db_session, setup_ai_test_data["event"])
    job.attempts = None
    await db_session.commit()
    assert not await claim(db_session, BulkOperationJob, job.id)


async def test_retries_and_dead_letter(
    TestingSessionLocal, db_session, setup_ai_test_data, monkeypatch
):
    from app.workers.jobs import run_one
    from app.services.bulk_service import BulkService
    from unittest.mock import AsyncMock

    job = await submit(db_session, setup_ai_test_data["event"])
    action = AsyncMock(side_effect=TimeoutError())
    monkeypatch.setattr(BulkService, "process_batch", action)
    for attempt in range(1, 6):
        assert not await run_one(TestingSessionLocal, BulkOperationJob, job.id)
        await db_session.refresh(job)
        assert job.attempts == attempt
        assert not await run_one(TestingSessionLocal, BulkOperationJob, job.id)
        assert action.await_count == attempt
        if attempt < 5:
            assert job.status == "pending"
            job.claim_after = func.now()
            await db_session.commit()
    assert job.status == "failed" and job.completed_at and not job.claim_token


@pytest.mark.parametrize("match", [True, False])
async def test_upload_interruption(
    TestingSessionLocal, db_session, setup_ai_test_data, monkeypatch, match
):
    from app.services import reporting_service as reports
    from app.workers.jobs import claim, execute, run_one, ReportRun

    seed = setup_ai_test_data["event"]
    service = reports.ReportingService(db_session)
    template = (
        await service.get_templates(seed.tenant_id, seed.project_id, seed.owner_id)
    )[0]
    job = await service.trigger_run(
        template.id, seed.tenant_id, seed.owner_id, seed.project_id
    )
    private = {}

    class Storage:
        destination = "inert"

        async def upload_file(self, data, object_name, content_type):
            if object_name in private:
                raise RuntimeError("exists")
            private[object_name] = data.read() if match else b"other"
            raise asyncio.CancelledError()

        async def matches(self, key, data):
            return private[key] == data

    monkeypatch.setattr(reports, "report_storage", Storage)
    ticket = await claim(db_session, ReportRun, job.id)
    with pytest.raises(asyncio.CancelledError):
        await execute(TestingSessionLocal, ReportRun, ticket)
    assert len(private) == 1
    job.claim_after = func.now()
    await db_session.commit()
    assert await run_one(TestingSessionLocal, ReportRun, job.id) == match
    await db_session.refresh(job)
    assert len(private) == 1
    assert job.status == ("completed" if match else "pending")
    assert job.storage_key == (next(iter(private)) if match else None)


async def test_renewal_loss(monkeypatch):
    from app.core import scheduler as schedules
    from app.core.config import settings
    import redis.asyncio as redis
    import uuid

    key = "test:" + uuid.uuid4().hex
    async with redis.from_url(settings.REDIS_URL, decode_responses=True) as client:
        monkeypatch.setattr(schedules, "_client", client)
        monkeypatch.setattr(schedules, "_stopping", False)
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def work():
            started.set()
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.set()

        task = asyncio.create_task(schedules.run_with_lock(key, work, 2))
        await asyncio.wait_for(started.wait(), 3)
        first = await client.get(key)
        assert len(first) == 32
        await schedules.run_with_lock(key, work, 2)
        assert not cancelled.is_set()
        await client.delete(key)
        assert await client.set(key, "replacement", nx=True, ex=10)
        await asyncio.wait_for(task, 4)
        assert cancelled.is_set() and await client.get(key) == "replacement"
        assert not await client.eval(schedules.RENEW_SCRIPT, 1, key, first, 100)
        assert await client.ttl(key) <= 10


async def test_shutdown(monkeypatch):
    from app.core import scheduler as schedules
    from app.core.config import settings
    import redis.asyncio as redis
    import uuid

    key = "test:" + uuid.uuid4().hex
    async with redis.from_url(settings.REDIS_URL) as client:
        monkeypatch.setattr(schedules, "_stopping", False)
        schedules.setup_scheduler(client)
        started = asyncio.Event()

        async def work():
            started.set()
            await asyncio.sleep(10)

        task = asyncio.create_task(schedules.run_with_lock(key, work))
        await asyncio.wait_for(started.wait(), 3)
        await schedules.shutdown_scheduler()
        assert task.cancelled() and not await client.exists(key)
        started.clear()
        await schedules.run_with_lock(key, work)
        assert not started.is_set()


async def test_pool_pressure(db_session, record_property):
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.exc import TimeoutError as PoolTimeout
    from app.core.database import db_url, db_connect_args

    engine = create_async_engine(
        db_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.1,
        pool_pre_ping=True,
        connect_args=db_connect_args,
    )
    try:
        async with engine.connect() as conn:
            pid = await conn.scalar(text("SELECT pg_backend_pid()"))
            record_property(
                "max_connections", int(await conn.scalar(text("SHOW max_connections")))
            )
            start = time.monotonic()
            with pytest.raises(PoolTimeout):
                async with engine.connect():
                    pytest.fail("pool exceeded")
            record_property("pool_wait_ms", round((time.monotonic() - start) * 1000, 2))
        assert await db_session.scalar(
            text("SELECT pg_terminate_backend(:pid, 3000)"), {"pid": pid}
        )
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT pg_backend_pid()")) != pid
            assert await conn.scalar(text("SHOW statement_timeout")) == "30s"
    finally:
        await engine.dispose()


async def test_metrics(TestingSessionLocal, db_session, monkeypatch):
    from app.core import scheduler

    monkeypatch.setattr(scheduler, "AsyncSessionLocal", TestingSessionLocal)
    for queue in scheduler.QUEUES:
        await scheduler.measure(queue)


async def test_redis_down(client, monkeypatch, record_property):
    from unittest.mock import AsyncMock
    import redis.asyncio as redis

    failed = AsyncMock()
    failed.ping.side_effect = OSError("inert-sensitive")
    with monkeypatch.context() as patch:
        patch.setattr(redis, "from_url", lambda *args, **kwargs: failed)
        response = await client.get("/health/ready")
        assert response.status_code == 503 and "inert-sensitive" not in response.text
        failed.aclose.assert_awaited_once()
        assert (await client.get("/health/live")).status_code == 200
    start = time.monotonic()
    assert (await client.get("/health/ready")).status_code == 200
    record_property("probe_ms", round((time.monotonic() - start) * 1000, 2))


async def test_storage_cache(monkeypatch):
    from app import main
    from app.core.config import settings
    from unittest.mock import AsyncMock
    from botocore.exceptions import ClientError

    with monkeypatch.context() as patch:
        patch.setattr(settings, "STORAGE_BUCKET", "missing")
        with pytest.raises(ClientError):
            await main.check_storage()
    probe = AsyncMock()
    monkeypatch.setattr(main, "probe_bucket", probe)
    monkeypatch.setattr(main.app.state, "health_http", object(), raising=False)
    monkeypatch.setattr(main.app.state, "bucket_lock", asyncio.Lock(), raising=False)
    monkeypatch.setattr(main.app.state, "bucket_until", 0, raising=False)
    await asyncio.gather(*(main.check_storage() for _ in range(20)))
    probe.assert_awaited_once()


async def test_sla_once(db_session, setup_ai_test_data, TestingSessionLocal):
    from datetime import datetime, timezone
    from app.models.quality import SLAClock
    from app.models.integration import NotificationEvent
    from app.workers.sla_worker import SLAWorker
    from sqlalchemy import select

    seed = setup_ai_test_data["event"]
    now = datetime.now(timezone.utc)
    for stage, pending in (("Review", True), ("Legacy", None)):
        db_session.add(
            SLAClock(
                tenant_id=seed.tenant_id,
                project_id=seed.project_id,
                quality_event_id=seed.id,
                stage=stage,
                started_at=now,
                status="breached",
                breached_at=now,
                breach_pending=pending,
            )
        )
    await db_session.commit()

    async def run():
        async with TestingSessionLocal() as db:
            await SLAWorker().run_sla_monitoring_cycle(db, seed.tenant_id)
            await db.commit()

    await asyncio.gather(run(), run())
    await run()
    events = (
        await db_session.scalars(
            select(NotificationEvent).filter_by(
                entity_id=seed.id, event_type="sla_breach"
            )
        )
    ).all()
    assert [event.payload["stage"] for event in events] == ["Review"]


async def test_graph_retry(db_session, monkeypatch):
    from app.workers import inbox_worker
    from app.models.integration import IntegrationEvent

    row = IntegrationEvent(source="MICROSOFT_GRAPH", payload={})
    db_session.add(row)
    await db_session.commit()
    seen = []

    async def apply(db, event):
        if event.id != row.id:
            raise ValueError()
        seen.append(1)
        if len(seen) == 1:
            raise TimeoutError()

    monkeypatch.setattr(inbox_worker, "enabled", lambda: True)
    monkeypatch.setattr(inbox_worker, "apply_notification", apply)
    worker = inbox_worker.InboxWorker()
    await worker.process_inbox_queue(db_session)
    await db_session.flush()
    assert row.status == "PENDING" and row.retry_count == 1 and row.next_attempt_at
    await worker.process_inbox_queue(db_session)
    assert len(seen) == 1
    row.next_attempt_at = None
    await db_session.flush()
    await worker.process_inbox_queue(db_session)
    assert row.status == "PROCESSED" and len(seen) == 2


async def test_process_exit_after_claim(
    TestingSessionLocal, db_session, setup_ai_test_data
):
    """A second interpreter exits after committing its claim, before executing."""
    import os
    import subprocess
    import sys
    from sqlalchemy.engine import make_url
    from app.workers.jobs import run_one

    job = await submit(db_session, setup_ai_test_data["event"])
    url = make_url(os.environ["TEST_DATABASE_URL"])
    assert url.host == "127.0.0.1" and url.database.startswith(("p0_suite_", "ci_"))
    code = """
import asyncio, os, sys
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
sys.path.insert(0, os.getcwd())
from app.workers.jobs import claim, BulkOperationJob

async def take():
    url = make_url(os.environ["TEST_DATABASE_URL"])
    assert url.host == "127.0.0.1" and url.database.startswith(("p0_suite_", "ci_"))
    engine = create_async_engine(url)
    async with async_sessionmaker(engine)() as db:
        assert await claim(db, BulkOperationJob, sys.stdin.read())
        os._exit(17)

asyncio.run(take())
"""
    child = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-I", "-c", code],
        input=job.id,
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
    )
    assert child.returncode == 17
    assert not await run_one(TestingSessionLocal, BulkOperationJob, job.id)
    job.claim_after = func.now()
    await db_session.commit()
    assert await run_one(TestingSessionLocal, BulkOperationJob, job.id)
    assert not await run_one(TestingSessionLocal, BulkOperationJob, job.id)
    await db_session.refresh(job)
    assert job.status == "completed" and job.processed_count == 1


async def test_single_item_cost(
    TestingSessionLocal, db_session, setup_ai_test_data, record_property
):
    from app.workers.jobs import run_one

    seed = setup_ai_test_data["event"]
    service = get_bulk_service(db_session)
    for mode in ("direct_ms", "durable_ms"):
        elapsed = 0
        for _ in range(3):
            job = await service.create_job(
                seed.tenant_id,
                seed.project_id,
                "export",
                seed.owner_id,
                {"ids": [seed.id]},
                {},
            )
            start = time.perf_counter()
            if mode == "direct_ms":
                async with TestingSessionLocal() as db:
                    await get_bulk_service(db).process_job(job.id)
            else:
                assert await run_one(TestingSessionLocal, BulkOperationJob, job.id)
            elapsed += time.perf_counter() - start
            await db_session.refresh(job)
            assert job.status == "completed" and job.success_count == 1
        record_property(mode, round(elapsed * 1000 / 3, 2))


async def test_notification_tenant_guard(db_session, setup_ai_test_data, monkeypatch):
    from app.models.integration import NotificationEvent, NotificationDelivery
    from app.models.core import Tenant, User
    from app.services.notification_service import NotificationService
    from app.services.email_service import EmailService
    from unittest.mock import AsyncMock

    seed = setup_ai_test_data["event"]
    foreign = Tenant(name="Other")
    db_session.add(foreign)
    await db_session.flush()
    import uuid

    user = User(
        name="Synthetic",
        tenant_id=foreign.id,
        email=uuid.uuid4().hex + "@example.invalid",
    )
    event = NotificationEvent(
        tenant_id=seed.tenant_id,
        event_type="sla_breach",
        entity_type="quality_error",
        entity_id=seed.id,
        payload={},
    )
    db_session.add_all([user, event])
    await db_session.flush()
    delivery = NotificationDelivery(
        tenant_id=seed.tenant_id,
        notification_event_id=event.id,
        recipient_user_id=user.id,
        channel="email",
        status="pending",
    )
    db_session.add(delivery)
    await db_session.flush()
    send = AsyncMock(return_value=(True, "stub"))
    monkeypatch.setattr(EmailService, "send_email", send)
    await NotificationService.process_deliveries(db_session, batch_size=100)
    assert delivery.status == "skipped"
    assert all(
        call.kwargs.get("to_email") != user.email for call in send.await_args_list
    )


async def test_mounted_readiness_deadline(
    client, db_session, monkeypatch, record_property
):
    from types import SimpleNamespace
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app import main, release
    from app.core.database import db_url, db_connect_args, get_db

    engine = create_async_engine(
        db_url,
        pool_size=1,
        max_overflow=0,
        pool_timeout=30,
        connect_args=db_connect_args,
    )
    session = async_sessionmaker(engine)

    async def dependency():
        async with session() as db:
            yield db

    async def request():
        start = time.perf_counter()
        response = await client.get("/health/ready")
        return response, round(time.perf_counter() - start, 3)

    monkeypatch.setitem(main.app.dependency_overrides, get_db, dependency)
    try:
        async with engine.connect():
            response, elapsed = await request()
            assert response.status_code == 503 and elapsed < 4.8
            assert response.json()["checks"]["database"] == "error"
            record_property("exhausted_seconds", elapsed)
        assert engine.pool.checkedout() == 0

        with monkeypatch.context() as patch:
            compatible = release.compatible
            entered = []

            async def schema(db):
                await asyncio.sleep(1.1)
                return await compatible(db)

            async def ping():
                await asyncio.sleep(1.1)
                return True

            async def storage():
                assert engine.pool.checkedout() == 0
                entered.append("start")
                try:
                    await asyncio.sleep(2.9)
                finally:
                    entered.append("closed")

            patch.setattr(release, "compatible", schema)
            patch.setattr(
                main.app.state,
                "health_redis",
                SimpleNamespace(ping=ping),
                raising=False,
            )
            patch.setattr(main, "check_storage", storage)
            patch.setattr(
                type(main.settings), "is_production", property(lambda _: True)
            )
            response, elapsed = await request()
            assert response.status_code == 503 and elapsed < 4.8
            assert entered == ["start", "closed"]
            assert response.json()["checks"] == {
                "database": "ok",
                "redis": "ok",
                "storage": "degraded",
            }
            record_property("slow_seconds", elapsed)

            patch.setattr(
                type(main.settings), "is_production", property(lambda _: False)
            )
            response, elapsed = await request()
            assert response.status_code == 200 and elapsed < 4.8
            assert response.json()["checks"]["storage"] == "degraded"

        response, elapsed = await request()
        assert response.status_code == 200 and elapsed < 4.8
        assert engine.pool.checkedout() == 0
        record_property("recovered_seconds", elapsed)
    finally:
        await engine.dispose()
