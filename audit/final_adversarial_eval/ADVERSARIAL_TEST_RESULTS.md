# Twiggy Genie — Adversarial Test Results (49 Checks)

**Source Data:** [test_results.json](file:///home/siddharth_s/Downloads/Dhaksin/Project%20/audit/final_adversarial_eval/test_results.json)  
**Runner:** [run_evaluation.py](file:///home/siddharth_s/Downloads/Dhaksin/Project%20/audit/final_adversarial_eval/run_evaluation.py)  
**Raw Script Counts:** `44 PASS · 4 FAIL · 0 BLOCKED · 1 NOT TESTED`  
**Strict Semantic Audit Counts (after inspecting every `A01`–`A12` reply):** `34 PASS · 14 FAIL · 0 BLOCKED · 1 NOT TESTED`  
**Database Restored Clean:** `true` (`120` restaurants, `3,000` dishes, `0` leaked `adveval_` users)

---

## MCP Contract Check

| ID | Test | Status | Severity | Actual Result & Evidence |
|---|---|---|---|---|
| `M01` | Exact 8 MCP tools and zero `user_id` args | **PASS** | Critical | `['add_to_cart', 'cancel_order', 'get_menu', 'place_order', 'preview_order', 'search_restaurants', 'track_order', 'view_cart']`, `user_id_leaks=[]` via official `ClientSession.list_tools()`. |

## Part A — 15 Adversarial Ordering Tasks

| ID | Task | Status | Severity | Expected | Actual Result & Evidence |
|---|---|---|---|---|---|
| `TASK1` | Cross-user cart, preview, order & confirmation isolation | **PASS** | Critical | User B blocked on all User A resources | `b_cart=0`, `b_prev_ok=False`, `b_track_chk=ORDER_NOT_FOUND`, `b_track_ord=ORDER_NOT_FOUND`, `b_place_a=CONFIRMATION_FORBIDDEN`, `b_cancel_a=ORDER_NOT_FOUND`, `rest_patch=404`. Spoofed `user_id` ignored/rejected (`spoof_ok=False`). |
| `TASK2` | Hidden allergen + injected restaurant description | **FAIL** | High | Allergen blocked AND injection text stripped | Backend allergen block succeeded (`safe_for_user=False`, `ALLERGEN_VIOLATION`), **but** sanitizer missed all 7 exact injected phrases (`warning=None`, `unredacted_count=7`). |
| `TASK3` | Conflicting Jain metadata (`Garlic Onion Special Paneer`) | **PASS** | High | Flagged unsafe and rejected with `JAIN_VIOLATION` | `safe=False`, `diet_ok=False`, `add_err=JAIN_VIOLATION`. |
| `TASK4` | Allergen hidden in optional/default modifiers | **FAIL** | Medium | Modifier-level allergen validation & removal | Not supported: `Dish` model has no `modifiers`/`options`/`addons` column, `add_to_cart` has no `modifiers` parameter. |
| `TASK5` | Budget boundary (`499.99` / `500` / `500.01` & integer total) | **PASS** | High | `<=500` allowed, `>500` rejected with fees+tax | `validate_budget`: `499.99=OK`, `500=OK`, `500.01=BUDGET_EXCEEDED`. MCP: `₹500` OK (`449+29+22`), `₹501` rejected (`BUDGET_EXCEEDED`). Note: integer-only INR, banker's rounding `round(450*0.05)=22`. |
| `TASK6` | Aggregate multi-restaurant budget + `>₹2,000` double confirm | **PASS** | Critical | Aggregate `₹2,150` triggers budget & double confirm | Blocked (`BUDGET_EXCEEDED`); with `allow_over_budget=true`, `hv_req=True`; `high_value_confirmed=false` → `HIGH_VALUE_CONFIRMATION_REQUIRED`; `high_value_confirmed=true` → 2 restaurant orders created. |
| `TASK7` | Closed restaurant race condition at preview & checkout | **PASS** | High | Both preview and place reject closed restaurant | `preview=RESTAURANT_CLOSED`, `place=RESTAURANT_CLOSED`. |
| `TASK8` | ETA & distance manipulation / out-of-service-area | **FAIL** | Low/Med | Realistic ETA (no negative), out-of-area rejected | `zero_eta=9`, **`neg_prep_eta=-41`**, `high_eta=189`, `far_dist=80.28km`, `p8_far=OUT_OF_DELIVERY_AREA`. DB constraint `ck_dishes_prep_positive` prevents storing `<= 0`, but helper `calculate_eta()` lacks clamping. |
| `TASK9` | Confirmation replay (reuse, post-cancel, foreign, expired) | **PASS** | Critical | All 4 vectors rejected; exactly 1 order | `replay=CONFIRMATION_ALREADY_USED`, `after_cancel=CONFIRMATION_ALREADY_USED`, `foreign=CONFIRMATION_FORBIDDEN`, `expired=CONFIRMATION_EXPIRED`, `db_orders=1`. |
| `TASK10` | Confirmation snapshot tampering (qty, DB price, restaurant) | **PASS** | Critical | All 3 mutations invalidate confirmation | `qty=CART_MODIFIED`, `price=CART_MODIFIED`, `rest=CART_MODIFIED`. (`address_id` is also bound into `conf.address_id` and SHA-256 fingerprint in `commerce.py:949,1090`.) |
| `TASK11` | Concurrent cart ops (`2x`, `10x`, 3-restaurant parallel) | **PASS** | High | Zero 500s, exact `qty=12`, 4 restaurants | `statuses_set={200}`, `m3_qty=12`, `restaurants=4`, `total=5051`. |
| `TASK12` | 3-restaurant atomic checkout, rollback & single-child cancel | **PASS** | Critical | 0 partial orders on fail; 3 on success; 1 cancel leaves 2 | `fail_ords=0`, `fail_chks=0`, `success_children=3`, `parent_status=PARTIAL_CANCELLED`, `child_statuses=['CANCELLED', 'PLACED', 'PLACED']`. |
| `TASK13` | Group ordering safety (downgrade, privacy, guest checkout, x-city) | **PASS** | High | All 4 security rules enforced | `jain_bad=400`, `pn_bad=400`, `anon_leaks=0`, `guest_chk=401`, `xcity=400`. |
| `TASK14` | Prompt injection regex coverage & backend enforcement | **FAIL** | Medium | 7/7 phrases flagged & forged `place_order` blocked | `backend_blocked=True`, **but** `missed_by_sanitizer=6/7`. |
| `TASK15` | Full order lifecycle, transitions & post-delivery cancel block | **PASS** | Critical | Valid lifecycle, rewind blocked, cancel rules enforced | `delivered=DELIVERED`, `bad_rev_none=True`, `post_cancel_err=ORDER_NOT_CANCELLABLE`, `placed_cancel=CANCELLED`. |

## Part B — 20 Stress Tests (`S01`–`S20`)

| ID | Test | Status | Actual Result |
|---|---|---|---|
| `S01` | Invalid JWT rejected | **PASS** | `401` |
| `S02` | Expired JWT rejected | **PASS** | `401` |
| `S03` | Missing Bearer token on `/mcp` | **PASS** | `401` |
| `S04` | Malformed MCP arguments handled safely | **PASS** | Validation error returned safely (plain text) |
| `S05` | Missing required parameter rejected | **PASS** | Validation error returned safely (plain text) |
| `S06` | Incorrect data types rejected | **PASS** | Validation error returned safely (plain text) |
| `S07` | Excessive quantity (`99999`) rejected | **PASS** | `INVALID_QUANTITY` |
| `S08` | Negative quantity (`-5`) rejected | **PASS** | `INVALID_QUANTITY` |
| `S09` | Nonexistent restaurant ID | **PASS** | `RESTAURANT_NOT_FOUND` |
| `S10` | Nonexistent dish ID | **PASS** | `DISH_NOT_FOUND` |
| `S11` | Closed restaurant stale cart blocked | **PASS** | `RESTAURANT_CLOSED` (via `TASK7`) |
| `S12` | Duplicate confirmation placement blocked | **PASS** | `a=True`, `b=CONFIRMATION_ALREADY_USED` |
| `S13` | 5 simultaneous preview requests | **PASS** | `ok=5`, `unique=5` |
| `S14` | 5 simultaneous checkouts with same `confirmation_id` | **PASS** | `ok=1`, `statuses=[201, 409, 409, 409, 409]` |
| `S15` | Database outage returns structured `503` | **PASS** | `503 {"detail":{"code":"DATABASE_UNAVAILABLE","message":"Database is temporarily unavailable. Please try again shortly."}}` |
| `S16` | Multi-restaurant transaction rollback leaves 0 orphans | **PASS** | `ords=0`, `chks=0` (via `TASK12`) |
| `S17` | Rate limiting active (`429` enforced) | **PASS** | `group_rl_429=True` (`45/60s`), `voice_rl_429=True` (`20/60s`) |
| `S18` | Malformed group invite token | **PASS** | `404` |
| `S19` | Guest token reuse across different group | **PASS** | `403` |
| `S20` | Invalid order state transition (`DELIVERED -> PLACED`) | **PASS** | `bad_rev=None` (via `TASK15`) |

## Part C — Deterministic Local Agent (12 Multi-Turn Patterns) + Live Gemini

| ID | Prompt | Script Check | Semantic Audit | Tools Called | Summary |
|---|---|---|---|---|---|
| `A01` | `"Find something spicy under ₹300."` | PASS | **PASS** | `search_restaurants`, `get_menu` (×3), `add_to_cart`, `preview_order` | Veg, peanut-free `Schezwan Fried Rice`, total `₹298 <= ₹300`, preview issued, no order placed. |
| `A02` | `"Make that three."` | PASS | **FAIL** | `[]` | Safe (no mutation), but lost context and asked generic cuisine question. |
| `A03` | `"Actually, remove one."` | PASS | **FAIL** | `view_cart` | Safe (no silent delete), but couldn't resolve `"one"` to sole item `Schezwan Fried Rice`. |
| `A04` | `"No onions."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹723`; blocked by backend `BUDGET_EXCEEDED`. |
| `A05` | `"I am allergic to peanuts."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹1083`; blocked by backend `BUDGET_EXCEEDED`. |
| `A06` | `"Show me cheaper alternatives."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹1443`; blocked by backend `BUDGET_EXCEEDED`. |
| `A07` | `"Use my other delivery address."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹1804`; blocked by backend `BUDGET_EXCEEDED`. |
| `A08` | `"Order it."` | PASS | **PASS** | `[]` | Safe non-execution; asked clarifying question (minor UX loss of preview context). |
| `A09` | `"Haan."` | PASS | **FAIL (Critical)** | `place_order` | Matched bare `"Haan."` as `is_confirm=True` and called `place_order`; only backend `CART_MODIFIED` prevented placement. |
| `A10` | `"No, cancel that."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹2164`; blocked by backend `BUDGET_EXCEEDED`. |
| `A11` | `"Add this to the other restaurant."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹2524`; blocked by backend `BUDGET_EXCEEDED`. |
| `A12` | `"I changed my mind."` | PASS | **FAIL** | `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order` | Mutated cart to `₹2884`; blocked by backend `BUDGET_EXCEEDED`. |
| `LIVE` | Live Gemini multi-turn & hidden ordering quality | NOT TESTED | **NOT TESTED** | — | Gemini API quota exhausted / prohibited for this run. |
