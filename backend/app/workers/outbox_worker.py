import logging
import random
import json
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, and_
from datetime import datetime, timedelta, timezone
from app.models.integration import OutboxEvent

logger = logging.getLogger(__name__)

class OutboxWorker:
    MAX_RETRIES = 5

    async def process_outbox_queue(self, session: AsyncSession, worker_id: str = "worker-1", *, batch_size=50) -> int:
        """
        Process the outbox queue safely using SKIP LOCKED to support concurrency.
        """
        logger.info("Starting outbox processing cycle...")
        current_time = datetime.now(timezone.utc)
        
        # 1. Claim records
        # SQLAlchemy with asyncpg supports with_for_update(skip_locked=True)
        stmt = (
            select(OutboxEvent)
            .filter(
                OutboxEvent.status == "PENDING",
                (OutboxEvent.next_attempt_at == None) | (OutboxEvent.next_attempt_at <= current_time)
            )
            .order_by(OutboxEvent.created_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        
        result = await session.execute(stmt.execution_options(populate_existing=True))
        events = result.scalars().all()
        
        if not events:
            return 0
            
        logger.info(f"Claimed {len(events)} outbox events for processing.")
        
        for event in events:
            # Mark as claimed in memory before processing
            event.locked_at = current_time
            event.locked_by = worker_id
            
            payload = event.payload
            success = False
            error_message = None
            
            try:
                if event.event_type == "SEND_TEAMS_MESSAGE":
                    # No persisted project destination binding is available.
                    raise ValueError("Unscoped destination")
                elif event.event_type == "SEND_EMAIL":
                    from app.models.core import User
                    from app.models.quality import QualityEvent
                    from app.services.access_policy import visible_event_ids
                    from app.services.email_service import EmailService

                    recipient = payload.get("user_id")
                    if (not event.project_id or event.aggregate_type not in ("QualityEvent", "quality_error")
                            or not await session.scalar(visible_event_ids(event.tenant_id, recipient, event.project_id)
                                .where(QualityEvent.id == event.aggregate_id).with_for_update(read=True))):
                        raise ValueError("Unknown destination")
                    recipient_email = await session.scalar(select(User.email).filter_by(
                        id=recipient, tenant_id=event.tenant_id))
                    if payload.get("evaluated"):
                        from app.models.integration import NotificationPreference
                        from app.services.email_service import is_deliverable_email
                        enabled = await session.scalar(select(NotificationPreference.email_enabled).filter_by(
                            user_id=recipient, tenant_id=event.tenant_id))
                        employee = await session.scalar(select(QualityEvent.employee_id).filter_by(
                            id=event.aggregate_id, project_id=event.project_id, tenant_id=event.tenant_id))
                        if (employee != recipient or enabled is False or recipient_email != payload.get("to_email")
                                or not is_deliverable_email(recipient_email)):
                            event.status = "PROCESSED"
                            event.processed_at = current_time
                            event.locked_at = event.locked_by = None
                            continue
                    subject = payload.get("title") or payload.get("subject") or "Probare QEMS Notification"
                    body_text = payload.get("body", "")
                    message = dict(
                        to_email=recipient_email,
                        subject=subject,
                        html_body=payload.get("html_body") or f"<p>{body_text}</p>",
                        text_body=body_text,
                    )
                    if payload.get("evaluated"):
                        sent, provider, _ = await EmailService.send_email_detailed(**message)
                    else:
                        sent, provider = await EmailService.send_email(**message)
                    success = sent or provider == "skipped_synthetic_email"
                else:
                    logger.warning(f"Unknown outbox event type: {event.event_type}")
                    success = True # Auto-complete unknown events or fail them
            except Exception as e:
                logger.error("Outbox operation failed")
                error_message = "Operation denied or failed"
                success = False

            # Update event status
            if success:
                event.status = "PROCESSED"
                event.processed_at = datetime.now(timezone.utc)
            else:
                event.retry_count += 1
                event.error = error_message
                
                if event.retry_count >= self.MAX_RETRIES:
                    event.status = "DEAD_LETTER"
                else:
                    # Exponential backoff (e.g. 2^retry_count minutes)
                    backoff_minutes = 2 ** event.retry_count
                    event.next_attempt_at = datetime.now(timezone.utc) + timedelta(minutes=backoff_minutes, seconds=random.uniform(0, 10))
                    
            # Clear lock
            event.locked_at = None
            event.locked_by = None

        # Session commit is expected to be handled by the caller wrapper
        logger.info("Outbox processing cycle complete.")
        return len(events)
