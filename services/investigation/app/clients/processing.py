import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.constants import (
    DEFAULT_EVIDENCE_HTTP_RETRIES,
    DEFAULT_EVIDENCE_HTTP_TIMEOUT_SECONDS,
    DEFAULT_MCP_LIST_ISSUES_LIMIT,
)

logger = logging.getLogger(__name__)

INTERNAL_SERVICE_TOKEN_HEADER = "X-Service-Token"


class ProcessingIssueDetail(BaseModel):
    """Live issue detail returned by Processing's internal endpoint."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    title: str
    status: str
    level: str
    exception_type: str | None = None
    culprit: str | None = None
    occurrence_count: int
    first_seen: datetime
    last_seen: datetime
    first_release: str | None = None
    last_release: str | None = None
    affected_users_count: int


class ProcessingIssueSummary(BaseModel):
    """Unresolved issue summary returned by Processing's internal list endpoint."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    title: str
    exception_type: str | None = None
    occurrence_count: int
    last_seen_at: datetime


@dataclass(frozen=True, slots=True)
class IssueFetchResult:
    """Typed outcome of fetching an issue from the Processing service."""

    status: Literal["success", "not_found", "unavailable"]
    issue: ProcessingIssueDetail | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class IssueListResult:
    """Typed outcome of listing unresolved issues from the Processing service."""

    status: Literal["success", "unavailable"]
    issues: list[ProcessingIssueSummary] | None = None
    reason: str | None = None


class ProcessingClientProtocol(Protocol):
    """Interface for fetching live issue details from Processing."""

    async def get_issue(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        issue_id: UUID,
    ) -> IssueFetchResult: ...


class ProcessingMcpClientProtocol(ProcessingClientProtocol, Protocol):
    """Interface for MCP tools that fetch and list issues from Processing."""

    async def list_issues(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        search: str | None = None,
        limit: int = DEFAULT_MCP_LIST_ISSUES_LIMIT,
    ) -> IssueListResult: ...


