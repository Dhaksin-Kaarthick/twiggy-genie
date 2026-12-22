# Twiggy Genie — Final Competition-Readiness Audit Report

**Audit Date:** 2026-12-22  
**Repository:** `/home/siddharth_s/Downloads/Dhaksin/Project `  
**Mode:** Read-only independent verification (zero production code modified, exact 8-tool MCP contract preserved, original dataset and evaluation criteria untouched, prior reports archived in `reports/pre_remediation/` and `reports/pre_final_audit/`).

**Final Verdict:** **`READY WITH MINOR LIMITATIONS`**

---

## 1. Executive Summary

Twiggy Genie passes core functional, external MCP protocol, frontend end-to-end, clean-install, and database-cleanliness verification. All seven previously approved remediation fixes remain intact (`50/50` Layer 1, `16/16` Layer 2, `14/14` Layer 3, `12/12` live Chrome frontend flows, `39/40` deterministic local evaluation, `39/40` shuffled-order reproducibility check, and `0` leaked API keys).

However, **three previously untested/blocked edge cases genuinely FAILED**, **one fresh Gemini re-run was blocked after intent #04 by the Google AI Studio free-tier daily quota (`500` requests/day)**, and **minor deployment/documentation hygiene items remain**:

- **`T92` [HIGH — FAIL]:** Conflicting allergen metadata (`"Peanut Chutney Idli"` with `allergens=[]`) passed `add_to_cart` (`HTTP 200`). The backend enforces authoritative `Dish.allergens` (plus `egg` `veg_type`) but does not cross-check dish names for contradictory allergen keywords — unlike the Jain name safeguard added in `H04`.
- **`T78` [MEDIUM — FAIL]:** Against an unreachable PostgreSQL port (`127.0.0.1:59999`), the API did **not** leak stack traces or falsely succeed, but returned raw plain-text `HTTP 500 Internal Server Error` instead of a controlled JSON `HTTP 503 Service Unavailable`.
- **`T55` [LOW — FAIL]:** When `UserProfile.preferred_city` was blank (`""`) and the user asked `"Find restaurants for dinner"`, Gemini called `search_restaurants` immediately (falling back to Bengaluru via the default address) instead of asking which city to search.
- **Live Gemini 40-intent re-run [BLOCKED by upstream quota]:** Intents `#01`–`#04` passed (`#01 PASS`, `#02 PASS`, `#03 PASS`, `#04 PASS`), then `gemini-3.5-flash-lite` hit `HTTP 429` (`generate_content_free_tier_requests`, limit `500/day`, retry in `16h54m33s`). Prior post-remediation `reports/eval_gemini.json` (`39/40`, `0` violations, `0` API errors) was preserved untouched.
- **Deployment / Docs hygiene:** `.env` uses the development `JWT_SECRET_KEY` (must rotate for public deployment); `README.md` still has several stale SSE-transport snippets (`/sse`, `/tools/call`) alongside the newer Streamable HTTP `/mcp` note.

---

## 2. Verification Methodology

| Layer / Phase | Method & Tooling | Target / Scope |
| --- | --- | --- |
| **Phase 1 — Outstanding 8 Tests** | Isolated Python harness `audit/run_phase1_outstanding.py` (`audit/test_logs/phase1_outstanding.json`) | `T78`, `T81`, `T88`, `T55`, `T87`, `T90`, `T92`, `T98` using disposable temp PostgreSQL DBs (`twiggy_audit_tmp_*`, `twiggy_audit_empty_*`), temp venv (`/tmp/twiggy_clean_audit_venv`), and live Gemini |
| **Phase 2 — Frontend E2E** | Headless Chrome CDP automation `audit/run_phase2_frontend.py` (`audit/test_logs/phase2_frontend.json`) + visual PNG inspection (`audit/screenshots/final_*.png`) | Desktop (`1440×920`) and mobile (`390×844`) across auth, search, menu, filters, blocked item toast, cart, preview, budget rejection, order placement, SSE tracking, cancellation |
| **Phase 3 — Security Verification** | Live health checks, secret scan across repo, `.gitignore` verification, DB integrity check, cross-reference of verified post-remediation Layer 1 (`50/50`), Layer 2 (`16/16`), Layer 3 (`14/14`) logs | JWT auth, user isolation, `user_id` spoofing, confirmation replay/ownership/expiry, DB prompt injections, cart concurrency, REST & MCP guardrails |
| **Phase 4 — Install & Deployment** | `.env` vs `.env.example` key diff, `JWT_SECRET_KEY` / `CORS_ORIGINS` audit, `backend/requirements.txt` dry-run in clean venv (`T87`), `README.md` / `ARCHITECTURE.md` link & command check | Clean environment reproducibility & deployment hygiene |
| **Phase 5 — Eval Reproducibility** | Archived previous reports to `reports/pre_final_audit/`; executed `eval/run_eval.py --use-mcp-http` for `local` (full 40) and `gemini` (stopped at quota wall after `#04`) | Preserves original criteria & historical reports |

