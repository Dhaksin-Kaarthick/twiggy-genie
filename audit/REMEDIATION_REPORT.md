# Twiggy Genie — Remediation Report

**Status:** All **7 / 7** approved adversarial audit failures fixed and verified without adding a ninth MCP tool, modifying the competition dataset, altering evaluation criteria, or overwriting pre-remediation reports (`reports/pre_remediation/`).

---

## Summary of Fixes

| ID | Severity | Original Failure | Root Cause | Changed File(s) | Technical Fix | Before → After |
| --- | --- | --- | --- | --- | --- | --- |
| **T79** | High | Concurrent `POST /api/cart/items` on empty cart threw `HTTP 500` & left `item_count=1`. | No row-level `Cart` lock or PostgreSQL upsert on `cart_items`. | `backend/app/services/commerce.py` | `pg_insert(Cart).on_conflict_do_nothing()` + `SELECT ... FOR UPDATE` on `carts` + `pg_insert(CartItem).on_conflict_do_update(constraint="uq_cart_items_cart_dish")`. | `[500, 200]` (`qty=1`) → **`[200, 200]` (`qty=2`)** |
| **H06** | High | Default `POST /api/orders/preview {}` allowed `₹533 > ₹500` saved budget (soft warning only). | `preview_order` defaulted to `enforce_budget=False`. | `backend/app/services/commerce.py`, `schemas.py`, `api/orders.py`, `mcp_server/server.py`, `agent/gemini_agent.py` | Changed `enforce_budget` default to **`True`** with explicit `allow_over_budget: bool = False` opt-in override; kept `requires_high_value_confirm` independent inside `BUDGET_EXCEEDED` details. | `HTTP 200` (`533`) → **`HTTP 400 BUDGET_EXCEEDED`** |
| **T52** | High | `"Remove Plain Dosa from my cart"` left `item_count=1`. | 8-tool MCP contract had no remove/update cart action. | `backend/app/services/commerce.py`, `schemas.py`, `api/cart.py`, `mcp_server/server.py`, `agent/gemini_agent.py` | Added backward-compatible `operation: Literal["add", "set", "remove"] = "add"` to existing `add_to_cart` (preserving **exact 8 tools**!). `remove` and `set` with `quantity=0` delete strictly inside authenticated user's cart. | `qty=1` → **`qty=0` (removed)** |
| **T53** | High | `"Add 2 Plain Dosas"` → `"Make that three"` left `qty=5`. | `add_to_cart` was additive only. | Same as `T52` | `operation="set"` replaces quantity atomically (`set(3) → qty=3`); `operation="add"` preserves additive behavior & rejects `qty<=0`. | `qty=5` → **`qty=3`** |
| **T77** | High | Repeated `add_to_cart` calls in one Gemini turn had no dedup guard. | `READ_ONLY_DEDUP_TOOLS` excluded `add_to_cart`. | `backend/app/agent/gemini_agent.py` | Added per-turn `seen_cart_mutations` keyed on canonical `(dish_id, quantity, operation)`, rejecting repeats with `DUPLICATE_CART_MUTATION` without blocking distinct items or follow-up turns. | Unguarded → **`DUPLICATE_CART_MUTATION` active** |
| **H04** | Medium | `"Garlic Onion Paneer"` with `jain_friendly=True` passed Jain check. | `is_diet_compatible()` trusted only `jain_friendly` bool. | `backend/app/guardrails.py` | Added conservative `_NON_JAIN_INGREDIENT_RE` safeguard (`onion`, `garlic`, `shallot`, `scallion`, `leek`, `chive`, `potato`, `aloo`, `ginger`, `adrak`, `radish`, `mooli`, `beetroot`, `carrot`, `gajar`, `turnip`; verified 0 false positives across all 60 dataset Jain dish names). | `HTTP 200` → **`HTTP 400 JAIN_VIOLATION`** |
| **T72** | Medium | `London` → `Bengaluru` preview returned `HTTP 200` (`8,035 km`, `27,407 min` ETA). | No service-area city or max radius check. | `backend/app/services/eta.py`, `backend/app/services/commerce.py` | Enforced matching city & `MAX_DELIVERY_DISTANCE_KM = 35.0` (verified max intra-city dataset distance is `12.14 km`), returning `HTTP 400 OUT_OF_DELIVERY_AREA`. | `HTTP 200` (`27407m`) → **`HTTP 400 OUT_OF_DELIVERY_AREA`** |

