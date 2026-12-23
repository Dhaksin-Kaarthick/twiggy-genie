"""Tests for MCP Streamable HTTP Host/Origin validation (DNS rebinding protection)."""
from __future__ import annotations

import json
import subprocess
import sys
import uuid
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import Settings
from app.database import AsyncSessionLocal
from app.mcp_server.server import (
    TOOL_REGISTRY,
    app as mcp_app,
    build_transport_security_settings,
    mcp,
)
from app.models import User, UserProfile
from app.security import create_access_token

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROD_MCP_HOST = "twiggy-genie-5nsi.onrender.com"
EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_init_payload() -> dict:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "host-validation-test", "version": "1.0.0"},
        },
    }


def test_default_transport_security_settings():
    ts = build_transport_security_settings(Settings(_env_file=None))
    assert ts.enable_dns_rebinding_protection is True
    assert PROD_MCP_HOST in ts.allowed_hosts
    assert "127.0.0.1:*" in ts.allowed_hosts
    assert "localhost:*" in ts.allowed_hosts
    assert "[::1]:*" in ts.allowed_hosts
    assert "http://127.0.0.1:*" in ts.allowed_origins
    assert "http://localhost:*" in ts.allowed_origins
    assert "http://[::1]:*" in ts.allowed_origins
    assert f"https://{PROD_MCP_HOST}" in ts.allowed_origins
    assert "https://twiggy-genie-gamma-ten.vercel.app" in ts.allowed_origins
    assert mcp.settings.transport_security is not None
    assert mcp.settings.transport_security.enable_dns_rebinding_protection is True


def test_custom_env_host_and_origin_settings_and_fail_closed():
    custom = Settings(
        _env_file=None,
        MCP_ALLOWED_HOSTS=" custom.example.com , localhost:*, custom.example.com , ",
        MCP_ALLOWED_ORIGINS=" https://app.example.com , http://localhost:* , ",
    )
    ts = build_transport_security_settings(custom)
    assert ts.enable_dns_rebinding_protection is True
    assert ts.allowed_hosts == ["custom.example.com", "localhost:*"]
    assert ts.allowed_origins == ["https://app.example.com", "http://localhost:*"]

    empty = Settings(_env_file=None, MCP_ALLOWED_HOSTS="   ", MCP_ALLOWED_ORIGINS="")
    ts_empty = build_transport_security_settings(empty)
    assert ts_empty.enable_dns_rebinding_protection is True
    assert ts_empty.allowed_hosts == []
    assert ts_empty.allowed_origins == []


