import logging
import uuid
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from datetime import datetime, timedelta, timezone
from app.models.integration import MicrosoftSubscription

logger = logging.getLogger(__name__)

class MicrosoftSubscriptionService:
    def __init__(self):
        # We could inject graph adapter if we need to call MS Graph to manage subscriptions
        pass

    async def create_subscription(
        self,
        session: AsyncSession,
        tenant_id: str,
        resource: str,
        external_subscription_id: str,
        expiration_date: datetime
    ) -> MicrosoftSubscription:
        """
        Register unbound metadata only. This cannot enable verified intake.
        """
        stmt = select(MicrosoftSubscription).filter_by(
            tenant_id=tenant_id,
            subscription_id=external_subscription_id
        ).with_for_update().execution_options(populate_existing=True)
        result = await session.execute(stmt)
        sub = result.scalars().first()

        if sub and sub.project_id is not None:
            raise ValueError("Bound subscriptions require reviewed reconciliation")
        if sub:
            sub.expiration_date = expiration_date
            sub.resource = resource
        else:
            sub = MicrosoftSubscription(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                subscription_id=external_subscription_id,
                resource=resource,
                expiration_date=expiration_date
            )
            session.add(sub)
        return sub

    async def renew_subscription(
        self,
        session: AsyncSession,
        subscription_id: str,
        new_expiration: datetime
    ) -> Optional[MicrosoftSubscription]:
        """
        The legacy signature carries no proof of owner or successful renewal.
        """
        raise ValueError("Unscoped renewal unavailable")

    async def delete_subscription(self, session: AsyncSession, subscription_id: str) -> bool:
        raise ValueError("Unscoped deletion unavailable")

    async def handle_lifecycle_notification(
        self, session: AsyncSession, lifecycle_event_type: str, subscription_id: str, tenant_id: str
    ) -> None:
        raise ValueError("Only verified inbox deliveries can transition subscriptions")

    async def reconcile_subscriptions(
        self,
        session: AsyncSession
    ) -> None:
        """
        Count subscriptions needing review without mutating provider or local state.
        To be called by a background job.
        """
        # Find all subscriptions expiring in the next 24 hours
        threshold = datetime.now(timezone.utc) + timedelta(hours=24)
        stmt = select(MicrosoftSubscription).filter(MicrosoftSubscription.expiration_date <= threshold)
        result = await session.execute(stmt)
        expiring_subs = result.scalars().all()
        
        logger.info("Subscriptions needing review: %d", len(expiring_subs))
