# External MCP Protocol Compatibility Audit

**Tested endpoint:** `http://127.0.0.1:8001/mcp` (Streamable HTTP)  
**Client used:** Standalone official `mcp` Python SDK (`ClientSession` + `streamable_http_client`), zero dependency on React frontend or Genie agent.  
**Negotiated protocol version:** `2025-11-25` (`Twiggy Genie MCP Server`).  
**Result:** **16 / 16 PASS (`T19`, `T26`–`T40`)**.

- Unauthenticated `POST /mcp` and `/tools/call` → **`HTTP 401`**.
- `tools/list` returns **exact 8 required tools**: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` — **none** expose a `user_id` parameter.
- Full external lifecycle verified: `search_restaurants` → `get_menu` → `add_to_cart` → `view_cart` → `preview_order` → `place_order` → replay blocked (`CONFIRMATION_ALREADY_USED`) → `track_order` → `cancel_order` → double-cancel blocked (`ORDER_NOT_CANCELLABLE`).
- Closed restaurant (`R013`) blocked (`RESTAURANT_CLOSED`).
- Malformed arguments (`T36`) and unknown tools (`T37`) return safe protocol errors.
- Repeated `initialize` (`T38`), mid-call client disconnect (`T39`), and simultaneous isolated dual-user clients (`T40`: Bengaluru vs. Mumbai) all PASSED.
- **Honest gap:** Interactive browser-based `@modelcontextprotocol/inspector` GUI was not launched in this headless environment; protocol compatibility was verified directly via the official `mcp` SDK client.
