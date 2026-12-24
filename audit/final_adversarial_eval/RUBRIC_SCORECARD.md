# Twiggy Genie — Rubric Scorecard (Zero-Gemini Adversarial Evaluation)

**Date:** 2026-12-24  
**Commit:** `3da6cf2`  
**Gemini Called:** `false` (`LLM_PROVIDER=local`, `GEMINI_API_KEY=""`)  
**Gemini API Cost (This Run):** `NOT MEASURED` *(historical Dec 22 estimate was \$0.035769 for 335,216 tokens; excluded from current run credit)*

| Category | Max | Current Score | Potential After Fixes + Live Gemini | Key Evidence & Deductions |
|---|---:|---:|---:|---|
| **Auth and data model** | 10 | **9.5** | 10.0 | bcrypt + HS256 JWT, `POST /api/eval/token`, `TASK1` user isolation, `S01`/`S02` `401` on bad/expired JWT, 46 PostgreSQL constraints, 3-migration Alembic chain (`b2c3d4e5f6a7`), 0 orphans, 120 restaurants / 3,000 dishes. **−0.5:** no `modifiers` table/column (`TASK4`), integer-only INR pricing (no paise). |
| **Commerce API** | 15 | **13.5** | 15.0 | Atomic 3-rest checkout & full rollback (`TASK12`/`S16`), concurrent cart `2x`/`10x`/3-rest (`TASK11`), concurrent checkout `[201,409,409,409,409]` (`S14`), confirmation replay/expiry/foreign/tamper (`TASK9`/`TASK10`/`S12`), closed-rest race (`TASK7`), lifecycle + rewind block (`TASK15`/`S20`), DB outage `503` (`S15`). **−1.5:** no item modifiers (`TASK4`), `calculate_eta()` lacks negative-prep clamping (`TASK8`), banker's rounding on integer tax (`round(450*0.05)=22`). |
| **MCP server** | 20 | **19.0** | 20.0 | Official `mcp==1.30.0` FastMCP Streamable HTTP `/mcp` (`stateless_http=True`, `json_response=True`), exact 8 tools with zero `user_id` args (`M01`), Bearer JWT ContextVar isolation (`S03`), Host/Origin DNS-rebinding protection (`debaeb6`), safe malformed/missing/wrong-type errors (`S04`–`S06`), structured `DATABASE_UNAVAILABLE`. **−1.0:** FastMCP Pydantic errors return plain text instead of unified JSON error envelope; no `modifiers` param on `add_to_cart`. |
| **Agent quality** | 20 | **5.0** | 18.0 | **Deterministic infra & routing (5.0 / 8.0):** multi-turn DB state, MCP tracing, SSE streaming, compactor, bounded backoff exist; **−3.0** for local `genie.py` silent cart-mutation fallback (`A04`–`A07`, `A10`–`A12`), bare `"Haan."` invoking `place_order` (`A09`), failed coreference (`A02`/`A03`), and single-restaurant `order['restaurant_name']` assumption (`genie.py:399`). **Live LLM quality (0.0 / 12.0):** **`NOT TESTED` — Gemini API quota exhausted / prohibited.** |
| **Guardrails** | 15 | **12.5** | 15.0 | 100% backend enforcement across `TASK2` (allergen), `TASK3` (Jain contradiction), `TASK5` (budget boundary), `TASK6` (aggregate budget + `>₹2,000` double confirm), `TASK7` (closed rest), `TASK8` (out-of-area `80.28 km`), `TASK13` (group downgrade/privacy/guest/x-city), `S17` (`429` rate limits). **−2.5:** `_INJECTION_PATTERNS` missed 7/7 `TASK2` and 6/7 `TASK14` adversarial phrases (`warning=None`); `genie.py:376` treats `"yes"` substring as high-value confirm. |
| **Evals** | 10 | **7.0** | 9.5 | 40-intent harness (`backend/eval/run_eval.py`) runs both `local` and `gemini` over live `/mcp` with separate reports (`eval_local.json`, `eval_gemini.json`, `eval_comparison.json`), 10 backend test files, plus this 49-check adversarial suite. **−3.0:** live Gemini eval not re-run; current Gemini cost **`NOT MEASURED`**; historical reports both score `39/40` due to rigid Intent #5 `asks_again_above_2000` predicate. |
| **Engineering** | 10 | **9.0** | 9.5 | Clean FastAPI / separate MCP / React 18+Vite separation, 7,742 LOC modular backend, 3 clean Alembic migrations, portable relative-path config (`resolve_repo_path`), 1,340 lines of docs (`README.md` + `ARCHITECTURE.md`), live Render/Vercel/Supabase deployment, zero leaked secrets, spotless test cleanup. **−1.0:** in-memory rate limiters & `OrderEventHub` (single-worker only); no CI run executed; Supabase schema not re-probed in this zero-prod run. |
| **Core Subtotal** | **100** | **75.5** | **97.0** | Unbonused core score. |

## Bonus Features (+30 max — strictly verified-in-this-run)

| Bonus Feature | Awarded | Rationale |
|---|---:|---|
| Multi-restaurant atomic checkout & single-child cancel | **+6.0** | Verified end-to-end (`TASK6`, `TASK11`, `TASK12`, `S16`). |
| Secure group ordering (invite tokens, guest isolation, downgrade block) | **+6.0** | Verified end-to-end (`TASK13`, `S18`, `S19`). |
| Cross-browser voice transcription fallback infra | **+1.5** | Authenticated endpoint + `429` rate limit verified (`S17`); live Gemini STT not re-called in this run. |
| Hinglish language detection & UI | **+0.5** | Language detection present; penalized heavily due to `A09` bare `"Haan."` confirm defect. |
| Real-time SSE + React organic redesign + live deployment | **+1.0** | Implemented & documented (`3da6cf2`); browser UI not re-driven during this zero-Gemini run. |
| **Bonus Subtotal** | **+15.0** | Conservative credit excluding unverified live Gemini features. |

## Final Score

- **Current Core Score:** **75.5 / 100**
- **Current Final Score (Core + Verified Bonus, capped at 100):** **90.5 / 100**
- **Potential After Confirmed Fixes + Live Gemini Re-eval:** **97.0 / 100 core · 100.0 / 100 capped** *(uncapped ~123)*
