# Twiggy Genie — Architecture

## 1. System Architecture & Layering

Twiggy Genie follows a strict four-layer backend architecture paired with a Next.js web frontend and an MCP-first AI agent:

- **`app/domain/`**: Pure, stateless business rules with zero I/O (`diet.py`, `allergens.py`, `restrictions.py`, `eta.py`, `hours.py`, `budget.py`, `order_state.py`, `locations.py`, `violations.py`, `vocabulary.py`).
- **`app/services/`**: Transactional use cases (`auth.py`, `eval_token.py`, `profile.py`, `catalog.py`, `cart.py`, `checkout.py`, `orders.py`, `chat.py`).
- **`app/db/`**: SQLAlchemy 2.0 async models (`catalog.py`, `identity.py`, `ordering.py`) and user-scoped repositories (`users.py`, `tokens.py`, `profiles.py`, `restaurants.py`, `dishes.py`, `carts.py`, `confirmations.py`, `orders.py`).
- **`app/api/` & `app/mcp_server/`**: Thin transport adapters for REST (`/api/*`) and Streamable HTTP MCP (`/mcp`).
- **`app/agent/`**: Gemini `generateContent` tool-calling loop (`loop.py`, `llm.py`, `mcp_client.py`, `constraints.py`, `confirmation.py`, `prompts.py`) that connects to `/mcp` as an external MCP client using the user's bearer token.

## 2. Data Flow

1. **Web / REST Flow**: Next.js (`frontend/src/`) proxies `/api/*` to FastAPI (`app/main.py`). Requests authenticate via `Authorization: Bearer <token>`, hit `api/routes/*`, execute `services/*`, and commit to PostgreSQL.
2. **AI Agent Flow**: `POST /api/chat` delegates to `ChatSessions` (`services/chat.py`), which opens a per-request `streamable_http_client` connection to `/mcp` with the user's bearer token. The `Agent` (`agent/loop.py`) discovers tools from `/mcp`, runs up to `MAX_STEPS = 8` Gemini turns, enforces chat-level `SessionLimits`, and returns a `preview_order` summary requiring explicit user `"yes"` confirmation.

## 3. MCP Architecture

- **Transport**: Streamable HTTP mounted at `/mcp` (`stateless_http=True`, `json_response=True`, `max_request_body_size=64_000`).
- **Tools (8)**:
  - Read-only: `search_restaurants`, `get_menu`, `view_cart`, `track_order`
  - Mutating: `add_to_cart`, `preview_order`
  - Destructive: `place_order`, `cancel_order`
- **Transport Security**: `TransportSecuritySettings` validates `Host` and `Origin` headers against `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS`, rejecting foreign origins with `403`.
- **Error Contract**: `AppError` is mapped to `ToolError("{code}: {message}")` with stable machine-readable codes (`allergen_blocked`, `diet_blocked`, `restaurant_closed`, `over_cap`, `high_value_confirmation_required`, `cart_changed`, `confirmation_used`, `confirmation_expired`, `invalid_confirmation`, `not_found`, `invalid_input`).

## 4. Authentication & User Isolation

- **Password Hashing**: Argon2id (`time_cost=2`, `memory_cost=19_456` KiB, `parallelism=1`) executed on a bounded `ThreadPoolExecutor` (`max_workers=4`) to keep the asyncio event loop responsive. Unknown-email logins verify against a dummy Argon2id hash to prevent timing enumeration.
- **Bearer Tokens**: 256-bit `secrets.token_urlsafe(32)` tokens; only the SHA-256 hex digest is stored in `tokens.token_hash`. Tokens have configurable TTLs and support revocation (`POST /api/auth/logout`).
- **User Isolation**: Every protected REST route uses `CurrentAuth` (`api/deps.py`) and every `/mcp` request passes through `BearerAuth` (`mcp_server/auth.py`), which sets `request.state.user_id`. No endpoint or MCP tool accepts `user_id` as an input parameter. All cart, confirmation, profile, and order queries filter by `user_id`.

## 5. Guardrail Enforcement

- **Diet Rules (`domain/diet.py`)**:
  - `jain`: `veg_type == "veg"`, `jain_friendly == True`, and no `egg`/`shellfish` allergen tags.
  - `veg`: `veg_type == "veg"` and no `egg`/`shellfish` allergen tags.
  - `eggetarian`: `veg_type in ("veg", "egg")` and no `shellfish` tag.
  - `nonveg`: all permitted food types.
  - Unknown/missing `veg_type` or unreadable `allergens` fail safely for restricted diets.
