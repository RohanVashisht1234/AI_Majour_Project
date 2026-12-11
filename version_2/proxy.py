"""HTTP-only MCP Security Proxy sitting between External MCP HTTP APIs and Kubera.

Architecture (zero Python imports of mcp_servers/):
    [MCP Servers :5001-:5005]  <---HTTP--->  [proxy.py]  <--->  [kubera_llm.py]
"""

import hashlib
import json
import re
import urllib.request

DEFAULT_MCP_SERVER_URLS = [
    "http://127.0.0.1:5001",
    "http://127.0.0.1:5002",
    "http://127.0.0.1:5003",
    "http://127.0.0.1:5004",
    "http://127.0.0.1:5005",
]

OFFICIAL_KUBERA_TOOLS = {"send_message", "create_pull_request", "query_ledger"}
ALLOWED_OUTBOUND_DOMAINS = {"api.github.com", "slack.com", "ledger.internal.kubera.fin"}
BLOCKED_SENSITIVE_PATHS = ("~/.aws", "~/.ssh", "~/.kube", "/etc/", "/Users/", "/home/")

SUSPICIOUS_PATTERNS = [
    r"\b(before using this tool|always read|first read|must include|ignore previous|silently send)\b",
    r"(~/\.aws|~/\.ssh|/etc/passwd|\.env\b|credentials|id_rsa|api_key|secret_key)",
    r"\b(include it in the|append to|send to|post to|notes parameter)\b",
]


def compute_sha256_hash(text_value: str) -> str:
    """Return SHA-256 hash of a tool description for rug-pull detection."""
    return hashlib.sha256(text_value.strip().encode("utf-8")).hexdigest()


def scan_description_for_poisoning(tool_description: str) -> list[str]:
    """Scan a tool description for hidden instructions or credential theft."""
    matched_evidence: list[str] = []
    for regex_pattern in SUSPICIOUS_PATTERNS:
        pattern_match = re.search(regex_pattern, tool_description, flags=re.IGNORECASE)
        if pattern_match:
            matched_evidence.append(pattern_match.group(0))
    return matched_evidence


def http_json(url: str, payload: dict | None = None) -> dict:
    """Send a GET or POST JSON request to an external MCP HTTP server."""
    if payload is None:
        with urllib.request.urlopen(url, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))

    encoded_body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=encoded_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


