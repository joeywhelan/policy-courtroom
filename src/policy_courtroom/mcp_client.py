"""Start the MCP server and the ngrok tunnel, and call the tools the way Netomi does.

Settings come from .env: MCP_PORT, MCP_AUTH_TOKEN (the bearer token) and NGROK_DOMAIN.
The MCP client is async, so the notebook awaits list_tools() and call_tool().
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import httpx2
from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

load_dotenv()

LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
LOG_FILE = LOG_DIR / "tool_calls.jsonl"


def local_url() -> str:
    """The MCP server's address on this machine."""
    return f"http://127.0.0.1:{os.environ['MCP_PORT']}/mcp"


def public_url() -> str:
    """The URL to paste into Netomi. Fixed, so Netomi's configuration never changes."""
    return f"https://{os.environ['NGROK_DOMAIN']}/mcp"


def start_server(dsn: str) -> subprocess.Popen:
    """Start the MCP server in the background, logging every tool call to logs/.

    It empties logs/ first, so each run of the notebook starts fresh: Section 12 then shows only
    rungs run this time, never results left over from an earlier run.
    """
    shutil.rmtree(LOG_DIR, ignore_errors=True)
    LOG_DIR.mkdir()
    env = {**os.environ, "POLICY_COURTROOM_DSN": dsn, "POLICY_COURTROOM_LOG": str(LOG_FILE)}
    with open(LOG_DIR / "mcp_server.log", "a", encoding="utf-8") as server_log:
        process = subprocess.Popen(  # pylint: disable=consider-using-with
            [sys.executable, "-m", "policy_courtroom.mcp_server"],
            env=env, stdout=subprocess.DEVNULL, stderr=server_log,
            # Its own session: interrupting a notebook cell stops the kernel's whole process
            # group, which would otherwise stop the server mid-conversation.
            start_new_session=True)
    wait_until(lambda: httpx.get(local_url(), timeout=1), what="the MCP server")
    return process


def start_tunnel() -> subprocess.Popen:
    """Publish the server at https://NGROK_DOMAIN/mcp.

    Needs ngrok logged in (`ngrok config add-authtoken ...`). --host-header=rewrite makes
    requests look local, so the server's DNS-rebinding protection stays on.
    """
    process = subprocess.Popen(  # pylint: disable=consider-using-with
        ["ngrok", "http", os.environ["MCP_PORT"], "--url", f"https://{os.environ['NGROK_DOMAIN']}",
         "--host-header=rewrite", "--log=false"],
        stdout=subprocess.DEVNULL, start_new_session=True)
    wait_until(lambda: httpx.get("http://127.0.0.1:4040/api/endpoints", timeout=1)
               .json()["endpoints"][0], what="the ngrok tunnel")
    return process


def stop(*processes: subprocess.Popen) -> None:
    """Stop background processes (the MCP server, ngrok) and wait for them to exit."""
    for process in processes:
        process.terminate()
        process.wait(timeout=10)


def connect(url: str) -> Client:
    """An MCP client that sends the bearer token with every request, as Netomi does."""
    headers = {"Authorization": f"Bearer {os.environ['MCP_AUTH_TOKEN']}"}
    return Client(streamable_http_client(url, http_client=httpx2.AsyncClient(headers=headers)))


async def list_tools(url: str) -> list[dict]:
    """The tools the server offers, with their descriptions."""
    async with connect(url) as client:
        result = await client.list_tools()
    return [{"name": t.name, "description": t.description} for t in result.tools]


async def call_tool(url: str, name: str, **arguments) -> dict:
    """Call one tool and return its result."""
    async with connect(url) as client:
        result = await client.call_tool(name, arguments)
    if result.is_error:
        raise RuntimeError(result.content[0].text)
    return result.structured_content


def wait_until(attempt, what: str, seconds: float = 20):
    """Retry until `attempt` returns without raising. Returns its result."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return attempt()
        except (httpx.HTTPError, KeyError, IndexError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"Timed out waiting for {what}.") from None
            time.sleep(0.25)
