"""Exercise cold imports without inheriting pytest's module cache."""

import json
import subprocess
import sys

import pytest


def test_legacy_dsl_import_first():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from py3plex.dsl_legacy import execute_query; "
            "from py3plex import dsl; assert dsl.execute_query is execute_query",
        ],
        check=True,
        timeout=60,
    )


@pytest.mark.skipif(sys.version_info < (3, 10), reason="MCP requires Python 3.10+")
def test_mcp_server_stdio_initialization():
    pytest.importorskip("mcp")
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "startup-test", "version": "1"},
        },
    }
    process = subprocess.run(
        [sys.executable, "-m", "py3plex_mcp.server"],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert process.returncode == 0, process.stderr
    response = json.loads(process.stdout)
    assert response["id"] == request["id"]
    assert response["result"]["serverInfo"]["name"] == "py3plex-mcp"
