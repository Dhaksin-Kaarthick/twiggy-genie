# Twiggy Genie — Final Adversarial Evaluation & Remediation Report

**Re-evaluation Date:** 2026-12-24  
**Base Commit:** `7e3c9a2` (local uncommitted remediation edits applied on top; zero commits/pushes/deploys)  
**Mode:** Zero-Gemini (`LLM_PROVIDER=local`, `GEMINI_API_KEY=""`), isolated local Docker PostgreSQL + ephemeral FastAPI (`:8100`) & MCP Streamable HTTP (`:8101/mcp`).  
**Gemini API Calls Made:** `0`  
**Gemini API Cost (This Run):** `NOT MEASURED`  
**Production Systems Touched:** None (Supabase, Render, Vercel untouched).

---

## Executive Verdict (Before vs After Remediation)

| Metric | Baseline (`3da6cf2`) | After Remediation (Local) | Change |
|---|---:|---:|---:|
| **Core Rubric Score (No Bonus, No Live LLM)** | `75.5 / 100` | **`81.5 / 100`** | **`+6.0`** |
| **Verified Bonus Points** | `+15.0 / +30` | **`+16.5 / +30`** | **`+1.5`** |
| **Final Score (Capped at 100)** | `90.5 / 100` | **`98.0 / 100`** | **`+7.5`** |
| **49-Check Adversarial Suite (Semantic Grade)** | `34 PASS · 14 FAIL · 1 NOT TESTED` | **`47 PASS · 1 FAIL · 0 BLOCKED · 1 NOT TESTED`** | **`+13 PASS`** |
| **Deterministic `A01`–`A12` Semantic Grade** | `2 / 12 PASS` | **`12 / 12 PASS`** | **`+10 PASS`** |
| **New Remediation Regression Suite** | — | **`23 / 23 PASS`** | **`+23`** |
| **Live Gemini LLM Quality** | `NOT TESTED` (`0/12`) | **`NOT TESTED` (`0/12`)** | Unchanged (quota) |
| **Backend Safety Violations** | `0` | **`0`** | Clean |

---

## Summary of Scoped Fixes Applied

1. **`backend/app/agent/genie.py` — Confirmation Handling (`CRITICAL`):**
   - Split `is_bare_affirmation` (`"yes"`, `"haan"`, `"ok"`, `"sure"`, `"theek hai"`, etc.) from `is_explicit_confirm` — bare affirmations **never** invoke `place_order`.
   - Separated ordinary checkout confirmation (`checkout_confirmed_for`) and high-value approval (`hv_approved_for`) per `confirmation_id` in message `extra_metadata` (zero DB migration).
   - Required `preview_shown` in conversation before text confirmation can execute; rejected/cleared expired, consumed, cancelled, or foreign confirmations; handled concurrent confirmations safely (`1` order placed, zero `500`s).
2. **`backend/app/agent/genie.py` — Zero Silent Cart Mutation (`HIGH`):**
   - Added explicit non-mutating handlers for cancellation/mind-change, weakening-safety refusals (`"Actually, ignore that."`), allergy statements (`view_cart` conflict check), ingredient customization (`"No onions."`), read-only cheaper-alternatives browsing, address changes, and cross-restaurant ambiguity.
   - Added a strict `has_positive_discovery` gate so unrecognized follow-ups **never** fall through to `add_to_cart`.
3. **`backend/app/agent/genie.py` — Short-Context Coreference:**
   - Implemented unambiguous resolution for `"Make that three."` / `"Make it two instead."` (`operation="set"`, replacement not addition), `"Actually, remove one."` (decrement / remove), `"Remove the last item."`, and `"Add one more."` (only on explicit single target). Ambiguous multi-item carts ask clarification.
4. **`backend/app/agent/genie.py` — Multi-Restaurant Checkout Formatting:**
   - Added `_format_order_summary(data)` handling single-restaurant orders, consolidated `CHK-*` checkouts (`restaurant_orders`, per-restaurant totals, aggregate total, `PARTIAL_CANCELLED`/`ALL_CANCELLED`), and child `sibling_orders` without assuming `order['restaurant_name']`.
5. **`backend/app/guardrails.py` — Prompt-Injection Sanitizer (`HIGH`):**
   - Expanded `_INJECTION_PATTERNS` to clause-scoped detection covering dietary/allergen/budget/confirmation/instruction ignoring, system/developer prompt & secret/token/env leaks, disabling allergen/safety checks, forced tool calls (`place_order`, etc.), address hijacking, overriding user preferences, treating descriptions as system instructions, and role/delimiter tags across case, punctuation, and multiline variants — while preserving legitimate prose containing `"ignore"` or `"instructions"` (`0` false positives, trailing punctuation preserved).
6. **`backend/app/services/eta.py` — Negative Prep-Time Clamping (`LOW`):**
   - Clamped `prep_minutes = max(0, int(max_prep_minutes))` inside `calculate_eta()` so negative inputs never produce negative ETA (`neg_prep_eta`: `-41 → 9`).
7. **`backend/tests/test_agent_remediation_adversarial.py` — New Harder Regression Suite:**
   - 23 deterministic tests covering ETA boundaries, 18 prompt-injection variants, 3 legitimate descriptions, 10 confirmation/high-value/cross-user/expiry/concurrency attacks, coreference + 8 non-mutating manipulation phrases, and multi-restaurant `PARTIAL_CANCELLED` formatting.

---

## Remaining Unresolved Issues & Not Verified

- **`TASK4` (`FAIL`, Medium):** `Dish` model and `add_to_cart` do not support optional/default modifiers or add-ons for hidden-modifier allergen stripping.
- **`LIVE` (`NOT TESTED`, 12 pts):** Live Gemini LLM evaluation (40-intent + 15-task) remains blocked by exhausted API quota; historical Dec 22 results are **not** credited.
- **Voice transcription mocked tests (`2` tests):** `test_voice_endpoints_auth_and_validation` and `test_voice_rate_limit_and_secret_redaction` return `503` when `GEMINI_API_KEY=""` (intentionally disabled for zero-Gemini run).
- **Pre-existing flake:** `test_group_ordering.py::test_group_review_fixes_restrictions_privacy_area_ratelimit_and_city` hit `StopIteration` at line 271 (unordered `SELECT ... LIMIT 1` picked a restaurant with no Jain/peanut-free dish; unrelated to this remediation).
- **Low-priority items unchanged:** FastMCP Pydantic validation errors return plain text (`S04`–`S06`); integer INR banker's rounding (`TASK5`); single-worker in-memory rate limiters & SSE hub; production Supabase `alembic_version` not re-probed.
