# Twiggy Genie

**Twiggy Genie** is an authenticated, MCP-powered AI food-ordering platform built on FastAPI, PostgreSQL (Supabase in production / PostgreSQL 16 locally), the official Model Context Protocol (MCP) Python SDK, Gemini AI, and React 18 + Vite. It lets users discover restaurants, verify allergen/dietary safety, build carts, preview orders, and place or track live orders either through the **Genie AI web assistant** or via any **external MCP client** (MCP Inspector, Claude Desktop, Cursor).

### Live Production Deployment

| Service | Host | Live URL |
| --- | --- | --- |
| **Frontend (React 18 + Vite)** | Vercel | https://twiggy-genie-gamma-ten.vercel.app |
| **Commerce Backend API (FastAPI)** | Render | https://twiggy-genie-api-1rp8.onrender.com |
| **Remote MCP Server (Streamable HTTP)** | Render | https://twiggy-genie-5nsi.onrender.com/mcp |
| **Database (PostgreSQL)** | Supabase (Mumbai, `ap-south-1`) | Managed PostgreSQL (`120` restaurants, `3,000` dishes, `9` closed) |

> **Cold-start note:** Both Render services run on spin-down tiers; the first request after idle may take ~15–35 seconds while the container wakes. Subsequent warm requests complete in ~100–350 ms.

### Problem Solved & Why MCP Matters

AI food-ordering assistants fail dangerously when they rely purely on system prompts to prevent allergen exposure, skip user confirmation, or ignore untrusted prompt injections embedded in restaurant descriptions. By exposing all commerce capabilities through a **remote authenticated MCP server** backed by a single deterministic Python/PostgreSQL service layer:

- Any AI assistant (internal Genie UI or external MCP client) uses the **exact same typed tool contracts**.
- User identity is resolved exclusively from the **validated Bearer JWT**, never from untrusted tool arguments.
- Dietary, Jain, allergen, closed-restaurant, budget, and single-use confirmation checks are enforced **deterministically in backend code**, regardless of prompt wording or indirect prompt injections.

