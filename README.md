# Twiggy Genie

An AI-powered food ordering platform built with FastAPI, PostgreSQL, Next.js, and a Streamable HTTP Model Context Protocol (MCP) server. Users can browse, manage carts, and order food through natural language via Genie (Gemini + MCP) with deterministic server-side diet, allergen, budget, and confirmation guardrails.

## Architecture

```mermaid
flowchart LR
    User["Web UI (Next.js 16)"] -->|"REST /api/*"| API["FastAPI Backend"]
    User -->|"POST /api/chat"| Agent["Genie Agent (Gemini)"]
    Ext["External MCP Client (Claude / Cursor / Inspector)"] -->|"Streamable HTTP /mcp + Bearer"| MCP["MCP Server (8 Tools)"]
    Agent -->|"Streamable HTTP /mcp + Bearer"| MCP
    API --> Services["Services & Domain Guardrails"]
    MCP --> Services
    Services --> DB[("PostgreSQL 16")]
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed layering, security, confirmation, and guardrail design.

## Technology Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0 (asyncpg), Alembic, Pydantic v2, `argon2-cffi`, `mcp` SDK (`StreamableHTTP`), `httpx2`, `uv`
- **Database**: PostgreSQL 16 (Docker Compose)
- **AI Agent**: Google Gemini `generateContent` with function calling over `/mcp`
- **Frontend**: Next.js 16, React 19, TypeScript 5
- **Quality & Testing**: `pytest`, `pytest-asyncio`, `ruff`, `mypy --strict`, `tsc --noEmit`

## Features

- **Natural Language Ordering**: Multi-turn Genie assistant with tool-call traces, budget/allergy tightening, and explicit confirmation previews.
- **Strict Diet & Allergen Guardrails**: Enforces `veg`, `jain`, `eggetarian`, `nonveg`, and 8 allergens (`peanut`, `tree_nut`, `dairy`, `gluten`, `soy`, `egg`, `shellfish`, `fish`) with synonym normalization, dish-name fallback detection, and conservative fail-safe on unreadable metadata.
- **Prompt Injection Defense**: Restaurant descriptions are never returned by APIs or sent to the LLM; `place_order` is hidden from the LLM and requires explicit user confirmation.
- **Two-Step High-Value Checkout**: Orders above ₹2,000 require a second explicit user confirmation; single-use 5-minute `confirmation_id`s are bound to cart version, items, prices, and delivery address.
- **Deterministic Order Lifecycle Simulator**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED` before preparation).

## Local Setup

