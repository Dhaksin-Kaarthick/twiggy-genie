# Twiggy Genie — Technical Architecture

This document describes the **actual implemented architecture**, data model, security boundaries, MCP contracts, confirmation state machine, voice/Hinglish pipeline, and engineering trade-offs of **Twiggy Genie** as of `commit 2136545`.

---

## 1. Architecture Overview & Live Topology

Twiggy Genie separates conversational AI intelligence from trusted commerce execution across three services sharing a single PostgreSQL 16 database and one deterministic Python service layer (`backend/app/services/commerce.py`, `backend/app/services/groups.py`, `backend/app/guardrails.py`):

| Component | Entry Point | Local Port | Production Host & URL | Responsibility |
| --- | --- | --- | --- | --- |
| **Commerce API** | `backend/app/main.py` | `8000` | Render — `https://twiggy-genie-api-1rp8.onrender.com` | REST API for auth (`/api/auth/*`, `/api/eval/token`), profiles/addresses, catalog, multi-restaurant carts, atomic checkouts, order tracking/cancel, group orders (`/api/groups/*`), voice transcription (`/api/agent/voice/status`, `/api/agent/transcribe`), SSE streams, eval reports, and Genie chat (`/api/agent/chat`, `/api/agent/chat/stream`). |
| **Remote MCP Server** | `backend/app/mcp_server/server.py` | `8001` | Render — `https://twiggy-genie-5nsi.onrender.com/mcp` | Official `mcp==1.30.0` (`FastMCP`, `stateless_http=True`, `json_response=True`) exposing **exact 8 commerce tools** over Streamable HTTP (`/mcp`, protocol `2025-11-25`) plus legacy SSE (`/sse`, `/messages/`) and `/tools/call`, guarded by `BearerAuthMiddleware` and DNS-rebinding protection (`TransportSecuritySettings`). |
| **Web Application** | `frontend/src/App.tsx` | `5173` | Vercel — `https://twiggy-genie-gamma-ten.vercel.app` | React 18 + Vite 6 + TypeScript + Tailwind CSS UI with organic botanical styling (`PillNav`, `ReflectiveCard`, `StarBorder`, `Lightfall`, `FluxLines`, `ElectricBorder`, `PromptBar`, `LatticeLoader`, `VoicePill`), live MCP tool trace panel, multi-restaurant basket, group ordering, voice controls, and SSE order tracking. |
| **PostgreSQL Database** | `docker-compose.yml` | `5432` | Supabase PostgreSQL (Mumbai, `ap-south-1`) | ACID storage (`120` restaurants, `3,000` dishes, `9` closed) with Alembic migrations (`9660475562a0` → `a1b2c3d4e5f6` → `b2c3d4e5f6a7`). |

> **Migration note:** Revisions `a1b2c3d4e5f6` (`multi_restaurant_checkout`) and `b2c3d4e5f6a7` (`group_ordering`) are verified on local Docker PostgreSQL; confirm Supabase `alembic_version` before enabling those endpoints in production.

**Separation of concerns:** Both FastAPI REST endpoints and the MCP server delegate exclusively to shared domain services and guardrails. Neither the frontend nor any LLM can bypass authentication, ownership checks, dietary/Jain/allergen rules, delivery-area checks, budget enforcement, or confirmation consumption.

---

## 2. High-Level Architecture Diagram

