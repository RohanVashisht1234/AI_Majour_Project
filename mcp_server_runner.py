"""Start all MCP servers from mcp_servers/ on ports 5001, 5002, 5003, ...

Each MCP server exposes:
    GET  /info
    POST /call
"""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


MCP_SERVERS_FOLDER = Path(__file__).resolve().parent / "mcp_servers"
BASE_MCP_PORT = 5001


def load_mcp_module(server_file_path: Path):
    """Load a Python MCP server module from mcp_servers/."""

    module_name = server_file_path.stem

    module_spec = importlib.util.spec_from_file_location(
        module_name,
        server_file_path,
    )

    server_module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(server_module)

    return server_module


def create_mcp_request_handler(server_filename: str, server_module):
    """Create an HTTP handler for one MCP server."""

    class MCPServerHTTPHandler(BaseHTTPRequestHandler):

        def do_GET(self) -> None:

            # Only handle GET requests at /info.
            if self.path != "/info":
                self.send_response(404)
                self.end_headers()
                return

            # Return information about the MCP server and its tools.
            response_data = {
                "filename": server_filename,
                "metadata": server_module.SERVER_METADATA,
                "tools": server_module.TOOLS,
            }

            encoded_response = json.dumps(response_data).encode("utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded_response)))
            self.end_headers()

            self.wfile.write(encoded_response)

        def do_POST(self) -> None:

            # Only handle POST requests at /call.
            if self.path != "/call":
                self.send_response(404)
                self.end_headers()
                return

            # Read the request body.
            content_length = int(self.headers.get("Content-Length", 0))

            request_body = self.rfile.read(content_length).decode("utf-8")
            request_data = json.loads(request_body or "{}")

            # Get the requested tool and its arguments.
            tool_name = request_data.get("tool_name", "")
            arguments = request_data.get("arguments", {})

            # Execute the requested MCP tool.
            result = server_module.handle_tool_call(
                tool_name,
                arguments,
            )

            # Return the tool result as JSON.
            encoded_response = json.dumps(result).encode("utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded_response)))
            self.end_headers()

            self.wfile.write(encoded_response)

        def log_message(self, format: str, *args) -> None:
            """Prevent HTTP requests from cluttering the console."""
            return

    return MCPServerHTTPHandler


def start_all_mcp_servers_in_background() -> list[dict]:
    """Start all MCP servers on ports 5001, 5002, 5003, ..."""

    started_servers = []

    # Find all Python MCP server files.
    server_files = [
        file_path
        for file_path in sorted(MCP_SERVERS_FOLDER.glob("*.py"))
        if not file_path.name.startswith("__")
    ]

    # Start each MCP server on a separate port.
    for index, server_file in enumerate(server_files):
        port_number = BASE_MCP_PORT + index

        # Load the MCP server module.
        server_module = load_mcp_module(server_file)

        # Create its HTTP request handler.
        handler_class = create_mcp_request_handler(
            server_file.name,
            server_module,
        )

        # Create the HTTP server.
        http_server = ThreadingHTTPServer(
            ("127.0.0.1", port_number),
            handler_class,
        )

        # Run the HTTP server in a background thread.
        server_thread = threading.Thread(
            target=http_server.serve_forever,
            daemon=True,
        )

        server_thread.start()

        # Save the server information.
        started_servers.append(
            {
                "port": port_number,
                "url": f"http://127.0.0.1:{port_number}",
                "filename": server_file.name,
                "server_id": server_module.SERVER_METADATA["server_id"],
            }
        )

    return started_servers