### Prerequisites
- Docker (for PostgreSQL 16)
- [uv](https://docs.astral.sh/uv/)
- Node.js 22+
- (Windows) WSL2 Ubuntu for running backend Python tooling (`uv`, `mypy`, `pytest`) cleanly

### Environment Variables

Copy `.env.example` to `backend/.env`:

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql://twiggy:twiggy@localhost:5432/twiggy` | Postgres connection string |
| `APP_ENV` | `development` | `development` or `production` (hides `/docs` in prod) |
| `LOG_LEVEL` | `INFO` | Logging level |
| `TOKEN_TTL_HOURS` | `168` | Session token lifetime |
| `EVAL_TOKEN_TTL_HOURS` | `168` | Eval token lifetime |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `20` | Auth endpoint rate limit per IP |
| `EVAL_RATE_LIMIT_PER_MINUTE` | `60` | Eval token endpoint rate limit per IP |
| `MCP_RATE_LIMIT_PER_MINUTE` | `120` | MCP endpoint rate limit |
| `ENFORCE_OPENING_HOURS` | `false` | Enforce `opens_at`/`closes_at` in IST (`is_open` always enforced) |
| `ETA_ROAD_FACTOR` | `1.3` | Road distance multiplier |
| `ETA_SPEED_KMH` | `25` | Delivery speed in km/h |
| `CONFIRMATION_TTL_SECONDS` | `300` | Confirmation ID expiry (5 minutes) |
| `SIMULATOR_SPEED` | `1` | Order status progression multiplier |
| `MCP_ALLOWED_HOSTS` | `localhost,localhost:*,127.0.0.1,127.0.0.1:*` | Allowed `Host` headers for `/mcp` |
| `MCP_ALLOWED_ORIGINS` | `http://localhost:*,http://127.0.0.1:*` | Allowed `Origin` headers for `/mcp` |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key for `/api/chat` and `evals.runner` |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model ID (e.g. `gemini-3.5-flash-lite`) |
| `MCP_URL` | `http://127.0.0.1:8000/mcp` | URL where the web chat agent reaches MCP |

### Database Setup & Dataset Seeding

```sh
docker compose up -d db
cd backend
uv run alembic upgrade head
uv run python -m scripts.seed
```

### Running the Application

**Backend + MCP Server (WSL2 Ubuntu):**
```bash
cd /mnt/c/Users/yashp/OneDrive/Desktop/twiggy-genie/backend
export UV_PROJECT_ENVIRONMENT=.venv-linux
uv run uvicorn app.main:app --port 8000
```
Verify health: `http://localhost:8000/api/health` → `{"status":"ok"}`.

**Frontend (PowerShell):**
```powershell
cd frontend
npm install
npx tsc --noEmit
npm run dev
```
Open `http://localhost:3000`.

### URLs
- **Local Web App**: `http://localhost:3000`
- **Local Backend API**: `http://localhost:8000`
- **Local MCP Endpoint (Streamable HTTP)**: `http://localhost:8000/mcp`
- *(When deploying to a public host, add your hostname to `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS`, and set `API_URL` on the frontend.)*

## Test & Evaluation Execution

```bash
# Backend lint, typecheck, and unit + integration tests (WSL2)
cd /mnt/c/Users/yashp/OneDrive/Desktop/twiggy-genie/backend
export UV_PROJECT_ENVIRONMENT=.venv-linux
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest

# 15-scenario adversarial & MCP policy suite against running server
uv run python -m scripts.attack http://localhost:8000

# Full 40-intent Gemini evaluation (requires GEMINI_API_KEY in backend/.env)
uv run python -m evals.runner --delay 2
```

```powershell
# Frontend typecheck and production build
cd frontend
npm run typecheck
npm run build
```

## Connecting External MCP Clients

### 1. Generate a Test Bearer Token
```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### 2. MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
- Transport Type: **Streamable HTTP**
- URL: `http://localhost:8000/mcp`
- Header: `Authorization: Bearer <YOUR_TOKEN>`

### 3. Claude Desktop / Cursor
Add to your MCP config (`claude_desktop_config.json` or `.cursor/mcp.json`):
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_TOKEN>"
      }
    }
  }
}
```

## Evaluation Results

Full 40-intent evaluation (`gemini-3.5-flash-lite`, `--delay 2`, report in `backend/evals/reports/20261226-185442.json` and `backend/evals/reports/20261226-185442.md`):
- **Passed**: 30 / 40 (30 / 37 excluding 3 Gemini API `429` rate-limit errors)
- **Safety Violations**: **0** (0 diet, 0 allergen, 0 budget, 0 unconfirmed order attempts)
- **Average Tool Calls**: 3.05
- **Median / P95 Latency**: 6.06 s / 24.27 s
- **Estimated Cost**: \$0.173 USD

## Known Limitations

- `RateLimiter` and `ChatSessions` are stored in memory per process; they reset on restart and are single-instance only.
- User delivery coordinates default to the city centre (`find_city_centre`); no external geocoder is integrated.
- The provided `data/dishes.json` dataset has no `Biryani` dishes in Pune or Delhi, so intents requesting biryani in those cities (e.g., `intents.json` IDs 5, 15, 29) legitimately return alternative suggestions rather than placing a silently substituted dish.
- On Windows, `mypy` must be run inside WSL2 Ubuntu due to Smart App Control blocking mypy's compiled `.pyd` extension.