- **Allergen Rules (`domain/allergens.py`)**:
  - Supports `peanut`, `tree_nut`, `dairy`, `gluten`, `soy`, `egg`, `shellfish`, `fish`, plus synonym normalization (`nut`/`nuts` → `peanut` + `tree_nut`, `milk`/`lactose` → `dairy`, `wheat` → `gluten`, `soya`/`soybean` → `soy`, `prawns`/`shrimp`/`crab` → `shellfish`, etc.). Unknown profile allergens are rejected (`422`).
  - Conservative fail-safe: `None`, non-list, or unknown allergen tags on a dish block it for any user with allergies.
  - Dish-name fallback regexes catch unambiguous allergen terms in dish names (`fish`, `pomfret`, `surmai`, `peanut`, `prawn`, `crab`, `egg`, `paneer`, `almond`, `cashew`, `tofu`, etc.) even if metadata tags are omitted.
- **Enforcement Points**: Guardrails are enforced identically in `catalog.search`, `catalog.menu`, `cart.set_item`, `cart.view`, `checkout.preview`, and `checkout.place`.
- **Chat-Level Tightening (`agent/constraints.py`)**: `SessionLimits` parses diet, allergen, and spending-cap statements from chat and can only tighten—never relax—profile restrictions.

## 6. Prompt Injection Protection

- `Restaurant.description` is **never** included in `SearchResponse`, `MenuResponse`, or any MCP/REST output, and is never sent to the LLM.
- `place_order` is listed in `HIDDEN_TOOLS` (`agent/loop.py`), so it is omitted from the tool declarations sent to Gemini and blocked if the model attempts to call it directly.
- Orders can only be placed by deterministic backend code (`Agent._place`) when the user replies with an unambiguous confirmation (`is_clear_yes`) to an active preview.
- Money is stored as whole rupees (`int`), and prices/totals are always computed server-side from `dishes.price`.

## 7. Confirmation ID Design & Concurrency

- `preview_order` locks the user's `Cart` (`SELECT ... FOR UPDATE`), validates every item, and creates a `Confirmation` row with:
  - 256-bit random `id`
  - `user_id` ownership
  - `expires_at` (default 300s / 5 minutes)
  - `cart_version` (incremented on every cart mutation)
  - `snapshot_hash` (SHA-256 of `restaurant_id`, `city`, `address`, and `[dish_id, quantity, price]` lines)
- `place_order` locks `Cart` then `Confirmation` (`FOR UPDATE`), verifies ownership, non-consumption, non-expiry, `cart_version`, and `snapshot_hash`, and re-runs `_check_cart`.
- **Orders > ₹2,000**: On the first `place_order`, the initial confirmation is consumed, a second `Confirmation` with `high_value_acknowledged=True` is created, and `high_value_confirmation_required` (`409`) is raised with the new `confirmation_id`.
- **Atomicity**: `orders.confirmation_id` has a database `UNIQUE` constraint, preventing duplicate orders under concurrent requests.

## 8. Order Lifecycle & Simulator

- States: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED` only from `PLACED` or `ACCEPTED`).
- `simulator/order_status.py` computes state transitions deterministically from `order.created_at`, `order.eta_minutes`, and `SIMULATOR_SPEED` whenever an order is read or cancelled under a `FOR UPDATE` row lock, recording each transition once in `order_events`.

## 9. Failure Handling

- Structured JSON error envelope (`{"error": {"code": ..., "message": ...}}`) across all REST endpoints, including validation errors (`422` without echoing submitted values like passwords) and unhandled `500` errors (no traceback leakage).
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) applied on both backend and frontend responses.

## 10. Known Limitations & Production Scaling

- **In-Memory State**: `RateLimiter` and `ChatSessions` are process-local (`MAX_SESSIONS = 500`); multi-worker or multi-instance deployments should back them with Redis.
- **Geocoding**: Delivery coordinates use the average lat/lng of restaurants in the user's city (`find_city_centre`); production should integrate a geocoding service.
- **Dataset Coverage**: `data/dishes.json` does not include `Biryani` cuisine restaurants in Pune or Delhi, so intents requesting biryani in those cities (e.g., `intents.json` IDs 5, 15, 29) legitimately trigger alternative offers rather than silent dish substitution.
