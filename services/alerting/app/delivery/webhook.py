import asyncio
import hmac
import ipaddress
import json
import socket
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from pydantic import AnyUrl

from app.core.config import settings
from app.core.constants import DEFAULT_HTTPS_PORT
from app.delivery.models import Delivery, NotificationChannel
from app.delivery.schemas import WebhookChannelCreate
from app.delivery.senders import DeliveryError, is_retryable_http_status


class WebhookDeliveryError(DeliveryError):
    """A delivery failure safe to record or return to the caller."""


_NAT64_NETWORK = ipaddress.IPv6Network("64:ff9b::/96")
_GLOBAL_IPV6_UNICAST = ipaddress.IPv6Network("2000::/3")


def _is_public_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address) and address in _NAT64_NETWORK:
        embedded_v4 = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        return embedded_v4.is_global and not embedded_v4.is_multicast
    if not address.is_global or address.is_multicast:
        return False
    if isinstance(address, ipaddress.IPv6Address) and (
        address not in _GLOBAL_IPV6_UNICAST or address.sixtofour is not None
    ):
        return False
    return True


async def _resolve_public_address(
    host: str, port: int, error_cls: type[DeliveryError] = WebhookDeliveryError
) -> str:
    records = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    for address in addresses:
        if not _is_public_address(address):
            raise error_cls("Destination must resolve to public addresses", retryable=False)
    if not addresses:
        raise error_cls("Destination could not be resolved")
    return next(
        (str(address) for address in addresses if isinstance(address, ipaddress.IPv4Address)),
        str(addresses[0]),
    )


class WebhookChannelSender:
    async def send(self, channel: NotificationChannel, delivery: Delivery) -> None:
        await self.send_payload(channel, delivery.payload, str(delivery.id))

    async def send_payload(
        self, channel: NotificationChannel, payload: dict[str, Any], delivery_id: str
    ) -> None:
        key = settings.webhook_encryption_key
        if key is None or not channel.credentials_encrypted:
            raise WebhookDeliveryError("Webhook credentials are unavailable", retryable=False)

        try:
            credentials = json.loads(
                Fernet(key.get_secret_value()).decrypt(channel.credentials_encrypted.encode())
            )
            secret = credentials["signing_secret"].encode()
            auth = credentials["auth"]
            destination = WebhookChannelCreate(
                name=channel.name,
                channel_type="webhook",
                destination=AnyUrl(channel.destination),
                auth=auth,
            )
        except (InvalidToken, ValueError, TypeError, KeyError, AttributeError):
            raise WebhookDeliveryError(
                "Webhook configuration is invalid", retryable=False
            ) from None

        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        signature = hmac.digest(secret, body, "sha256").hex()
        url = httpx.URL(str(destination.destination))
        headers = {
            "Host": url.netloc.decode("ascii"),
            "Content-Type": "application/json",
            "X-Faultline-Delivery-Id": delivery_id,
            "X-Faultline-Signature": f"sha256={signature}",
        }
        if auth is not None:
            if auth["type"] == "bearer":
                headers["Authorization"] = f"Bearer {auth['value']}"
            else:
                headers[auth["name"]] = auth["value"]

        try:
            async with asyncio.timeout(settings.webhook_timeout_seconds):
                address = await _resolve_public_address(
                    url.raw_host.decode("ascii"), url.port or DEFAULT_HTTPS_PORT
                )
                # Connect to the validated address while verifying TLS for the original host.
                request = httpx.Request(
                    "POST",
                    url.copy_with(host=address),
                    content=body,
                    headers=headers,
                    extensions={"sni_hostname": url.raw_host.decode("ascii")},
                )
                async with httpx.AsyncHTTPTransport(trust_env=False) as transport:
                    response = await transport.handle_async_request(request)
                    try:
                        if not response.is_success:
                            raise WebhookDeliveryError(
                                f"Webhook receiver returned HTTP {response.status_code}",
                                retryable=is_retryable_http_status(response.status_code),
                                http_status_code=response.status_code,
                            )
                    finally:
                        await response.aclose()
        except (TimeoutError, httpx.TimeoutException):
            raise WebhookDeliveryError("Webhook request timed out") from None
        except (OSError, httpx.RequestError, ValueError):
            raise WebhookDeliveryError("Could not connect to the webhook receiver") from None
