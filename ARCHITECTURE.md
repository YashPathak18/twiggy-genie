# Architecture

## Layering

`domain/` holds pure rules, `services/` holds use cases, `db/repositories/` queries Postgres,
and `api/` and `mcp_server/` only translate requests.

## Decisions

- Restaurant descriptions are untrusted and are never returned or sent to a model.
- A unique `orders.confirmation_id` lets the database refuse a duplicate order.
- Money is stored as whole rupees.