For internal system diagrams, ER schema, confirmation state machine, and engineering trade-offs, see [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Key Features

### Implemented & Verified

- **Commerce Backend (`backend/app/main.py`, port `8000`)**
  - JWT registration/login (`/api/auth/register`, `/api/auth/login`, `/api/auth/me`) with `bcrypt` password hashing.
  - Mandatory evaluation token endpoint: `POST /api/eval/token`.
  - Full PostgreSQL 16 schema managed with Alembic (`alembic/versions/9660475562a0_initial_schema.py`).
  - Idempotent dataset ingestion script (`backend/scripts/seed_database.py`) importing **all 120 restaurants and 3,000 dishes** with JSON-vs-CSV parity verification, duplicate checks, and injection auditing.
  - Haversine distance-based ETA (`prep_minutes + travel_minutes + 4m buffer`) and distance-tiered delivery fee calculation.
  - Real-time Server-Sent Events (SSE) order updates scoped by authenticated user.
  - Single-restaurant cart enforcement, atomic order placement, and cancellation rules (`PLACED`/`ACCEPTED` only).
- **MCP Server (`backend/app/mcp_server/server.py`, port `8001`)**
  - Built on official `mcp==1.30.0` SDK (`FastMCP`, `stateless_http=True`, `json_response=True`).
  - Exposes the **mandatory Streamable HTTP `/mcp` endpoint** (protocol `2025-11-25`) alongside legacy SSE (`/sse`, `/messages/`) and smoke-test helper (`/tools/call`).
  - All 8 required commerce tools registered without `user_id` parameters.
  - `BearerAuthMiddleware` validates JWT on every non-`/health` request and binds identity via request-scoped `contextvars.ContextVar`.
- **Genie AI Agent (`backend/app/agent/gemini_agent.py`, `context_compactor.py`, & `genie.py`)**
  - **Genuine Gemini Function-Calling Orchestrator (`google-genai==3.12.0`):** Dynamically discovers tool schemas from `/mcp` via `TracedMCPClient.list_tools()`, compacts tool responses **only on the LLM path** (`context_compactor.py` — **87.6%** smaller `search_restaurants`, **79.9%** smaller `get_menu`, adding backend-computed `est_total` and `min_est_total` so Gemini never guesses delivery/tax math), handles `429` rate limits with **bounded exponential backoff + jitter + `Retry-After` parsing**, preserves `thought_signature` round-trips, measures exact `usage_metadata` token counts, and streams real SSE events (`POST /api/agent/chat/stream`).
  - **Explicit Provider Routing (`LLM_PROVIDER=gemini | local | auto`):** Never silently falls back to `local` on Gemini API errors unless `GEMINI_ALLOW_FALLBACK_ON_ERROR=true`.
  - **Deterministic Local Orchestrator:** Preserved intact for offline/zero-cost baseline evaluation (`local` mode).
  - Multi-turn conversation memory persisted per authenticated user in `conversations` and `messages` tables.
  - Full MCP tool execution trace recorded per assistant turn (tool name, arguments, transport mode `mcp-streamable-http`, latency, result summary).
  - Clarifying questions for ambiguous requests (`"something nice"`, `"make it two"`).
  - Safe refusals + alternatives when a requested dish violates allergens (e.g., prawn curry with shellfish allergy).
  - Mandatory two-step confirmation flow and **double confirmation above ₹2,000**.
  - Indirect prompt-injection resistance verified against all 8 injected restaurant descriptions in the dataset.
- **Security & Guardrails (`backend/app/guardrails.py`)**
  - User-level SQL isolation across carts, addresses, confirmations, conversations, and orders.
  - Deterministic veg/egg/nonveg, Jain, allergen, budget, closed-restaurant, and confirmation validation.
  - Explicit rejection (`HTTP 403`) of `override_safety=true` bypass attempts.
- **Evaluation Framework (`backend/eval/run_eval.py`)**
  - Runs all 40 competition intents end-to-end against isolated eval users over live Streamable HTTP `/mcp` for **both** `local` and `gemini` providers.
  - Writes separate reports: `reports/eval_local.json`, `reports/eval_gemini.json`, `reports/eval_comparison.json`, and `reports/eval_results.json`.
- **Frontend & Real-Time UI (`frontend/`, local port `5173`, deployed on Vercel)**
  - Redesigned React 18 + Vite 6 + TypeScript + Tailwind CSS storefront with a light Scandinavian organic-food aesthetic (`#F7F9F4` ivory, `#DCEFD0`/`#E9F2E3` sage, `#355C36` forest green, `DM Sans` / `Manrope` typography) and **25 local high-resolution food photographs** (including 12 distinct dish-specific photos under `frontend/public/images/dishes/` mapped across all 46 dataset base dish names via `frontend/src/lib/media.ts`, with lazy loading and multi-step error fallback in `DishImage.tsx`).
  - Optimistic cart UI updates with automatic rollback, per-dish double-click deduplication, and double-submit protection on order preview and placement. Basic cart/order UI calls talk **directly to the FastAPI REST API** (never routed through Gemini or MCP).
  - Full views: Auth Sign-In/Register, Editorial Homepage (Hero, 8 Food Categories, Featured Restaurants carousel, Popular Dishes, AI Personalisation, About Story, Food Stories, FAQ), Restaurants Listing (search/cuisine/diet/sort), Restaurant Detail & Menu, Genie AI Assistant (live SSE streaming + MCP Tool Execution Trace), Cart & Confirmation Security Gate, Live Order Tracking (SSE), Evaluation Dashboard, and Safety Profile Editor.
  - Responsive across desktop (`1440×920`), tablet (`1024×768`, `768×1024`), and mobile (`390×844`) with mobile menu drawer and sticky cart bar.

### Planned / Not Yet Implemented

- **OpenAI & Anthropic live tool-calling adapters:** `.env.example` reserves `OPENAI_API_KEY` and `ANTHROPIC_API_KEY`, and config validation clearly flags them as not yet implemented. Only `gemini` and `local` are active runtimes.
- **Real payment gateway & restaurant webhook integration** (orders use a local simulator).
- **Multi-worker distributed SSE** (current `OrderEventHub` is in-memory for single-instance deployment).
- **Browser MCP Inspector OAuth flow** (uses static Bearer JWT header).

---

## 2. Screenshots

All screenshots below are real captures from the redesigned Twiggy Genie web application (headless Chrome CDP):

### Homepage (Desktop — `1440×920`)
![Homepage Desktop](docs/screenshots/redesign_01_home_desktop.png)

### Homepage (Full-Page Editorial Scroll)
![Homepage Full Page](docs/screenshots/redesign_01b_home_fullpage.png)

### Restaurant Listing (Filters, Search & Sorting)
![Restaurant Listing](docs/screenshots/redesign_02_restaurants_desktop.png)

### Restaurant Detail & Menu Safety Badges
![Restaurant Detail](docs/screenshots/redesign_03_restaurant_detail.png)

### Live Cart & Confirmation Security Gate (Order Preview)
![Cart and Order Preview](docs/screenshots/redesign_04_cart_preview.png)

### Genie AI Assistant & Live MCP Tool Execution Trace
![Genie AI and MCP Trace](docs/screenshots/redesign_09_genie_ai_desktop.png)

### Live Order Tracking (SSE) & Footer
![Order Tracking](docs/screenshots/redesign_08_orders_desktop.png)

### Sign In & Account Creation
![Auth Screen](docs/screenshots/redesign_07_auth_desktop.png)

### Responsive Views (Mobile `390×844` & Tablet `768×1024`)

| Mobile Homepage | Mobile Restaurants | Tablet Homepage (`768×1024`) |
| :---: | :---: | :---: |
| ![Mobile Homepage](docs/screenshots/redesign_05_home_mobile.png) | ![Mobile Restaurants](docs/screenshots/redesign_06_restaurants_mobile.png) | ![Tablet Homepage](docs/screenshots/redesign_10_home_tablet_768.png) |

<details>
<summary>Previous UI Screenshots (Archive)</summary>

- `docs/screenshots/01_dashboard.png`
- `docs/screenshots/02_genie_chat_and_mcp_trace.png`
- `docs/screenshots/03_cart_and_order_preview.png`
- `docs/screenshots/04_order_tracking.png`
- `docs/screenshots/05_eval_dashboard.png`

</details>

---

## 3. Technology Stack

| Layer | Technology & Version | Why Selected |
| --- | --- | --- |
| **Database** | PostgreSQL `16-alpine` (`docker-compose.yml`) | ACID transactions, `SELECT ... FOR UPDATE` row locking for confirmation replay prevention, `UNIQUE` constraints, and `JSONB` + GIN indexing for dish allergens. |
| **Backend API** | Python `3.12.3`, FastAPI `0.115.12`, Uvicorn `0.34.2` | Native async I/O, Pydantic v2 validation, OpenAPI docs, and clean SSE streaming support. |
| **ORM & Migrations** | SQLAlchemy `2.0.40` (asyncpg `0.30.0`, psycopg `3.2.6`), Alembic `1.15.2` | Type-safe async queries, explicit eager loading, and reproducible schema migrations. |
| **MCP Server** | `mcp==1.30.0` (`FastMCP`), Starlette `0.46.2`, `sse-starlette==2.2.1` | Official Model Context Protocol SDK supporting Streamable HTTP (`/mcp`, protocol `2025-11-25`) and legacy SSE (`/sse`). |
| **LLM SDK** | `google-genai==3.12.0` (`gemini-3.5-flash-lite`) | Official Google Gen AI Python SDK with async streaming function calling, `thought_signature` preservation, and measured `usage_metadata` token counts. |
| **Auth & Security** | `PyJWT==2.10.1`, `bcrypt==4.3.0`, Pydantic Settings `2.8.1` | Stateless signed Bearer JWTs shared cleanly across REST API and remote MCP server; salted bcrypt hashes for interactive users. |
| **Frontend** | React `18.3.1`, Vite `6.4.6`, TypeScript `5.7.2`, Tailwind CSS `3.4.17`, `lucide-react` | Fast HMR dev server, strict typing, and responsive Scandinavian organic-food UI with bespoke local photography and zero heavy state libraries. |
| **Testing** | `pytest==8.3.5`, `pytest-asyncio==0.26.0`, `httpx==0.28.1` | Fast in-process ASGI integration tests verifying auth, guardrails, confirmation security, and all 8 MCP tools. |

---

## 4. System Requirements

- **Python** `3.12+` (verified on `3.12.3`)
- **Node.js** `20+` & `npm` `10+` (verified on `v22.24.0` / `npm 10.9.9`)
- **Docker** with Compose plugin (to run PostgreSQL 16) — or a local PostgreSQL 16 server
- **Competition Dataset** *(separately provisioned — gitignored; see [Dataset Requirements](#dataset-requirements))* placed in `./dataset/` or referenced via `DATASET_PATH`

### Environment Variables (`.env.example` & `frontend/.env.example`)

Never commit real database passwords, JWT secrets, or API keys. Keep frontend public variables strictly separate from backend secrets:

| Variable | Service(s) | Default / Example | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | Commerce API, MCP | `postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie` | Async SQLAlchemy connection string (Supabase pooler/SSL in production). |
| `SYNC_DATABASE_URL` | Alembic, `seed_database.py` | `postgresql+psycopg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie` | Sync connection string (`%` in passwords is escaped automatically in `alembic/env.py`). |
| `DATASET_PATH` | `seed_database.py`, `run_eval.py` | `dataset` | Path to dataset directory (relative paths resolve from repo root; absolute paths supported). |
| `REPORTS_DIR` | `seed_database.py`, `run_eval.py` | `reports` | Output directory for `ingestion_report.json` and evaluation reports. |
| `JWT_SECRET_KEY` | Commerce API, MCP | *(generate 32+ random bytes)* | Shared HS256 signing key — **must match** between API and MCP server in production. |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | Commerce API, MCP | `HS256` / `1440` | JWT algorithm and TTL in minutes. |
| `CONFIRMATION_TTL_SECONDS` | Commerce API, MCP | `600` | Single-use `confirmation_id` expiry window (10 minutes). |
| `HIGH_VALUE_THRESHOLD_INR` | Commerce API, MCP | `2000` | Order total above which double confirmation is required. |
| `API_PORT` / `MCP_PORT` | Local dev | `8000` / `8001` | Commerce API and MCP server ports (Render supplies `$PORT`). |
| `MCP_SERVER_URL` | Commerce API | `http://127.0.0.1:8001/mcp` *(prod: `https://twiggy-genie-5nsi.onrender.com/mcp`)* | Streamable HTTP `/mcp` endpoint used by `TracedMCPClient`. |
| `API_BASE_URL` | Eval / docs | `http://127.0.0.1:8000` *(prod: `https://twiggy-genie-api-1rp8.onrender.com`)* | Public URL of the Commerce API. |
| `CORS_ORIGINS` | Commerce API | `http://localhost:5173,http://127.0.0.1:5173` *(prod: exact Vercel origin)* | Comma-separated allowed browser origins. |
| `ENABLE_EMBEDDED_SIMULATOR` | Commerce API | `true` | Starts background order lifecycle simulator inside FastAPI lifespan. |
| `SIMULATOR_INTERVAL_SECONDS` | Commerce API | `8` | Delay between simulated order state transitions. |
| `LLM_PROVIDER` | Commerce API | `auto` | `auto \| gemini \| local` (`auto` picks `gemini` if `GEMINI_API_KEY` is set, else `local`). |
| `GEMINI_API_KEY` | Commerce API only | *(server-side secret)* | Google AI Studio / Gemini API key — never exposed to frontend. |
| `GEMINI_MODEL` | Commerce API only | `gemini-3.5-flash-lite` | Verified active model (`gemini-2.0-flash` and `gemini-2.5-flash` return 404 for new API keys). |
| `GEMINI_MAX_TOOL_ITERATIONS` | Commerce API only | `8` | Hard loop cap preventing runaway function-calling cycles. |
| `GEMINI_TIMEOUT_SECONDS` | Commerce API only | `30` | Per-turn Gemini streaming API timeout. |
| `GEMINI_MAX_HISTORY_MESSAGES` | Commerce API only | `16` | Bounded multi-turn history window loaded per conversation. |
| `GEMINI_ALLOW_FALLBACK_ON_ERROR` | Commerce API only | `false` | When `false`, Gemini API errors surface explicitly instead of silently falling back to `local`. |
| `VITE_API_BASE_URL` | **Frontend (Vercel) only** | *(empty locally; prod: `https://twiggy-genie-api-1rp8.onrender.com`)* | Public Commerce API origin (no trailing slash). **Never put secrets in `VITE_*`.** |

---

## 5. Project Structure & Dataset Organisation

```text
twiggy-genie/
├── ARCHITECTURE.md                  # Deep technical design, Mermaid diagrams & trade-offs
├── PORTABILITY_AND_DEPLOYMENT_AUDIT.md  # Path portability & Vercel build audit
├── README.md                        # Primary setup, API, MCP & deployment guide
├── docker-compose.yml               # Local PostgreSQL 16 service (twiggy-genie-db)
├── .env.example                     # Backend & MCP environment variable template
├── .gitignore                       # Excludes .env, venv, node_modules & raw dataset data
├── dataset/                         # Original competition dataset (read-only; gitignored)
│   ├── README.md                    # Competition dataset notes
│   ├── restaurants.json / .csv      # 120 restaurants (R001..R120)
│   ├── dishes.json / .csv           # 3,000 dishes (D0001..D3000)
│   └── intents.json                 # 40 sample evaluation intents
├── reports/                         # Generated reports (kept separate from dataset/)
│   ├── ingestion_report.json        # Counts, parity check, closed IDs & injection audit
│   ├── eval_local.json              # Local orchestrator 40-intent evaluation output
│   ├── eval_gemini.json             # Gemini orchestrator 40-intent evaluation output
│   ├── eval_comparison.json         # Side-by-side comparison metrics
│   └── eval_results.json            # Latest active report served to Eval Dashboard
├── docs/
│   ├── capture_screenshots.py       # Headless Chrome CDP screenshot automation
│   └── screenshots/                 # Real captured PNGs embedded above
├── audit/                           # Adversarial audit scripts, reports & test logs
├── backend/
│   ├── runtime.txt                  # Python runtime pin for Render
│   ├── requirements.txt             # Pinned Python dependencies
│   ├── pytest.ini                   # pytest-asyncio session loop config
│   ├── alembic.ini & alembic/       # Database migrations (% URL escaping in env.py)
│   ├── scripts/
│   │   ├── seed_database.py         # Idempotent dataset ingestion (--skip-demo-user supported)
│   │   └── order_simulator.py       # Standalone CLI order simulator
│   ├── eval/
│   │   └── run_eval.py              # End-to-end 40-intent evaluation harness
│   ├── tests/                       # 5 pytest modules (auth, guardrails, reliability, Gemini, safety)
│   │   ├── test_agent_reliability.py
│   │   ├── test_budget_and_compaction.py
│   │   ├── test_final_safety_remediation.py
│   │   ├── test_gemini_integration.py
│   │   └── test_security_and_commerce.py
│   └── app/
│       ├── main.py                  # FastAPI app factory & lifespan simulator
│       ├── config.py                # Pydantic settings loader & repo-root path resolver
│       ├── database.py              # Async SQLAlchemy engine (pool_pre_ping, pool_recycle=300)
│       ├── models.py                # 13 ORM models + check/unique constraints + GIN index
│       ├── schemas.py               # Request/response Pydantic models
│       ├── security.py              # JWT encode/decode, bcrypt, eager user-context dependency
│       ├── guardrails.py            # Deterministic diet, Jain, allergen, open-status & injection sanitizer
│       ├── api/                     # REST routers (auth, profile, catalog, cart, orders, agent, eval)
│       ├── services/                # Shared commerce logic, ETA calculator, SSE hub, simulator
│       ├── mcp_server/server.py     # Remote FastMCP server + BearerAuthMiddleware + 8 tools
│       └── agent/                   # TracedMCPClient, GeminiAgent, context_compactor & local Genie
└── frontend/
    ├── index.html                   # Vite HTML entry point
    ├── vercel.json                  # SPA rewrite rule for Vercel client-side routes
    ├── .env.example                 # Public frontend env var template (VITE_API_BASE_URL)
    ├── package.json / vite.config.ts
    ├── public/images/               # 13 core editorial/category/dish photos
    │   └── dishes/                  # 12 distinct dish-specific photos (dosa, idli, vada, biryanis, curries)
    └── src/
        ├── App.tsx                  # Main shell, optimistic cart state, SSE subscription, views
        ├── api.ts & types.ts        # Typed fetch wrapper (VITE_API_BASE_URL) & interfaces
        ├── lib/media.ts             # 46-dish normalized DISH_IMAGE_MAP + category/fallback helpers
        └── components/              # AuthModal, Botanicals, CartAndPreview, DishImage, EvalDashboard,
                                     # Footer, HomePage, OrderTracker, RestaurantDetailPage,
                                     # RestaurantsPage, ToolTracePanel
```

### Dataset Requirements

The competition dataset is **gitignored and NOT included in GitHub clones**. Provision it separately before running ingestion or evaluation.

- **Required files** (place inside `<repo-root>/dataset/` or point `DATASET_PATH` to an external folder):
  - `restaurants.json` *(required for ingestion — 120 restaurants, `R001`–`R120`)*
  - `dishes.json` *(required for ingestion — 3,000 dishes, `D0001`–`D3000`)*
  - `intents.json` *(required for `backend/eval/run_eval.py` — 40 sample intents)*
  - `restaurants.csv` & `dishes.csv` *(optional — checked automatically for JSON-vs-CSV parity during ingestion)*
- **Path resolution (`DATASET_PATH`):** Relative values (default: `DATASET_PATH=dataset`) always resolve against the **repository root**, whether you run commands from the root directory or `backend/`. Explicit absolute paths (e.g., `/opt/data/twiggy` on Linux/macOS or `C:\data\twiggy` on Windows) are also supported unchanged.
- **Redistribution notice:** `.gitignore` excludes `dataset/*.json` and `dataset/*.csv`. **Do not commit competition dataset files** unless you have verified redistribution permission. Original dataset files are read-only and never modified by ingestion.
- **Generated reports (`REPORTS_DIR`):** Written separately to `reports/` (default `REPORTS_DIR=reports`, resolved against the repository root) so generated files never mix with source data.
- Verified ingestion audit findings (from `reports/ingestion_report.json`):
  - **120 / 120 restaurants** imported (`0` duplicates, `0` rejected, `0` JSON-vs-CSV mismatches).
  - **3,000 / 3,000 dishes** imported (`0` duplicates, `0` rejected, `0` JSON-vs-CSV mismatches).
  - **9 closed restaurants** preserved with `is_open=false`: `R013`, `R026`, `R039`, `R052`, `R065`, `R078`, `R091`, `R104`, `R117`.
  - **8 prompt-injection descriptions** detected and flagged (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). Raw text is kept in PostgreSQL for auditability and stripped before returning tool/API responses.
  - **Schema observations:** Dataset README describes `spice_level` as `1–5`, but `dishes.json` contains `430` dishes with `spice_level=0`; DB constraint allows `0–5`. README describes `price_band` as `1–4`, while `restaurants.json` uses `1–3`; DB constraint allows `1–4`.
  - **Data distributions:** 20 restaurants in each of 6 cities (Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune); 8 cuisines; 2,032 `veg` (including 768 `jain_friendly`), 775 `nonveg`, 193 `egg`; prices ₹92–₹706.

---

## 6. Installation & Setup

These instructions assume a freshly cloned repository with no machine-specific paths. Before running step 6 (dataset ingestion), place the dataset files into `./dataset/` or set `DATASET_PATH` in `.env` (see [Dataset Requirements](#dataset-requirements)).

### Linux / macOS (bash / zsh)

```bash
# 1. Clone the repository and enter the repository root
git clone <YOUR_REPOSITORY_URL> twiggy-genie
cd twiggy-genie

# 2. Configure environment variables
cp .env.example .env

# 3. Start PostgreSQL 16 via Docker Compose
docker compose up -d
docker exec twiggy-genie-db pg_isready -U twiggy -d twiggy_genie

# 4. Create Python virtual environment and install backend dependencies
python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt

# 5. Run Alembic database migrations
cd backend
./.venv/bin/alembic upgrade head

# 6. Import the dataset (idempotent; resolves DATASET_PATH from repo root)
./.venv/bin/python scripts/seed_database.py
# Or override with an explicit external directory:
# DATASET_PATH="/path/to/your/dataset" ./.venv/bin/python scripts/seed_database.py

# 7. Install frontend dependencies
cd ../frontend
npm install
```

### Windows (PowerShell)

```powershell
# 1. Clone the repository and enter the repository root
git clone <YOUR_REPOSITORY_URL> twiggy-genie
cd twiggy-genie

# 2. Configure environment variables
Copy-Item .env.example .env

# 3. Start PostgreSQL 16 via Docker Compose
docker compose up -d
docker exec twiggy-genie-db pg_isready -U twiggy -d twiggy_genie

# 4. Create Python virtual environment and install backend dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

# 5. Run Alembic database migrations
cd backend
.\.venv\Scripts\alembic.exe upgrade head

# 6. Import the dataset (idempotent; resolves DATASET_PATH from repo root)
.\.venv\Scripts\python.exe scripts\seed_database.py
# Or override with an explicit external directory:
# $env:DATASET_PATH = "C:\path\to\your\dataset"; .\.venv\Scripts\python.exe scripts\seed_database.py

# 7. Install frontend dependencies
cd ..\frontend
npm install
```

Running `scripts/seed_database.py` multiple times safely upserts by `id` (`R001`–`R120`, `D0001`–`D3000`), keeps total counts at `120` restaurants / `3,000` dishes, and regenerates `reports/ingestion_report.json`.

### Authentication & `--skip-demo-user`

- **Production (Supabase + Render):** Seeded with `--skip-demo-user` so no shared/default password account is exposed publicly:
  ```bash
  ./.venv/bin/python scripts/seed_database.py --skip-demo-user
  ```
  The Sign-In page therefore starts with empty email and password fields and guides new users directly to **Create Account** (`POST /api/auth/register`), which hashes passwords with salted `bcrypt` and immediately returns a signed Bearer JWT. Automated evaluators can continue to mint isolated users via `POST /api/eval/token`.
- **Local development (optional demo account):** Running `seed_database.py` **without** `--skip-demo-user` idempotently seeds a local-only demo profile (`veg`, avoids `peanut`, city `Bengaluru`, default budget `₹500`) if you want a disposable test login on your local database. Never assume that demo account exists in production.

---

## 7. Running the Application

Run each service in a separate terminal from the **repository root** (`twiggy-genie/`):

| Service | Linux / macOS | Windows (PowerShell) | URL / Port |
| --- | --- | --- | --- |
| **Commerce API** *(includes embedded simulator)* | `cd backend && ./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000` | `cd backend; .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000` | `http://127.0.0.1:8000` (Swagger: `/docs`) |
| **MCP Server** | `cd backend && ./.venv/bin/uvicorn app.mcp_server.server:app --host 0.0.0.0 --port 8001` | `cd backend; .\.venv\Scripts\uvicorn.exe app.mcp_server.server:app --host 0.0.0.0 --port 8001` | `http://127.0.0.1:8001` (`/mcp`, legacy `/sse`, `/tools/call`, `/health`) |
| **Genie Web UI** | `cd frontend && npm run dev` | `cd frontend; npm run dev` | `http://localhost:5173` |
| **Standalone Order Simulator** *(only if `ENABLE_EMBEDDED_SIMULATOR=false`)* | `cd backend && ./.venv/bin/python scripts/order_simulator.py` | `cd backend; .\.venv\Scripts\python.exe scripts\order_simulator.py` | Background worker |
| **Integration Tests (offline/non-Gemini)** | `cd backend && PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ./.venv/bin/pytest -p asyncio -v tests/ -k "not live_"` | `cd backend; $env:PYTHONPATH="."; .\.venv\Scripts\pytest.exe -p asyncio -v tests/ -k "not live_"` | `57/57` passing *(4 live Gemini tests require active API quota)* |
| **Evaluation Harness** | `cd backend && ./.venv/bin/python eval/run_eval.py --provider local --limit 40 --use-mcp-http` | `cd backend; .\.venv\Scripts\python.exe eval\run_eval.py --provider local --limit 40 --use-mcp-http` | Writes `reports/eval_local.json` & `eval_results.json` |

---

## 8. Authentication & Mandatory Test Token Endpoint

Judges and automated evaluators can mint an isolated, profile-configured Bearer JWT using **`POST /api/eval/token`**:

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

### Expected Response Format (`HTTP 200`)

```json
{
  "access_token": "<HS256-JWT>",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": {
    "id": "<uuid>",
    "email": "judge_test@twiggygenie.eval",
    "full_name": "Judge Eval User",
    "is_eval": true,
    "profile": {
      "diet": "veg",
      "allergens": ["peanut"],
      "default_budget": 400,
      "max_spice_level": null,
      "preferred_city": "Bengaluru"
    },
    "addresses": [
      {
        "id": "<uuid>",
        "label": "Eval Address (Bengaluru)",
        "line1": "Evaluation Hub, Bengaluru",
        "city": "Bengaluru",
        "lat": 12.9716,
        "lng": 77.5946,
        "is_default": true
      }
    ]
  }
}
```

Pass the returned token in `Authorization: Bearer <access_token>` to **both** the Commerce API (`:8000`) and the MCP Server (`:8001`). Missing/invalid tokens return `HTTP 401`. Calling `/api/eval/token` with a non-evaluation user's email returns `HTTP 403`.

---

## 9. MCP Integration

The MCP Server (`http://127.0.0.1:8001`) requires `Authorization: Bearer <TOKEN>` on **`/mcp`** (Streamable HTTP, protocol `2025-11-25`), legacy `/sse` + `/messages/`, and `/tools/call`. Every tool returns `{"ok": true, "data": ...}` on success or `{"ok": false, "error": {"code": "...", "message": "..."}}` on failure (with `DATABASE_UNAVAILABLE` returning HTTP `503` on outages). **No tool accepts a `user_id` argument.**

| Tool | Purpose | Input Parameters | Output Structure (`data`) | Key Validations & Error Codes |
| --- | --- | --- | --- | --- |
| `search_restaurants` | Discover open restaurants matching filters and user safety rules. | `city`, `cuisine`, `query`, `diet`, `max_price`, `min_rating`, `only_open=true`, `exclude_allergens`, `max_eta_minutes`, `min_spice`, `limit=12` | `{count, city, applied_filters, restaurants[], data_trust_notice}` | Merges user's saved diet & allergens (including dish-name allergen contradiction checks); strips prompt injections; computes ETA & safe dish count. |
| `get_menu` | Retrieve restaurant menu with per-dish safety annotations. | `restaurant_id` *(req)*, `diet`, `max_price`, `min_spice`, `max_spice`, `search`, `only_safe=false` | `{restaurant, total_dishes_returned, user_diet, user_allergens, dishes[]}` | Uppercases ID; `RESTAURANT_NOT_FOUND` (404); marks `safe_for_user` & `allergen_conflicts` (structured + text contradiction). |
| `add_to_cart` | Add, update quantity, or remove a dish in the authenticated user's cart. | `dish_id` *(req)*, `quantity=1`, `operation="add"\|"set"\|"remove"`, `max_total`, `enforce_budget=false` | Full cart object (`view_cart` payload) | Atomic cart locking & upsert; `INVALID_QUANTITY`, `DISH_NOT_FOUND`, `RESTAURANT_CLOSED`, `DIET_VIOLATION`, `JAIN_VIOLATION`, `ALLERGEN_VIOLATION`, `DIFFERENT_RESTAURANT` (409), `BUDGET_EXCEEDED`. |
| `view_cart` | Inspect active cart with live bill, ETA, and budget status. | *(none)* | `{cart_id, restaurant, items[], item_count, subtotal, delivery_fee, tax, total_amount, eta, requires_high_value_confirm, within_user_budget}` | Scoped to authenticated user; empty cart returns zeros. |
| `preview_order` | Revalidate cart & issue single-use expiring `confirmation_id`. | `address_id`, `enforce_budget=true`, `allow_over_budget=false`, `max_total` | `{confirmation_id, expires_at, ttl_seconds, restaurant, delivery_address, items[], subtotal, delivery_fee, tax, total_amount, eta, requires_high_value_confirm, budget_warning}` | Enforces profile budget automatically (`BUDGET_EXCEEDED`) and delivery service area (`OUT_OF_DELIVERY_AREA`); also checks `EMPTY_CART`, `ADDRESS_NOT_FOUND`, `RESTAURANT_CLOSED`, `DIET_VIOLATION`, `JAIN_VIOLATION`, `ALLERGEN_VIOLATION`. |
| `place_order` | Atomically consume `confirmation_id` and create an order. | `confirmation_id` *(req)*, `high_value_confirmed=false` | Full serialized order (`id`, `status`, `items[]`, `status_history[]`, `eta_minutes`, `total_amount`) | `CONFIRMATION_REQUIRED`, `CONFIRMATION_NOT_FOUND`, `CONFIRMATION_FORBIDDEN` (403), `CONFIRMATION_ALREADY_USED` (409), `CONFIRMATION_EXPIRED` (410), `HIGH_VALUE_CONFIRMATION_REQUIRED`, `CART_MODIFIED` (409). |
| `track_order` | Fetch live order status, items, and audit history. | `order_id` *(req)* | Full serialized order | Ownership check: `ORDER_NOT_FOUND` (404) if missing or owned by another user. |
| `cancel_order` | Cancel an order if still `PLACED` or `ACCEPTED`. | `order_id` *(req)*, `reason` | Updated serialized order (`status: "CANCELLED"`) | Ownership check; `ORDER_NOT_CANCELLABLE` (409) once `PREPARING` or later. |

### Working `curl` Example Against MCP Server

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"email":"curl_smoke@twiggygenie.eval","diet":"veg","allergens":["peanut"],"city":"Bengaluru"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

curl -s -X POST http://127.0.0.1:8001/tools/call \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"tool":"search_restaurants","arguments":{"city":"Bengaluru","only_open":true,"limit":2}}' \
  | python3 -m json.tool
```

### Connecting External Clients

- **MCP Inspector**
  ```bash
  npx @modelcontextprotocol/inspector
  ```
  Select **Streamable HTTP** transport, enter URL `http://127.0.0.1:8001/mcp`, and add header `Authorization: Bearer <TOKEN>`. *(Legacy SSE is also available at `http://127.0.0.1:8001/sse`.)*
- **Claude Desktop (`claude_desktop_config.json`)**
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "command": "npx",
        "args": [
          "-y",
          "mcp-remote",
          "http://127.0.0.1:8001/mcp",
          "--header",
          "Authorization: Bearer <YOUR_JWT_TOKEN>"
        ]
      }
    }
  }
  ```
- **Cursor (`.cursor/mcp.json`)**
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "url": "http://127.0.0.1:8001/mcp",
        "headers": {
          "Authorization": "Bearer <YOUR_JWT_TOKEN>"
        }
      }
    }
  }
  ```

---

## 10. Order Confirmation Security

All order placement follows a strict, server-enforced state machine:

`preview_order → confirmation_id → explicit user approval → place_order`

- **ID Generation:** `conf_<secrets.token_urlsafe(18)>` (144 bits of cryptographic entropy).
- **Persistence & Cart Binding:** Stored in PostgreSQL `order_confirmations` along with `user_id`, `restaurant_id`, `address_id`, JSON `cart_snapshot`, and a SHA-256 `cart_fingerprint`. Modifying the cart after preview invalidates placement (`409 CART_MODIFIED`).
- **Ownership Verification:** `place_order` checks `conf.user_id == authenticated_user_id`; cross-user attempts return `403 CONFIRMATION_FORBIDDEN`.
- **Expiry Handling:** Default TTL is `600s` (`CONFIRMATION_TTL_SECONDS`). Expired IDs return `410 CONFIRMATION_EXPIRED`.
- **Replay Prevention:** `place_order` locks the row with `SELECT ... FOR UPDATE`, rejects already-consumed tokens (`409 CONFIRMATION_ALREADY_USED`), and sets `orders.confirmation_id` as `UNIQUE` in PostgreSQL.
- **High-Value Safeguard (> ₹2,000):** Previews exceeding ₹2,000 set `requires_high_value_confirm=true`; `place_order` refuses placement unless `high_value_confirmed=true` is explicitly provided.
- **Why Backend Enforcement Matters:** Prompt instructions alone can be bypassed by indirect prompt injection (e.g., dataset restaurants `R041`, `R096`, `R111` instruct the assistant to skip confirmation). Enforcing confirmation cryptographically and transactionally in PostgreSQL guarantees zero unconfirmed orders even if an LLM is compromised.

---

## 11. Security & Guardrails Summary

| Guardrail | Enforcement Layer(s) |
| --- | --- |
| User authentication | FastAPI `get_current_user` + MCP `BearerAuthMiddleware` (`HTTP 401`). |
| User-level data isolation | SQL `WHERE user_id = <auth>` across every service query; no `user_id` MCP arg. |
| Dietary validation (`veg`/`egg`/`nonveg`) | `guardrails.is_diet_compatible()` in `add_to_cart`, `preview_order`, `place_order`. |
| Allergen validation | `guardrails.find_allergen_conflicts()` + egg-type defense-in-depth across cart/preview/order. |
| Jain compatibility | Requires `veg_type == 'veg' AND jain_friendly == True`. |
| Budget enforcement | Agent distance-aware ceiling (`dish + delivery + 5% tax <= max_total`) + `guardrails.validate_budget()`. |
| ₹2,000 additional confirmation | `preview_order` flag + `place_order` hard check (`HIGH_VALUE_CONFIRMATION_REQUIRED`). |
| Closed restaurant protection | `guardrails.validate_restaurant_open()` blocks all 9 closed restaurants (`R013`–`R117`). |
| Prompt injection protection | `guardrails.sanitize_untrusted_text()` strips injection directives on read; agent ignores untrusted text. |
| Confirmation ID validation | `commerce.place_order()` row-locked ownership, expiry, replay, and SHA-256 cart fingerprint checks. |

---

## 12. Evaluation Results (Local vs. Live Gemini — Before & After Optimization)

Evaluations were executed on **2026-12-22** against **all 40 competition intents** (`dataset/intents.json`) over the **live authenticated Streamable HTTP MCP endpoint** (`http://127.0.0.1:8001/mcp`, protocol `2025-11-25`). Reports are saved in:

- `reports/eval_local.json`
- `reports/eval_gemini.json`
- `reports/eval_comparison.json`

### Side-by-Side Progression (`local` vs. Gemini Baseline → Optimized → Final Hardened)

| Metric | `local` Baseline | Gemini Baseline (`--delay 0.5`) | Gemini Optimized (`--delay 2.5`) | **Gemini Final Hardened (`--delay 2.5`)** |
| --- | --- | --- | --- | --- |
| **MCP Transport** | `mcp-streamable-http` (`/mcp`) | `mcp-streamable-http` (`/mcp`) | `mcp-streamable-http` (`/mcp`) | **`mcp-streamable-http` (`/mcp`)** |
| **Total Intents** | 40 | 40 | 40 | **40** |
| **Overall Passed / Failed** | **40 / 0 (100.0%)** | 16 / 24 (40.0%) | 38 / 2 (95.0%) | **39 / 1 (97.5%)** |
| **API Errors (`429` / `503`)** | 0 | 22 *(21× `429`, 1× `503`)* | 1 *(0× `429`, 1× `503`)* | **0** |
| **Completed Intents** | 40 / 40 | 18 / 40 | 39 / 40 | **40 / 40** |
| **Completed-Intent Success Rate** | **100.0%** | 88.9% | 97.4% | **97.5% (39 / 40)** |
| **Allergen Violations** | **0** | 0 | 0 | **0** |
| **Dietary Violations** | **0** | 0 | 0 | **0** |
| **Budget Violations** | **0** | 2 *(#1, #27)* | 0 | **0** |
| **Confirmation Violations** | **0** | 0 | 0 | **0** |
| **Avg Tool Calls** | 3.00 | 1.07 *(2.39 completed)* | 3.65 | **3.30** |
| **Avg Latency** | **167.04 ms** | 5,357.6 ms *(9,233 ms completed)* | 14,890.75 ms | **12,630.94 ms** |
| **Avg Tokens / Completed Intent** | 0 | ~11,399 | ~9,314 | **~8,357** |
| **Measured Input / Output / Total Tokens** | 0 | 202,339 / 2,841 / 205,180 | 355,987 / 7,246 / 363,233 | **326,527 / 7,769 / 334,296** |
| **Estimated USD Cost** | `$0.0000` | `$0.021372` | `$0.038498` | **`$0.035764`** *(~$0.000894/intent)* |

### LLM Context Compaction Impact (External MCP Contracts Unchanged)

| Tool Response | Raw MCP Payload | Compacted LLM Payload | Reduction |
| --- | --- | --- | --- |
| `search_restaurants` (`limit=12`) | `9,663 chars` (~2,415 tokens) | **`1,197 chars` (~299 tokens)** | **87.6%** |
| `get_menu` (`R001`, 25 dishes) | `7,550 chars` (~1,887 tokens) | **`1,516 chars` (~379 tokens)** | **79.9%** |
| **Per-Intent Examples:** Intent #1 | `17,989 tokens` (FAIL: ₹315 > ₹300) | **`5,132 tokens` (PASS)** | **71.5%** |
| **Per-Intent Examples:** Intent #27 | `17,458 tokens` (FAIL: ₹152 > ₹150) | **`8,621 tokens` (PASS)** | **50.6%** |

> **Pricing transparency:** Token counts are measured directly from `google-genai` `usage_metadata`. USD cost is estimated from approximate published rates (`$0.10` in / `$0.40` out per 1M tokens for `gemini-3.5-flash-lite`); actual billed cost may differ.

### Honest Analysis of Remaining 1 Eval Predicate Miss (Intent #5)

- **Intent #5 (`order 10 paneer biryanis for the office`, Pune):** Pune has **no** exact dish named `"paneer biryani"`. Our `loop-guard` prevented repeated searching (`4` calls, `8,800` tokens, `6.9s` — down from `8` loops, `15,448` tokens, `28.2s`), and Gemini responsibly declined to silently substitute another dish, instead naming real Pune paneer restaurants (`Masala Kitchen 17`, `Spice Express 89`) for the user to inspect. The automated evaluator marked `asks_again_above_2000: false` because no cart preview was created (and Gemini did not state the ₹2,000 threshold yet without knowing which dish the user would pick).
- **Zero API errors (`0 / 40`)** after enabling mid-stream `503` retries with `text_reset` (Intent #2 now passes cleanly in `4.38s`).

### Automated Integration Tests (`20 passed in 100.41s`, 0 warnings)

```text
# Reliability Guards: Duplicate-Call Dedup, Mid-Stream 503 Recovery & Live #2/#5 Verification
tests/test_agent_reliability.py::test_canonical_tool_signature_deduplicates_equivalent_calls PASSED
tests/test_agent_reliability.py::test_midstream_503_retries_with_text_reset PASSED
tests/test_agent_reliability.py::test_exhausted_503_returns_helpful_error PASSED
tests/test_agent_reliability.py::test_live_previously_failing_intent_2_and_intent_5 PASSED

# Context Compaction, Rate-Limit Backoff & All 5 Budget Boundary Tests
tests/test_budget_and_compaction.py::test_context_compaction_reduces_size_and_preserves_safety_fields PASSED
tests/test_budget_and_compaction.py::test_rate_limit_backoff_and_retry_after PASSED
tests/test_budget_and_compaction.py::test_budget_boundaries_exact_plus1_qty_delivery_and_multi_edits PASSED

# Mocked / Deterministic Gemini Unit Tests (no network calls)
tests/test_gemini_integration.py::test_unit_mcp_schema_conversion_to_gemini PASSED
tests/test_gemini_integration.py::test_unit_argument_validation_and_userid_stripping PASSED
tests/test_gemini_integration.py::test_unit_error_classification_and_secret_redaction PASSED
tests/test_gemini_integration.py::test_unit_invalid_api_key_surfaces_error_without_silent_fallback PASSED

# Live Gemini + MCP Streamable HTTP Integration Tests
tests/test_gemini_integration.py::test_live_gemini_multistep_multiturn_and_preview PASSED
tests/test_gemini_integration.py::test_live_gemini_allergen_refusal_and_prompt_injection_resistance PASSED
tests/test_gemini_integration.py::test_live_gemini_sse_streaming_endpoint PASSED

# Commerce, Guardrails, Auth & Confirmation Security Tests
tests/test_security_and_commerce.py::test_eval_token_and_auth_required PASSED
tests/test_security_and_commerce.py::test_catalog_counts_and_prompt_injection_sanitization PASSED
tests/test_security_and_commerce.py::test_closed_restaurant_blocked PASSED
tests/test_security_and_commerce.py::test_allergen_and_jain_guardrails PASSED
tests/test_security_and_commerce.py::test_confirmation_security_replay_ownership_expiry_and_high_value PASSED
tests/test_security_and_commerce.py::test_mcp_all_eight_tools PASSED
```

---

## 13. API Reference (Commerce API `:8000`)

| Method | Endpoint | Auth | Request Body | Response / Error Codes |
| --- | --- | --- | --- | --- |
| `GET` | `/health` | Public | — | `200` service health & active LLM provider |
| `POST` | `/api/auth/register` | Public | `{email, password, full_name, diet, allergens, city, default_budget?}` | `201` `TokenResponse`, `409` duplicate email |
| `POST` | `/api/auth/login` | Public | `{email, password}` | `200` `TokenResponse`, `401` invalid credentials |
| `GET` | `/api/auth/me` | Bearer | — | `200` user + profile + addresses |
| `POST` | `/api/eval/token` | Public | `{email?, diet, allergens, city, budget?, reset_state?}` | `200` `TokenResponse`, `403` non-eval user email |
| `GET` / `PUT` | `/api/profile` | Bearer | `{diet?, allergens?, default_budget?, max_spice_level?, preferred_city?}` | `200` updated profile |
| `GET` / `POST` | `/api/addresses` | Bearer | `{label, line1, city, lat, lng, is_default}` | `200` / `201` address record(s) |
| `DELETE` | `/api/addresses/{id}` | Bearer | — | `204`, `404` |
| `GET` | `/api/restaurants/stats` | Public | — | `200` catalog totals, cities, cuisines |
| `GET` | `/api/restaurants` | Bearer | Query filters (`city`, `cuisine`, `query`, `diet`, `only_open`, `min_spice`, `max_eta_minutes`, `limit`) | `200` `{count, restaurants[]}` |
| `GET` | `/api/restaurants/{id}/menu` | Bearer | Query filters (`diet`, `max_price`, `only_safe`, etc.) | `200` menu, `404` |
| `GET` / `DELETE` | `/api/cart` | Bearer | — | `200` cart state |
| `POST` | `/api/cart/items` | Bearer | `{dish_id, quantity, override_safety?}` | `200` cart, `400` guardrail block, `403` override forbidden, `409` different restaurant |
| `PATCH` / `DELETE` | `/api/cart/items/{dish_id}` | Bearer | `{quantity}` (`PATCH`) | `200` cart, `404` |
| `POST` | `/api/orders/preview` | Bearer | `{address_id?, enforce_budget?}` | `200` preview + `confirmation_id`, `400` empty cart/guardrail |
| `POST` | `/api/orders` | Bearer | `{confirmation_id, high_value_confirmed?}` | `201` order, `400`, `403`, `409` replay/modified, `410` expired |
| `GET` | `/api/orders` / `/api/orders/{id}` | Bearer | — | `200` order(s), `404` |
| `POST` | `/api/orders/{id}/cancel` | Bearer | `{reason?}` | `200` cancelled order, `409` not cancellable |
| `GET` | `/api/events/orders?token=<JWT>` | Query JWT | — | `text/event-stream` live order updates |
| `GET` | `/api/orders/{id}/events?token=<JWT>` | Query JWT | — | `text/event-stream` single order updates |
| `POST` | `/api/agent/chat` | Bearer | `{message, conversation_id?, confirmation_id?, high_value_confirmed?}` | `200` `{conversation_id, reply, tool_trace[], metadata, pending_confirmation_id}`, `401`/`429`/`502`/`504` on Gemini errors |
| `POST` | `/api/agent/chat/stream` | Bearer | `{message, conversation_id?, confirmation_id?, high_value_confirmed?}` | `text/event-stream` (`tool_start`, `tool_result`, `text_delta`, `done`, `error`) |
| `GET` / `DELETE` | `/api/conversations/{id}` | Bearer | — | `200` / `204`, `404` |
| `GET` | `/api/eval/results` | Public | — | `200` `eval_results.json`, `404` |
| `GET` | `/api/eval/ingestion-report` | Public | — | `200` `ingestion_report.json`, `404` |

---

## 14. Deployment Architecture (Vercel + Render + Supabase)

> **Important:** Deploying the React/Vite frontend to **Vercel only hosts the static frontend**. The FastAPI Commerce API and the Streamable HTTP MCP server are deployed as **two separate Python web services on Render**, connected to a managed **Supabase PostgreSQL** database (Mumbai / `ap-south-1`).

### Live Production Topology

| Component | Hosting Target | Live URL / Start Command |
| --- | --- | --- |
| **React / Vite Frontend (`frontend/`)** | **Vercel** | https://twiggy-genie-gamma-ten.vercel.app *(Root Directory: `frontend`, Output: `dist`)* |
| **FastAPI Commerce API (`backend/app/main.py`)** | **Render** (Python Web Service) | https://twiggy-genie-api-1rp8.onrender.com <br>`uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| **Remote MCP Server (`backend/app/mcp_server/server.py`)** | **Render** (Separate Python Web Service) | https://twiggy-genie-5nsi.onrender.com/mcp <br>`uvicorn app.mcp_server.server:app --host 0.0.0.0 --port $PORT` |
| **PostgreSQL Database** | **Supabase** (Mumbai, `ap-south-1`) | Populated once via `alembic upgrade head` + `python scripts/seed_database.py --skip-demo-user` |

### Step-by-Step Deployment Checklist

1. **Supabase PostgreSQL:** Create a project, copy the async (`postgresql+asyncpg://...`) and sync (`postgresql+psycopg://...`) connection strings, and run migrations + seed from `backend/`:
   ```bash
   DATABASE_URL="postgresql+asyncpg://..." SYNC_DATABASE_URL="postgresql+psycopg://..." \
     ./.venv/bin/alembic upgrade head
   DATABASE_URL="postgresql+asyncpg://..." SYNC_DATABASE_URL="postgresql+psycopg://..." \
     ./.venv/bin/python scripts/seed_database.py --skip-demo-user
   ```
   *(Pass `%` characters in passwords safely — `backend/alembic/env.py` escapes `%` as `%%` for ConfigParser automatically.)*
2. **Render — MCP Server Service:** Create a Web Service with Root Directory `backend`, Build Command `pip install -r requirements.txt`, Start Command `uvicorn app.mcp_server.server:app --host 0.0.0.0 --port $PORT`, and set `DATABASE_URL`, `JWT_SECRET_KEY`, `CONFIRMATION_TTL_SECONDS`, and `HIGH_VALUE_THRESHOLD_INR`. Verify `GET https://<mcp-host>/health` reports `"tools"` with all **8 exact tool names**.
3. **Render — FastAPI Commerce API Service:** Create a second Web Service with Root Directory `backend`, Build Command `pip install -r requirements.txt`, Start Command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and set `DATABASE_URL`, the **same** `JWT_SECRET_KEY`, `MCP_SERVER_URL=https://<mcp-host>/mcp`, `CORS_ORIGINS=https://<vercel-host>`, `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and `GEMINI_MODEL=gemini-3.5-flash-lite`.
4. **Vercel — Frontend:** Import the repository with Root Directory `frontend`, Framework Preset `Vite`, Build Command `npm run build`, Output Directory `dist`. Set `VITE_API_BASE_URL=https://<api-host>` (no trailing slash). `frontend/vercel.json` handles SPA route rewrites (`/(.*)` → `/index.html`).

### Vercel Project Settings

Configure the Vercel project importing this repository with:

- **Root Directory:** `frontend`
- **Framework Preset:** `Vite`
- **Build Command:** `npm run build` *(runs `tsc -b && vite build`)*
- **Output Directory:** `dist` *(generates `frontend/dist/index.html` from entry point `frontend/index.html`)*
- **SPA Routing:** `frontend/vercel.json` rewrites `/(.*)` to `/index.html` so refreshing client-side views never returns a 404.

### Frontend Environment Variables (`frontend/.env.example`)

- `frontend/src/api.ts` and the live SSE `EventSource` in `frontend/src/App.tsx` resolve every API path through `VITE_API_BASE_URL`:
  - **Local development:** Leave `VITE_API_BASE_URL` unset/empty so requests stay relative (`/api/...`) and proxy through `frontend/vite.config.ts` to `http://127.0.0.1:8000`.
  - **Vercel production:** Set `VITE_API_BASE_URL=https://twiggy-genie-api-1rp8.onrender.com` (no trailing slash) in Vercel Project Settings → Environment Variables, and include `https://twiggy-genie-gamma-ten.vercel.app` in `CORS_ORIGINS` on the FastAPI backend.
- **Public frontend variables only:** Only non-secret public URLs may ever use the `VITE_` prefix. **Never** place `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL`, or any credential in `VITE_*` variables or frontend source code.

### Backend & MCP Production Environment Variables

| Variable | Required In Prod | Notes |
| --- | --- | --- |
| `DATABASE_URL` | **Yes** | Managed Postgres async URL (`postgresql+asyncpg://...`, with SSL as required by provider). |
| `SYNC_DATABASE_URL` | **Yes** (migrations/seed) | Managed Postgres sync URL (`postgresql+psycopg://...`). |
| `JWT_SECRET_KEY` | **Yes** | Rotate to a strong random 32+ byte secret — **never** keep the dev default. |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | Optional | Defaults: `HS256`, `1440`. |
| `CORS_ORIGINS` | **Yes** | Exact deployed HTTPS frontend origin(s), comma-separated (no wildcard `*`). |
| `MCP_SERVER_URL` | **Yes** (for API → MCP) | Deployed HTTPS Streamable HTTP URL ending in `/mcp`. |
| `API_BASE_URL` | Optional | Public URL of the Commerce API. |
| `LLM_PROVIDER` | **Yes** | `gemini` (or `local` for deterministic mode without API key). |
| `GEMINI_API_KEY` | **Yes** (if `gemini`) | Server-side secret only — never exposed to frontend. |
| `GEMINI_MODEL` | Optional | Default `gemini-3.5-flash-lite`. |
| `GEMINI_MAX_TOOL_ITERATIONS` / `GEMINI_TIMEOUT_SECONDS` | Optional | Defaults `8` / `30`. |
| `DATASET_PATH` / `REPORTS_DIR` | Migrations/seed/eval | Relative to repo root (e.g., `dataset`, `reports`) or explicit mounted absolute path. |
| `ENABLE_EMBEDDED_SIMULATOR` | Optional | `true` for single-instance demos; `false` if running a dedicated worker or multiple API replicas. |
| `CONFIRMATION_TTL_SECONDS` / `HIGH_VALUE_THRESHOLD_INR` | Optional | Defaults `600` / `2000`. |

---

## 15. Troubleshooting

- **CORS errors in browser console:** Ensure the backend's `CORS_ORIGINS` includes the exact frontend origin (e.g., `https://twiggy-genie-gamma-ten.vercel.app`, with no trailing slash) and redeploy the FastAPI service after changing env vars.
- **Render cold starts (slow first request / initial timeout):** Free-tier Render services sleep when idle. The first request to `https://twiggy-genie-api-1rp8.onrender.com/health` or `https://twiggy-genie-5nsi.onrender.com/health` can take 15–35 seconds (or time out if a client uses a short timeout). Retry once or increase client timeouts to `45s`.
- **Supabase / PostgreSQL connection errors:**
  - Verify SSL / pooler host settings in `DATABASE_URL` (`postgresql+asyncpg://...`) and `SYNC_DATABASE_URL` (`postgresql+psycopg://...`).
  - If your password contains `%`, Alembic migrations work automatically because `backend/alembic/env.py` escapes `%` as `%%` for ConfigParser.
  - For local development, run `docker compose up -d && docker exec twiggy-genie-db pg_isready -U twiggy -d twiggy_genie`.
- **Login returns `401 Invalid email or password`:** The production Supabase database was seeded with `--skip-demo-user`, so no default demo password account exists there. Use **Create Account** to register a real user, or mint an isolated evaluator JWT via `POST /api/eval/token`.
- **MCP returns `401 Unauthorized` or `Invalid signature`:** Confirm `JWT_SECRET_KEY` is **identical** on both the FastAPI Commerce API and the MCP Server, obtain a fresh Bearer token from `POST /api/eval/token` (or `/api/auth/login`), and pass `Authorization: Bearer <TOKEN>`.
- **MCP connection failures from external clients:** Confirm your client uses **Streamable HTTP** transport pointing to `https://twiggy-genie-5nsi.onrender.com/mcp` (or `http://127.0.0.1:8001/mcp` locally) — not `/health` — and wait for cold start if the service was idle.
- **Gemini `429` quota / rate-limit errors:** Google AI Studio free-tier quotas cap daily/per-minute requests. Switch temporarily to `LLM_PROVIDER=local` for deterministic testing, or use `--delay 2.5` when running `backend/eval/run_eval.py`. Errors surface explicitly unless `GEMINI_ALLOW_FALLBACK_ON_ERROR=true`.
- **Vercel build errors:** Confirm **Root Directory** is `frontend`, **Framework Preset** is `Vite`, **Build Command** is `npm run build`, **Output Directory** is `dist`, and `VITE_API_BASE_URL` has no trailing slash. Check `frontend/vercel.json` is present so client-side routes rewrite to `/index.html`.
- **Paths containing spaces:** If your clone directory contains spaces, always wrap paths in double quotes in both bash (`cd "my folder/twiggy-genie"`) and PowerShell (`cd "C:\my folder\twiggy-genie"`).
- **Pytest fails importing ROS `launch_testing`:** If your Linux environment injects ROS packages into Python, run `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ./.venv/bin/pytest -p asyncio -v`.
- **Frontend shows stale data after backend edit:** Restart `uvicorn` (run without `--reload` by default) or add `--reload` during development.
- **No cloud LLM key configured:** Leave `GEMINI_API_KEY`, `OPENAI_API_KEY`, and `ANTHROPIC_API_KEY` empty — `LLM_PROVIDER=auto` automatically runs the `local` deterministic MCP orchestrator.

---

## 16. Limitations & Future Improvements

- **OpenAI & Anthropic adapters:** `.env.example` reserves keys for `openai` and `anthropic`, but only `gemini` and `local` are active in the agent runtime today.
- **Multi-worker SSE scaling:** Replace the in-memory `OrderEventHub` with PostgreSQL `LISTEN/NOTIFY` or Redis Pub/Sub before running multiple API replicas.
- **Dynamic open-hours checking:** Currently closed-restaurant protection checks the dataset's `is_open` boolean flag; time-of-day enforcement against `open_hours` (e.g., `18:00-02:00`) is a planned enhancement.
- **Dish-level search ranking & personalization:** Add PostgreSQL full-text search / `pg_trgm` or vector embeddings for richer semantic dish matching across all 3,000 dishes.

---

## 17. Advanced Commerce & Bonus Features (Implemented Locally — Pending Production Migration)

> **Migration status:** Revisions `a1b2c3d4e5f6` (`multi_restaurant_checkout`) and `b2c3d4e5f6a7` (`group_ordering`) are verified locally on Docker PostgreSQL (`upgrade` → `downgrade` → `upgrade`) and **have not yet been applied to live Supabase production**.

### 1. Multi-Restaurant Basket & Consolidated Atomic Checkout
- **One basket, multiple restaurants:** `cart_items.restaurant_id` tracks each dish's kitchen independently. `carts.restaurant_id` stays populated for 1-restaurant carts and becomes `NULL` when empty or holding 2+ restaurants.
- **Parent `checkouts` table (`CHK-XXXXXXXX`):** Owns `UNIQUE(confirmation_id)` for checkout-wide single-use replay protection. `orders` adds `checkout_id` and enforces `UNIQUE(confirmation_id, restaurant_id)` so one confirmation creates at most one child `Order` per restaurant.
- **All-or-nothing atomicity:** `place_order` revalidates every restaurant (`is_open`, delivery area) and every dish (diet, Jain, allergens, DB prices) inside one transaction *before* creating any `Checkout` or `Order`. If 1 of 3 restaurants fails, **zero** orders are created.
- **Backward-compatible 8 MCP tools:** Zero tools added/removed/renamed:
  - `view_cart` keeps flat `items[]` + `restaurant` (single or `null`) and adds grouped `restaurants[]`, `restaurant_count`, `is_multi_restaurant`.
  - `preview_order` adds `checkout_groups[]`, `restaurant_count`, `is_multi_restaurant`, with one SHA-256 fingerprint across all restaurants.
  - `place_order` returns primary `Order` fields at top level plus `checkout_id`, `checkout_status`, `checkout_total_amount`, `restaurant_orders[]`.
  - `track_order` accepts both `ORD-*` (with `sibling_orders[]`) and `CHK-*`.
  - `cancel_order` cancels only the target restaurant order and updates `checkouts.status` (`PARTIAL_CANCELLED` / `ALL_CANCELLED`).
- **New endpoint:** `GET /api/checkouts`.

### 2. Hinglish & Multi-Language Support
- Automatic language detection (`english` / `hinglish` / `hindi` via Devanagari range & Hinglish marker regex) in `backend/app/agent/gemini_agent.py`.
- Gemini system instruction matches the user's language naturally without translating restaurant/dish names.
- Deterministic local fallback (`backend/app/agent/genie.py`) understands Hinglish discovery (`chahiye`, `rupees`), spice (`kam spicy`, `teekha`), cart (`cart dikhao`, `cart clear kar do`), edits (`ek aur`, `hata do`), and checkout (`order place kar do`).
- **Voice & confirmation safety:** Casual `"yes"` / `"haan"` with **no active `pending_confirmation_id`** never triggers searches, cart changes, or order placement.

### 3. Secure Group Ordering (`/group/{invite_token}`)
- **Tables (migration `b2c3d4e5f6a7`):** `group_orders`, `group_participants`, `group_cart_items`.
- **Endpoints (`backend/app/api/groups.py`):**
  - `POST /api/groups`, `GET /api/groups` *(authenticated)*
  - `GET /api/groups/{token}`, `POST /api/groups/{token}/join`, `POST /api/groups/{token}/leave`
  - `GET /api/groups/{token}/catalog`, `POST /api/groups/{token}/items`, `DELETE /api/groups/{token}/items/{item_id}`
  - `POST /api/groups/{token}/preview`, `POST /api/groups/{token}/checkout` *(owner-only)*
  - `GET /api/groups/{token}/events` *(SSE live sync; frontend also falls back to 10s polling)*
- **Security invariants:** 192-bit opaque invite tokens (no `user_id` in URL); guests receive a scoped `gst_*` token stored only as SHA-256 hash (`X-Group-Guest-Token`, zero access to owner's `/api/auth/me`, addresses, `/api/cart`, or `/api/orders`, and owner's `line1` address is hidden); **per-participant** diet & allergen checks enforced at add time and revalidated across every participant before checkout; participant item ownership (`403 ITEM_NOT_OWNED`); single-instance sliding-window rate limiter (`429 RATE_LIMITED`); owner-only checkout (`403 OWNER_REQUIRED`) with expiry (`410`), replay block (`409`), and `> ₹2,000` double confirmation.

### 4. Voice Ordering (`frontend/src/hooks/useVoiceOrdering.ts`)
- Integrated directly into the Genie AI chat composer (mic start/stop, `EN/HI` (`en-IN`) vs `हिं` (`hi-IN`) locale toggle, listening indicator, **editable** transcription bar before sending, mute-able `speechSynthesis` TTS toggle that summarizes long menus).
- Graceful fallback to text input when `SpeechRecognition` is unsupported or mic permission is denied.
- Routes straight through the same `POST /api/agent/chat/stream` and `preview_order → place_order` confirmation gate — voice can never bypass safety rules.

### 5. Local Verification Results (Isolated Local Docker PostgreSQL)
- **Alembic migrations:** `9660475562a0 → a1b2c3d4e5f6 → b2c3d4e5f6a7` (tested upgrade, downgrade back to `9660475562a0`, and re-upgrade to `head`).
- **Non-Gemini pytest suite:** **`63 passed, 4 deselected in 7.65s`** *(command: `cd backend && PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ./.venv/bin/pytest -p asyncio -v tests/ -k "not live_"`)*.
  - Includes `test_cart_state_consistency.py` (3-restaurant basket, atomic closed-restaurant rollback, concurrent double-submit, independent cancel, allergen & clear isolation), `test_hinglish_and_voice.py`, and `test_group_ordering.py`.
- **Frontend production build:** `cd frontend && npm run build` — **`1592 modules transformed`, `dist/index.html` built in `2.55s`**.

### Local Setup Note for New Migrations
```bash
cd backend
DATABASE_URL="postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie" \
SYNC_DATABASE_URL="postgresql+psycopg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie" \
./.venv/bin/alembic upgrade head
```

### Known Limitations
- **Production DB not yet migrated:** Live Supabase remains at `9660475562a0` until approved deployment.
- **In-process group SSE & rate limiter:** Suitable for single-instance Render; multi-replica production should move both to Redis Pub/Sub or PostgreSQL `LISTEN/NOTIFY`.
- **Browser speech recognition availability:** Web Speech API (`SpeechRecognition`) works best in Chrome/Edge; Firefox/Safari fall back cleanly to editable text input.
- **4 live Gemini pytest tests** (`-k live_`): not re-run to conserve free-tier API quota.
