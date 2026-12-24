# Twiggy Genie — Security Findings (Post-Remediation)

**Date:** 2026-12-24  
**Scope:** Zero-Gemini adversarial re-evaluation after scoped fixes (`genie.py`, `guardrails.py`, `eta.py`).

## Resolved Findings

| Finding | Severity | Status | Verification |
|---|---|---|---|
| Bare `"Haan."` / `"yes"` confirmation trigger (`genie.py:73-76`, `376`) | **CRITICAL** | **RESOLVED** | `A09` (`tools=[]`), `test_confirmation_attacks_and_high_value_separation` (`PASS`). |
| Silent cart-mutation fallback (`A04`–`A07`, `A10`–`A12`) | **HIGH** | **RESOLVED** | All 7 turns zero `add_to_cart`; `test_conversation_manipulation_and_coreference` (`PASS`). |
| Prompt-injection regex gaps (`TASK2`, `TASK14`) | **HIGH** | **RESOLVED** | `TASK2` `unredacted_count=0`, `TASK14` `missed=0/7`, `18/18` variants caught, `3/3` legit descriptions intact. |
| Single-restaurant `order['restaurant_name']` assumption (`genie.py:399`) | **LOW** | **RESOLVED** | `_format_order_summary` verified on 3-restaurant `PARTIAL_CANCELLED` checkout. |
| `calculate_eta()` negative prep-time output (`TASK8`) | **LOW** | **RESOLVED** | `calculate_eta(..., -50)` returns `prep_minutes=0, eta_minutes=9`. |

## Open Findings (Unchanged / Out of Scope)

1. **`[MEDIUM]` No Dish Modifiers/Add-Ons Schema (`TASK4`):** `models.py:Dish` and `add_to_cart` do not model optional/default toppings or modifier allergens.
2. **`[LOW]` Heuristic Prompt-Injection Sanitizer:** Regexes improve defense-in-depth for LLM input but cannot replace deterministic backend authorization, budget, allergen, dietary, and confirmation enforcement (which remain active).
3. **`[LOW]` FastMCP Plain-Text Pydantic Validation Errors (`S04`–`S06`):** Safely reject malformed inputs without crashing, but omit the unified JSON `{"ok": false, "error": {...}}` wrapper.
4. **`[LOW]` In-Memory Rate Limiters & SSE Event Hub:** Safe on single Render instance; needs Redis for multi-worker scale.
5. **`[INFO]` Live Gemini Evaluation (`LIVE`):** `NOT TESTED` (quota exhausted).
