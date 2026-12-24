<div align="center">

# Twiggy Genie

**Safe, natural-language AI food ordering backed by an authenticated 8-tool MCP server.**

Order across multiple kitchens in English, Hinglish, or Hindi — with distinct photography for every dish, interactive spotlight cards, automatic thermal receipt printing, group ordering, and deterministic PostgreSQL + Python enforcement of diet, allergen, budget, and confirmation rules.

<p>
  <a href="https://twiggy-genie-gamma-ten.vercel.app"><strong>Launch Live App</strong></a> ·
  <a href="docs/demo-receipt.mp4"><strong>Watch Demo (1m28s)</strong></a> ·
  <a href="ARCHITECTURE.md"><strong>Architecture</strong></a> ·
  <a href="audit/FINAL_AUDIT_REPORT.md"><strong>Audit Report</strong></a> ·
  <a href="docs/SETUP.md"><strong>Setup Guide</strong></a>
</p>

![React 18](https://img.shields.io/badge/React-18-355C36?logo=react&logoColor=white)
![Vite 6](https://img.shields.io/badge/Vite-6-75B64A?logo=vite&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-355C36?logo=fastapi&logoColor=white)
![MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP-75B64A)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16%20%2F%20Supabase-355C36?logo=postgresql&logoColor=white)
![Gemini](https://img.shields.io/badge/LLM-Gemini%20%7C%20Local-75B64A)

</div>

---

## Problem & Solution

Ordering food with dietary restrictions, food allergies, or a tight budget still forces users to manually scan menus and trust that nothing slipped through. Most AI wrappers compound that risk by relying on prompts alone.

**Twiggy Genie** separates conversational discovery from trusted commerce execution: every dietary rule, allergen contradiction check, budget cap, closed-kitchen rejection, delivery-area check, and two-step confirmation is enforced deterministically in the backend service layer — identically for the React UI, the Genie AI agent, and any external MCP client.

---

## Product Demo

[![Twiggy Genie Live Browser Demo & Thermal Receipt Printer — Click to play docs/demo-receipt.mp4](docs/demo-thumbnail.png)](docs/demo-receipt.mp4)

**[Watch Featured Demo: Ordering & Thermal Bill Receipt (`docs/demo-receipt.mp4`, 1m28s, 1280×720 H.264, 6.7 MB)](docs/demo-receipt.mp4)** · [Extended Walkthrough (`docs/demo.mp4`, 2m13s, 3.9 MB)](docs/demo.mp4)

Recorded directly from a continuous real-browser session (Chrome CDP screencast, smooth cursor movement, typing, scrolling, and real API calls — no slideshow or mocked responses):

1. **Sign In** — `Lightfall` + WebGL glass `ReflectiveCard` login (password masked).
2. **Dashboard** — `PillNav`, `StarBorder`, `PixelMagnetCursor` swarm, and `SpotlightCard` hover glow.
3. **Genie AI Chat** — types *"Find me a spicy vegetarian meal under ₹300, without peanuts."*, showing live 6-tool MCP execution (`search_restaurants → get_menu ×3 → add_to_cart → preview_order`) returning a verified ₹298 preview.
4. **Restaurants & Menu** — browses kitchens, opens Tadka Cafe 73, and adds a second safe dish to create a multi-restaurant basket.
5. **Multi-Restaurant Cart & Order Preview** — generates a single-use `confirmation_id` across both kitchens (`₹774`).
6. **Automatic Thermal Receipt Printer** — clicking **Approve & Place Order** automatically feeds a live 80mm thermal receipt with barcode and interactive tear-off.
7. **Live Order Tracking** — consolidated checkout (`CHK-*`) with independent child orders (`ORD-*`) progressing live over SSE (`PLACED → ACCEPTED`).

> *Transparency note:* Recorded locally against Docker PostgreSQL (`120` restaurants, `3,000` dishes) with `LLM_PROVIDER=local` and a disposable demo account to avoid touching production Supabase or consuming Gemini API quota. Credentials and tokens are never exposed.

---

## Screenshots

### Dashboard & Navigation (`PillNav` · `SpotlightCard` · `PixelMagnetCursor`)
![Twiggy Genie Dashboard](docs/screenshots/02-dashboard.png)

### Genie AI Conversation & Live MCP Tool Execution Trace
![Genie AI Chat with Live MCP Trace](docs/screenshots/03-genie-ai.png)

### Restaurant Discovery & Menu (`ReflectiveCard` Banner · 46 Distinct Dish Photos)
| Explore Restaurants | Restaurant Menu |
| :---: | :---: |
| ![Explore Restaurants](docs/screenshots/04-restaurants.png) | ![Tadka Cafe 73 Menu](docs/screenshots/05-menu.png) |

### Multi-Restaurant Checkout, Automatic Thermal Receipt & Live Tracking
| Multi-Restaurant Cart & Confirmation Gate | Auto Thermal Receipt Printer (80mm) |
| :---: | :---: |
| ![Multi-Restaurant Cart and Preview](docs/screenshots/06-cart-preview.png) | ![Automatic Thermal Receipt Printer](docs/screenshots/07-receipt-printer.png) |

### Order Tracking, Group Ordering & Sign In
| Live Order Tracking (SSE) | Group Ordering | Sign In |
| :---: | :---: | :---: |
| ![Live Order Tracking](docs/screenshots/08-order-tracking.png) | ![Group Ordering](docs/screenshots/09-group-ordering.png) | ![Sign In Page](docs/screenshots/01-login.png) |

---

## Key Features

- **Natural-language ordering & multi-turn memory:** Discovers kitchens, filters menus, replaces/decrements cart quantities via coreference, and rejects bare `"yes"` / `"haan"` confirmations without an explicit preview.
- **46 distinct local dish photographs:** Every one of the 46 base dishes across all 3,000 menu entries maps 1-to-1 to a verified, CC-licensed local photo (zero cross-dish duplicates, zero hotlinks, attributed in `frontend/public/images/dishes/ATTRIBUTION.json`).
- **Interactive UI polish:** React Bits-inspired `SpotlightCard` hover glow & border catch across dish/restaurant/homepage picture cards, global `PixelMagnetCursor` swarm, `PillNav`, `StarBorder`, `Lightfall`, WebGL `ReflectiveCard`, and automatic tear-off `ReceiptPrinter` (`Copy text` + `Download .txt`).
- **Multi-restaurant atomic checkout:** One basket creates a parent checkout (`CHK-*`) and independent restaurant child orders (`ORD-*`) in a single ACID transaction with isolated per-child cancellation.
- **Secure group ordering:** Shareable 192-bit invite links, scoped hashed guest tokens, per-participant diet/allergen enforcement (authenticated users cannot downgrade saved restrictions), and host-only final checkout.
- **Hinglish & cross-browser voice ordering:** Supports English, Hinglish, and Hindi; native Web Speech API with automatic `MediaRecorder` + authenticated server-side Gemini fallback (in-memory only, rate-limited, never stored) and TTS playback.
- **Real-time order tracking:** Server-Sent Events (SSE) push `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` transitions with cancellation allowed only in `PLACED`/`ACCEPTED`.

---

## Architecture Overview

```mermaid
flowchart LR
    U["User / Browser<br/>React 18 + Vite (Vercel)"] -->|"REST + SSE<br/>Bearer JWT"| API["FastAPI Commerce API<br/>(Render)"]
    EXT["External MCP Client<br/>Inspector / Claude / Cursor"] -->|"Streamable HTTP /mcp<br/>Bearer JWT"| MCP["Remote MCP Server<br/>8 Tools (Render)"]
    API -->|"TracedMCPClient<br/>/mcp"| MCP
    API -->|"Function Calling<br/>(optional)"| LLM["Gemini API<br/>google-genai"]
    API --> DB[("PostgreSQL 16<br/>Supabase")]
    MCP --> DB
```

See **[ARCHITECTURE.md](ARCHITECTURE.md)** for full sequence diagrams, ER schema, confirmation state machine, and engineering trade-offs.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS, `lucide-react`, `motion`, HTML5 Canvas / WebGL |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2 (`asyncpg` / `psycopg`), Alembic, PyJWT, bcrypt |
| **Database** | PostgreSQL 16 (local Docker) / Supabase PostgreSQL (`ap-south-1`), `120` restaurants & `3,000` dishes |
| **AI & MCP** | `mcp==1.30.0` (FastMCP Streamable HTTP `/mcp`), `google-genai`, deterministic local fallback |
| **Deployment** | Vercel (frontend), Render (API + separate MCP server), Supabase (PostgreSQL) |

---

## MCP Integration (8 Authenticated Tools)

Streamable HTTP endpoint: **`/mcp`** (protocol `2025-11-25`). Zero `user_id` parameters — identity is extracted strictly from the verified Bearer JWT (`POST /api/eval/token` or `/api/auth/login`).

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Filter open kitchens by city, cuisine, diet, excluded allergens, price, and spice |
| `get_menu` | Retrieve restaurant dishes annotated with per-user safety flags |
| `add_to_cart` | Add, replace, or remove items (`operation`: `add` / `set` / `remove`) with atomic upserts |
| `view_cart` | Inspect single or multi-restaurant basket, fees, tax, budget status, and ETA |
| `preview_order` | Revalidate all guardrails and issue a single-use expiring `confirmation_id` |
| `place_order` | Execute order placement only with valid `confirmation_id` (and `high_value_confirmed` if `> ₹2,000`) |
| `track_order` | Read live order status, lifecycle history, and ETA (owner-scoped) |
| `cancel_order` | Cancel own order while in `PLACED` or `ACCEPTED` status |

---

## Security & Safety Guardrails

- **Dietary & allergen enforcement:** Backend blocks `veg`/`jain`/`egg`/`nonveg` violations, structured allergen conflicts, and contradictory dish names (e.g., *Peanut Chutney Idli* with empty allergen array).
- **Budget & service area:** Automatically enforces saved profile budget against full total (subtotal + delivery + 5% tax) and rejects closed kitchens or out-of-area destinations (`> 35 km`).
- **Two-step confirmation gate:** Single-use expiring `confirmation_id` bound to user JWT and SHA-256 cart fingerprint; orders above `₹2,000` require a separate `high_value_confirmed=true` approval.
- **Auth, isolation & resilience:** Per-user JWT isolation on REST, SSE, and MCP; clause-scoped prompt-injection sanitization; secret-redacted HTTP `503` on database outages.

---

## Deployment Links

| Service | Host | URL |
| --- | --- | --- |
| **Frontend Web App** | Vercel | https://twiggy-genie-gamma-ten.vercel.app |
| **Commerce API Health** | Render | https://twiggy-genie-api-1rp8.onrender.com/health |
| **MCP Server Health** | Render | https://twiggy-genie-5nsi.onrender.com/health |
| **MCP Streamable HTTP** | Render | `https://twiggy-genie-5nsi.onrender.com/mcp` |

> *Cold-start note:* Render free-tier services sleep when idle; allow ~15–35s for the first wake-up request.

---

## Quick Start

> Full Linux/macOS/Windows setup, env vars, MCP client configs, and troubleshooting live in **[docs/SETUP.md](docs/SETUP.md)**.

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

---

## Contributors

Built by **Dhaksin Kaarthick** for the **Twiggy Genie** AI & MCP food-ordering challenge · [Repository](https://github.com/Dhaksin-Kaarthick/twiggy-genie)