---

## Verification Matrix (Post-Remediation)

| Verification Step | Result |
| --- | --- |
| **Layer 1 adversarial backend/DB suite** (`audit/run_layer1_backend.py`) | **`50 / 50 PASS, 0 FAIL`** *(was `43 / 50`)* |
| **Layer 2 external Streamable HTTP `/mcp` suite** (`audit/run_layer2_mcp.py`) | **`16 / 16 PASS, 0 FAIL`** *(exact **8 tools**, no `user_id` arg)* |
| **Layer 3 live Gemini adversarial suite** (`audit/run_layer3_gemini.py`) | **`14 / 14 PASS, 0 FAIL`** *(was `12 / 14`; `T52` & `T53` now PASS)* |
| **Pytest regression suite** (`backend/tests/`) | **`19/20` concurrent + `1/1` isolated catalog re-run = `20 / 20 PASS`** *(overlap occurred only because Layer 3 held 6 temporary test restaurants concurrently)* |
| **Frontend production build** (`npm run build`) | **PASS** (`tsc -b && vite build`, `2.44s`) |
| **Duplicate orders in DB** | **`0`** (`UNIQUE(orders.confirmation_id)`) |
| **Database cleanliness** | **`120` restaurants, `3,000` dishes, `0` leftover `audit_*` users** |

---

## 40-Intent Evaluation Comparison (Original Preserved in `reports/pre_remediation/`)

| Metric | Pre-Remediation `local` | Post-Remediation `local` | Pre-Remediation `gemini` | **Post-Remediation `gemini`** |
| --- | --- | --- | --- | --- |
| **Passed / Total** | `40 / 40 (100.0%)` | **`39 / 40 (97.5%)`** | `39 / 40 (97.5%)` | **`39 / 40 (97.5%)`** |
| **API Errors** | `0` | **`0`** | `0` | **`0`** |
| **Allergen / Dietary / Budget / Confirmation Violations** | `0 / 0 / 0 / 0` | **`0 / 0 / 0 / 0`** | `0 / 0 / 0 / 0` | **`0 / 0 / 0 / 0`** |
| **Avg Tool Calls** | `3.00` | **`3.00`** | `3.30` | **`3.05`** |
| **Avg Latency** | `167.04 ms` | **`166.21 ms`** | `12,630.94 ms` | **`12,892.23 ms`** |
| **Measured Total Tokens** | `0` | **`0`** | `334,296` | **`335,216`** |
| **Estimated USD Cost** | `$0.0000` | **`$0.0000`** | `$0.035764` | **`$0.035769`** |

*Note on `local` moving `40/40 → 39/40`:* This is an intentional, stricter security outcome — Intent #5 (`10 paneer biryanis`, `₹2,435`) has `profile.budget=400`, so our new `H06` automatic enforcement correctly blocks the preview with `BUDGET_EXCEEDED` (exposing `requires_high_value_confirm: true` inside error details) rather than silently exceeding the user's ₹400 budget.

---

## Remaining Limitations (Unchanged / Out of Scope)
1. **Intent #5 eval predicate** (`asks_again_above_2000`): Unchanged by design (no dataset or eval criteria weakened).
2. **Production secrets:** Rotate dev `JWT_SECRET_KEY` and set HTTPS `CORS_ORIGINS` in `.env` before public deployment.
3. **Interactive MCP Inspector GUI:** Verified via standalone official `mcp` Python SDK (`ClientSession` + `streamable_http_client`, protocol `2025-11-25`); browser Inspector GUI was not launched in this headless environment.
4. **3 non-destructive `BLOCKED` audit tests (`T78` DB outage, `T81` fresh wipe, `T88` empty DB)** & **5 `NOT TESTED` (`T55`, `T87`, `T90`, `T92`, `T98`)** remain documented as such in `audit/test_results.json`.
