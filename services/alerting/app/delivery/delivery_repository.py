import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from app.core.constants import DEFAULT_DELIVERY_BATCH_SIZE
from app.delivery.models import Delivery, DeliveryAttempt, NotificationChannel

logger = logging.getLogger(__name__)


class DeliveryRepository:
    """Repository for querying and updating deliveries outbox and attempts."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_pending_deliveries(
        self, limit: int = DEFAULT_DELIVERY_BATCH_SIZE
    ) -> Sequence[Delivery]:
        """Fetch due pending deliveries with channel preloaded, ordered by schedule/creation."""
        now = datetime.now(UTC).replace(tzinfo=None)
        query = (
            select(Delivery)
            .where(
                Delivery.status == "pending",
                or_(Delivery.next_attempt_at.is_(None), Delivery.next_attempt_at <= now),
            )
            .outerjoin(
                Delivery.channel.and_(
                    NotificationChannel.workspace_id == Delivery.workspace_id,
                    NotificationChannel.project_id == Delivery.project_id,
                )
            )
            .options(contains_eager(Delivery.channel))
            .order_by(
                func.coalesce(Delivery.next_attempt_at, Delivery.created_at).asc(),
                Delivery.created_at.asc(),
            )
            .limit(limit)
        )
        result = await self.session.execute(query)
        return result.scalars().all()

    async def record_attempt(
        self,
        delivery: Delivery,
        status: str,
        error_message: str | None = None,
        response_summary: str | None = None,
        http_status_code: int | None = None,
        next_attempt_at: datetime | None = None,
    ) -> None:
        """Record attempt in delivery_attempts and update delivery status."""
        delivery.attempt_count = (delivery.attempt_count or 0) + 1
        now = datetime.now(UTC).replace(tzinfo=None)

        attempt = DeliveryAttempt(
            id=uuid.uuid4(),
            delivery_id=delivery.id,
            attempt_number=delivery.attempt_count,
            status=status,
            http_status_code=http_status_code,
            response_summary=response_summary,
            error_message=error_message,
            started_at=now,
            finished_at=now,
        )
        self.session.add(attempt)

        if status == "success":
            delivery.status = "delivered"
            delivery.delivered_at = now
            delivery.next_attempt_at = None
            delivery.last_error = None
        elif next_attempt_at is not None:
            delivery.status = "pending"
            delivery.next_attempt_at = next_attempt_at
            delivery.last_error = error_message
        else:
            delivery.status = "failed"
            delivery.next_attempt_at = None
            delivery.last_error = error_message

        await self.session.flush()
