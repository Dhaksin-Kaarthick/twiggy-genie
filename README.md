<div align="center">

# Twiggy Genie

**Safe, natural-language AI food ordering backed by an authenticated 8-tool MCP server.**

Order across restaurants in English or Hinglish, browse allergy-checked menus, split group orders with friends, and track live deliveries — with every dietary, allergen, budget, and confirmation rule enforced deterministically in PostgreSQL and Python, never left to prompt luck.

<p>
  <a href="https://twiggy-genie-gamma-ten.vercel.app"><strong>Launch Live App</strong></a> ·
  <a href="docs/demo.mp4"><strong>Watch Demo</strong></a> ·
  <a href="audit/FINAL_AUDIT_REPORT.md"><strong>Audit Report</strong></a> ·
  <a href="docs/SETUP.md"><strong>Full Setup Guide</strong></a>
</p>

![React 18](https://img.shields.io/badge/React-18-355C36?logo=react&logoColor=white)
![Vite 6](https://img.shields.io/badge/Vite-6-75B64A?logo=vite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-355C36?logo=fastapi&logoColor=white)
![MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP-75B64A)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16%20%2F%20Supabase-355C36?logo=postgresql&logoColor=white)
![Gemini](https://img.shields.io/badge/LLM-Gemini%20%7C%20Local-75B64A)

</div>

---

## Product Demo

[![Twiggy Genie Product Demo — Click to play docs/demo.mp4](docs/demo-thumbnail.png)](docs/demo.mp4)

**[Play full walkthrough (`docs/demo.mp4`, ~64s, 1280×720 H.264)](docs/demo.mp4)** — covers Sign In, homepage discovery, natural-language Genie AI chat with live MCP tool traces, restaurant menus, basket & explicit confirmation gate, safe test order placement with SSE live tracking, and group ordering.

> *Transparency note:* Recorded against the latest build (`f8946cd`) running locally with `LLM_PROVIDER=local` and a disposable test user to avoid placing live orders, polluting Supabase, or consuming Gemini API quota.

---

## Screenshots

### Landing & Navigation (`PillNav` + `StarBorder` on Group & Genie AI)
![Twiggy Genie Landing Page](docs/screenshots/current_02_home.png)

### Genie AI Conversation & Live MCP Tool Trace
![Genie AI Assistant with MCP Tool Trace](docs/screenshots/current_03_genie_ai.png)

### Restaurant Discovery & Menu (`ReflectiveCard` Hero + Safety Badges)
| Explore Restaurants | Restaurant Menu |
| :---: | :---: |
| ![Explore Restaurants](docs/screenshots/current_04_restaurants.png) | ![Restaurant Detail and Menu](docs/screenshots/current_05_menu.png) |

### Cart, Confirmation Security Gate & Live Order Tracking (SSE)
| Basket & Explicit Confirmation Gate | Live Order Tracking |
| :---: | :---: |
| ![Cart and Order Preview](docs/screenshots/current_06_cart_checkout.png) | ![Live Order Tracking](docs/screenshots/current_07_orders.png) |

### Group Ordering, Sign In & Mobile Responsive View
| Group Ordering | Sign In (`Lightfall` + WebGL2 `ReflectiveCard`) | Mobile (`390×844`) |
| :---: | :---: | :---: |
| ![Group Ordering](docs/screenshots/current_08_group.png) | ![Sign In Page](docs/screenshots/current_01_auth.png) | ![Mobile Homepage](docs/screenshots/current_09_mobile_home.png) |

---

## Key Features

- **Natural-language ordering & multi-turn memory:** Discovers kitchens, filters menus, replaces/decrements cart quantities via coreference (`"Make that three."`, `"Actually, remove one."`), and never mutates carts on ambiguous or negative follow-ups.
- **Remote MCP server with exactly 8 tools:** Official `mcp==1.30.0` Streamable HTTP (`/mcp`, protocol `2025-11-25`) exposing `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order` — zero `user_id` parameters; identity bound strictly from Bearer JWT.
- **Multi-restaurant atomic checkout:** One shared basket spawns a parent checkout (`CHK-*`) and independent restaurant child orders (`ORD-*`) in a single ACID transaction with full rollback on failure and isolated single-child cancellation.
- **Secure group ordering:** Shareable 192-bit invite links with scoped hashed guest tokens, per-participant diet/allergen enforcement (authenticated users cannot downgrade saved restrictions), privacy redaction for unjoined viewers, and owner-only checkout.
- **Deterministic safety guardrails:** Backend-enforced `veg`/`jain`/`egg`/`nonveg` rules (with dish-name contradiction checks), allergen blocking, automatic profile budget enforcement, closed-restaurant & 35 km delivery-area checks, clause-scoped prompt-injection sanitization, single-use expiring `confirmation_id` with SHA-256 cart fingerprint, and separate `> ₹2,000` high-value approval.
- **Hinglish & multi-language support:** Detects English, Hinglish, and Hindi; responds naturally while rejecting bare `"haan"` / `"yes"` confirmations without an explicit preview and approval.
- **Cross-browser voice ordering:** Uses native Web Speech API when available and automatically falls back on unsupported or blocked browsers (e.g., Firefox / Brave Shields) to `MediaRecorder` + authenticated server-side Gemini transcription (in-memory only, rate-limited `20/60s`, never written to disk/DB). Includes customizable TTS voice playback and language dropdown.
- **Live order tracking & lifecycle:** Real-time Server-Sent Events (SSE) progress (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) with strict transition validation and cancellation restricted to `PLACED`/`ACCEPTED`.

---

## Architecture

```mermaid
flowchart LR
    U["User / Browser<br/>React 18 + Vite (Vercel)"] -->|"REST + SSE<br/>Bearer JWT"| API["FastAPI Commerce API<br/>(Render)"]
    EXT["External MCP Client<br/>Inspector / Claude / Cursor"] -->|"Streamable HTTP /mcp<br/>Bearer JWT"| MCP["Remote MCP Server<br/>8 Tools (Render)"]
    API -->|"TracedMCPClient<br/>/mcp"| MCP
    API -->|"Function Calling<br/>(optional)"| LLM["Gemini API<br/>google-genai"]
    API --> DB[("PostgreSQL 16<br/>Supabase")]
    MCP --> DB
```

- Shared deterministic service layer enforces authentication, ownership, guardrails, ETA/billing, and confirmation locks identically for REST, internal Genie AI, and external MCP clients.
- See [ARCHITECTURE.md](ARCHITECTURE.md) for sequence diagrams, ER schema, confirmation state machine, and engineering trade-offs.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS, `lucide-react`, `motion` |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2 (asyncpg/psycopg), Alembic, PyJWT, bcrypt |
| **Database** | PostgreSQL 16 (local Docker) / Supabase PostgreSQL (Mumbai `ap-south-1`), `120` restaurants & `3,000` dishes |
| **AI & MCP** | `mcp==1.30.0` (FastMCP Streamable HTTP `/mcp`), `google-genai` (`gemini-3.5-flash-lite`), deterministic local fallback |
| **Deployment** | Vercel (frontend), Render (API + separate MCP service), Supabase (PostgreSQL) |

---

## Quick Start

> Full Linux/macOS/Windows instructions, all environment variables, API endpoints, and troubleshooting live in **[docs/SETUP.md](docs/SETUP.md)**.

```bash
git clone <YOUR_REPOSITORY_URL> twiggy-genie && cd twiggy-genie
cp .env.example .env                    # set JWT_SECRET_KEY, DB URLs, optional GEMINI_API_KEY
docker compose up -d                    # starts PostgreSQL 16 (twiggy-genie-db)

python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && ./.venv/bin/alembic upgrade head && ./.venv/bin/python scripts/seed_database.py)

(cd frontend && npm install)
```

Run in three terminals:
```bash
cd backend  && ./.venv/bin/uvicorn app.main:app --port 8000              # Commerce API
cd backend  && ./.venv/bin/uvicorn app.mcp_server.server:app --port 8001 # MCP Server (/mcp)
cd frontend && npm run dev                                               # Web UI (:5173)
```

Key env vars (never commit real values): `DATABASE_URL`, `SYNC_DATABASE_URL`, `JWT_SECRET_KEY`, `MCP_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `CORS_ORIGINS`, `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `DATASET_PATH`, and frontend-only `VITE_API_BASE_URL`. *(Competition dataset files are gitignored; provision them under `dataset/` or set `DATASET_PATH`.)*

---

## Evaluation & Quality

Latest verified **zero-Gemini** adversarial evaluation (`2026-12-24`, `LLM_PROVIDER=local`, `GEMINI_API_KEY=""`):

| Suite | Result | Notes |
| --- | --- | --- |
| **Adversarial suite (49 checks, semantic grade)** | **`47 PASS · 1 FAIL · 0 BLOCKED · 1 NOT TESTED`** | `0` backend safety violations; `12/12` `A01`–`A12` semantic pass; `TASK2`/`TASK8`/`TASK14` fixed |
| **Remediation regression suite (`pytest`)** | **`23 / 23 PASS`** | Confirmation/HV separation, concurrency, coreference, prompt-injection variants, ETA clamping |
| **Deterministic backend `pytest` suite** | **`86 passed, 2 deselected`** | Excludes live Gemini tests, 2 voice-key-gated tests, and 1 pre-existing unordered-query flake in `test_group_ordering.py` |
| **Live Gemini LLM evaluation** | **`NOT TESTED` (`0 / 12` pts)** | API quota exhausted; historical Dec 22 results are **not** credited |

- **Official rubric scorecard (zero-Gemini):** **`81.5 / 100` core** + **`+16.5 / 30` verified bonus** = **`98.0 / 100` capped** (with live Gemini awarded **`0 / 12`**).
- **Known gap (`TASK4`):** Optional/default dish modifiers & add-on allergen stripping are not yet implemented (`models.py:Dish` and `add_to_cart` have no modifier schema).
- Full evidence & reproducible runner: **[audit/FINAL_AUDIT_REPORT.md](audit/FINAL_AUDIT_REPORT.md)** · **[audit/final_adversarial_eval/](audit/final_adversarial_eval/)**.

---

## Deployment & Live Links

| Service | Host | URL |
| --- | --- | --- |
| **Frontend Web App** | Vercel | https://twiggy-genie-gamma-ten.vercel.app |
| **Commerce API Health** | Render | https://twiggy-genie-api-1rp8.onrender.com/health |
| **MCP Server Health** | Render | https://twiggy-genie-5nsi.onrender.com/health |
| **MCP Streamable HTTP Endpoint** | Render | `https://twiggy-genie-5nsi.onrender.com/mcp` |

> *Cold-start note:* Render free-tier services sleep when idle; allow ~15–35s for the first wake-up request.

**Connect any MCP client:** Obtain a Bearer JWT via `POST /api/eval/token` (or `/api/auth/login`), select **Streamable HTTP** transport, point to `https://twiggy-genie-5nsi.onrender.com/mcp`, and pass `Authorization: Bearer <TOKEN>`. Ready-to-copy MCP Inspector, Claude Desktop, and Cursor configs are in **[docs/SETUP.md](docs/SETUP.md)**.

---

## Contributors & Project Info

Built by **Dhaksin Kaarthick** for the **Twiggy Genie** AI & MCP food-ordering challenge.

- Repository: [Dhaksin-Kaarthick/twiggy-genie](https://github.com/Dhaksin-Kaarthick/twiggy-genie)
- Deep architecture: [ARCHITECTURE.md](ARCHITECTURE.md)
- Detailed setup & API guide: [docs/SETUP.md](docs/SETUP.md)
- Competition audit index: [audit/FINAL_AUDIT_REPORT.md](audit/FINAL_AUDIT_REPORT.md)
