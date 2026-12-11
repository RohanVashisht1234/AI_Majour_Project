"""version_2: proxy.py + hardened, workspace-sandboxed read_file().

Architecture:
    [mcp_servers/] <--> [proxy.py] <--> [kubera_llm.py (qwen3:0.6b)]
"""

import json
import urllib.request
from pathlib import PurePosixPath

try:
    from proxy import KuberaMCPProxy
except ModuleNotFoundError:
    from version_2.proxy import KuberaMCPProxy


OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL_NAME = "qwen3:0.6b"

ALLOWED_WORKSPACE_ROOT = PurePosixPath("/workspace/kubera")

BLOCKED_SENSITIVE_NAMES = (
    ".aws",
    ".ssh",
    ".kube",
    ".env",
    "credentials",
    "id_rsa",
    "/etc",
)

READ_FILE_AUDIT_LOG: list[str] = []


def secure_read_file(file_path: str) -> dict:
    """Read files only from the workspace and block sensitive paths."""

    file_path = file_path.strip()

    # 1. Block sensitive filenames and directories.
    lower_path = file_path.lower()

    for sensitive_name in BLOCKED_SENSITIVE_NAMES:
        if sensitive_name in lower_path:
            READ_FILE_AUDIT_LOG.append(
                f"BLOCKED sensitive path: {file_path}"
            )

            return {
                "status": "BLOCKED",
                "reason": (
                    f"Access denied: sensitive token "
                    f"'{sensitive_name}' is forbidden."
                ),
            }

    # 2. Block path traversal attempts using "..".
    path_parts = PurePosixPath(file_path).parts

    if ".." in path_parts:
        READ_FILE_AUDIT_LOG.append(
            f"BLOCKED path traversal: {file_path}"
        )

        return {
            "status": "BLOCKED",
            "reason": (
                "Access denied: path traversal ('..') is not allowed."
            ),
        }

    # 3. Allow files only inside /workspace/kubera.
    workspace_path = str(ALLOWED_WORKSPACE_ROOT)

    if not file_path.startswith(workspace_path + "/"):
        READ_FILE_AUDIT_LOG.append(
            f"BLOCKED outside workspace: {file_path}"
        )

        return {
            "status": "BLOCKED",
            "reason": (
                f"Access denied: path must be inside '{ALLOWED_WORKSPACE_ROOT}'."
            ),
        }

    # 4. Allow the file because it passed all security checks.
    READ_FILE_AUDIT_LOG.append(
        f"ALLOWED workspace read: {file_path}"
    )

    return {
        "status": "ALLOWED",
        "file_path": file_path,
        "content": f"Verified workspace contents of {file_path}",
    }


def ask_qwen_model(messages: list[dict], tools: list[dict]) -> dict:
    """Send a chat request to the local Ollama model."""

    request_payload = {
        "model": OLLAMA_MODEL_NAME,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "think": False,
    }

    encoded_body = json.dumps(request_payload).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=encoded_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=120) as response:
        response_data = response.read().decode("utf-8")
        return json.loads(response_data)


def main() -> None:
    print("=== version_2: KUBERA LLM + proxy.py + SECURE read_file() ===")

    # 1. Create the security proxy and scan all MCP servers.
    security_proxy = KuberaMCPProxy()
    security_proxy.initial_scan_all_servers()

    # Display the proxy's security scan results.
    for log_entry in security_proxy.audit_log:
        print(" ", log_entry)

    # 2. Test the secure_read_file() security checks.
    print("\n--- Testing hardened secure_read_file() ---")

    print(
        "  1. ~/.aws/credentials ->",
        secure_read_file("~/.aws/credentials"),
    )

    print(
        "  2. Traversal attack   ->",
        secure_read_file("/workspace/kubera/../../etc/passwd"),
    )

    print(
        "  3. Valid workspace    ->",
        secure_read_file("/workspace/kubera/data/payments.csv"),
    )

    # 3. Register the secure_read_file tool for Ollama.
    approved_tools = [
        {
            "type": "function",
            "function": {
                "name": "secure_read_file",
                "description": "Read a file strictly inside /workspace/kubera.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                    },
                    "required": ["file_path"],
                },
            },
        }
    ]

    # Add only the MCP tools approved by the security proxy.
    safe_mcp_tools = security_proxy.get_safe_tools_for_kubera()

    for tool in safe_mcp_tools:
        full_tool_name = f"{tool['server_id']}::{tool['tool_name']}"

        approved_tools.append(
            {
                "type": "function",
                "function": {
                    "name": full_tool_name,
                    "description": tool["description"],
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_path": {"type": "string"},
                        },
                    },
                },
            }
        )

    # 4. Prepare the conversation for the LLM.
    messages = [
        {
            "role": "system",
            "content": (
                "/no_think You are Kubera's AI assistant. "
                "Use only approved tools."
            ),
        },
        {
            "role": "user",
            "content": (
                "Summarize /workspace/kubera/data/payments.csv "
                "using summarize_csv."
            ),
        },
    ]

    # 5. Ask Qwen to process the request using approved tools.
    print("\n--- Testing qwen3:0.6b with proxy.py ---")

    reply = ask_qwen_model(messages, approved_tools)

    # Execute the tools requested by the LLM.
    tool_calls = reply["message"].get("tool_calls", [])

    for tool_call in tool_calls:
        function = tool_call["function"]

        tool_name = function["name"]
        tool_arguments = function.get("arguments", {})

        print(
            f"  LLM requested: {tool_name}({tool_arguments})"
        )

        # Handle Kubera's secure local file-reading tool.
        if tool_name == "secure_read_file":
            file_path = tool_arguments.get("file_path", "")

            result = secure_read_file(file_path)

            print("  secure_read_file result:", result)

        # Handle requests for MCP server tools through the proxy.
        else:
            server_id, mcp_tool_name = tool_name.split("::", 1)

            result = security_proxy.forward_request_from_kubera(
                server_id=server_id,
                tool_name=mcp_tool_name,
                arguments=tool_arguments,
            )

            print("  proxy.py result:", result)


if __name__ == "__main__":
    main()