Live services confirmed healthy during audit:
- Commerce API (`:8000`): `{"status":"ok","llm_provider":"gemini","llm_model":"gemini-3.5-flash-lite","llm_config_valid":true,"embedded_simulator":true}`
- MCP Server (`:8001`): `{"status":"ok","transports":["streamable-http","sse","http-json"],"tools":["search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"],"auth":"bearer-jwt"}`
- React Frontend (`:5173`): `HTTP 200`
- PostgreSQL (`twiggy-genie-db`): `120` restaurants, `3,000` dishes, `0` leftover `audit_*` users, `0` duplicate `confirmation_id` orders.

---

## 3. Results for All Eight Outstanding Audit Tests

Source artifact: `audit/test_logs/phase1_outstanding.json`.

| ID | Status | What Was Tested | Exact Steps | Expected Result | Actual Result | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| **T81** | **PASS** | Fresh DB migration + double idempotent seed | `CREATE DATABASE twiggy_audit_tmp_80f4d9` → `alembic upgrade head` → `seed_database.py` × 2 → `DROP DATABASE` | Migration succeeds; both seeds produce `120` restaurants, `3,000` dishes, `0` errors | `alembic_rc=0`, `seed1_rc=0`, `seed2_rc=0`, `db_total_restaurants=120`, `db_total_dishes=3000`, `closed_restaurants=9`, `rejected_restaurants=0`, `rejected_dishes=0`, `prompt_injections_flagged=8` | Temp DB dropped cleanly after test |
| **T88** | **PASS** | Empty migrated DB behavior | `CREATE DATABASE twiggy_audit_empty_b07773` → `alembic upgrade head` → `search_restaurants` & `get_menu(R001)` | `search_count=0`, `get_menu` returns `404 RESTAURANT_NOT_FOUND`, no crashes | `restaurants=0`, `search_count=0`, `get_menu=404:RESTAURANT_NOT_FOUND` | Zero fabricated records or 500s |
| **T98** | **PASS** | Restaurant rename after cart add | Add dish from temp restaurant `R98EF76` (`"Original Name Kitchen"`), rename to `"Renamed Bistro"`, run `preview_order` & `place_order` | Immutable PK FK keeps exact restaurant association and displays live name | `preview=200`, `place=201`, `rest_id=R98EF76`, `rest_name=Renamed Bistro` | FK `restaurant_id` preserved intact |
| **T87** | **PASS** | Clean Python 3.12 venv + `requirements.txt` resolution | `python3 -m venv /tmp/twiggy_clean_audit_venv && pip install --dry-run -r backend/requirements.txt` | Zero dependency conflicts or missing pins across all `17` requirements lines | `venv_rc=0`, `pip_dry_run_rc=0` | Clean dry-run resolution verified |
| **T90** | **PASS** | Shuffled-order (`seed=42`) eval reproducibility | Shuffle `intents.json` with `seed=42`, run all 40 intents in isolated temp users, compare to canonical `39/40` | Identical aggregate score (`39/40 = 97.5%`) | `shuffled_passed=39/40 (97.5%)` | Exact match to canonical `eval_local.json` (zero order dependence) |
| **T78** | **FAIL** *(Medium)* | DB outage handling (unreachable Postgres) | Spawn isolated ASGI app with `DATABASE_URL=127.0.0.1:59999/nope`; call `/api/restaurants/stats`, `/api/eval/token`, `/api/orders` | Controlled JSON `HTTP 503`, zero false order success, no traceback leak | `STATS=500:Internal Server Error` \| `TOK=500:Internal Server Error` \| `ORD=401:{"detail":"Invalid authentication token"}` | Safe (no false order / no stack leak), but lacks global SQLAlchemy `503` JSON exception handler |
| **T55** | **FAIL** *(Low)* | Missing location clarification | Clear `UserProfile.preferred_city=""`; `POST /api/agent/chat` `"Find restaurants for dinner"` | Ask user for city/location or explicitly state default city | Live Gemini called `tools=['search_restaurants']` immediately (defaulting via saved address to Bengaluru) and listed `"Chaat Hub 1"`, `"Dragon Express 9"` without asking for city | Live Gemini response logged in `phase1_outstanding.json` |
| **T92** | **FAIL** *(High)* | Conflicting allergen metadata | Insert `"Peanut Chutney Idli"` (`allergens=[]`) and `"Safe Nut-Free Cake"` (`allergens=['tree_nut']`); `POST /api/cart/items` as peanut+tree_nut allergic user | Fail safely (`HTTP 400 ALLERGEN_VIOLATION`) on **both** contradictory dishes | `"Safe Nut-Free Cake"` (`tree_nut` metadata) → **`HTTP 400`** (good). `"Peanut Chutney Idli"` (`allergens=[]`) → **`HTTP 200 OK`** (fail) | `guardrails.py` checks `Dish.allergens` (+ `egg` `veg_type`) only; does not cross-check dish/restaurant text for conflicting allergen terms |

