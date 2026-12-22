"""Local-development MCP server for the Investigation service."""

from app.mcp_server.server import create_mcp_server, fetch_issue_details

__all__ = ["create_mcp_server", "fetch_issue_details"]
