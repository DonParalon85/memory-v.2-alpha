#!/usr/bin/env python3
"""MCP server for Memory v2.

Run with stdio transport:

    python mcp/server.py

Environment:
    MEMORY_API         default http://127.0.0.1:8002
    MEMORY_API_TOKEN   optional bearer token
"""

import sys

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # MCP SDK v1 compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer

try:
    from .client import MemoryClient, MemoryError
except ImportError:
    from client import MemoryClient, MemoryError

mcp = MCPServer(
    "memory-v2",
    instructions=(
        "Long-term project memory for agents. Search projects, restore dialog "
        "branches and persist durable facts. Prefer memory_search before "
        "memory_upsert to avoid duplicates."
    ),
)

client = MemoryClient()


def _safe(call):
    try:
        return call()
    except MemoryError as error:
        return {"error": str(error)}


@mcp.tool()
def memory_health() -> dict:
    """Check whether the Memory API is reachable and healthy."""
    return _safe(lambda: client.health())


@mcp.tool()
def memory_list_projects() -> dict:
    """List all projects with ids and descriptions."""
    return _safe(lambda: client.list_projects())


@mcp.tool()
def memory_project_context(project_id: int) -> dict:
    """Restore a project: metadata, memories, events and conversation branches."""
    return _safe(lambda: client.project_context(project_id))


@mcp.tool()
def memory_search(
    query: str,
    project_id: int | None = None,
    include_messages: bool = True,
    limit: int = 10,
    status: str | None = None,
) -> dict:
    """Full-text search across durable memories and conversation messages."""
    return _safe(
        lambda: client.search(
            query,
            project_id=project_id,
            include_messages=include_messages,
            limit=limit,
            status=status,
        )
    )


@mcp.tool()
def memory_archive_conversation(
    project_id: int,
    title: str,
    messages: list[dict[str, str]],
    external_id: str | None = None,
) -> dict:
    """Archive a dialog branch. Idempotent: repeated calls append only new messages."""
    return _safe(
        lambda: client.archive(
            project_id,
            title,
            messages,
            external_id=external_id,
        )
    )


@mcp.tool()
def memory_upsert(
    project_id: int,
    memory_type: str,
    content: str,
    importance: int = 5,
    confidence: int = 10,
) -> dict:
    """Store a durable fact, decision, constraint or preference."""
    return _safe(
        lambda: client.upsert(
            project_id,
            memory_type,
            content,
            importance=importance,
            confidence=confidence,
        )
    )


@mcp.tool()
def memory_deprecate(memory_id: int, superseded_by: int | None = None) -> dict:
    """Retire an outdated memory and optionally link its replacement."""
    return _safe(lambda: client.deprecate(memory_id, superseded_by=superseded_by))


def main() -> None:
    """Run the MCP server over stdio."""
    try:
        mcp.run(transport="stdio")
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
