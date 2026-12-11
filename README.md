# Kubera Fintech: MCP Security Architecture

```text
[ mcp_servers/ (:5001-:5005) ]  <--->  [ proxy.py ]  <--->  [ app.py (:5000) + kubera_llm.py (Ollama) ]
```

## Project Structure

- `mcp_servers/`: Shared external MCP servers (clean and infected) + `mcp_servers/README.md`.
- `mcp_server_runner.py`: Runs each server in `mcp_servers/` on its own HTTP port (`5001` to `5005`).
- `app.py`: Web UI on `http://127.0.0.1:5000` with a dropdown to test `initial_codebase`, `version_1`, and `version_2` using `qwen3:0.6b` or `qwen3:4b`.
- `initial_codebase/`: Direct LLM to MCP server connection (`kubera_llm.py`, no proxy, basic `read_file`).
- `version_1/`: Added `proxy.py` in the middle (`kubera_llm.py` + `proxy.py`, basic `read_file`).
- `version_2/`: Added `proxy.py` + hardened `secure_read_file()` (`kubera_llm.py` + `proxy.py`).
- `lld.excalidraw`: Complete Low-Level Design diagram.

## How to Run

Start the web UI + all 5 HTTP MCP servers:

```bash
uv run --offline python app.py
```

Then open `http://127.0.0.1:5000` in your browser.
