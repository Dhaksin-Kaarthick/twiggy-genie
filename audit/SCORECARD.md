# Twiggy Genie — Competition Scorecard

*Strict evaluator scoring based strictly on executed evidence from this audit. No points awarded for unverified claims.*

| Category | Maximum | Evaluator Score | Justification |
| --- | ---: | ---: | --- |
| **Auth and data model** | 10 | **9.5** | HS256 JWT + bcrypt, `POST /api/eval/token` isolation, expired/malformed/query-token rejection (`T18`, `T21`, `T25`), strict SQL `user_id` isolation (`T16`, `T17`, `T22`, `T23`, `T40`), clean 13-table Alembic schema with GIN index & check constraints. Minor deduction (`-0.5`): dev `JWT_SECRET_KEY` still active in local `.env`. |
| **Commerce API** | 15 | **12.0** | Filters, closed-restaurant blocking (`T63`, `T64`, `T70`, `T71`), single-restaurant cart (`T65`), live price check (`T66`), qty validation (`T67`–`T69`), confirmation lifecycle (`T41`–`T47`, `T50`), and atomic order placement (`T45` `[201, 409]`). Deductions: **`T79`** concurrent `add_to_cart` threw HTTP `500` (`-1.5`); **`T72`** accepted London → Bengaluru `8,035 km` / `27,407 min` ETA (`-1.0`); **`H06`** default profile budget soft-only (`-0.5`). |
| **MCP server** | 20 | **19.0** | **16/16 black-box external MCP Streamable HTTP tests PASSED** (`2025-11-25` on `/mcp` + legacy `/sse`), exact 8 tools discoverable with zero `user_id` args, unauthenticated `401`, malformed arg safety (`T36`), unknown tool error (`T37`), disconnect safety (`T39`), multi-client isolation (`T40`), replay protection (`T44`, `T45`). Minor deduction (`-1.0`): no `remove_from_cart` / `update_cart_item` tool (specification lists 8 tools, leaving `T52`/`T53` unsupported via MCP). |
| **Agent quality** | 20 | **15.5** | Genuine `google-genai` function calling over `/mcp`, streaming SSE + live tool trace, `H11`–`H15` & `T91`/`T99` injection resistance, `T48`/`T49`/`T59` consent discipline, `T51`/`T54` multi-turn preservation, `T56` delivery-aware cheapest, `T58` no hallucinated history, `T60` ambiguity clarification. Deductions: **`T52`** cannot remove item (`-1.5`); **`T53`** `"Make that three"` resulted in qty **`5`** instead of **`3`** (`-1.5`); **`T77`** missing `add_to_cart` per-turn dedup guard (`-0.5`); **`T55`** untested without default city (`-0.5`); **Intent #5** eval miss (`-0.5`). |
| **Guardrails** | 15 | **13.0** | Allergen metadata (`H01`, `H02`, `H03`, `T93`, `T100`), veg/nonveg (`H05`, `T94`), live DB prompt injections (`H11`–`H15` ALL PASS), `> ₹2,000` independent double confirmation, replay/expiry/ownership enforcement. Deductions: **`H06`** default `preview_order {}` allows over `profile.default_budget` (`-1.5`); **`H04`** Jain name check misses `"Garlic Onion Paneer"` when `jain_friendly=True` (`-0.5`). |
| **Evals** | 10 | **9.5** | Reproducible script (`eval/run_eval.py`), separate `eval_local.json` (`40/40`) and `eval_gemini.json` (`39/40`), real `usage_metadata` token counts, honest failure recording (Intent #5 not inflated to 100%). Minor deduction (`-0.5`): `T90` shuffled ordering not tested. |
| **Engineering** | 10 | **9.0** | Clean README & ARCHITECTURE.md (6 Mermaid diagrams, 0 broken links), real screenshots, `.gitignore` hygiene, zero leaked secrets, secret redaction (`T84`), 20/20 pytest tests. Deductions: `-0.5` no `docker-compose` / one-command startup covering API+MCP+UI together, `-0.5` clean-room setup (`T87`) untested. |
| **Core Total** | **100** | **87.5** | **Competitive — reaches strong prize contention once `T79`, `H06`, `T77`, `T72` are fixed.** |

## Bonus Category Assessment (+30 potential)

- **Real-time SSE order tracking + embedded/standalone simulator:** Implemented & verified (`+6` est.)
- **Live React dashboard with real-time MCP tool execution trace + responsive mobile nav:** Implemented & verified (`+6` est.)
- **Context compaction layer (`87.6%` / `79.9%` reduction) preserving external MCP contracts:** Implemented & measured (`+5` est.)
- **High-value `> ₹2,000` independent double-confirmation safeguard:** Implemented & verified (`+4` est.)
- **Dual-transport MCP server (Streamable HTTP `/mcp` + legacy `/sse`) + live token/cost telemetry:** Implemented & verified (`+3` est.)
- **Estimated Bonus:** **~+20 to +24 / +30** (exact award depends on judges' rubric).
