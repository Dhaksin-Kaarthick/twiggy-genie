# Twiggy Genie — Final Competition Audit Index

This directory contains the authoritative, competition-ready evaluation artifacts for **Twiggy Genie** (older overlapping reports, intermediate dumps, and superseded runners have been pruned).

## Authoritative Evaluation (Zero-Gemini, Post-Remediation — `2026-12-24`)

See [`final_adversarial_eval/`](final_adversarial_eval/):

- [FINAL_ADVERSARIAL_AUDIT.md](final_adversarial_eval/FINAL_ADVERSARIAL_AUDIT.md) — Executive verdict, before/after comparison, scoped fixes, and open items.
- [RUBRIC_SCORECARD.md](final_adversarial_eval/RUBRIC_SCORECARD.md) — Official 7-category rubric (**`81.5/100` core**, **`+16.5/30` verified bonus**, **`98.0/100` capped**; live Gemini `0/12` `NOT TESTED`).
- [ADVERSARIAL_TEST_RESULTS.md](final_adversarial_eval/ADVERSARIAL_TEST_RESULTS.md) — Detailed results for all 49 checks (**`47 PASS · 1 FAIL · 0 BLOCKED · 1 NOT TESTED`**) plus the 23-test remediation suite.
- [SECURITY_FINDINGS.md](final_adversarial_eval/SECURITY_FINDINGS.md) — Resolved and open security findings (`TASK4` modifiers unsupported; regex sanitizer defense-in-depth note).
- [AGENT_QUALITY.md](final_adversarial_eval/AGENT_QUALITY.md) — Deterministic local agent semantic evaluation (`12/12 PASS`; live Gemini `NOT TESTED`).
- [MCP_COMPATIBILITY.md](final_adversarial_eval/MCP_COMPATIBILITY.md) — Streamable HTTP `/mcp` contract verification (exact 8 tools, zero `user_id` args).
- [DATABASE_INTEGRITY.md](final_adversarial_eval/DATABASE_INTEGRITY.md) — Schema, constraints (`b2c3d4e5f6a7`), and zero-orphan verification (`120` restaurants, `3,000` dishes).
- [test_results.json](final_adversarial_eval/test_results.json) — Machine-readable evaluation output.
- [run_evaluation.py](final_adversarial_eval/run_evaluation.py) — Reproducible zero-Gemini evaluation harness.

## Current UI Screenshots (`../docs/screenshots/`)

Legacy dark-UI (`audit/screenshots/`) and intermediate redesign (`redesign_*.png`) captures have been removed. Fresh screenshots of the latest shipped UI live in `docs/screenshots/`:

- [01-login.png](../docs/screenshots/01-login.png) — Sign-in page (`Lightfall` + glass `ReflectiveCard`).
- [02-dashboard.png](../docs/screenshots/02-dashboard.png) — Organic desktop homepage (`PillNav`, `StarBorder`, `SpotlightCard`, `PixelMagnetCursor`).
- [03-genie-ai.png](../docs/screenshots/03-genie-ai.png) — Genie AI chat & live MCP tool execution trace.
- [04-restaurants.png](../docs/screenshots/04-restaurants.png) — Restaurant discovery & dietary filters.
- [05-menu.png](../docs/screenshots/05-menu.png) — Restaurant detail banner & safe-menu counts.
- [06-cart-preview.png](../docs/screenshots/06-cart-preview.png) — Multi-restaurant basket & confirmation security gate.
- [07-receipt-printer.png](../docs/screenshots/07-receipt-printer.png) — Automatic 80mm thermal receipt printer.
- [08-order-tracking.png](../docs/screenshots/08-order-tracking.png) — Live SSE order tracking.
- [09-group-ordering.png](../docs/screenshots/09-group-ordering.png) — Secure group ordering.

## Retained Unique Evidence Logs (`test_logs/`)

These two JSON logs are preserved because each contains unique historical evidence not duplicated in `final_adversarial_eval/`:

- [layer3_gemini_results.json](test_logs/layer3_gemini_results.json) — Historical Dec 22 live Gemini adversarial log (`14/14 PASS`; cannot be re-run while API quota is exhausted).
- [phase1_outstanding.json](test_logs/phase1_outstanding.json) — Fresh DB (`T81`), empty DB (`T88`), clean venv (`T87`), reproducibility (`T90`), and restaurant-identity mapping (`T98`) evidence.
