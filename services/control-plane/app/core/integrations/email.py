import logging
from email.message import EmailMessage
from typing import Protocol

import aiosmtplib

from app.core.config import settings
from app.core.constants import DEFAULT_OTP_EXPIRES_IN_MINUTES
from app.core.integrations.email_templates import render_verification_code_email

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Domain error raised when sending an email fails."""


class EmailSender(Protocol):
    """Adapter interface for sending emails."""

    async def send_verification_code(
        self,
        to_email: str,
        code: str,
        expires_in_minutes: int = DEFAULT_OTP_EXPIRES_IN_MINUTES,
    ) -> None:
        """Send a verification code email to the specified recipient."""
        ...


class SMTPEmailSender:
    """aiosmtplib-based SMTP implementation of EmailSender."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        from_email: str | None = None,
        timeout: float | None = None,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool | None = None,
    ) -> None:
        self.host = host or settings.smtp_host
        self.port = port or settings.smtp_port
        self.from_email = from_email or settings.smtp_from
        self.timeout = timeout if timeout is not None else settings.smtp_timeout_seconds
        self.username = username if username is not None else settings.smtp_username
        self.password = password if password is not None else settings.smtp_password
        self.use_tls = use_tls if use_tls is not None else settings.smtp_use_tls

    async def send_verification_code(
        self,
        to_email: str,
        code: str,
        expires_in_minutes: int = DEFAULT_OTP_EXPIRES_IN_MINUTES,
    ) -> None:
        rendered = render_verification_code_email(
            code=code,
            expires_in_minutes=expires_in_minutes,
        )
        message = EmailMessage()
        message["From"] = self.from_email
        message["To"] = to_email
        message["Subject"] = rendered.subject
        message.set_content(rendered.text_body)
        message.add_alternative(rendered.html_body, subtype="html")

        try:
            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
                timeout=self.timeout,
                username=self.username or None,
                password=self.password or None,
                start_tls=self.use_tls,
            )
            logger.info("Verification email successfully sent to %s", to_email)
        except Exception as exc:
            # Never log the raw code
            logger.error("Failed to send verification email to %s: %s", to_email, exc)
            raise EmailDeliveryError(f"Failed to send verification email to {to_email}") from exc


_default_sender = SMTPEmailSender()


def get_email_sender() -> EmailSender:
    """FastAPI dependency provider for EmailSender."""
    return _default_sender
