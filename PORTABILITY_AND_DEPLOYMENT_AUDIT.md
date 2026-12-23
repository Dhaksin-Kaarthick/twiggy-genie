# Twiggy Genie — Portability & Deployment-Documentation Audit

**Audit Date:** 2026-12-23  
**Mode:** Minimal portability fixes & documentation audit (**no commits or pushes performed**, zero database schema/API/MCP tool/dataset/eval-report modifications).

---

## 1. Summary of Hardcoded Path Findings & Resolution

An initial scan for `/home/siddharth_s`, `Downloads/Dhaksin`, and `Dhaksin/Project` found matches across four categories:

| Category | Before | Action Taken | After |
| --- | --- | --- | --- |
| **`README.md`** | `8` lines contained `/home/siddharth_s/Downloads/Dhaksin/Project ` | Replaced with repository-relative paths (`dataset`, `reports`), `<YOUR_REPOSITORY_URL>`, and OS-agnostic guidance | **`0` matches** |
| **`.env.example`** | `DATASET_PATH` & `REPORTS_DIR` defaulted to `/home/siddharth_s/Downloads/Dhaksin/Project /...` | Changed to portable repo-relative defaults: `DATASET_PATH=dataset`, `REPORTS_DIR=reports` | **`0` matches** |
| **`ARCHITECTURE.md` & `backend/{app,scripts,eval}`** | `0` hardcoded user paths, **but** `seed_database.py`, `run_eval.py`, and `api/eval.py` called raw `Path(...)`, causing relative paths to break when invoked from `backend/` | Added `resolve_repo_path()`, `Settings.dataset_dir`, and `Settings.reports_dir` in `backend/app/config.py`; wired through `seed_database.py`, `run_eval.py`, and `api/eval.py` | **`0` matches**; relative paths resolve identically from repo root & `backend/` |
| **Historical reports & standalone dev/audit scripts** | `reports/*.json` (`dataset_path` provenance), `audit/*.md` (historical audit headers), `audit/run_*.py`, and `docs/*.py` contain historical paths | **Intentionally left untouched** per minimal-change rule and to preserve existing evaluation & audit reports verbatim | Listed below under Remaining Items |

---

## 2. Files Changed

1. **`backend/app/config.py`**
   - Added `resolve_repo_path(value: str | Path) -> Path` which expands `~`, preserves explicit absolute paths verbatim, and resolves relative paths against `PROJECT_ROOT`.
   - Changed defaults from `str(PROJECT_ROOT / "dataset")` / `str(PROJECT_ROOT / "reports")` to `"dataset"` / `"reports"`.
   - Added `Settings.dataset_dir` and `Settings.reports_dir` properties.
2. **`backend/scripts/seed_database.py`**
   - Uses `resolve_repo_path()` for `dataset_path` / `DATASET_PATH`, `report_path`, and `REPORTS_DIR` (now also honors `REPORTS_DIR` env override directly).
3. **`backend/eval/run_eval.py`**
   - Uses `resolve_repo_path()` for `DATASET_PATH` and `REPORTS_DIR` (now also honors `REPORTS_DIR` env override directly).
4. **`backend/app/api/eval.py`**
   - Uses `settings.reports_dir / "eval_results.json"` and `settings.reports_dir / "ingestion_report.json"` (removed unused `Path` import).
5. **`.env.example`**
   - Replaced hardcoded absolute paths with `DATASET_PATH=dataset` and `REPORTS_DIR=reports`.
6. **`README.md`**
   - Removed all `8` machine-specific path occurrences.
   - Added explicit **Dataset Requirements** section (required vs. optional files, `<repo-root>/dataset/` placement, `DATASET_PATH` behavior, gitignored/non-redistributable notice).
   - Rewrote **Section 6: Installation & Setup** for a freshly cloned repository with `<YOUR_REPOSITORY_URL>` and separate **Linux / macOS** and **Windows (PowerShell)** commands.
   - Updated **Section 7: Running the Application** with both Linux/macOS and Windows PowerShell commands.
   - Added **Section 14: Deployment Architecture (Vercel Frontend + Hosted Backend & MCP)** covering topology, explicit notice that Vercel hosts only the static frontend, accurate relative `/api` proxy / `vercel.json` note, public-only `VITE_` policy, and full backend production env-var matrix.
   - Generalized **Troubleshooting** for arbitrary directory paths containing spaces.
7. **`PORTABILITY_AND_DEPLOYMENT_AUDIT.md`** *(this report)*

