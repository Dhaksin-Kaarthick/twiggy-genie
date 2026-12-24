# Twiggy Genie — Detailed Setup, API, MCP & Deployment Guide

This guide holds the full installation, environment-variable, API, MCP client configuration, and deployment reference linked from the concise root [README.md](../README.md).

---

## 1. Prerequisites

- **Python** `3.12+` (verified on `3.12.3`)
- **Node.js** `20+` & **npm** `10+`
- **Docker** with Compose plugin (or local PostgreSQL 16)
- **Competition dataset** (gitignored; place `restaurants.json`, `dishes.json`, `intents.json`, and optional `.csv` files under `dataset/` or set `DATASET_PATH`)

---

## 2. Local Installation

### Linux / macOS

```bash
git clone <YOUR_REPOSITORY_URL> twiggy-genie
cd twiggy-genie

cp .env.example .env
docker compose up -d
docker exec twiggy-genie-db pg_isready -U twiggy -d twiggy_genie

python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt

cd backend
./.venv/bin/alembic upgrade head
./.venv/bin/python scripts/seed_database.py
# Production seeding (omits shared demo account):
# ./.venv/bin/python scripts/seed_database.py --skip-demo-user

cd ../frontend
npm install
```

### Windows (PowerShell)

```powershell
git clone <YOUR_REPOSITORY_URL> twiggy-genie
cd twiggy-genie

Copy-Item .env.example .env
docker compose up -d
docker exec twiggy-genie-db pg_isready -U twiggy -d twiggy_genie

python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_database.py

cd ..\frontend
npm install
```

### Start All Services (3 Terminals)

1. **Commerce API (`:8000`):** `cd backend && ./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000`
2. **MCP Server (`:8001`):** `cd backend && ./.venv/bin/uvicorn app.mcp_server.server:app --host 0.0.0.0 --port 8001`
3. **Frontend (`:5173`):** `cd frontend && npm run dev`

---

## 3. Environment Variables Reference

Never commit real secrets. Place public frontend URLs only in `frontend/.env` (`VITE_*`).

| Variable | Service(s) | Default / Example | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | API, MCP | `postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie` | Async PostgreSQL URL. |
| `SYNC_DATABASE_URL` | Alembic, seed | `postgresql+psycopg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie` | Sync URL (`%` escaped automatically by `alembic/env.py`). |
| `DATASET_PATH` / `REPORTS_DIR` | seed, eval | `dataset` / `reports` | Relative paths resolve from repo root; absolute paths supported. |
| `JWT_SECRET_KEY` | API, MCP | *(32+ random bytes)* | Must match between API and MCP server. |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | API, MCP | `HS256` / `1440` | JWT algorithm and TTL. |
| `CONFIRMATION_TTL_SECONDS` | API, MCP | `600` | Single-use `confirmation_id` expiry window. |
| `HIGH_VALUE_THRESHOLD_INR` | API, MCP | `2000` | Double-confirmation threshold in INR. |
| `MCP_SERVER_URL` | API | `http://127.0.0.1:8001/mcp` | Remote Streamable HTTP `/mcp` URL. |
| `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS` | MCP | `127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-5nsi.onrender.com` | DNS-rebinding allowlists. |
| `CORS_ORIGINS` | API | `http://localhost:5173,http://127.0.0.1:5173` | Exact allowed browser origins (no wildcard `*` in prod). |
| `LLM_PROVIDER` | API | `auto` | `auto \| gemini \| local`. |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | API only | *(secret)* / `gemini-3.5-flash-lite` | Server-side Gemini credentials. |
| `GEMINI_MAX_TOOL_ITERATIONS` / `GEMINI_TIMEOUT_SECONDS` | API only | `8` / `30` | Hard loop cap and per-turn streaming timeout. |
| `GEMINI_ALLOW_FALLBACK_ON_ERROR` | API only | `false` | Surface Gemini errors explicitly unless enabled. |
| `VOICE_TRANSCRIPTION_ENABLED` / `VOICE_MAX_AUDIO_BYTES` | API only | `true` / `5242880` | Server-side audio transcription fallback (in-memory only, `20 req/60s`). |
| `ENABLE_EMBEDDED_SIMULATOR` / `SIMULATOR_INTERVAL_SECONDS` | API | `true` / `8` | Local order lifecycle simulator. |
| `VITE_API_BASE_URL` | Frontend only | *(empty locally; prod Render URL)* | Public Commerce API origin (no trailing slash). |

