"""Stdio MCP server exposing read-only investigation tools for local development."""

import logging
from typing import Any
from uuid import UUID

from app.clients.processing import ProcessingClient, ProcessingClientProtocol
from app.core.config import Settings, settings
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)

MCP_SERVER_NAME = "faultline-investigation"


def build_processing_client(config: Settings) -> ProcessingClient:
    """Construct a ProcessingClient from service settings."""
    return ProcessingClient(
        base_url=config.processing_url,
        service_token=config.processing_internal_service_secret,
        timeout_seconds=config.evidence_http_timeout_seconds,
        retries=config.evidence_http_retries,
    )


def _format_unavailable_error(reason: str | None) -> str:
    """Return a short, safe error message without exposing internal details."""
    if reason and "timed out" in reason.lower():
        return "Processing request timed out"
    return "Processing service unavailable"


async def fetch_issue_details(
    *,
    client: ProcessingClientProtocol,
    workspace_id: UUID | None,
    project_id: UUID | None,
    issue_id: UUID,
) -> dict[str, Any]:
    """Fetch issue details from Processing within the configured tenant scope."""
    if workspace_id is None or project_id is None:
        logger.warning(
            "MCP get_issue_details called without MCP_WORKSPACE_ID/MCP_PROJECT_ID configured",
        )
        return {"error": "MCP_WORKSPACE_ID and MCP_PROJECT_ID must be configured"}

    try:
        result = await client.get_issue(
            workspace_id=workspace_id,
            project_id=project_id,
            issue_id=issue_id,
        )
    except Exception as exc:
        logger.warning(
            "MCP get_issue_details failed unexpectedly (issue_id=%s, error=%s)",
            issue_id,
            type(exc).__name__,
        )
        return {"error": "Processing service unavailable"}

    if result.status == "success" and result.issue is not None:
        return result.issue.model_dump(mode="json")

    if result.status == "not_found":
        return {"error": "Issue not found"}

    logger.warning(
        "MCP get_issue_details unavailable (issue_id=%s, reason=%s)",
        issue_id,
        result.reason,
    )
    return {"error": _format_unavailable_error(result.reason)}


def create_mcp_server(
    *,
    config: Settings | None = None,
    processing_client: ProcessingClientProtocol | None = None,
) -> Any:
    """Create and configure the FastMCP server with the get_issue_details tool."""
    from mcp.server.fastmcp import FastMCP

    cfg = config or settings
    client = processing_client or build_processing_client(cfg)
    mcp = FastMCP(MCP_SERVER_NAME)

    @mcp.tool(
        description=(
            "Fetch read-only issue details from the Processing service "
            "for the configured local-dev workspace and project."
        ),
    )
    async def get_issue_details(issue_id: UUID) -> dict[str, Any]:
        """Return issue details for the given issue ID."""
        return await fetch_issue_details(
            client=client,
            workspace_id=cfg.mcp_workspace_id,
            project_id=cfg.mcp_project_id,
            issue_id=issue_id,
        )

    return mcp


def main() -> None:
    """Run the Investigation MCP server over stdio."""
    setup_logging(settings.log_level)

    if settings.mcp_workspace_id is None or settings.mcp_project_id is None:
        logger.error(
            "MCP_WORKSPACE_ID and MCP_PROJECT_ID must be set to start the MCP server",
        )
        raise SystemExit(1)

    logger.info("Starting %s MCP server (stdio transport)", MCP_SERVER_NAME)
    mcp = create_mcp_server(config=settings)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