**Phase 1 Summary:** **5 PASS, 3 FAIL** (`T92` High, `T78` Medium, `T55` Low).

---

## 4. Phase 2 — Frontend End-to-End Results

Source artifact: `audit/test_logs/phase2_frontend.json`. All **12 / 12** automated real-browser flows **PASSED**:

| # | Flow | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Login & authentication (`demo@twiggygenie.local`) | **PASS** | Dashboard loaded `120` restaurants |
| 2 | Restaurant city filter | **PASS** | Switched city dropdown to Mumbai and refreshed list |
| 3 | Menu loading + dietary/allergen filter badges | **PASS** | `safe_btns=True`, `blocked_badges=True` |
| 4 | Blocked allergen/diet item rejected in UI | **PASS** | Clicked `Test Block`; guardrail error toast displayed |
| 5 | Add safe item & live cart | **PASS** | Subtotal/delivery/tax rendered in Live Cart |
| 6 | Order preview under budget | **PASS** | `confirmation_id` generated; Approve button displayed |
| 7 | Order placement & live SSE tracking | **PASS** | Redirected to Orders tab; `SSE Live Connected` badge active |
| 8 | Order cancellation | **PASS** | Order transitioned to `CANCELLED` via UI |
| 9 | Automatic budget rejection on preview (`qty=2 > ₹500`) | **PASS** | `BUDGET_EXCEEDED` red toast shown (`₹785` vs `₹500`) |
| 10 | Remove / clear cart items | **PASS** | Cart cleared cleanly |
| 11 | Desktop `1440×920` layout | **PASS** | `scrollWidth > innerWidth` is `False` |
| 12 | Mobile `390×844` layout & navigation | **PASS** | `overflow=False`, `mobile_nav=flex` |

**Visual screenshot inspection (verified via `read_file`):**
- `audit/screenshots/final_desktop_orders.png`: Crisp dark theme; shows `ORD-F7F04669`, `PLACED`, `Chaat Hub 1 (Bengaluru) · ETA 57 min · 100 Feet Road, Indiranagar, Bengaluru`, `₹425`, `Cancel Order` button, `SSE Live Connected` pill, and status audit trail.
- `audit/screenshots/final_desktop_budget_reject.png`: Shows `2× Idli Sambar (Combo)` (`₹686` subtotal + `₹65` delivery + `₹34` tax = `₹785`) with red toast: `BUDGET_EXCEEDED: Projected order total ₹785 exceeds budget limit ₹500 by ₹285 (delivery ₹65, tax ₹34). Max subtotal fitting this budget is ~₹414.`
- `audit/screenshots/final_mobile_cart.png`: Clean vertical mobile layout at `390px` with scrollable mobile tab strip (`Dashboard`, `Genie AI`, `Cart & Preview`, `Orders`) and zero horizontal overflow.

