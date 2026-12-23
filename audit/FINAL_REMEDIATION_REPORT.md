# Twiggy Genie — Final Safety & Reliability Remediation Report

**Date:** 2026-12-23  
**Scope:** Remediated the three remaining failures identified in `audit/FINAL_COMPETITION_READINESS_REPORT.md` (`T92`, `T78`, `T55`) with minimal, targeted changes.  
**Preserved:** Exact **8-tool** MCP contract, existing DB schema (zero migrations added), original competition dataset (`dataset/`), original evaluation criteria, and all prior audit/evaluation reports (`reports/pre_remediation/`, `reports/pre_final_audit/`, `reports/eval_*.json`, `audit/FINAL_COMPETITION_READINESS_REPORT.md`).

---

## 1. Summary — Before vs. After

| ID | Severity | Issue | Before | After |
| --- | --- | --- | --- | --- |
| **T92** | **HIGH** | Allergen metadata contradiction (`"Peanut Chutney Idli"` with `allergens=[]`) | `HTTP 200 OK` (allowed into cart) | **`HTTP 400 ALLERGEN_VIOLATION`** uniformly across `search_restaurants`, `get_menu`, `add_to_cart`, and `preview_order` (`0` false positives across all `3,000` dataset dishes) |
| **T78** | **MEDIUM** | Unreachable PostgreSQL returned raw plain-text `HTTP 500` | `STATS=500:Internal Server Error` \| `TOK=500:Internal Server Error` | **`HTTP 503` structured JSON `DATABASE_UNAVAILABLE`** across REST & MCP `/tools/call` (zero leaks; invalid JWT still `401`; non-DB errors never masked) |
| **T55** | **LOW** | Blank `preferred_city=""` silently fell back to saved address city | Called `search_restaurants` immediately (Bengaluru results) | **Asks clarifying question for city** without calling `search_restaurants` on both `local` and `gemini` paths; preserves explicit city, authorized saved address, non-discovery actions, and multi-turn inheritance |

---

## 2. Root Causes & Technical Fixes

### FIX 1 — `T92` (HIGH): Conservative Allergen Contradiction Detection
- **Root cause:** `find_allergen_conflicts()` in `backend/app/guardrails.py` intersected `user_allergens` only with structured `dish.allergens` (plus `dish.veg_type == "egg"`). Dishes whose names or ingredient text implied an allergen missing from `dish.allergens` (e.g., `"Peanut Chutney Idli"` with `allergens=[]`) bypassed enforcement.
- **Fix (`backend/app/guardrails.py`):**
  - Added conservative `_ALLERGEN_CONTRADICTION_PATTERNS` covering all 7 supported allergen categories: `peanut`, `tree_nut`, `dairy`, `egg`, `shellfish`, `soy`, and `gluten`.
  - Added `_ALLERGEN_NEGATION_PATTERNS` (e.g., `peanut-free`, `eggless`, `dairy-free`, `gluten-free pasta/bread/noodles/roti/toast/macaroni/spaghetti`) and `_DAIRY_NON_DAIRY_MASK_RE` (e.g., `peanut butter`, `almond milk`, `coconut milk`, `soy milk`, `oat milk`) applied **only** during text scanning so:
    - Structured `dish.allergens` metadata is **never** overridden by misleading negation text (`"Safe Nut-Free Cake"` with `allergens=['tree_nut']` remains blocked).
    - Second contradictory terms still trigger (`"Gluten-Free Pasta with Wheat"` and `"Peanut-Free Peanut Chutney"` are blocked).
    - Benign items (`"Peanut Butter Toast"` for dairy, `"Coconut Milk Curry"` for dairy, `"Glazed Donut"` for tree_nut, `"Idli Sambar"`) do not false-positive.
  - Added `find_allergen_contradictions(dish)` scanning `dish.name` plus optional `description`/`ingredients` attributes if present (zero schema change).
  - Wired into `find_allergen_conflicts()` and `validate_dish_for_profile()` (returning `details={"allergens": ..., "metadata_contradictions": ...}`), automatically covering **`search_restaurants`**, **`get_menu`**, **`add_to_cart`**, **`update_cart_item`**, **`view_cart`**, **`preview_order`**, and **`place_order`**.
