from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import DEFAULT_PAGE_LIMIT
from app.delivery.delivery_repository import DeliveryRepository
from app.delivery.models import Delivery
from app.delivery.schemas import DeliveryAttemptResponse, DeliveryResponse


def map_delivery_to_response(delivery: Delivery) -> DeliveryResponse:
    """Map a Delivery ORM instance (with preloaded channel & attempts) to DeliveryResponse."""
    sorted_attempts = sorted(
        delivery.attempts or [],
        key=lambda attempt: attempt.attempt_number,
    )
    channel = delivery.channel
    return DeliveryResponse(
        id=delivery.id,
        project_id=delivery.project_id,
        alert_id=delivery.alert_id,
        channel_id=delivery.channel_id,
        idempotency_key=delivery.idempotency_key,
        status=delivery.status,
        attempt_count=delivery.attempt_count,
        next_attempt_at=delivery.next_attempt_at,
        delivered_at=delivery.delivered_at,
        last_error=delivery.last_error,
        payload=delivery.payload,
        created_at=delivery.created_at,
        updated_at=delivery.updated_at,
        channel_name=channel.name if channel is not None else None,
        channel_type=channel.channel_type if channel is not None else None,
        attempts=[DeliveryAttemptResponse.model_validate(a) for a in sorted_attempts],
    )


class DeliveryService:
    """Service owning business rules and transaction boundaries for notification deliveries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = DeliveryRepository(session)

    async def list_deliveries(
        self,
        workspace_id: UUID,
        project_id: UUID,
        *,
        alert_id: UUID | None = None,
        limit: int = DEFAULT_PAGE_LIMIT,
    ) -> list[DeliveryResponse]:
        """List notification deliveries for a project within the authenticated workspace."""
        deliveries = await self.repository.list_by_project(
            workspace_id,
            project_id,
            alert_id=alert_id,
            limit=limit,
        )
        return [map_delivery_to_response(delivery) for delivery in deliveries]

    async def retry_delivery(
        self,
        workspace_id: UUID,
        project_id: UUID,
        delivery_id: UUID,
    ) -> DeliveryResponse:
        """Re-queue a failed or pending notification delivery for immediate retry."""
        delivery = await self.repository.get_by_id(workspace_id, project_id, delivery_id)
        if delivery is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Delivery {delivery_id} not found in project {project_id}",
            )

        if delivery.status == "delivered":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot retry a notification delivery that has already been delivered",
            )

        if delivery.channel is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot retry delivery because its notification channel no longer exists",
            )

        now = datetime.now(UTC).replace(tzinfo=None)
        delivery.status = "pending"
        delivery.next_attempt_at = now
        delivery.updated_at = now

        await self.session.commit()
        return map_delivery_to_response(delivery)
