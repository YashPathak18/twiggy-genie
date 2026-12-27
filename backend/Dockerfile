
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv

WORKDIR /srv/backend

COPY backend/pyproject.toml backend/uv.lock ./

RUN uv sync --frozen --no-dev

COPY backend/ ./
COPY data/ /srv/data/

RUN useradd --system app

USER app

# Apply database migrations and seed the dataset before starting the API.

CMD ["sh", "-c", "set -e && echo 'Running database migrations...' && .venv/bin/alembic upgrade head && echo 'Seeding restaurant dataset...' && .venv/bin/python -m scripts.seed && echo 'Starting Twiggy Genie API...' && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

