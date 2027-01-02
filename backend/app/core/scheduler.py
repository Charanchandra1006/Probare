import logging
import time
import uuid
from sqlalchemy import select, func
from app.core.logging import logger as metrics
from app.models.core import Tenant
from app.models.integration import (
    BulkOperationJob,
    ReportRun,
    NotificationDelivery,
    OutboxEvent,
    IntegrationEvent,
)
from app.workers.jobs import run_one
import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.workers.sla_worker import SLAWorker
from app.workers.outbox_worker import OutboxWorker
from app.workers.inbox_worker import InboxWorker
from app.services.notification_service import NotificationService
from app.services.workflow_service import WorkflowService
from app.services.outbox_service import OutboxService

logger = logging.getLogger(__name__)

# Initialize services
outbox_service = OutboxService()
notification_service = NotificationService(outbox_service=outbox_service)
from app.services.quality_event_service import QualityEventService
from app.services.audit_service import AuditService
from app.services.timeline_service import TimelineService

audit_service = AuditService()
timeline_service = TimelineService()
event_service = QualityEventService()

workflow_service = WorkflowService(
    event_service=event_service,
    audit_service=audit_service,
    timeline_service=timeline_service,
    outbox_service=outbox_service,
)

sla_worker = SLAWorker(
    notification_service=notification_service, workflow_service=workflow_service
)
outbox_worker = OutboxWorker()
inbox_worker = InboxWorker()

scheduler = None
_client = None
_active = set()
_stopping = False
_last_tenant = None

RELEASE_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
end
return 0
"""
RENEW_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("expire", KEYS[1], ARGV[2])
end
return 0
"""


async def run_with_lock(lock_key, job_func, ttl_seconds=55):
    if _stopping:
        return
    queue = lock_key.rsplit(":", 1)[-1]
    token = uuid.uuid4().hex
    task = asyncio.current_task()
    _active.add(task)
    start = time.monotonic()
    client = _client
    acquired = False
    outcome = {"failed": 1}
    try:
        acquired = await client.set(lock_key, token, nx=True, ex=ttl_seconds)
        if not acquired:
            outcome = {"contended": 1}
            return
        if _stopping:
            return

        async def renew():
            while True:
                await asyncio.sleep(ttl_seconds / 3)
                if not await client.eval(RENEW_SCRIPT, 1, lock_key, token, ttl_seconds):
                    return

        work = asyncio.create_task(job_func())
        lease = asyncio.create_task(renew())
        try:
            done, _ = await asyncio.wait(
                (work, lease), return_when=asyncio.FIRST_COMPLETED, timeout=110
            )
            if lease in done or not done:
                outcome = {"lost": 1}
                logger.warning("scheduler_failed")
                return
            await work
            outcome = {"heartbeat": 1}
        finally:
            work.cancel()
            lease.cancel()
            await asyncio.gather(work, lease, return_exceptions=True)
    except Exception:
        logger.error("scheduler_failed")
    finally:
        if acquired:
            try:
                await client.eval(RELEASE_SCRIPT, 1, lock_key, token)
            except Exception:
                logger.warning("scheduler_failed")
        _active.discard(task)
        metrics.bind(
            queue=queue, duration_ms=round((time.monotonic() - start) * 1000), **outcome
        ).info("worker")


QUEUES = {
    "bulk": (
        BulkOperationJob,
        ("pending", "running"),
        "failed",
        BulkOperationJob.attempts,
    ),
    "reports": (ReportRun, ("pending", "running"), "failed", ReportRun.attempts),
    "inbox": (IntegrationEvent, ("PENDING",), "FAILED", IntegrationEvent.retry_count),
    "outbox": (OutboxEvent, ("PENDING",), "DEAD_LETTER", OutboxEvent.retry_count),
    "notifications": (
        NotificationDelivery,
        ("pending",),
        "failed",
        NotificationDelivery.attempt_count,
    ),
}


async def measure(queue):
    model, active, terminal, attempts = QUEUES[queue]
    pending = model.status.in_(active)
    async with AsyncSessionLocal() as db:
        start = time.monotonic()
        await db.connection()
        wait = round((time.monotonic() - start) * 1000, 2)
        depth, age, retries, failed, held = (
            await db.execute(
                select(
                    func.count().filter(pending),
                    func.extract(
                        "epoch", func.now() - func.min(model.created_at).filter(pending)
                    ),
                    func.count().filter(pending, attempts > 0),
                    func.count().filter(model.status == terminal),
                    func.count().filter(pending, attempts.is_(None)),
                ).where(pending | (model.status == terminal))
            )
        ).one()
    metrics.bind(
        queue=queue,
        depth=depth,
        oldest_seconds=int(age or 0),
        retries=retries,
        terminal=failed,
        legacy=held,
        pool_wait_ms=wait,
    ).info("worker")


async def drain(queue):
    if queue == "sla":
        global _last_tenant
        async with AsyncSessionLocal() as db:
            query = select(Tenant.id)
            if _last_tenant:
                query = query.order_by(Tenant.id <= _last_tenant)
            tenants = (await db.scalars(query.order_by(Tenant.id).limit(100))).all()
        for tenant in tenants:
            _last_tenant = tenant
            try:
                async with asyncio.timeout(15), AsyncSessionLocal() as db:
                    await sla_worker.run_sla_monitoring_cycle(db, tenant_id=tenant)
                    await db.commit()
            except Exception:
                logger.error("scheduler_failed")
        return
    if queue in ("reports", "bulk"):
        for _ in range(5):
            if not await run_one(AsyncSessionLocal, QUEUES[queue][0]):
                break
    elif queue == "inbox":
        async with AsyncSessionLocal() as db:
            await inbox_worker.process_inbox_queue(db)
            await db.commit()
    else:
        # A slow transport must not roll back previous acknowledgements.
        consume = (
            NotificationService.process_deliveries
            if queue == "notifications"
            else outbox_worker.process_outbox_queue
        )
        for _ in range(50):
            async with AsyncSessionLocal() as db:
                if not await consume(db, batch_size=1):
                    break
                await db.commit()
    await measure(queue)


async def tick(queue):
    await run_with_lock("qems:scheduler:" + queue, lambda: drain(queue))


def setup_scheduler(client):
    global _client, scheduler, _stopping
    _client, _stopping = client, False
    scheduler = AsyncIOScheduler()
    for queue, name in (
        ("sla", "sla_monitoring_job"),
        ("outbox", "outbox_dispatcher_job"),
        ("inbox", "inbox_dispatcher_job"),
        ("notifications", "notification_delivery_job"),
        ("bulk", "bulk_job"),
        ("reports", "reports_job"),
    ):
        interval = (
            10 if queue in ("bulk", "reports") else settings.SLA_CHECK_INTERVAL_SECONDS
        )
        scheduler.add_job(
            tick,
            "interval",
            args=[queue],
            seconds=interval,
            jitter=1,
            id=name,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    scheduler.start()


async def shutdown_scheduler():
    global _stopping, _client
    _stopping = True
    scheduler.pause()
    tasks = tuple(_active)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    scheduler.shutdown(wait=False)
    await asyncio.sleep(0)
    _client = None