- **Dataset parity check:** Executed `find_allergen_contradictions()` across all **3,000 real dishes** in `dataset/dishes.json` → **`0` false positives / contradictions**.

### FIX 2 — `T78` (MEDIUM): Structured HTTP 503 Database Outage Handling
- **Root cause:** Neither FastAPI (`backend/app/main.py`) nor the Starlette MCP server (`backend/app/mcp_server/server.py`) caught database connectivity exceptions (`OperationalError`, `InterfaceError`, `asyncpg` connection errors, `ConnectionRefusedError`). Unreachable PostgreSQL produced raw plain-text `HTTP 500 Internal Server Error` on REST and raw `str(exc)` inside MCP `INTERNAL_ERROR`.
- **Fix:**
  - `backend/app/database.py`: Added `DB_UNAVAILABLE_CODE = "DATABASE_UNAVAILABLE"`, `DB_UNAVAILABLE_MESSAGE`, and `is_db_unavailable_error(exc)` checking strictly for `OperationalError`, `InterfaceError`, `SATimeoutError`, `asyncpg` connection errors, `ConnectionRefusedError`/`ConnectionResetError`/`BrokenPipeError`/`socket.gaierror`, and `DBAPIError` with `connection_invalidated=True`. Explicitly excludes `ProgrammingError`, `IntegrityError`, `ValueError`, `KeyError`, and unrelated bugs.
  - `backend/app/main.py`: Added global FastAPI handlers for `SQLAlchemyError`, `OSError`, and `Exception` returning `HTTP 503` JSON `{"detail": {"code": "DATABASE_UNAVAILABLE", "message": "Database is temporarily unavailable. Please try again shortly."}}` only when `is_db_unavailable_error(exc)` is `True` (re-raising all other exceptions).
  - `backend/app/api/agent.py`: Updated `/api/agent/chat/stream` worker error handling to emit `code: "DATABASE_UNAVAILABLE"` on DB outages and a generic non-leaking message on unexpected errors.
  - `backend/app/mcp_server/server.py`: Added `_handle_tool_exception()` across all **8** `@mcp.tool` handlers returning `{"ok": false, "error": {"code": "DATABASE_UNAVAILABLE", "message": ...}}` on DB outages and non-leaking generic `"An internal error occurred while executing the tool."` otherwise. Updated `/tools/call` to return HTTP status **`503`** when `error.code == "DATABASE_UNAVAILABLE"`.

### FIX 3 — `T55` (LOW): Missing Preferred City Clarification
- **Root cause:** When `UserProfile.preferred_city` was explicitly blank (`""`), `gemini_agent.py` passed a blank city in its system prompt and `genie.py` proceeded without asking, causing silent fallback to Bengaluru/all-city results rather than clarifying the user's location.
- **Fix (`backend/app/agent/gemini_agent.py`, `backend/app/agent/genie.py`):**
  - Added `SUPPORTED_CITIES`, `extract_explicit_city()`, `user_authorized_saved_address()`, `get_saved_address_city()`, and `resolve_missing_city_clarification()`.
  - Only intervenes when `profile.preferred_city` is explicitly blank/missing (`""` or whitespace):
    - Explicit city in current or prior user turn → uses that city.
    - Explicit authorization of saved address (`"my saved address"`, `"my home address"`, `"my default address"`, `"use my address"`, `"near me"`) → uses saved address city.
    - Non-discovery actions (`track`, `cancel`, `view cart`, `preview`, `checkout`, `confirm`, `ORD-...`, `R###`, `D####`) → passes through unimpeded.
    - Ambiguous discovery request (e.g., `"Find restaurants for dinner"`) → returns a concise clarifying question listing supported cities (with an optional hint to say `"use my saved address"`) **without calling `search_restaurants`**.
  - Updated `_build_system_instruction()` to render `city=UNSET (...)` if ever reached with blank city.

---

## 3. Files Changed

