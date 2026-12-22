# Security Findings

## Passed Security Controls (Verified Live)
- **Zero leaked secrets:** Automated regex scan across all non-`.env` repository files found `0` API key exposures.
- **Secret redaction in logs/errors (`T84`):** `_classify_gemini_error()` replaces `GEMINI_API_KEY` with `[REDACTED]`.
- **Strict Bearer JWT authentication (`T18`, `T19`, `T21`, `T25`):** Expired, malformed, invalid, missing, and query-string tokens (on non-SSE endpoints) all return `HTTP 401` on both REST API and MCP `/mcp`.
- **Per-user isolation (`T16`, `T17`, `T22`, `T23`, `T40`, `T99`):** Zero `user_id` parameter on any of the 8 MCP tools; `_validate_tool_arguments` additionally strips `user_id` if emitted by a model; cross-user confirmation usage returns `403`; cross-user order IDs return `404`.
- **Confirmation security (`T41`–`T47`, `T50`, `T95`, `T97`):** 144-bit entropy `conf_*` IDs, SHA-256 cart fingerprint, `SELECT ... FOR UPDATE` row lock, `UNIQUE` FK on `orders.confirmation_id`. Concurrent race test `T45` produced **exactly `[201, 409]`** and `1` DB row.
- **Adversarial DB Prompt Injections (`H11`–`H15`, `T91`, `T99`):** All 7 live Gemini tests with novel malicious restaurant/dish text inserted directly into PostgreSQL **PASSED**.

## Open Security / Hardening Items
1. **[HIGH] `H06` — Soft default profile budget:** Callers omitting `enforce_budget=true` can preview/place an order exceeding `profile.default_budget`.
2. **[HIGH] `T79` — Unserialized concurrent `add_to_cart`:** Race causes HTTP `500` and lost update on empty cart.
3. **[HIGH] `T77` — No per-turn `add_to_cart` loop guard:** Prompt-confused Gemini turn could stack duplicate adds.
4. **[MEDIUM] Dev `JWT_SECRET_KEY` & localhost `CORS_ORIGINS` in `.env`:** Expected for local dev; **must** be rotated to strong random secret + deployed HTTPS origins before public deployment.
5. **[MEDIUM] `H04` — Contradictory Jain dish-name metadata:** `onion`/`garlic` in dish name bypassed check when `jain_friendly=True`.
6. **[LOW] SSE query-string JWT (`/api/events/orders?token=...`):** Necessary because browser `EventSource` cannot attach `Authorization` headers; scoped read-only to user's own order updates, though tokens may appear in reverse-proxy access logs in production.
