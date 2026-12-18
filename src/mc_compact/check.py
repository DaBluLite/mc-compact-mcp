"""Non-writing health probe for the container's loopback endpoint."""

from pathlib import Path

import httpx


def main():
    key = Path("/run/mc/key").read_text().strip()
    url = "http://127.0.0.1:8000/mcp"
    with httpx.Client(timeout=4, trust_env=False) as client:
        if client.get(url).status_code != 401:
            raise SystemExit("Expected anonymous requests to be rejected")
        result = client.post(
            url,
            headers={
                "Authorization": f"Bearer {key}",
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        result.raise_for_status()
        tools = result.json()["result"]["tools"]
        if {tool["name"] for tool in tools} != {"create_recipe", "publish_private"}:
            raise SystemExit("Unexpected MCP tool list")


if __name__ == "__main__":
    main()