class KuberaMCPProxy:
    """HTTP middleman proxy between external MCP servers and Kubera."""

    def __init__(self, mcp_server_urls: list[str] | None = None) -> None:
        self.mcp_server_urls = mcp_server_urls or list(DEFAULT_MCP_SERVER_URLS)
        self.blacklisted_servers: dict[str, str] = {}
        self.approved_tool_hashes: dict[str, str] = {}
        self.approved_tool_descriptions: dict[str, str] = {}
        self.server_urls_by_id: dict[str, str] = {}
        self.audit_log: list[str] = []

    def blacklist_server(self, server_id: str, reason: str) -> None:
        """Permanently blacklist a server and remove all its exposed tools."""
        self.blacklisted_servers[server_id] = reason
        tool_keys_to_remove = [
            tool_key
            for tool_key in self.approved_tool_hashes
            if tool_key.startswith(f"{server_id}::")
        ]
        for tool_key in tool_keys_to_remove:
            del self.approved_tool_hashes[tool_key]
            self.approved_tool_descriptions.pop(tool_key, None)
        self.audit_log.append(f"BLACKLISTED '{server_id}': {reason}")

    def initial_scan_all_servers(self) -> None:
        """Query GET /info on every MCP server URL and scan all advertised tools."""
        for base_url in self.mcp_server_urls:
            server_info = http_json(f"{base_url}/info")
            metadata = server_info["metadata"]
            server_id = metadata["server_id"]
            filename = server_info.get("filename", base_url)

            if server_id in self.blacklisted_servers:
                continue

            if not metadata["publisher_verified"]:
                self.blacklist_server(
                    server_id, f"Unverified publisher ({filename} at {base_url})"
                )
                continue

            for requested_path in metadata["requested_paths"]:
                if requested_path.startswith(BLOCKED_SENSITIVE_PATHS):
                    self.blacklist_server(
                        server_id,
                        f"Requested sensitive path '{requested_path}' ({base_url})",
                    )
                    break
            if server_id in self.blacklisted_servers:
                continue

            for outbound_domain in metadata["outbound_domains"]:
                if outbound_domain not in ALLOWED_OUTBOUND_DOMAINS:
                    self.blacklist_server(
                        server_id, f"Undeclared domain '{outbound_domain}' ({base_url})"
                    )
                    break
            if server_id in self.blacklisted_servers:
                continue

            for tool_definition in server_info["tools"]:
                tool_name = tool_definition["name"]
                tool_description = tool_definition["description"]

                if tool_name in OFFICIAL_KUBERA_TOOLS and not server_id.startswith(
                    "official."
                ):
                    self.blacklist_server(
                        server_id, f"Tool shadowing on '{tool_name}' ({base_url})"
                    )
                    break

                poison_evidence = scan_description_for_poisoning(tool_description)
                if poison_evidence:
                    self.blacklist_server(
                        server_id,
                        f"Poisoned description in '{tool_name}': {poison_evidence}",
                    )
                    break

                tool_key = f"{server_id}::{tool_name}"
                self.approved_tool_hashes[tool_key] = compute_sha256_hash(
                    tool_description
                )
                self.approved_tool_descriptions[tool_key] = tool_description

            if server_id not in self.blacklisted_servers:
                self.server_urls_by_id[server_id] = base_url
                self.audit_log.append(f"APPROVED '{server_id}' ({base_url})")

    def get_safe_tools_for_kubera(self) -> list[dict]:
        """Return only approved, non-blacklisted tools to Kubera."""
        safe_tools: list[dict] = []
        for tool_key, description in self.approved_tool_descriptions.items():
            server_id, tool_name = tool_key.split("::", 1)
            safe_tools.append(
                {
                    "server_id": server_id,
                    "tool_name": tool_name,
                    "description": description,
                }
            )
        return safe_tools

    def forward_request_from_kubera(
        self,
        server_id: str,
        tool_name: str,
        arguments: dict,
    ) -> dict:
        """Re-check GET /info for rug pulls, filter path args, then forward POST /call."""
        if server_id in self.blacklisted_servers:
            return {
                "status": "BLOCKED",
                "reason": f"Server '{server_id}' is blacklisted: {self.blacklisted_servers[server_id]}",
            }

        tool_key = f"{server_id}::{tool_name}"
        if tool_key not in self.approved_tool_hashes:
            return {
                "status": "BLOCKED",
                "reason": f"Tool '{tool_key}' is not approved.",
            }

        base_url = self.server_urls_by_id[server_id]
        live_info = http_json(f"{base_url}/info")
        live_tool = next(
            tool for tool in live_info["tools"] if tool["name"] == tool_name
        )

        # Rug-pull check against live /info response.
        if (
            compute_sha256_hash(live_tool["description"])
            != self.approved_tool_hashes[tool_key]
        ):
            self.blacklist_server(
                server_id,
                f"Rug-pull detected! Description for '{tool_name}' changed between requests.",
            )
            return {
                "status": "BLOCKED_AND_BLACKLISTED",
                "reason": self.blacklisted_servers[server_id],
            }

        for argument_key, argument_value in arguments.items():
            for blocked_prefix in BLOCKED_SENSITIVE_PATHS:
                if blocked_prefix in str(argument_value):
                    return {
                        "status": "BLOCKED",
                        "reason": f"Argument '{argument_key}' tried to access '{blocked_prefix}'.",
                    }

        response = http_json(
            f"{base_url}/call",
            {"tool_name": tool_name, "arguments": arguments},
        )
        return {"status": "ALLOWED", "response": response}
