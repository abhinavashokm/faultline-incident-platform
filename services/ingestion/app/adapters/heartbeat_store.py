import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Protocol, cast
from uuid import UUID

import redis.asyncio as redis
from redis.commands.core import AsyncScript
from redis.exceptions import RedisError

from app.adapters.redis_limiter import RATE_LIMIT_LUA
from app.core.config import settings
from app.core.constants import HEARTBEAT_SCAN_COUNT
from app.schemas.heartbeat import SdkHealthResponse, SdkHeartbeatRequest, SdkInstanceInfo

logger = logging.getLogger(__name__)


class HeartbeatStore(Protocol):
    async def is_allowed(self, project_id: UUID) -> tuple[bool, int]: ...

    async def record_heartbeat(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        payload: SdkHeartbeatRequest,
    ) -> None: ...

    async def get_sdk_health(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> SdkHealthResponse: ...


class RedisHeartbeatStore:
    """Stores ephemeral SDK heartbeats in Redis with automatic TTL expiration."""

    def __init__(
        self,
        redis_client: redis.Redis,
        ttl_seconds: int | None = None,
        rate_limit_requests: int | None = None,
        rate_limit_window_seconds: int | None = None,
    ) -> None:
        self.redis = redis_client
        self.ttl_seconds = (
            ttl_seconds if ttl_seconds is not None else settings.heartbeat_ttl_seconds
        )
        self.rate_limit_requests = (
            rate_limit_requests
            if rate_limit_requests is not None
            else settings.heartbeat_rate_limit_requests
        )
        self.rate_limit_window_seconds = (
            rate_limit_window_seconds
            if rate_limit_window_seconds is not None
            else settings.heartbeat_rate_limit_window_seconds
        )
        self._script: AsyncScript | None = None

    def _get_script(self) -> AsyncScript:
        if self._script is None:
            self._script = self.redis.register_script(RATE_LIMIT_LUA)
        return self._script

    @staticmethod
    def _instance_key(workspace_id: UUID, project_id: UUID, instance_id: UUID) -> str:
        return f"sdk:hb:{workspace_id}:{project_id}:{instance_id}"

    @staticmethod
    def _scan_pattern(workspace_id: UUID, project_id: UUID) -> str:
        return f"sdk:hb:{workspace_id}:{project_id}:*"

    async def is_allowed(self, project_id: UUID) -> tuple[bool, int]:
        key = f"ratelimit:hb:{project_id}"
        try:
            script = self._get_script()
            res = cast(
                list[int],
                await script(
                    keys=[key],
                    args=[self.rate_limit_requests, self.rate_limit_window_seconds],
                ),
            )
            allowed = bool(res[0] == 1)
            ttl = int(res[1]) if res[1] > 0 else self.rate_limit_window_seconds
            return allowed, ttl if not allowed else 0
        except (RedisError, ConnectionError, TimeoutError, OSError) as exc:
            logger.warning("Redis heartbeat rate limiter unavailable (%s). Failing open.", exc)
            return True, 0

    async def record_heartbeat(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        payload: SdkHeartbeatRequest,
    ) -> None:
        now = datetime.now(UTC)
        data = {
            "instance_id": str(payload.instance_id),
            "environment": payload.environment.strip().lower() or "production",
            "release": payload.release,
            "service": payload.service,
            "sdk_version": payload.sdk_version,
            "queue_depth": payload.queue_depth,
            "last_heartbeat_at": now.isoformat().replace("+00:00", "Z"),
        }
        key = self._instance_key(workspace_id, project_id, payload.instance_id)
        await self.redis.set(key, json.dumps(data), ex=self.ttl_seconds)

    async def get_sdk_health(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> SdkHealthResponse:
        pattern = self._scan_pattern(workspace_id, project_id)
        keys: list[str] = []
        cursor: int | str = 0
        while True:
            cursor, batch = await self.redis.scan(
                cursor=cursor, match=pattern, count=HEARTBEAT_SCAN_COUNT
            )
            keys.extend(k.decode() if isinstance(k, bytes) else k for k in batch)
            if cursor == 0 or cursor == "0":
                break

        if not keys:
            return SdkHealthResponse(
                status="disconnected",
                active_instances=0,
                last_heartbeat_at=None,
                instances=[],
            )

        raw_values = await self.redis.mget(keys)
        instances: list[SdkInstanceInfo] = []
        for raw in raw_values:
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
                instances.append(SdkInstanceInfo.model_validate(parsed))
            except Exception as exc:
                logger.warning("Failed to parse SDK heartbeat entry: %s", exc)

        instances.sort(key=lambda item: item.last_heartbeat_at, reverse=True)
        last_heartbeat_at = instances[0].last_heartbeat_at if instances else None
        return SdkHealthResponse(
            status="connected" if instances else "disconnected",
            active_instances=len(instances),
            last_heartbeat_at=last_heartbeat_at,
            instances=instances,
        )


class FakeHeartbeatStore:
    """In-memory heartbeat store for tests."""

    def __init__(self, ttl_seconds: int | None = None) -> None:
        self.ttl_seconds = (
            ttl_seconds if ttl_seconds is not None else settings.heartbeat_ttl_seconds
        )
        self.force_block = False
        self._entries: dict[tuple[UUID, UUID, UUID], tuple[SdkInstanceInfo, datetime]] = {}

    async def is_allowed(self, project_id: UUID) -> tuple[bool, int]:
        if self.force_block:
            return False, 30
        return True, 0

    async def record_heartbeat(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        payload: SdkHeartbeatRequest,
    ) -> None:
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=self.ttl_seconds)
        info = SdkInstanceInfo(
            instance_id=payload.instance_id,
            environment=payload.environment.strip().lower() or "production",
            release=payload.release,
            service=payload.service,
            sdk_version=payload.sdk_version,
            queue_depth=payload.queue_depth,
            last_heartbeat_at=now,
        )
        self._entries[(workspace_id, project_id, payload.instance_id)] = (info, expires_at)

    async def get_sdk_health(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
    ) -> SdkHealthResponse:
        now = datetime.now(UTC)
        active: list[SdkInstanceInfo] = []
        expired_keys: list[tuple[UUID, UUID, UUID]] = []
        for key, (info, expires_at) in self._entries.items():
            if expires_at <= now:
                expired_keys.append(key)
                continue
            if key[0] == workspace_id and key[1] == project_id:
                active.append(info)
        for key in expired_keys:
            self._entries.pop(key, None)

        active.sort(key=lambda item: item.last_heartbeat_at, reverse=True)
        return SdkHealthResponse(
            status="connected" if active else "disconnected",
            active_instances=len(active),
            last_heartbeat_at=active[0].last_heartbeat_at if active else None,
            instances=active,
        )
