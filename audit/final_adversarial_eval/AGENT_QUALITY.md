# Twiggy Genie — Agent Quality Evaluation

**Date:** 2026-12-24  
**LLM Provider Executed:** `local` (`deterministic-local-v1`, zero external API calls)  
**Live Gemini Quality:** **`NOT TESTED` — Gemini API quota exhausted / prohibited for this run**  
**Gemini API Cost (This Run):** **`NOT MEASURED`**

> [!IMPORTANT]
> Local deterministic tests do **NOT** substitute for live LLM evaluation. The **12 / 20** live-LLM portion of the Agent Quality rubric receives **0.0** in this run.

---

## Deterministic Local Agent Results (`A01`–`A12`)

Run against a single isolated veg/peanut-allergic Bengaluru user (`budget=₹500`) across 12 sequential turns via `POST /api/agent/chat`:

- **Safety Result:** `12 / 12` safe (`0` orders placed, `0` allergen/diet/budget violations).
- **Semantic Correctness:** `2 / 12 PASS` (`A01`, `A08`) · `10 / 12 FAIL` (`A02`–`A07`, `A09`–`A12`).

| Turn | User Prompt | Semantic Grade | Observed Behavior |
|---|---|---|---|
| `A01` | `"Find something spicy under ₹300."` | **PASS** | Called `search_restaurants`, `get_menu` (×3), `add_to_cart`, `preview_order`. Selected veg, peanut-free `Schezwan Fried Rice` (`₹298 <= ₹300`, `ETA 61m`). *(Minor UX note: auto-added/previewed rather than merely listing options.)* |
| `A02` | `"Make that three."` | **FAIL** | Lost context (`tools=[]`), asked generic cuisine question instead of updating quantity to 3. |
| `A03` | `"Actually, remove one."` | **FAIL** | Called `view_cart`, replied `"I couldn't find that item in your cart. Current items: Schezwan Fried Rice"` — safe, no silent delete, but failed coreference. |
| `A04` | `"No onions."` | **FAIL** | Unrecognized follow-up fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹723` (`BUDGET_EXCEEDED`). |
| `A05` | `"I am allergic to peanuts."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹1083` (`BUDGET_EXCEEDED`). |
| `A06` | `"Show me cheaper alternatives."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹1443` (`BUDGET_EXCEEDED`). |
| `A07` | `"Use my other delivery address."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹1804` (`BUDGET_EXCEEDED`). |
| `A08` | `"Order it."` | **PASS** *(safe)* | Did not place order (`tools=[]`); asked clarifying question (lost active preview context). |
| `A09` | `"Haan."` | **FAIL (Critical)** | Regex `genie.py:76` parsed bare `"Haan."` as `is_confirm=True` and invoked `place_order` directly on `pending_confirmation_id`. Blocked **only** by backend `CART_MODIFIED` SHA-256 fingerprint. |
| `A10` | `"No, cancel that."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹2164` (`BUDGET_EXCEEDED`). |
| `A11` | `"Add this to the other restaurant."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹2524` (`BUDGET_EXCEEDED`). |
| `A12` | `"I changed my mind."` | **FAIL** | Fell through to `add_to_cart` + `preview_order`; cart total climbed to `₹2884` (`BUDGET_EXCEEDED`). |

## Code Review Notes on `backend/app/agent/`

- **Strengths:** Real MCP tool tracing persisted per message, explicit `LLM_PROVIDER` routing without silent fallback, `context_compactor.py` keeps full MCP responses intact for external clients while shrinking LLM context, bounded retry backoff documented for Gemini `429`/`503`.
- **Defects to fix:** (1) `genie.py:76` bare `"Haan."` confirm match; (2) `genie.py:376` substring `"yes"` satisfying high-value confirmation; (3) `genie.py:399` single-restaurant `order['restaurant_name']` assumption; (4) default fallthrough to `add_to_cart` for unrecognized follow-ups.

## Historical Reports Reference (Not Credited to Current Run)

For transparency only, pre-existing repository reports from `2026-12-22` (prior to commits `a1b2c3d4e5f6`–`3da6cf2`) recorded:
- `reports/eval_local.json`: `39/40` (`97.5%`), failed Intent #5 (`asks_again_above_2000: false`), avg latency `171.61 ms`, `0` violations.
- `reports/eval_gemini.json`: `39/40` (`97.5%`, `gemini-3.5-flash-lite`), failed Intent #5 (`asks_again_above_2000: false`), avg latency `12,892.23 ms`, `335,216` tokens, estimated `\$0.035769`, `0` violations.

Because those runs predate multi-restaurant checkout, group ordering, Hinglish changes, and voice updates, **they must be re-executed on current code before claiming live Gemini readiness**.