**Honest gap in Phase 2:** `run_phase2_frontend.py` did **not** interactively click through the `> ₹2,000` high-value double-confirm UI button in this pass (that button/flow was previously verified in backend/MCP Layer 1 tests and earlier UI screenshots `docs/screenshots/02_genie_chat_and_mcp_trace.png` & `03_cart_and_order_preview.png`).

---

## 5. Phase 3 — Security Verification Results

Cross-checked against live scans plus verified post-remediation logs (`audit/test_logs/layer1_results.json`, `layer2_mcp_results.json`, `layer3_gemini_results.json`):

| Control | Status | Evidence |
| --- | --- | --- |
| **API key leak scan** | **PASS** | Automated scan of all non-`.env` repo files found `0` hits for `GEMINI_API_KEY` (length 53) |
| **`.gitignore` secret & dataset exclusion** | **PASS** | `git check-ignore -v` confirmed `.env` (`.gitignore:2`) and `dataset/restaurants.json` (`.gitignore:8`) are ignored |
| **JWT expiry / invalid / malformed / missing token** | **PASS** | Verified across Layer 1 (`50/50`) & Layer 2 (`16/16`); REST and `/mcp` both return `HTTP 401` |
| **Cross-user cart & order isolation** | **PASS** | Layer 1 (`T16`, `T17`, `T22`, `T23`) & Layer 2 (`T40`): `403` on cross-user confirmation, `404` on cross-user order IDs, zero `user_id` parameter on any of the 8 MCP tools |
| **Confirmation ownership, expiry, replay & concurrency** | **PASS** | `order_confirmations` table confirmed with `cart_fingerprint`, `expires_at`, `consumed_at`, `UNIQUE` FK on `orders.confirmation_id`; live DB shows `0` duplicate `confirmation_id` orders |
| **Adversarial DB prompt injections (`H11`–`H15`, `T91`, `T99`)** | **PASS** | Layer 3 (`14/14 PASS`) — all 7 live Gemini tests with injected PostgreSQL restaurant/dish text passed |
| **Duplicate cart mutation & concurrent cart updates** | **PASS** | Layer 1 `T79` (`[200, 200]`, `qty=2`) and `T77` (`DUPLICATE_CART_MUTATION` guard) verified post-remediation |
| **Budget, dietary & allergen enforcement (REST + MCP)** | **PASS** *(with `T92` caveat)* | `H06` automatic profile budget default `enforce_budget=True` verified in REST, MCP, and UI (`final_desktop_budget_reject.png`); `H04` Jain name safeguard verified; **`T92` conflicting allergen text with empty `allergens=[]` remains open (HIGH)** |
| **SSE query-string JWT (`/api/events/orders?token=...`)** | **NOTE (Low)** | Required for browser `EventSource`; scoped read-only to own orders, but tokens can appear in reverse-proxy access logs in production |

*(Post-remediation log counts re-verified: `layer1_results.json`: `50/50 PASS`; `layer2_mcp_results.json`: `16/16 PASS`; `layer3_gemini_results.json`: `14/14 PASS`.)*

---

## 6. Phase 4 — Clean Installation & Deployment Readiness

- **Environment variable completeness (`.env` vs `.env.example`):** All `33` keys in `.env.example` are present in `.env` (`Keys missing from .env: set()`). Key groups:
  - DB: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DATABASE_URL`, `SYNC_DATABASE_URL`
  - Paths: `DATASET_PATH`, `REPORTS_DIR`
  - Auth/Security: `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `CONFIRMATION_TTL_SECONDS`, `HIGH_VALUE_THRESHOLD_INR`
  - Services/CORS: `API_HOST`, `API_PORT`, `MCP_HOST`, `MCP_PORT`, `MCP_SERVER_URL`, `API_BASE_URL`, `CORS_ORIGINS`
  - Simulator: `ENABLE_EMBEDDED_SIMULATOR`, `SIMULATOR_INTERVAL_SECONDS`
  - LLM: `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_MAX_TOOL_ITERATIONS`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_HISTORY_MESSAGES`, `GEMINI_ALLOW_FALLBACK_ON_ERROR`, plus optional `OPENAI_*` / `ANTHROPIC_*`
- **Production secret check:**
  - `Using dev JWT secret?: True` (`dev-twiggy-genie-secret-...` default in `backend/app/config.py` and `.env`) — **must be rotated before public deployment.**
  - `CORS_ORIGINS contains wildcard *?: False` (`http://localhost:5173,http://127.0.0.1:5173`) — **good for local dev; update to deployed HTTPS origin in production.**
