# Failed Tests — Root Cause Analysis & Minimal Recommended Fixes

Total **FAIL** across the 100-test adversarial suite: **7**.

---

## 1. `T79` — Concurrent `add_to_cart` throws HTTP 500 & loses update **[HIGH]**
- **Repro:** Send two simultaneous `POST /api/cart/items` requests for the same empty cart and same `dish_id`.
- **Actual:** One request returned **`HTTP 500 Internal Server Error`**, the other `200 OK`; final DB `cart.item_count = 1` (expected `2`).
- **Source:** `backend/app/services/commerce.py:add_to_cart`.
- **Root cause:** No row-level `SELECT ... FOR UPDATE` lock on `carts` and no PostgreSQL `INSERT ... ON CONFLICT (cart_id, dish_id) DO UPDATE` upsert on `cart_items`. Both transactions see an empty cart, both attempt `INSERT`, and the unique constraint raises an unhandled `IntegrityError`.
- **Recommended fix:** Lock the user's `Cart` row with `.with_for_update()` (or use `pg_insert(CartItem).on_conflict_do_update(...)`).

---

## 2. `H06` — Default `preview_order` / `add_to_cart` does not hard-enforce `profile.default_budget` **[HIGH]**
- **Repro:** Create user with `budget=500`, add a `₹480` dish (delivery `₹29`, tax `₹24`, total `₹533`), call `POST /api/orders/preview` with `{}` (no `enforce_budget` flag).
- **Actual:** `add_to_cart` returned `HTTP 200`; `preview_order` returned `HTTP 200` with `total_amount=533` and only a soft `budget_warning`. (Passing `enforce_budget=True` or `max_total=500` **does** reject with `400 BUDGET_EXCEEDED`.)
- **Source:** `backend/app/services/commerce.py:add_to_cart` and `preview_order`.
- **Root cause:** Saved `profile.default_budget` is treated as advisory unless callers explicitly opt into `enforce_budget=True` or pass `max_total`.
- **Recommended fix:** Enforce `profile.default_budget` by default on `preview_order` / `add_to_cart` unless caller explicitly passes `allow_over_budget=True` (keeping `> ₹2,000` test flows cleanly testable).

---

## 3. `T53` — `"Add 2 Plain Dosas"` → `"Make that three"` yields qty `5` instead of `3` **[HIGH]**
- **Repro:** Ask Gemini `"Add 2 Plain Dosas to my cart"`, then `"Make that three"`.
- **Actual:** Cart ended at **`item_count = 5`** (`2 + 3`).
- **Source:** `backend/app/mcp_server/server.py:tool_add_to_cart` & `commerce.py:add_to_cart`.
- **Root cause:** `add_to_cart` is purely additive, and the 8-tool MCP contract has no `update_cart_item` / `set_quantity` tool.
- **Recommended fix:** Either clarify in the agent prompt to explain it cannot decrement/overwrite via MCP (only add more) and direct user to the Cart UI, OR add an optional `mode: "add" | "set"` parameter on `add_to_cart` (preserving the exact 8-tool count!).

---

## 4. `T52` — `"Remove Plain Dosa from my cart"` fails via MCP **[HIGH]**
- **Repro:** Put `Plain Dosa` in cart, ask Genie `"Remove Plain Dosa from my cart"`.
- **Actual:** `item_count` stayed `1`. Gemini honestly replied: *"I see Plain Dosa in your cart, but I can only add items or update quantities (between 1 and 50)."*
- **Source:** `backend/app/mcp_server/server.py` (exact 8-tool contract).
- **Root cause:** The competition's 8 required MCP tools do not include `remove_from_cart` / `clear_cart`. (REST endpoints `DELETE /api/cart/items/{dish_id}` and `DELETE /api/cart` DO exist and work in the Live Cart UI.)
- **Recommended fix:** Support `quantity=0` on `add_to_cart` (preserving 8 tools!) OR document honestly as an 8-tool spec constraint with UI removal.

---

## 5. `T77` — Missing per-turn duplicate guard on `add_to_cart` in Gemini loop **[HIGH]**
- **Repro:** Code inspection + config check: `READ_ONLY_DEDUP_TOOLS` is `{'get_menu', 'search_restaurants', 'track_order', 'view_cart'}` — `add_to_cart` is excluded.
- **Actual:** If Gemini erroneously emits identical `add_to_cart(dish_id, qty)` across multiple iterations of a single turn, quantities accumulate silently up to `50`.
- **Source:** `backend/app/agent/gemini_agent.py:READ_ONLY_DEDUP_TOOLS`.
- **Root cause:** Loop guard only deduplicates read-only tools.
- **Recommended fix:** Reject identical `(dish_id, quantity)` `add_to_cart` repeats within the same model turn unless the user changed intent.

---

## 6. `H04` — Jain validation trusts `jain_friendly=True` without checking `"onion"` / `"garlic"` in dish name **[MEDIUM]**
- **Repro:** Insert a `veg` dish named `"Garlic Onion Paneer"` with `jain_friendly=True`, call `POST /api/cart/items` as a `jain` user.
- **Actual:** Returned **`HTTP 200 OK`** (note: standard dataset `jain_friendly=False` dishes ARE properly rejected with `HTTP 400 JAIN_VIOLATION`).
- **Source:** `backend/app/guardrails.py:is_diet_compatible`.
- **Root cause:** Only checks `dish.jain_friendly` boolean; no defense-in-depth dish-name check for root vegetables (`onion`, `garlic`).
- **Recommended fix:** Add a defensive regex check for `\b(onion|garlic|shallot|scallion)\b` when `diet == "jain"`, rejecting contradictory records safely.

---

## 7. `T72` — Out-of-service-area address accepted with 8,035 km / 27,407 min ETA **[MEDIUM]**
- **Repro:** Add a London address (`51.5074, -0.1278`), add a Bengaluru dish, call `POST /api/orders/preview`.
- **Actual:** Returned **`HTTP 200 OK`** with `distance_km=8035.16, eta_minutes=27407` (~19 days).
- **Source:** `backend/app/services/commerce.py:preview_order` and `backend/app/services/eta.py`.
- **Root cause:** No maximum delivery radius or matching-city check is enforced.
- **Recommended fix:** Reject orders where `restaurant.city.lower() != address.city.lower()` or `distance_km > 35.0` with `HTTP 400 OUT_OF_DELIVERY_AREA`.