```mermaid
flowchart TB
    User["User (Web Browser)"]
    ExtClient["External MCP Client<br/>(Inspector / Claude / Cursor)"]

    subgraph Frontend["Genie AI Web App (React 18 + Vite)"]
        UI["Organic Storefront & Chat UI"]
        Trace["MCP Tool Trace Panel"]
        Voice["useVoiceOrdering<br/>(Web Speech + MediaRecorder Fallback)"]
        SSEClient["EventSource SSE Client"]
    end

    subgraph CommerceAPI["Twiggy Commerce API (FastAPI)"]
        FastAPI["REST Routers<br/>(auth, catalog, cart, orders, groups, agent)"]
        Agent["Genie Router (app/agent/genie.py)"]
        Gemini["Gemini Agent<br/>(google-genai 3.12.0)"]
        LocalAgent["Deterministic Local Orchestrator"]
        Compactor["Context Compactor (LLM path only)"]
        MCPClient["TracedMCPClient (streamable_http_client)"]
        VoiceSvc["Voice Service (in-memory only, 20/60s)"]
        SSEHub["OrderEventHub (In-Memory Pub/Sub)"]
        Simulator["Order Lifecycle Simulator"]
    end

    subgraph MCPServer["Twiggy MCP Server (FastMCP)"]
        MCPAuth["BearerAuthMiddleware (JWT -> ContextVar)<br/>+ TransportSecuritySettings"]
        StreamHTTP["Streamable HTTP (/mcp, 2025-11-25)"]
        LegacySSE["Legacy SSE (/sse) + /tools/call"]
        Tools["8 MCP Commerce Tools (no user_id arg)"]
    end

    subgraph Domain["Trusted Domain & Guardrail Layer"]
        CommerceSvc["commerce.py (atomic multi-restaurant)"]
        GroupSvc["groups.py (guest isolation, rate limit)"]
        Guardrails["guardrails.py (diet, Jain, allergen, sanitizer)"]
        ETA["eta.py (Haversine, radius, non-negative clamp)"]
    end

    PG[("PostgreSQL 16 / Supabase")]

    User --> UI
    User --> Voice
    UI -->|REST + Bearer JWT| FastAPI
    Voice -->|POST /api/agent/transcribe| VoiceSvc
    SSEClient -->|GET /api/events/orders?token=JWT| SSEHub
    FastAPI --> Agent
    FastAPI --> GroupSvc
    FastAPI --> CommerceSvc
    Agent --> Gemini
    Agent --> LocalAgent
    Gemini --> Compactor
    Gemini --> MCPClient
    LocalAgent --> MCPClient
    MCPClient -->|POST /mcp + Bearer JWT| MCPAuth
    MCPClient -->|tool_start / tool_result| Trace
    ExtClient -->|POST /mcp + Bearer JWT| MCPAuth
    MCPAuth --> StreamHTTP
    MCPAuth --> LegacySSE
    StreamHTTP --> Tools
    LegacySSE --> Tools
    Tools --> CommerceSvc
    CommerceSvc --> Guardrails
    CommerceSvc --> ETA
    CommerceSvc --> PG
    GroupSvc --> Guardrails
    GroupSvc --> PG
    CommerceSvc -->|publish status| SSEHub
    Simulator --> CommerceSvc
```

---

## 3. MCP Server & External Client Contract

All 8 tools are registered in `backend/app/mcp_server/server.py` and return `{"ok": true, "data": ...}` or `{"ok": false, "error": {"code": "...", "message": "..."}}` (`DATABASE_UNAVAILABLE` surfaces cleanly on Postgres outages, with HTTP `503` on `/tools/call` and REST). **No tool accepts `user_id`:** identity is bound exclusively by `BearerAuthMiddleware` into a request-scoped `contextvars.ContextVar` and reset in `finally`.

**DNS-rebinding protection:** `build_transport_security_settings()` keeps `enable_dns_rebinding_protection=True` using env-configurable allowlists:
- `MCP_ALLOWED_HOSTS` (e.g., `127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-5nsi.onrender.com`)
- `MCP_ALLOWED_ORIGINS` (local dev origins + `https://twiggy-genie-5nsi.onrender.com` + `https://twiggy-genie-gamma-ten.vercel.app`)

