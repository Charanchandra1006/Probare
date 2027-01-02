import logging
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.integration import IntegrationEvent
from app.services.graph_inbox import apply_notification, enabled

logger = logging.getLogger(__name__)


class InboxWorker:
    MAX_RETRIES = 5

    async def process_inbox_queue(self, session: AsyncSession, worker_id: str = "inbox-worker-1") -> None:
        """
        Process the inbound integration events queue safely using SKIP LOCKED.
        """
        logger.info("Starting inbox processing cycle...")
        batch_size = 50
        current_time = datetime.now(timezone.utc)

        stmt = (
            select(IntegrationEvent)
            .filter(
                IntegrationEvent.status == "PENDING",
                (IntegrationEvent.next_attempt_at == None) | (IntegrationEvent.next_attempt_at <= current_time),
            )
            .order_by(IntegrationEvent.created_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )

        if not enabled():
            stmt = stmt.where(IntegrationEvent.source != "MICROSOFT_GRAPH")
        result = await session.execute(stmt.execution_options(populate_existing=True))
        events = result.scalars().all()
        if not events:
            return

        logger.info(f"[{worker_id}] Claimed {len(events)} inbox events for processing.")

        for event in events:
            try:
                async with session.begin_nested():
                    if event.source == "MICROSOFT_GRAPH":
                        await apply_notification(session, event)
                    else:
                        event.error_info = "Unsupported source"
                    event.status = "PROCESSED"
            except ValueError:
                event.status = "FAILED"
                event.error_info = "Unverified delivery"
            except Exception:
                logger.error("Inbox processing failed")
                await session.refresh(event)
                event.retry_count = (event.retry_count or 0) + 1
                event.error_info = "Processing failed"
                if event.retry_count >= self.MAX_RETRIES:
                    event.status = "FAILED"
                else:
                    backoff_seconds = min(3600, 60 * (2 ** (event.retry_count - 1)))
                    event.next_attempt_at = current_time + timedelta(seconds=backoff_seconds + random.uniform(0, 10))

        logger.info("Inbox processing cycle complete.")