@pytest.mark.asyncio
async def test_mcp_streamable_http_host_origin_and_tools():
    uid = str(uuid.uuid4())
    email = f"mcp-host-{uid[:8]}@twiggygenie.eval"
    token, _ = create_access_token(uid, email, is_eval=True)
    base_headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    async with AsyncSessionLocal() as db:
        user = User(
            id=uid,
            email=email,
            full_name="MCP Host Test User",
            password_hash="not-used-for-jwt",
            is_eval=True,
        )
        profile = UserProfile(
            user_id=uid,
            diet="veg",
            allergens=[],
            preferred_city="Bengaluru",
            default_budget=1000,
        )
        db.add_all([user, profile])
        await db.commit()

    try:
        transport = httpx.ASGITransport(app=mcp_app)
        async with mcp_app.router.lifespan_context(mcp_app):
            async with httpx.AsyncClient(transport=transport, base_url=f"https://{PROD_MCP_HOST}") as client:
                # 1. Unauthenticated request still rejected with 401
                r_unauth = await client.post(
                    "/mcp",
                    headers={"Host": PROD_MCP_HOST, "Content-Type": "application/json"},
                    json=_mcp_init_payload(),
                )
                assert r_unauth.status_code == 401

                # 2. Public Render Host succeeds
                r_prod = await client.post(
                    "/mcp",
                    headers={**base_headers, "Host": PROD_MCP_HOST},
                    json=_mcp_init_payload(),
                )
                assert r_prod.status_code == 200, r_prod.text
                assert r_prod.json()["result"]["serverInfo"]["name"] == "Twiggy Genie MCP Server"

                # 3. Localhost / development Hosts remain allowed
                for dev_host in ("127.0.0.1:8001", "localhost:8001", "[::1]:8001"):
                    r_dev = await client.post(
                        "/mcp",
                        headers={**base_headers, "Host": dev_host},
                        json=_mcp_init_payload(),
                    )
                    assert r_dev.status_code == 200, f"{dev_host} failed: {r_dev.status_code} {r_dev.text}"

                # 4. Unapproved Host is still rejected with HTTP 421
                for bad_host in ("evil.example.com", f"evil-{PROD_MCP_HOST}", f"{PROD_MCP_HOST}.evil.com"):
                    r_bad = await client.post(
                        "/mcp",
                        headers={**base_headers, "Host": bad_host},
                        json=_mcp_init_payload(),
                    )
                    assert r_bad.status_code == 421, f"{bad_host} unexpectedly got {r_bad.status_code}"
                    assert "Invalid Host header" in r_bad.text

                # 5. Approved Origins succeed; unapproved Origin rejected with HTTP 403
                for ok_origin in (
                    f"https://{PROD_MCP_HOST}",
                    "https://twiggy-genie-gamma-ten.vercel.app",
                    "http://localhost:5173",
                ):
                    r_ok_orig = await client.post(
                        "/mcp",
                        headers={**base_headers, "Host": PROD_MCP_HOST, "Origin": ok_origin},
                        json=_mcp_init_payload(),
                    )
                    assert r_ok_orig.status_code == 200, f"{ok_origin} failed: {r_ok_orig.status_code} {r_ok_orig.text}"

                r_bad_orig = await client.post(
                    "/mcp",
                    headers={**base_headers, "Host": PROD_MCP_HOST, "Origin": "https://evil.example.com"},
                    json=_mcp_init_payload(),
                )
                assert r_bad_orig.status_code == 403
                assert "Invalid Origin header" in r_bad_orig.text

            # 6. Official MCP SDK Streamable HTTP ClientSession with production Host header
            sdk_http = httpx.AsyncClient(
                transport=transport,
                base_url=f"https://{PROD_MCP_HOST}",
                headers={"Authorization": f"Bearer {token}", "Host": PROD_MCP_HOST},
            )
            async with streamable_http_client(f"https://{PROD_MCP_HOST}/mcp", http_client=sdk_http) as (
                read_stream,
                write_stream,
                _,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    init = await session.initialize()
                    assert init.serverInfo.name == "Twiggy Genie MCP Server"

                    tools_resp = await session.list_tools()
                    names = {t.name for t in tools_resp.tools}
                    assert names == EXPECTED_TOOLS
                    assert set(TOOL_REGISTRY.keys()) == EXPECTED_TOOLS
                    for tool in tools_resp.tools:
                        props = (tool.inputSchema or {}).get("properties", {})
                        assert "user_id" not in props, f"{tool.name} must not accept user_id"

                    call_resp = await session.call_tool(
                        "search_restaurants",
                        arguments={"city": "Bengaluru", "limit": 2},
                    )
                    payload = json.loads(call_resp.content[0].text)
                    assert payload["ok"] is True
                    assert len(payload["data"]["restaurants"]) >= 1
    finally:
        async with AsyncSessionLocal() as db:
            row = await db.get(User, uid)
            if row is not None:
                await db.delete(row)
                await db.commit()


def test_mcp_host_env_override_subprocess():
    script = """
import json, os
os.environ["MCP_ALLOWED_HOSTS"] = "staging-mcp.example.com,127.0.0.1:*"
os.environ["MCP_ALLOWED_ORIGINS"] = "https://staging-ui.example.com"
from app.mcp_server.server import mcp
ts = mcp.settings.transport_security
print(json.dumps({
    "enabled": ts.enable_dns_rebinding_protection,
    "hosts": ts.allowed_hosts,
    "origins": ts.allowed_origins,
}))
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout.strip())
    assert data["enabled"] is True
    assert data["hosts"] == ["staging-mcp.example.com", "127.0.0.1:*"]
    assert data["origins"] == ["https://staging-ui.example.com"]