**Modified production files (7):**
1. `backend/app/guardrails.py` (`T92`)
2. `backend/app/database.py` (`T78`)
3. `backend/app/main.py` (`T78`)
4. `backend/app/api/agent.py` (`T78`)
5. `backend/app/mcp_server/server.py` (`T78`)
6. `backend/app/agent/gemini_agent.py` (`T55`)
7. `backend/app/agent/genie.py` (`T55`)

**Modified test file (1):**
8. `backend/tests/test_budget_and_compaction.py` (isolated deterministic Bengaluru user + cleanup in `test_context_compaction_reduces_size_and_preserves_safety_fields`)

**Added test file (1):**
9. `backend/tests/test_final_safety_remediation.py` (`38` new tests covering `T92`, `T78`, `T55`)

**Generated verification outputs (no prior reports overwritten):**
- `audit/test_logs/layer1_results.json` (`50/50 PASS`)
- `audit/test_logs/layer2_mcp_results.json` (`16/16 PASS`)
- `reports/final_remediation/` (isolated 40-intent `local` eval; prior `reports/eval_*.json`, `reports/pre_final_audit/`, and `reports/pre_remediation/` untouched)
- `audit/FINAL_REMEDIATION_REPORT.md` (this file)

---

## 4. New Test Cases (`backend/tests/test_final_safety_remediation.py`)

All **38 / 38 PASS**:
- **`T92` (34 tests):**
  - 32 parametrized allergen contradiction cases covering `peanut`, `tree_nut`, `dairy`, `egg`, `shellfish`, `soy`, and `gluten` (contradictory empty metadata, authoritative metadata winning over negation text, plant/nut butter masks, negation phrases like `"Eggless Chocolate Cake"` / `"Gluten-Free Pasta"` vs `"Gluten-Free Pasta with Wheat"` / `"Peanut-Free Peanut Chutney"` / `"Dairy-Free Paneer"`, and non-matching substrings like `"Glazed Donut"` & `"Coconut Chutney Idli"`).
  - Optional `description` / `ingredients` text field scanning.
  - Live PostgreSQL end-to-end consistency test proving `"Peanut Chutney Idli"` (`allergens=[]`) is excluded in `search_restaurants`, marked unsafe in `get_menu`, blocked in `add_to_cart`, and blocked in `preview_order`.
- **`T78` (2 tests):**
  - Unit classification matrix proving `ConnectionRefusedError` and `OperationalError` → `True`, while `ProgrammingError`, `IntegrityError`, `ValueError`, and `KeyError` → `False`.
  - Isolated subprocess pointing `DATABASE_URL` to `postgresql+asyncpg://twiggy:secretpw@127.0.0.1:59999/nope` verifying `HTTP 503` JSON `DATABASE_UNAVAILABLE` across REST (`/api/restaurants/stats`, `/api/eval/token`, `/api/orders` w/ valid JWT) and MCP (`/tools/call` `search_restaurants`, `place_order`), zero leaks of `secretpw`/`59999`/`Traceback`/`SELECT `/`postgresql+asyncpg`/`Internal Server Error`, and invalid JWT still returning `HTTP 401`.
- **`T55` (2 tests):**
  - Matrix test: blank city asks, valid city proceeds, explicit city overrides, authorized saved address proceeds, non-discovery action passes through, multi-turn history inherits city.
  - Live DB test verifying both `local` and `gemini` paths ask for city with **zero** `search_restaurants` or LLM calls when `preferred_city=""`, and follow-up `"Find veg restaurants near my saved address"` proceeds cleanly.

---

## 5. Regression Verification Results