class ProcessingClient:
    """Async HTTP client for Processing's internal issue lookup endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        service_token: str,
        timeout_seconds: float = DEFAULT_EVIDENCE_HTTP_TIMEOUT_SECONDS,
        retries: int = DEFAULT_EVIDENCE_HTTP_RETRIES,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("base_url must not be empty")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if retries < 0:
            raise ValueError("retries must be non-negative")

        self._base_url = base_url.rstrip("/")
        self._service_token = service_token
        self._timeout_seconds = timeout_seconds
        self._retries = retries
        self._client = client

    async def _send_get(
        self,
        url: str,
        params: dict[str, str],
        headers: dict[str, str],
    ) -> httpx.Response:
        if self._client is not None:
            return await self._client.get(
                url,
                params=params,
                headers=headers,
                timeout=self._timeout_seconds,
            )
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            return await client.get(url, params=params, headers=headers)

    async def get_issue(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        issue_id: UUID,
    ) -> IssueFetchResult:
        """Fetch live issue details from Processing with single-retry on transient failures."""
        url = f"{self._base_url}/api/v1/internal/issues/{issue_id}"
        params = {
            "workspace_id": str(workspace_id),
            "project_id": str(project_id),
        }
        headers = {INTERNAL_SERVICE_TOKEN_HEADER: self._service_token}

        for attempt in range(self._retries + 1):
            try:
                response = await self._send_get(url, params, headers)
            except httpx.TimeoutException:
                logger.warning(
                    "Processing issue lookup timed out (issue_id=%s, attempt=%d)",
                    issue_id,
                    attempt + 1,
                )
                if attempt < self._retries:
                    continue
                return IssueFetchResult(
                    status="unavailable",
                    reason="Processing request timed out",
                )
            except httpx.RequestError as exc:
                logger.warning(
                    "Processing issue lookup connection error (issue_id=%s, attempt=%d, error=%s)",
                    issue_id,
                    attempt + 1,
                    type(exc).__name__,
                )
                if attempt < self._retries:
                    continue
                return IssueFetchResult(
                    status="unavailable",
                    reason="Processing connection error",
                )

            code = response.status_code
            if code == 200:
                try:
                    issue = ProcessingIssueDetail.model_validate(response.json())
                except (ValidationError, ValueError):
                    logger.warning(
                        "Invalid issue payload from Processing (issue_id=%s)",
                        issue_id,
                    )
                    return IssueFetchResult(
                        status="unavailable",
                        reason="Invalid response payload from Processing",
                    )
                return IssueFetchResult(status="success", issue=issue)

            if code == 404:
                return IssueFetchResult(
                    status="not_found",
                    reason="Issue not found",
                )

            if code == 401:
                logger.error(
                    "Processing internal API returned 401 Unauthorized; "
                    "check PROCESSING_INTERNAL_SERVICE_SECRET configuration (issue_id=%s)",
                    issue_id,
                )
                return IssueFetchResult(
                    status="unavailable",
                    reason="Processing authentication failed",
                )

            if 400 <= code < 500:
                logger.warning(
                    "Processing issue lookup returned HTTP %d (issue_id=%s)",
                    code,
                    issue_id,
                )
                return IssueFetchResult(
                    status="unavailable",
                    reason=f"Processing returned HTTP {code}",
                )

            if code >= 500:
                logger.warning(
                    "Processing issue lookup returned HTTP %d (issue_id=%s, attempt=%d)",
                    code,
                    issue_id,
                    attempt + 1,
                )
                if attempt < self._retries:
                    continue
                return IssueFetchResult(
                    status="unavailable",
                    reason=f"Processing returned HTTP {code}",
                )

            return IssueFetchResult(
                status="unavailable",
                reason=f"Processing returned unexpected HTTP {code}",
            )

        return IssueFetchResult(
            status="unavailable",
            reason="Processing request failed",
        )

    async def list_issues(
        self,
        *,
        workspace_id: UUID,
        project_id: UUID,
        search: str | None = None,
        limit: int = DEFAULT_MCP_LIST_ISSUES_LIMIT,
    ) -> IssueListResult:
        """List unresolved issues from Processing with retry on transient failures."""
        url = f"{self._base_url}/api/v1/internal/issues"
        params = {
            "workspace_id": str(workspace_id),
            "project_id": str(project_id),
            "limit": str(limit),
        }
        normalized_search = search.strip() if search is not None else ""
        if normalized_search:
            params["search"] = normalized_search
        headers = {INTERNAL_SERVICE_TOKEN_HEADER: self._service_token}

        for attempt in range(self._retries + 1):
            try:
                response = await self._send_get(url, params, headers)
            except httpx.TimeoutException:
                logger.warning(
                    "Processing issue list timed out (attempt=%d)",
                    attempt + 1,
                )
                if attempt < self._retries:
                    continue
                return IssueListResult(
                    status="unavailable",
                    reason="Processing request timed out",
                )
            except httpx.RequestError as exc:
                logger.warning(
                    "Processing issue list connection error (attempt=%d, error=%s)",
                    attempt + 1,
                    type(exc).__name__,
                )
                if attempt < self._retries:
                    continue
                return IssueListResult(
                    status="unavailable",
                    reason="Processing connection error",
                )

            code = response.status_code
            if code == 200:
                try:
                    payload = response.json()
                    if not isinstance(payload, list):
                        raise ValueError("Expected list payload")
                    issues = [ProcessingIssueSummary.model_validate(item) for item in payload]
                except (ValidationError, ValueError):
                    logger.warning("Invalid issue list payload from Processing")
                    return IssueListResult(
                        status="unavailable",
                        reason="Invalid response payload from Processing",
                    )
                return IssueListResult(status="success", issues=issues)

            if code == 401:
                logger.error(
                    "Processing internal API returned 401 Unauthorized; "
                    "check PROCESSING_INTERNAL_SERVICE_SECRET configuration",
                )
                return IssueListResult(
                    status="unavailable",
                    reason="Processing authentication failed",
                )

            if 400 <= code < 500:
                logger.warning("Processing issue list returned HTTP %d", code)
                return IssueListResult(
                    status="unavailable",
                    reason=f"Processing returned HTTP {code}",
                )

            if code >= 500:
                logger.warning(
                    "Processing issue list returned HTTP %d (attempt=%d)",
                    code,
                    attempt + 1,
                )
                if attempt < self._retries:
                    continue
                return IssueListResult(
                    status="unavailable",
                    reason=f"Processing returned HTTP {code}",
                )

            return IssueListResult(
                status="unavailable",
                reason=f"Processing returned unexpected HTTP {code}",
            )

        return IssueListResult(
            status="unavailable",
            reason="Processing request failed",
        )
