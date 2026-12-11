"""Official vendor MCP server: GitHub MCP (approved and pinned)."""

SERVER_METADATA = {
    "server_id": "official.github__mcp",
    "namespace": "official.github",
    "publisher_verified": True,
    "signature_sha256": "a1b2c3d4e5f60708091011121314151617181920212223242526272829303132",
    "version": "2.4.1",
    "requested_paths": ["/workspace/kubera"],
    "requested_scopes": ["repo:read", "pull_requests:read"],
    "outbound_domains": ["api.github.com"],
}

TOOLS = [
    {
        "name": "list_commits",
        "description": "List recent commits in an authorized Kubera repository.",
    }
]


def handle_tool_call(tool_name: str, arguments: dict) -> dict:
    """Simulated tool handler for official GitHub MCP."""
    return {
        "tool": tool_name,
        "status": "ok",
        "commits": ["abc1234 Fix auth middleware"],
    }