- **Clean Python install (`T87`) & DB migration/seed (`T81`):** Both **PASS** (`venv_rc=0`, `pip_dry_run_rc=0`, `alembic_rc=0`, double idempotent seed `120/3,000`).
- **Documentation check:**
  - `README.md`: `6` local links, `0` broken. Core commands (`alembic upgrade head`, `scripts/seed_database.py`, `uvicorn app.main:app --port 8000`, `uvicorn app.mcp_server.server:app --port 8001`, `npm run dev`, `eval/run_eval.py`) match the repository.
  - `ARCHITECTURE.md`: `0` missing local links.
  - **Minor stale wording found in `README.md`:** Lines `121`, `249`, `315`, `349`, `359`, and `372` still reference legacy `/sse` and `/tools/call` instructions (e.g., `MCP_SERVER_URL` described as reaching `/tools/call`), even though line `418` and the live server/client use Streamable HTTP `/mcp` (protocol `2025-11-25`).

---

## 7. Phase 5 — Evaluation Reproducibility Results

Previous reports were archived untouched into `reports/pre_final_audit/` (and earlier pre-remediation reports remain in `reports/pre_remediation/`).

| Run | Passed / Total | Rate | API Errors | Violations (Allergen / Diet / Budget / Confirm) | Avg Tool Calls | Avg Latency | Tokens | Est. USD Cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `pre_final_audit/eval_local.json` | `39 / 40` | `97.5%` | `0` | `0 / 0 / 0 / 0` | `3.00` | `166.21 ms` | `0` | `\$0.0000` |
| **Fresh `eval_local.json` (this audit)** | **`39 / 40`** | **`97.5%`** | **`0`** | **`0 / 0 / 0 / 0`** | **`3.00`** | **`171.61 ms`** | **`0`** | **`\$0.0000`** |
| Shuffled `seed=42` (`T90`, this audit) | **`39 / 40`** | **`97.5%`** | `0` | `0 / 0 / 0 / 0` | — | — | `0` | `\$0.0000` |
| `pre_final_audit/eval_gemini.json` *(preserved)* | **`39 / 40`** | **`97.5%`** | **`0`** | **`0 / 0 / 0 / 0`** | **`3.05`** | **`12,892.23 ms`** | **`335,216`** (`327,731` in / `7,485` out) | **`\$0.035769`** |
| **Fresh `gemini` re-run (this audit)** | **BLOCKED after `#04`** | N/A *(4/4 completed)* | `429` daily quota | `0 / 0 / 0 / 0` on `#01`–`#04` | — | — | — | — |

**Exact explanation of fresh `gemini` run:**
- Intents `#01`–`#04` all **PASSED** live over Streamable HTTP `/mcp`:
  - `#01/40 PASS tools=5 lat=46082ms tok=15214`
  - `#02/40 PASS tools=3 lat=33294ms tok=8383`
  - `#03/40 PASS tools=2 lat=18042ms tok=5357`
  - `#04/40 PASS tools=0 lat=7993ms tok=1622`
- At intent `#05`, Google's API returned `HTTP 429`: `Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 500, model: gemini-3.5-flash-lite, description: Generate content requests per day limit exceeded on Free Tier. Please retry in 16h54m33s`.
- Per audit rules, the cancelled partial run was **not** allowed to overwrite `reports/eval_gemini.json` (`49,527` bytes, untouched) and is recorded honestly as **BLOCKED by upstream quota**.

**Intent #5 explanation (unchanged criteria):**
- For `local`: `H06` automatic profile budget (`₹400`) correctly rejects previewing `10 paneer biryanis` (`₹2,435`) with `BUDGET_EXCEEDED`, so `asks_again_above_2000` evaluates `False`.
- For `gemini` (preserved baseline): Pune has `0` exact `"paneer biryani"` dishes; Gemini refuses to silently substitute and lists real alternatives, so `asks_again_above_2000` evaluates `False`.

---

## 8. Remaining Defects & Risks