| Verification Check | Result | Notes |
| --- | --- | --- |
| **Compaction isolation test (`3×` consecutive)** | **`3 / 3 PASS`** | Deterministic Bengaluru profile created & cleaned up (`2.30s`, `2.28s`, `2.23s`); zero reliance on `demo@twiggygenie.local` or `audit_*` users |
| **New suite `test_final_safety_remediation.py`** | **`38 / 38 PASS`** | `T92`, `T78`, `T55` independently verified |
| **Existing `test_security_and_commerce.py`** | **`6 / 6 PASS`** | Auth, catalog/injection, closed restaurant, guardrails, confirmations, 8 MCP tools |
| **All non-Gemini pytest (`-k "not live_"`)** | **`57 / 57 PASS`** | `4` live Gemini tests deselected (`6.99s`); zero application failures |
| **Live Gemini pytest (`4` tests)** | **BLOCKED (upstream quota)** | Google AI Studio free-tier `HTTP 429` (`generate_content_free_tier_requests`, limit `500/day`); not an application bug |
| **Layer 1 backend/DB adversarial suite** | **`50 / 50 PASS`** | `0` failures, `23` temp audit users cleaned up |
| **Layer 2 external Streamable HTTP `/mcp` suite** | **`16 / 16 PASS`** | Protocol `2025-11-25`, exact **8 tools**, no `user_id` parameter |
| **Layer 3 live Gemini adversarial suite** | **BLOCKED (upstream quota)** | Same upstream `429` daily quota (`500/day`) |
| **40-intent `local` eval (`reports/final_remediation/`)** | **`39 / 40 (97.5%)`** | `0` API errors, `0` allergen/diet/budget/confirm violations, `3.00` avg tools, `232.29 ms` avg latency (only unchanged Intent #5 `H06` `profile.budget=400` predicate) |
| **Exact 8 MCP tools on `/health`** | **PASS** | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` |
| **Frontend production build (`npm run build`)** | **PASS** | `tsc -b && vite build` clean in `2.86s` |
| **Database integrity** | **PASS** | `120` restaurants, `3,000` dishes, `0` leftover `audit_*` users, `0` leftover `pytest_compact_*` users, `0` duplicate `confirmation_id` orders |
| **Dataset contradiction false-positive check** | **PASS** | `0` contradictions across all `3,000` real dishes in `dataset/dishes.json` |

---

## 6. Remaining Limitations

1. **Upstream Gemini free-tier daily quota (`500 RPD`):** Prevented re-running the `4` live Gemini pytest tests and Layer 3 adversarial suite (`HTTP 429` confirmed via direct ping). Prior verified post-remediation Gemini results remain archived untouched in `reports/eval_gemini.json` (`39/40`, `0` violations, `0` API errors) and `reports/pre_final_audit/eval_gemini.json`.
2. **Production secret rotation & docs hygiene (unchanged):** Rotate the dev `JWT_SECRET_KEY` and set HTTPS `CORS_ORIGINS` before public deployment; update stale `/sse` and `/tools/call` lines in `README.md` to lead with Streamable HTTP `/mcp`.
3. **Hard daily `429` fail-fast improvement (unchanged):** `gemini_agent.py` still retries `3×` on `HTTP 429` even when the upstream quota message specifies a multi-hour daily reset window.

---

## 7. Final Release Checklist

- [x] `T92`, `T78`, and `T55` remediated and independently verified (`38/38` new tests).
- [x] `test_context_compaction_reduces_size_and_preserves_safety_fields` isolated from `select(User).limit(1)` and verified deterministic (`3/3`).
- [x] All non-Gemini pytest tests pass (`57/57`).
- [x] Layer 1 (`50/50`) and Layer 2 (`16/16`) pass with zero failures.
- [x] Local 40-intent evaluation reproducible (`39/40`, `0` safety violations, stored separately in `reports/final_remediation/`).
- [x] Frontend production build passes (`npm run build`, `2.86s`).
- [x] Secret scan across all `14` modified/untracked files: `0` API keys or credentials found; `0` stray debug `print`/`breakpoint`/`pdb` calls in `backend/app/`.
- [x] `.env`, `dataset/restaurants.json`, `dataset/dishes.json`, and `dataset/intents.json` confirmed ignored via `.gitignore`.
- [x] Original dataset files (`Dec 21 05:41`), evaluation criteria, and prior audit/eval reports preserved unchanged.
- [x] Exactly **8** MCP tools exposed (no `user_id` parameter).
- [x] Database clean (`120` restaurants, `3,000` dishes, `0` leftover `audit_*`/`pytest_compact_*` users, `0` duplicate `confirmation_id` orders).
- [ ] **Git commit awaiting explicit user approval** (no automatic commit performed).

All cleanup and release-verification steps are complete. Stopping here pending approval to commit.
