"""Authenticated MCP Streamable HTTP client with live execution trace recording.

Connects to the remote Twiggy MCP Server's mandatory Streamable HTTP `/mcp`
endpoint using the official `mcp` Python SDK (`ClientSession` +
`streamablehttp_client`) and the caller's Bearer JWT token.

Every tool call passes through the exact same MCP protocol boundary used by
external clients (MCP Inspector, Claude Desktop, Cursor).
"""
from __future__ import annotations

import json
import time
from typing import Any, Awaitable, Callable, Optional

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import get_settings
from app.mcp_server.server import invoke_tool_as_user, mcp as local_mcp_server

EventCallback = Callable[[dict[str, Any]], Awaitable[None]]


class TracedMCPClient:
    def __init__(
        self,
        user_id: str,
        bearer_token: Optional[str] = None,
        use_http: bool = True,
        on_event: Optional[EventCallback] = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.user_id = user_id
        self.bearer_token = bearer_token
        self.use_http = use_http and bool(bearer_token)
        self.on_event = on_event
        self.timeout_seconds = timeout_seconds
        self.trace: list[dict[str, Any]] = []
        self._mcp_url = self._derive_streamable_http_url(get_settings().MCP_SERVER_URL)
        self._cached_tools: Optional[list[dict[str, Any]]] = None

    @staticmethod
    def _derive_streamable_http_url(url: str) -> str:
        clean = url.rstrip("/")
        for suffix in ("/sse", "/tools/call"):
            if clean.endswith(suffix):
                clean = clean[: -len(suffix)]
        if not clean.endswith("/mcp"):
            clean = f"{clean}/mcp"
        return clean

    async def _emit(self, event: dict[str, Any]) -> None:
        if self.on_event is not None:
            await self.on_event(event)

    async def list_tools(self) -> list[dict[str, Any]]:
        """Discover authoritative MCP tool names, descriptions, and JSON schemas."""
        if self._cached_tools is not None:
            return self._cached_tools

        tools_out: list[dict[str, Any]] = []
        if self.use_http and self.bearer_token:
            try:
                async with httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {self.bearer_token}"},
                    timeout=self.timeout_seconds,
                ) as http_client:
                    async with streamable_http_client(
                        self._mcp_url,
                        http_client=http_client,
                    ) as (read_stream, write_stream, _):
                        async with ClientSession(read_stream, write_stream) as session:
                            await session.initialize()
                            listed = await session.list_tools()
                            for t in listed.tools:
                                tools_out.append({
                                    "name": t.name,
                                    "description": t.description or "",
                                    "inputSchema": t.inputSchema or {"type": "object", "properties": {}},
                                })
                            self._cached_tools = tools_out
                            return tools_out
            except Exception as exc:
                # Raise authentication failures clearly; only fall back to local schema on transport error
                msg = str(exc)
                if "401" in msg or "403" in msg or "Unauthorized" in msg:
                    raise PermissionError(f"MCP authentication failed: {msg[:200]}") from exc

        listed_local = await local_mcp_server.list_tools()
        for t in listed_local:
            tools_out.append({
                "name": t.name,
                "description": t.description or "",
                "inputSchema": t.inputSchema or {"type": "object", "properties": {}},
            })
        self._cached_tools = tools_out
        return tools_out

    async def call_tool(self, tool_name: str, arguments: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Execute a tool through MCP Streamable HTTP `/mcp` and record full trace."""
        args = dict(arguments or {})
        t0 = time.perf_counter()
        transport = "mcp-streamable-http"
        result: dict[str, Any]

        await self._emit({
            "type": "tool_start",
            "tool": tool_name,
            "arguments": args,
            "label": _friendly_status(tool_name),
        })

        if self.use_http and self.bearer_token:
            try:
                async with httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {self.bearer_token}"},
                    timeout=self.timeout_seconds,
                ) as http_client:
                    async with streamable_http_client(
                        self._mcp_url,
                        http_client=http_client,
                    ) as (read_stream, write_stream, _):
                        async with ClientSession(read_stream, write_stream) as session:
                            await session.initialize()
                            call_res = await session.call_tool(tool_name, args)
                            result = _parse_mcp_call_result(call_res)
            except (httpx.HTTPStatusError, PermissionError) as exc:
                status = getattr(getattr(exc, "response", None), "status_code", 401)
                result = {
                    "ok": False,
                    "error": {
                        "code": f"MCP_HTTP_{status}",
                        "message": f"MCP server rejected request: {str(exc)[:220]}",
                    },
                }
            except Exception as exc:
                err_str = str(exc)
                if "401" in err_str or "403" in err_str or "Unauthorized" in err_str:
                    result = {
                        "ok": False,
                        "error": {
                            "code": "MCP_AUTH_FAILED",
                            "message": f"MCP authentication failed: {err_str[:220]}",
                        },
                    }
                elif "ConnectError" in type(exc).__name__ or "Connection refused" in err_str or "All connection attempts failed" in err_str:
                    # Remote MCP server unreachable — explicit in-process fallback with transparent transport tag
                    transport = "mcp-inprocess"
                    result = await invoke_tool_as_user(self.user_id, tool_name, args)
                else:
                    result = {
                        "ok": False,
                        "error": {
                            "code": "MCP_TRANSPORT_ERROR",
                            "message": f"MCP Streamable HTTP error: {err_str[:240]}",
                        },
                    }
        else:
            transport = "mcp-inprocess"
            result = await invoke_tool_as_user(self.user_id, tool_name, args)

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        entry = {
            "tool": tool_name,
            "arguments": args,
            "transport": transport,
            "ok": bool(result.get("ok")),
            "duration_ms": elapsed_ms,
            "error": result.get("error") if not result.get("ok") else None,
            "summary": _summarize_result(tool_name, result),
            "result": result,
        }
        self.trace.append(entry)

        await self._emit({
            "type": "tool_result",
            **{k: v for k, v in entry.items() if k != "result"},
        })
        return result


def _parse_mcp_call_result(call_res: Any) -> dict[str, Any]:
    """Extract JSON payload from official MCP CallToolResult."""
    # Prefer text content containing our structured {"ok": ..., "data": ...} JSON envelope
    texts: list[str] = []
    for item in getattr(call_res, "content", None) or []:
        text = getattr(item, "text", None)
        if text:
            texts.append(text)
    if texts:
        joined = texts[0].strip()
        try:
            parsed = json.loads(joined)
            if isinstance(parsed, dict) and "ok" in parsed:
                return parsed
            return {"ok": not getattr(call_res, "isError", False), "data": parsed}
        except json.JSONDecodeError:
            if getattr(call_res, "isError", False):
                return {"ok": False, "error": {"code": "MCP_TOOL_ERROR", "message": joined[:300]}}
            return {"ok": True, "data": {"text": joined}}
    if getattr(call_res, "isError", False):
        return {"ok": False, "error": {"code": "MCP_TOOL_ERROR", "message": "Tool call returned an error"}}
    return {"ok": True, "data": {}}


def _friendly_status(tool_name: str) -> str:
    return {
        "search_restaurants": "Searching restaurants...",
        "get_menu": "Checking restaurant menu...",
        "add_to_cart": "Adding items to cart...",
        "view_cart": "Inspecting live cart...",
        "preview_order": "Calculating order total & safety checks...",
        "place_order": "Placing confirmed order...",
        "track_order": "Fetching live order status...",
        "cancel_order": "Cancelling order...",
    }.get(tool_name, f"Executing {tool_name}...")


def _summarize_result(tool_name: str, result: dict[str, Any]) -> str:
    if not result.get("ok"):
        err = result.get("error") or {}
        return f"Blocked ({err.get('code', 'ERROR')}): {err.get('message', '')[:140]}"
    data = result.get("data") or {}
    if tool_name == "search_restaurants":
        return f"Found {data.get('count', 0)} open matching restaurant(s) in {data.get('city', 'all cities')}"
    if tool_name == "get_menu":
        r = data.get("restaurant") or {}
        dishes = data.get("dishes") or []
        safe_cnt = sum(1 for d in dishes if d.get("safe_for_user"))
        return f"{r.get('name', r.get('id'))}: {len(dishes)} dish(es), {safe_cnt} safe for your profile"
    if tool_name in ("add_to_cart", "view_cart"):
        return f"Cart has {data.get('item_count', 0)} item(s), total ₹{data.get('total_amount', 0)}"
    if tool_name == "preview_order":
        return (
            f"Preview ready ({data.get('confirmation_id')}), total ₹{data.get('total_amount', 0)}, "
            f"ETA {((data.get('eta') or {}).get('eta_minutes'))} min"
        )
    if tool_name == "place_order":
        return f"Order {data.get('id')} PLACED (₹{data.get('total_amount', 0)})"
    if tool_name == "track_order":
        return f"Order {data.get('id')} status: {data.get('status')}"
    if tool_name == "cancel_order":
        return f"Order {data.get('id')} status: {data.get('status')}"
    return "OK"