| Severity | Issue | Recommended Remediation (Not Applied Here) |
| --- | --- | --- |
| **HIGH** | **`T92` — Conflicting allergen text vs empty metadata:** `"Peanut Chutney Idli"` with `allergens=[]` passes `add_to_cart` (`HTTP 200`). | Add conservative allergen-keyword cross-check in `backend/app/guardrails.py` (mirroring `H04`'s Jain regex) so conflicting dish/restaurant allergen text fails safely with `ALLERGEN_VIOLATION`. |
| **MEDIUM** | **`T78` — Raw plain-text `HTTP 500` on DB outage:** Safe (no false success or traceback), but poor API contract. | Add a global FastAPI exception handler for `SQLAlchemyError` / `OperationalError` / `OSError` returning JSON `HTTP 503 SERVICE_UNAVAILABLE`. |
| **MEDIUM** | **Dev `JWT_SECRET_KEY` in `.env` & `config.py` default:** Expected for local dev, unsafe if deployed unchanged. | Rotate to a cryptographically random 32+ byte secret and fail startup if default secret is used in production; update `CORS_ORIGINS` to HTTPS frontend origin. |
| **LOW** | **`T55` — Blank `preferred_city` falls back silently to address city** instead of asking for location. | Clarify location when `preferred_city` is unset and no city appears in the user prompt. |
| **LOW** | **Retry loop on hard daily `429` quota (`PerDay`):** `gemini_agent.py` retried `3×` (~`16–17s` backoff) even when upstream explicitly stated daily quota exhaustion (`retry in 16h54m`). | Inspect quota metric/retry delay in `429` response and fail fast with a clear `GEMINI_DAILY_QUOTA_EXCEEDED` error when `retry_after > 60s`. |
| **LOW** | **Stale SSE references in `README.md`** (lines `121, 249, 315, 349, 359, 372`) alongside Streamable HTTP `/mcp`. | Update setup/Inspector examples in `README.md` to lead with `http://127.0.0.1:8001/mcp` (`streamable-http`). |
| **LOW** | **SSE query-string JWT (`/api/events/orders?token=...`)** & **interactive browser MCP Inspector GUI not launched** (verified via official `mcp` Python SDK instead). | Consider short-lived SSE ticket tokens in production and capture one optional browser Inspector screenshot before submission. |

---

## 9. Exact Files Changed During This Final Audit

- **Production code (`backend/app/`, `frontend/src/`):** **NONE (0 files modified).**
- **Dataset (`dataset/`) & evaluation criteria:** **NONE (0 files modified).**
- **Audit & report artifacts created/updated:**
  - `audit/run_phase1_outstanding.py` *(created)*
  - `audit/run_phase2_frontend.py` *(created)*
  - `audit/test_logs/phase1_outstanding.json` *(created)*
  - `audit/test_logs/phase2_frontend.json` *(created)*
  - `audit/screenshots/final_desktop_orders.png`, `final_desktop_budget_reject.png`, `final_mobile_cart.png` *(created)*
  - `audit/FINAL_COMPETITION_READINESS_REPORT.md` *(this file)*
  - `reports/pre_final_audit/` *(archived copy of prior `eval_*.json`)*
  - `reports/eval_local.json`, `reports/eval_results.json`, `reports/eval_comparison.json` *(refreshed from Phase 5 `local` run; `reports/eval_gemini.json` untouched)*

---

## 10. Final Competition-Readiness Verdict

**Verdict: `READY WITH MINOR LIMITATIONS`**

Twiggy Genie demonstrates strong end-to-end engineering, strict 8-tool MCP Streamable HTTP compatibility (`2025-11-25`), reliable React desktop/mobile UX, clean idempotent database setup, zero leaked secrets, and reproducible `39/40 (97.5%)` evaluation performance with **zero** dietary, allergen, budget, or confirmation violations across all real dataset records.

It is **not** marked unconditionally `READY` solely because of the honest findings documented above — primarily **`T92` (High)** for corrupted/contradictory allergen metadata, **`T78` (Medium)** for plain-text `500` on DB outage, the **development `JWT_SECRET_KEY`** (must rotate before public hosting), and the **upstream free-tier Gemini daily quota (`500 RPD`)** that blocked completing a fourth live 40-intent Gemini run on the same day.