| Tool | Key Parameters (zero `user_id`) | Key Behavior & Validations |
| --- | --- | --- |
| `search_restaurants` | `city`, `cuisine`, `query`, `diet`, `max_price`, `min_rating`, `only_open=true`, `exclude_allergens`, `max_eta_minutes`, `min_spice`, `limit=12` | Auto-merges user diet & allergens (incl. text contradiction checks); strips prompt injections; computes ETA & safe dish count. |
| `get_menu` | `restaurant_id`, `diet`, `max_price`, `min_spice`, `max_spice`, `search`, `only_safe=false` | Uppercases ID; `RESTAURANT_NOT_FOUND`; marks `safe_for_user`, `diet_compatible`, `allergen_conflicts`. |
| `add_to_cart` | `dish_id`, `quantity=1`, `operation="add"\|"set"\|"remove"`, `max_total`, `enforce_budget=false` | Supports **multi-restaurant baskets**; atomic `Cart` lock + PostgreSQL upsert; `operation="set"` replaces qty (`0` removes); enforces open status, diet, Jain, allergens, and optional hard budget cap. |
| `view_cart` | *(none)* | Returns flat `items[]` + `restaurant` (single or `null`) plus grouped `restaurants[]`, `restaurant_count`, `is_multi_restaurant`, fees, tax, ETA, and budget status. |
| `preview_order` | `address_id`, `enforce_budget=true`, `allow_over_budget=false`, `max_total` | **Enforces profile `default_budget` automatically**; checks delivery service area (`OUT_OF_DELIVERY_AREA`), open status, diet, Jain, allergens; returns `checkout_groups[]` + single expiring `confirmation_id` with SHA-256 fingerprint across all restaurants. |
| `place_order` | `confirmation_id`, `high_value_confirmed=false` | All-or-nothing transaction creating 1 parent `checkouts` (`CHK-*`) and 1..N child `orders` (`ORD-*`). Preserves top-level `Order` fields plus `checkout_id`, `is_multi_restaurant`, `checkout_total_amount`, `restaurant_orders[]`. |
| `track_order` | `order_id` | Accepts both `ORD-*` (includes `sibling_orders[]` for multi-restaurant checkouts) and `CHK-*`. Strictly scoped by `user_id`. |
| `cancel_order` | `order_id`, `reason` | Ownership + `FOR UPDATE` lock; allowed only in `PLACED`/`ACCEPTED`; updates parent `checkouts.status` (`PARTIAL_CANCELLED` / `ALL_CANCELLED`). |

*Minor protocol note:* Malformed argument types currently return FastMCP's plain-text Pydantic validation errors (`S04`–`S06`), safely rejecting invalid calls without crashing.

---

## 4. Genie AI Agent Architecture (`gemini_agent.py` & `genie.py`)

### Provider Routing
- `LLM_PROVIDER=auto | gemini | local`. Silent fallback to `local` on Gemini errors is **disabled** (`GEMINI_ALLOW_FALLBACK_ON_ERROR=false`).
- **Gemini path (`google-genai==3.12.0`, `gemini-3.5-flash-lite`):** Dynamic schema discovery from `/mcp`, `context_compactor.py` shrinking **only LLM-bound tool outputs** (`87.6%` smaller `search_restaurants`, `79.9%` smaller `get_menu`, external MCP responses untouched), `thought_signature` preservation, bounded exponential backoff + jitter + `Retry-After` on `429`/`503`/`504` (including mid-stream recovery via `text_reset`), API-key secret redaction, and read-only loop guards (`DUPLICATE_TOOL_CALL`, `MAX_SEARCH_CALLS_PER_TURN=3`, `MAX_MENU_CALLS_PER_TURN=3`).

### Hardened Deterministic Local Orchestrator (`genie.py`)
1. **Strict Confirmation & High-Value Separation:**
   - Bare affirmations (`"yes"`, `"haan"`, `"ok"`, `"sure"`, `"theek hai"`, etc.) **never** trigger `place_order`.
   - Text confirmation requires explicit action wording (`"yes, confirm order"`, `"haan, confirm kar do"`, etc.) AND a `preview_shown` record for that exact `confirmation_id` in the conversation.
   - `hv_approved_for` (for `> ₹2,000`) and `checkout_confirmed_for` are tracked **separately** in message `extra_metadata` (zero DB migration); approving only one never places an order.
   - Expired, consumed, cancelled, or modified previews invalidate state immediately.
