# Twiggy Genie — Updated Rubric Scorecard (Post-Remediation, Zero-Gemini)

**Date:** 2026-12-24  
**Gemini Called:** `false` (`0` calls; cost **`NOT MEASURED`**)

| Category | Max | Baseline | Current | Potential w/ Live Gemini & `TASK4` | Evidence Behind Score |
|---|---:|---:|---:|---:|---|
| **Auth and data model** | 10 | 9.5 | **9.5** | 10.0 | bcrypt/HS256 JWT, `TASK1` isolation, `S01`/`S02` `401`, 46 constraints, `b2c3d4e5f6a7`, 0 orphans. **−0.5:** no `modifiers` table (`TASK4`), integer INR. |
| **Commerce API** | 15 | 13.5 | **14.0** | 15.0 | Atomic multi-rest rollback (`TASK12`), concurrent cart (`TASK11`), concurrent checkout `[201,409×4]` (`S14`), replay/tamper (`TASK9`/`TASK10`), DB `503` (`S15`), **`TASK8` negative prep clamped (`-41 → 9`)**. **−1.0:** no item modifiers (`TASK4`), banker's rounding on integer tax. |
| **MCP server** | 20 | 19.0 | **19.0** | 20.0 | Exact 8 tools, zero `user_id` args (`M01`), Bearer JWT ContextVar (`S03`), DNS-rebinding allowlist. **−1.0:** plain-text FastMCP Pydantic errors (`S04`–`S06`), no `modifiers` param. |
| **Agent quality** | 20 | 5.0 | **8.0** | 19.0 | **Deterministic infra & routing: `8.0 / 8.0`** — `A01`–`A12` **`12/12 PASS` semantically**, bare `"Haan."`/`"yes"` fixed, separate HV/checkout confirmation, zero silent `add_to_cart` fallback, coreference `set`/`remove`, multi-restaurant `_format_order_summary`. **Live LLM quality: `0.0 / 12.0` (`NOT TESTED` — quota exhausted).** |
| **Guardrails** | 15 | 12.5 | **14.5** | 15.0 | Backend safety 100% (`TASK2`, `TASK3`, `TASK5`–`TASK8`, `TASK13`, `S17`). **`TASK2` unredacted `7/7 → 0/7`, `TASK14` missed `6/7 → 0/7`**, `18/18` injection variants stripped, `3/3` legit descriptions intact, `"yes"` HV bypass removed. **−0.5:** regex sanitization is defense-in-depth, not a complete semantic barrier. |
| **Evals** | 10 | 7.0 | **7.5** | 9.5 | 40-intent harness, 10+1 test files (**23 new remediation tests passed**), full 49-check adversarial suite re-executed (`47/48` active checks passing). **−2.5:** live Gemini eval `NOT TESTED` (cost `NOT MEASURED`). |
| **Engineering** | 10 | 9.0 | **9.0** | 9.5 | Minimal scoped diff, zero migrations, zero prod touches, clean DB restoration. **−1.0:** in-memory limiters/SSE hub; pre-existing `test_group_ordering.py:271` flake; prod Supabase not re-probed. |
| **Core Subtotal** | **100** | **75.5** | **81.5** | **98.0** | **Core score strictly excluding live Gemini (`0/12`) and bonus.** |

## Verified Bonus Features (+30 max)

| Bonus Feature | Baseline | Current | Evidence |
|---|---:|---:|---|
| Multi-restaurant atomic checkout & partial cancel | +6.0 | **+6.0** | Verified in `TASK6`, `TASK11`, `TASK12`, `S16`, plus `_format_order_summary` unit test. |
| Secure group ordering | +6.0 | **+6.0** | Verified in `TASK13`, `S18`, `S19`. |
| Cross-browser voice transcription fallback infra | +1.5 | **+1.5** | `S17` rate limit verified; live Gemini STT not re-called. |
| Hinglish language support | +0.5 | **+2.0** | Bare `"Haan."` confirm defect fixed (`A09 PASS`), Hinglish refusal/clarification verified, existing Hinglish multi-turn test verified. |
| Real-time SSE + React UI + live deployment | +1.0 | **+1.0** | Documented & deployed; browser UI not re-driven in this zero-Gemini run. |
| **Bonus Subtotal** | **+15.0** | **+16.5** | Conservative verified-only bonus. |

## Totals

- **Core Score:** **`81.5 / 100`** *(baseline `75.5`, `+6.0`)*
- **Final Score (Core + Bonus, capped at 100):** **`98.0 / 100`** *(baseline `90.5`, `+7.5`)*
- **Potential After Live Gemini Re-eval + `TASK4`:** **`98.0 / 100` core · `100.0 / 100` capped**