**Untouched (verified):** `dataset/*`, `reports/*`, `backend/app/models.py`, `backend/alembic/*`, `backend/app/mcp_server/server.py`, `backend/app/guardrails.py`, `frontend/src/*`, `backend/eval/` scoring logic, and Git history (no commits/pushes).

---

## 3. Verification Results

| Check | Command / Scope | Result |
| --- | --- | --- |
| **Hardcoded path scan** | `grep -rnE "/home/siddharth_s\|Downloads/Dhaksin\|Dhaksin/Project" README.md ARCHITECTURE.md .env.example backend/app backend/scripts backend/eval` *(excluding `__pycache__`)* | **`0` source matches** |
| **README local link check** | All Markdown relative links/images in `README.md` | **`12 / 12` valid (`0` missing)** |
| **Path resolution from repo root** | `DATASET_PATH=dataset REPORTS_DIR=reports` via `app.config` | Resolved to `<repo-root>/dataset` & `<repo-root>/reports` (**PASS**) |
| **Path resolution from `backend/`** | `DATASET_PATH=dataset REPORTS_DIR=reports` via `app.config` | Resolved to `<repo-root>/dataset` & `<repo-root>/reports` (**PASS**) |
| **Explicit absolute path support** | `resolve_repo_path('/tmp')` | Preserved verbatim as `/tmp` (**PASS**) |
| **Isolated dataset ingestion & report output** | `cd backend && DATASET_PATH=dataset REPORTS_DIR=/tmp/twiggy_portability_check ./.venv/bin/python scripts/seed_database.py` | **`120` restaurants, `3,000` dishes, `9` closed, `0` rejected, `8` injections flagged**; report written to `/tmp/twiggy_portability_check/ingestion_report.json` (`5.5 KB`); existing `reports/` untouched (**PASS**) |
| **Backend non-Gemini tests** | `PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ./.venv/bin/pytest -p asyncio -q tests/ -k "not live_"` | **`57 passed, 4 deselected in 5.73s`** (`4` live Gemini tests skipped due to upstream free-tier quota) |
| **Frontend production build** | `cd frontend && npm run build` | **PASS** (`tsc -b && vite build`, `2.60s`) |
| **MCP tool contract** | `GET http://127.0.0.1:8001/health` | Exactly **8 tools** unchanged (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) |

---

## 4. Remaining Deployment Prerequisites & Limitations

1. **Rotate production secrets before hosting:** Replace the development default `JWT_SECRET_KEY` in your hosting provider's secret store with a cryptographically random 32+ byte value. Never commit `.env` or place secrets in `VITE_*` variables.
2. **Provision separate Python & PostgreSQL hosts:** Vercel hosts only the static `frontend/dist` build. Deploy `backend/app/main.py` (Commerce API), `backend/app/mcp_server/server.py` (Streamable HTTP `/mcp`), and managed PostgreSQL 16 separately, then set exact HTTPS `CORS_ORIGINS` and `MCP_SERVER_URL` (`https://<mcp-host>/mcp`).
3. **Vercel API routing wiring:** `frontend/src/api.ts` and `EventSource('/api/events/orders?token=...')` currently use relative `/api/...` paths proxied locally by `frontend/vite.config.ts`. For Vercel production, add `frontend/vercel.json` rewrites forwarding `/api/:path*` and `/health` to your hosted FastAPI URL (or update frontend code to read a public `VITE_API_BASE_URL` with CORS). Verify SSE streaming timeout limits on your chosen proxy.
4. **Provision dataset manually on fresh clones:** Because `dataset/*.json` and `dataset/*.csv` are gitignored, fresh clones must supply `restaurants.json`, `dishes.json`, and `intents.json` locally (or via `DATASET_PATH`) before running `seed_database.py` or `eval/run_eval.py`.
5. **Local developer scripts still using historical paths (non-runtime):** `audit/run_layer1_backend.py`, `audit/run_layer2_mcp.py`, `audit/run_layer3_gemini.py`, `audit/run_phase1_outstanding.py`, `audit/run_phase2_frontend.py`, `docs/capture_screenshots.py`, and `docs/verify_redesign.py` retain hardcoded workspace paths from original local audit execution. Left untouched here so historical audit harnesses weren't modified unnecessarily; convert to `Path(__file__).resolve().parents[1]` if redistributing those helper scripts.
6. **Historical JSON provenance:** Existing files in `reports/` (`ingestion_report.json`, `eval_*.json`, `pre_remediation/`, `pre_final_audit/`, `final_remediation/`) keep their original `dataset_path` string as truthful provenance of where they were generated.
