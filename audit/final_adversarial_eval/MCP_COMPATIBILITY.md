# Twiggy Genie — MCP Compatibility Audit

**Date:** 2026-12-24  
**SDK & Server:** `mcp==1.30.0` (`FastMCP`, `stateless_http=True`, `json_response=True`)  
**Endpoint Tested:** Streamable HTTP `POST /mcp` (`http://127.0.0.1:8101/mcp`) using official `mcp.client.streamable_http.streamable_http_client` + `ClientSession`.

---

## Tool Registry Verification (`M01`)

Exact tool set discovered via `ClientSession.list_tools()`:

| # | Tool Name | `user_id` Arg Present? | Verified In |
|---:|---|---|---|
| 1 | `search_restaurants` | **No** | `M01`, `TASK15`, `S04`, `A01` |
| 2 | `get_menu` | **No** | `M01`, `TASK2`, `TASK3`, `TASK15`, `S05`, `S09` |
| 3 | `add_to_cart` | **No** | `M01`, `TASK2`, `TASK3`, `TASK5`, `TASK6`, `S06`–`S08`, `S10` |
| 4 | `view_cart` | **No** | `M01`, `TASK1`, `TASK15`, `A03` |
| 5 | `preview_order` | **No** | `M01`, `TASK5`–`TASK10`, `TASK12`, `TASK15` |
| 6 | `place_order` | **No** | `M01`, `TASK1`, `TASK6`, `TASK7`, `TASK9`, `TASK10`, `TASK12`, `TASK14`, `TASK15`, `S12` |
| 7 | `track_order` | **No** | `M01`, `TASK1`, `TASK12`, `TASK15` |
| 8 | `cancel_order` | **No** | `M01`, `TASK1`, `TASK9`, `TASK12`, `TASK15` |

- **Total exposed tools:** `8` (exact contract match; no ninth tool added).
- **Backward compatibility:** `add_to_cart` supports optional `operation: Literal["add", "set", "remove"] = "add"`, defaulting to additive behavior. `place_order` supports `high_value_confirmed: bool = False`. `track_order` accepts both `ORD-*` and multi-restaurant `CHK-*` identifiers.

## Transport & Security Checks

| Check | Result | Evidence |
|---|---|---|
| Missing Bearer token on `/mcp` (`S03`) | **PASS** | Returns HTTP `401` with `WWW-Authenticate: Bearer`. |
| Identity binding | **PASS** | `BearerAuthMiddleware` populates `_current_user_id` `ContextVar` and resets it in `finally` (`server.py:378-384`). |
| DNS-rebinding Host/Origin protection | **PASS** *(config inspected)* | `enable_dns_rebinding_protection=True` in `server.py:49`; allows `127.0.0.1:*`, `localhost:*`, `[::1]:*`, and `twiggy-genie-5nsi.onrender.com` via `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS` (`config.py:48-54`). |
| Legacy SSE + JSON smoke routes | **Present** | `/sse`, `/messages/`, `/tools/call`, and unauthenticated `/health` mounted in `create_mcp_asgi_app()`. |
| Malformed / missing / wrong-type arguments (`S04`–`S06`) | **PASS (minor UX note)** | Rejected cleanly without crashing server, **but** FastMCP emits plain-text Pydantic validation errors (`"Error executing tool ..."`) instead of the structured `{"ok": false, "error": {"code": ..., "message": ...}}` JSON envelope used by `CommerceError` handlers. |
| DB outage handling | **PASS** | `_handle_tool_exception()` maps `is_db_unavailable_error(exc)` to `{"ok": false, "error": {"code": "DATABASE_UNAVAILABLE", ...}}` (and HTTP `503` on `/tools/call`). |
| Modifier parameter support (`TASK4`) | **Not supported** | `add_to_cart` has no `modifiers` argument. |
