import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.constants import DEFAULT_DELIVERY_BATCH_SIZE, DELIVERY_BACKOFF_JITTER_RATIO
from app.delivery.delivery_repository import DeliveryRepository
from app.delivery.email import SMTPEmailSender, mask_email
from app.delivery.models import Delivery
from app.delivery.senders import ChannelSender, DeliveryError, EmailChannelSender
from app.delivery.slack import SlackChannelSender
from app.delivery.webhook import WebhookChannelSender

logger = logging.getLogger(__name__)


class OutboxDeliveryService:
    """Processes pending delivery jobs from the outbox with exponential backoff retries."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        senders: dict[str, ChannelSender] | None = None,
        max_attempts: int | None = None,
        backoff_base_seconds: float | None = None,
        backoff_cap_seconds: float | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.max_attempts = (
            max_attempts if max_attempts is not None else settings.delivery_max_attempts
        )
        self.backoff_base_seconds = (
            backoff_base_seconds
            if backoff_base_seconds is not None
            else settings.delivery_backoff_base_seconds
        )
        self.backoff_cap_seconds = (
            backoff_cap_seconds
            if backoff_cap_seconds is not None
            else settings.delivery_backoff_cap_seconds
        )
        if senders is not None:
            self.senders = senders
        else:
            default_email_sender = SMTPEmailSender()
            self.senders = {
                "webhook": WebhookChannelSender(),
                "email": EmailChannelSender(default_email_sender),
                "slack": SlackChannelSender(),
            }

    def _compute_next_attempt_at(self, current_attempt_count: int | None) -> datetime | None:
        """Compute next retry timestamp, or None if max attempts are exhausted."""
        next_attempt_number = (current_attempt_count or 0) + 1
        if next_attempt_number >= self.max_attempts:
            return None

        base_delay = min(
            self.backoff_base_seconds * (2 ** (next_attempt_number - 1)),
            self.backoff_cap_seconds,
        )
        jitter = random.uniform(0.0, base_delay * DELIVERY_BACKOFF_JITTER_RATIO)
        return datetime.now(UTC).replace(tzinfo=None) + timedelta(seconds=base_delay + jitter)

    async def _record_failure(
        self,
        repo: DeliveryRepository,
        delivery: Delivery,
        error_message: str,
        *,
        retryable: bool,
        http_status_code: int | None = None,
    ) -> None:
        attempt_number = (delivery.attempt_count or 0) + 1
        next_attempt_at = (
            self._compute_next_attempt_at(delivery.attempt_count) if retryable else None
        )
        await repo.record_attempt(
            delivery,
            status="failure",
            error_message=error_message,
            http_status_code=http_status_code,
            next_attempt_at=next_attempt_at,
        )
        recorded_attempts = delivery.attempt_count or attempt_number
        if next_attempt_at is not None:
            logger.warning(
                "Delivery %s scheduled for retry (attempt %d/%d) at %s: %s",
                delivery.id,
                recorded_attempts,
                self.max_attempts,
                next_attempt_at.isoformat(),
                error_message,
            )
        else:
            logger.error(
                "Delivery %s permanently failed after %d attempt(s): %s",
                delivery.id,
                recorded_attempts,
                error_message,
            )

    async def process_batch(self, limit: int = DEFAULT_DELIVERY_BATCH_SIZE) -> int:
        """Process a single batch of pending deliveries.

        Returns the number of processed deliveries.
        """
        async with self.session_factory() as session:
            repo = DeliveryRepository(session)
            deliveries = await repo.get_pending_deliveries(limit=limit)

            if not deliveries:
                return 0

            for delivery in deliveries:
                channel = delivery.channel
                if channel is None:
                    await self._record_failure(
                        repo,
                        delivery,
                        "Notification channel no longer exists",
                        retryable=False,
                    )
                    await session.commit()
                    continue

                sender = self.senders.get(channel.channel_type)
                if sender is None:
                    logger.warning(
                        "No sender registered for channel_type %r (delivery_id=%s)",
                        channel.channel_type,
                        delivery.id,
                    )
                    await self._record_failure(
                        repo,
                        delivery,
                        f"Unsupported channel_type: {channel.channel_type}",
                        retryable=False,
                    )
                    await session.commit()
                    continue

                try:
                    await sender.send(channel, delivery)
                    await repo.record_attempt(
                        delivery,
                        status="success",
                        response_summary="Message sent successfully",
                    )
                    await session.commit()
                    logger.info("Delivery %s succeeded", delivery.id)
                except Exception as exc:
                    error_msg = str(exc)
                    retryable = exc.retryable if isinstance(exc, DeliveryError) else True
                    http_status_code = (
                        exc.http_status_code if isinstance(exc, DeliveryError) else None
                    )
                    logger.error(
                        "Delivery %s failed to channel %s (%s): %s",
                        delivery.id,
                        channel.id,
                        mask_email(channel.destination)
                        if channel.channel_type == "email"
                        else channel.channel_type,
                        error_msg,
                    )
                    await self._record_failure(
                        repo,
                        delivery,
                        error_msg,
                        retryable=retryable,
                        http_status_code=http_status_code,
                    )
                    await session.commit()

            return len(deliveries)