---

## 4. Minting an Evaluation Bearer Token

```bash
curl -s -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "email": "judge_test@twiggygenie.eval",
    "full_name": "Judge Eval User",
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 400,
    "reset_state": true
  }' | python3 -m json.tool
```

Pass the returned JWT in `Authorization: Bearer <TOKEN>` for both the REST API and MCP `/mcp`.

---

## 5. External MCP Client Configuration

### MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
Select **Streamable HTTP**, set URL to `https://twiggy-genie-5nsi.onrender.com/mcp` (or `http://127.0.0.1:8001/mcp`), and add header `Authorization: Bearer <TOKEN>`.

### Claude Desktop (`claude_desktop_config.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-5nsi.onrender.com/mcp",
        "--header",
        "Authorization: Bearer <YOUR_JWT_TOKEN>"
      ]
    }
  }
}
```

### Cursor (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-5nsi.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}
```

### Exact Eight MCP Tools

| Tool | Purpose | Key Safety / Error Codes |
| --- | --- | --- |
| `search_restaurants` | Search open kitchens with diet, allergen, budget, spice & ETA filters | Strips prompt injections; merges profile restrictions |
| `get_menu` | Menu with per-dish safety flags & allergen contradiction checks | `RESTAURANT_NOT_FOUND` |
| `add_to_cart` | Add, `set` quantity, or `remove` dishes (multi-restaurant basket) | `ALLERGEN_VIOLATION`, `JAIN_VIOLATION`, `DIET_VIOLATION`, `RESTAURANT_CLOSED`, `INVALID_QUANTITY` |
| `view_cart` | Grouped per-restaurant & aggregate basket summary | User-scoped only |
| `preview_order` | Revalidate cart, enforce budget & service area, issue `confirmation_id` | `BUDGET_EXCEEDED`, `OUT_OF_DELIVERY_AREA`, `EMPTY_CART` |
| `place_order` | Atomically create parent `CHK-*` & child `ORD-*` orders | `CONFIRMATION_FORBIDDEN`, `CONFIRMATION_ALREADY_USED`, `CONFIRMATION_EXPIRED`, `CART_MODIFIED`, `HIGH_VALUE_CONFIRMATION_REQUIRED` |
| `track_order` | Live status & history for `ORD-*` or `CHK-*` | `ORDER_NOT_FOUND` |
| `cancel_order` | Cancel `PLACED` / `ACCEPTED` order independently | `ORDER_NOT_CANCELLABLE` |

No MCP tool accepts a `user_id` argument — identity is bound strictly from the validated Bearer JWT via `ContextVar`.

---

## 6. Deployment Topology (Vercel + Render + Supabase)

- **Vercel (Frontend):** Root Directory `frontend`, Preset `Vite`, Build `npm run build`, Output `dist`, env `VITE_API_BASE_URL=https://twiggy-genie-api-1rp8.onrender.com`. SPA rewrites live in `frontend/vercel.json`.
- **Render (FastAPI Commerce API):** Root Directory `backend`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Render (Remote MCP Server):** Separate service, Root Directory `backend`, Start `uvicorn app.mcp_server.server:app --host 0.0.0.0 --port $PORT`. Must share the **exact same `JWT_SECRET_KEY`** and include its public hostname in `MCP_ALLOWED_HOSTS`.
- **Supabase (PostgreSQL, Mumbai):** Run `alembic upgrade head` and `python scripts/seed_database.py --skip-demo-user`. Note: verify migrations `a1b2c3d4e5f6` and `b2c3d4e5f6a7` are applied before enabling multi-restaurant/group checkout in production.
- **Cold-start note:** Free-tier Render services sleep when idle; first request may take ~15–35s.

---

## 7. Running Deterministic Tests

```bash
cd backend
PYTHONPATH=. LLM_PROVIDER=local GEMINI_API_KEY="" \
  ./.venv/bin/pytest -v --ignore=tests/test_gemini_integration.py \
  --ignore=tests/test_voice_transcription.py \
  -k "not test_live_ and not live_gemini"
```

And the standalone zero-Gemini adversarial suite:
```bash
cd backend
PYTHONPATH=. LLM_PROVIDER=local GEMINI_API_KEY="" \
  ./.venv/bin/python ../audit/final_adversarial_eval/run_evaluation.py
```
