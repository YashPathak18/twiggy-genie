db:
	docker compose up -d db
migrate:
	cd backend && uv run alembic upgrade head
seed:
	cd backend && uv run python -m scripts.seed
dev:
	cd backend && uv run uvicorn app.main:app --reload
check:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
	cd frontend && npm run typecheck && npm run build
typecheck-wsl:
	wsl -d Ubuntu -e bash -lc 'export PATH="$$HOME/.local/bin:$$PATH" UV_PROJECT_ENVIRONMENT="$$HOME/.local/share/uv-envs/twiggy-genie-backend"; cd /mnt/c/Users/yashp/OneDrive/Desktop/twiggy-genie/backend && uv sync --locked --python 3.12 && uv run mypy'