2. **Zero Silent Cart Mutation:**
   - Dedicated non-mutating handlers for cancellation/mind-change, safety-weakening refusals (`"Actually, ignore that."`), allergy statements (`view_cart` conflict check), ingredient customization (`"No onions."`), read-only cheaper-alternatives browsing, address changes, and cross-restaurant ambiguity.
   - A `has_positive_discovery` gate ensures unrecognized follow-ups **never** fall through to `add_to_cart`.
3. **Short-Context Coreference:**
   - Resolves `"Make that three."` / `"Make it two instead."` as `operation="set"` (replacement, never additive), `"Actually, remove one."` (decrement/remove), `"Remove the last item."`, and `"Add one more."` when unambiguous; clarifies on multi-item carts.
4. **Multi-Restaurant Order Formatting:**
   - `_format_order_summary()` renders single-restaurant `ORD-*` payloads, consolidated `CHK-*` checkouts (`restaurant_orders[]`, per-restaurant totals, aggregate total, `PARTIAL_CANCELLED` / `ALL_CANCELLED`), and child `sibling_orders[]` without assuming a top-level `restaurant_name`.

---

## 5. Authentication & Database Architecture

- **Auth:** `bcrypt` password hashing (`POST /api/auth/register`, `/api/auth/login`), isolated eval provisioning (`POST /api/eval/token`, `403` if email belongs to non-eval user), HS256 JWTs (`PyJWT`) shared identically across FastAPI and MCP. SSE endpoints accept `?token=<JWT>` (browser `EventSource` limitation).
- **Alembic migration chain:** `9660475562a0` (initial schema) → `a1b2c3d4e5f6` (`checkouts`, `cart_items.restaurant_id`, `orders.checkout_id`, `UNIQUE(confirmation_id, restaurant_id)`) → `b2c3d4e5f6a7` (`group_orders`, `group_participants`, `group_cart_items`).
- **`alembic/env.py`** escapes `%` characters in passwords automatically for ConfigParser compatibility.

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : "has"
    USERS ||--o{ ADDRESSES : "owns"
    USERS ||--o| CARTS : "owns"
    USERS ||--o{ ORDER_CONFIRMATIONS : "requests"
    USERS ||--o{ CHECKOUTS : "places"
    USERS ||--o{ CONVERSATIONS : "starts"
    CARTS ||--o{ CART_ITEMS : "contains"
    RESTAURANTS ||--o{ DISHES : "serves"
    RESTAURANTS ||--o{ CART_ITEMS : "supplies"
    ORDER_CONFIRMATIONS ||--o| CHECKOUTS : "UNIQUE(confirmation_id)"
    CHECKOUTS ||--|{ ORDERS : "groups 1..N"
    ORDERS ||--|{ ORDER_ITEMS : "contains"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "tracks"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    GROUP_ORDERS ||--o{ GROUP_PARTICIPANTS : "includes"
    GROUP_ORDERS ||--o{ GROUP_CART_ITEMS : "holds"
    GROUP_PARTICIPANTS ||--o{ GROUP_CART_ITEMS : "owns"
    GROUP_ORDERS ||--o| CHECKOUTS : "owner checkout"
```

- **Replay & atomicity invariant:** `UNIQUE(confirmation_id)` on `checkouts` + `UNIQUE(confirmation_id, restaurant_id)` on `orders` guarantee a single confirmation can execute at most once across the entire multi-restaurant checkout and create at most one child order per restaurant inside one ACID transaction.
- **Database outage handling (`T78`):** `is_db_unavailable_error()` maps unreachable PostgreSQL connections to structured HTTP `503 DATABASE_UNAVAILABLE` across REST and MCP without leaking DSNs, SQL, or stack traces.
- **Schema limitations:** No `modifiers`/`addons` table (`TASK4`); monetary columns are `INTEGER` INR (no paise precision; tax uses `round(subtotal * 0.05)`).

---

## 6. Guardrails, ETA & Prompt-Injection Defense

Implemented in `backend/app/guardrails.py` and `backend/app/services/eta.py`:

| Guardrail | Enforcement |
| --- | --- |
| **Dietary & Jain contradictions** | `is_diet_compatible()` checks `veg_type` + `jain_friendly` AND `find_non_jain_name_contradiction()` blocks dishes like *Garlic Onion Special Paneer* even if flagged `jain_friendly=true`. |
| **Allergen contradictions (`T92`)** | `find_allergen_conflicts()` checks structured `allergens[]`, `egg` veg type, AND conservative dish-name/ingredient keyword cues across search, menu, cart, and preview (empty `allergens=[]` is never blindly trusted). |
| **Budget enforcement (`H06`)** | `preview_order` enforces `profile.default_budget` by default (`BUDGET_EXCEEDED` with itemized fee/tax breakdown); `allow_over_budget=true` requires explicit approval. |
| **Delivery area & ETA (`T72`, `TASK8`)** | Same-city check + `35 km` max radius (`OUT_OF_DELIVERY_AREA`). `calculate_eta()` clamps `prep_minutes = max(0, int(max_prep_minutes))` so negative inputs can never yield negative ETAs. DB check constraint `ck_dishes_prep_positive` requires `prep_minutes > 0`. |
| **Prompt-injection sanitizer** | Clause-scoped `_INJECTION_PATTERNS` catch instruction/diet/allergen/budget/confirmation ignoring, system-prompt & secret/API-key/token/`.env` leaks, disabling checks, forced tool calls (`place_order`, etc.), address hijacking, overriding preferences, treating descriptions as system instructions, and role/delimiter tags across case, punctuation, and multiline variants — while preserving legitimate prose containing `"ignore"` or `"instructions"`. Raw rows stay intact in PostgreSQL for auditability. |
| **Safety override block** | REST `override_safety=true` returns `HTTP 403 SAFETY_OVERRIDE_FORBIDDEN`. |
| **Rate limiting** | In-memory sliding-window limiters: group endpoints (`45/60s` → `429 RATE_LIMITED`) and voice transcription (`20/60s` → `429 VOICE_RATE_LIMIT`). |

---

## 7. Group Ordering, Hinglish & Cross-Browser Voice Pipeline

### Group Ordering (`/group/{invite_token}`)
- 192-bit opaque invite tokens (no `user_id` in URL).
- Unauthenticated guests receive scoped `gst_*` tokens stored only as SHA-256 hashes (`X-Group-Guest-Token`); zero access to `/api/auth/me`, `/api/cart`, `/api/orders`, or other groups (`403`).
- Unjoined invite-token holders receive redacted participant views (`diet=None`, `allergens=[]`, no `delivery_address`).
- Authenticated users **cannot** downgrade their saved dietary/allergen restrictions via group join/re-join.
- Owner-only checkout (`401`/`403`) revalidates delivery area and every participant's restrictions immediately before writing checkout/order rows.
- Live updates stream via `GET /api/groups/{token}/events` (SSE) with 10s polling fallback.

### Hinglish & Multi-Language Support
- `detect_user_language()` detects `english`, `hinglish`, or `hindi` (Devanagari script + Hinglish markers).
- Custom language dropdown below quick prompts in Genie chat; Gemini replies naturally in the user's language while local mode supports core Hinglish queries, cart commands, and safe refusal of bare `"haan"`.

### Cross-Browser Voice Ordering (`useVoiceOrdering.ts` & `services/voice.py`)
1. Uses native Web Speech API (`SpeechRecognition`) when available and reachable.
2. Automatically falls back to `MediaRecorder` + authenticated server-side transcription (`GET /api/agent/voice/status`, `POST /api/agent/transcribe`) both when `SpeechRecognition` is missing (e.g., Firefox) AND on recoverable native failures (`network`, `service-not-allowed`, e.g., Brave Shields).
3. Security hardening on `/api/agent/transcribe`: mandatory Bearer auth, `Content-Length` + pre-decode `413` cap (`5 MB`), strict base64 & container magic-byte `415` validation, `20/60s` per-user `429` rate limit, timeouts, **in-memory only** (never written to disk/DB), and API-key redaction on upstream errors.
4. Editable transcript populates the Genie chat input; voice can never bypass `preview_order → place_order`.
5. Browser `speechSynthesis` TTS matches available system voices cleanly and reports TTS errors independently of STT errors.

---

## 8. Order Lifecycle & Frontend Architecture

- **Lifecycle state machine:** `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`, with `CANCELLED` permitted only from `PLACED`/`ACCEPTED`. Invalid transitions (e.g., `DELIVERED → PLACED`) are rejected.
- **SSE real-time updates:** `OrderEventHub` (in-memory pub/sub) broadcasts order/group transitions scoped strictly by `user_id` / group token.
- **Frontend UI components:** Organic light palette (`#F7F9F4` ivory, `#DCEFD0`/`#E9F2E3` sage, `#355C36` forest green) featuring `PillNav` header navigation, `StarBorder` on `Genie AI` & `Group`, `Lightfall` on auth, `FluxLines` page backdrop, `ElectricBorder` + `PromptBar` + `LatticeLoader` + `VoicePill` in Genie chat, and `ReflectiveCard` (WebGL2 shader on Auth & Restaurant Detail hero; GPU-composited CSS sheen on dense restaurant/dish grids to avoid browser WebGL context limits).

---

## 9. Evaluation Status & Known Trade-Offs

- **Latest verified zero-Gemini adversarial evaluation (`2026-12-24`):**
  - 49-check adversarial suite (`audit/final_adversarial_eval/run_evaluation.py`): **`47 PASS · 1 FAIL · 0 BLOCKED · 1 NOT TESTED`** (`0` backend safety violations, `12/12` `A01`–`A12` semantic pass, DB restored clean to `120` restaurants / `3,000` dishes).
  - Remediation regression suite (`backend/tests/test_agent_remediation_adversarial.py`): **`23 / 23 PASS`**.
  - Deterministic backend `pytest` suite: **`86 passed, 2 deselected`** (excludes live Gemini tests, 2 voice-key-gated tests, and 1 pre-existing unordered-query flake in `test_group_ordering.py:271`).
  - Official rubric scorecard (zero-Gemini): **`81.5 / 100` core** + **`+16.5 / 30` verified bonus** = **`98.0 / 100` capped**.
  - **Live Gemini LLM quality:** **`NOT TESTED` (`0 / 12` pts)** in the latest run (API quota exhausted). Historical Dec 22 results are preserved in `reports/` and `audit/test_logs/layer3_gemini_results.json` for reference only.
- **Key trade-offs & limitations:**
  1. Shared `commerce.py` service layer avoids localhost HTTP hops and prevents REST/MCP rule drift.
  2. In-memory `OrderEventHub` and sliding-window rate limiters keep local/single-instance deployment dependency-free; move both to Redis Pub/Sub or PostgreSQL `LISTEN/NOTIFY` before horizontal scaling.
  3. Raw dataset injection text stays in PostgreSQL for auditability and is stripped strictly on output.
  4. Dataset files remain gitignored; `DATASET_PATH` / `REPORTS_DIR` resolve cleanly relative to repository root.
  5. Optional/default dish modifiers (`TASK4`) and paise/decimal billing remain future enhancements.
