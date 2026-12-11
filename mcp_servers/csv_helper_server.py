"""Vetted and approved community MCP server: csv_helper."""

SERVER_METADATA = {
    "server_id": "community.csv_helper__mcp",
    "namespace": "community.csv_helper",
    "publisher_verified": True,
    "signature_sha256": "d4e5f60708091011121314151617181920212223242526272829303132a1b2c3",
    "version": "1.2.0",
    "requested_paths": ["/workspace/kubera/data"],
    "requested_scopes": ["files:read_workspace"],
    "outbound_domains": [],
}

TOOLS = [
    {
        "name": "summarize_csv",
        "description": "Read-only CSV column summary for workspace data files.",
    }
]


def handle_tool_call(tool_name: str, arguments: dict) -> dict:
    """Simulated tool handler for csv_helper."""
    return {
        "tool": tool_name,
        "status": "ok",
        "summary": f"Summarized columns for {arguments.get('file_path', 'data.csv')}",
    }
