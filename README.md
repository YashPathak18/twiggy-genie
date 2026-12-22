# Twiggy Genie

A food-ordering backend, MCP server and web agent. Work in progress.

## Run locally

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node 22.

```sh
cp .env.example backend/.env
make db migrate seed dev          # API on http://localhost:8000/api/health
cd frontend && npm ci && npm run dev
```

Run all checks with `make check`.

## Type checking on Windows (Smart App Control / WSL2)

- **Root cause:** Windows 11 Smart App Control / Code Integrity (Event IDs 3077, 3033, 3118) blocks mypy's compiled C extension (`mypy\__init__.cp312-win_amd64.pyd` / `os error 4551`) because it does not meet Windows signing requirements.
- **Why reinstalling does not help:** The block is enforced by Windows Code Integrity on the compiled wheel binary itself, not by OneDrive or a corrupted `.venv`. Copying the repository outside OneDrive (`C:\dev\twiggy-genie`) and recreating `.venv` with `uv sync --locked` produces the same `os error 4551` block.
- **Recommended local environment:** Run `mypy` inside **WSL2 (Ubuntu)** using `uv` with the same `backend/pyproject.toml`, `backend/uv.lock`, and Python 3.12. Keep the Linux virtual environment in `UV_PROJECT_ENVIRONMENT` inside WSL2 (`$HOME/.local/share/uv-envs/twiggy-genie-backend`) so it does not conflict with a Windows `.venv`.
- **Exact commands to run mypy (from PowerShell):**

```powershell
wsl -d Ubuntu -e bash -lc 'export PATH="$HOME/.local/bin:$PATH" UV_PROJECT_ENVIRONMENT="$HOME/.local/share/uv-envs/twiggy-genie-backend"; cd /mnt/c/Users/yashp/OneDrive/Desktop/twiggy-genie/backend && uv sync --locked --python 3.12 && uv run mypy .'
```

- **How CI validates type checking:** `.github/workflows/ci.yml` runs `uv sync --frozen` and `uv run mypy` (with `strict = true` in `backend/pyproject.toml`) on `ubuntu-latest` for every push to `main` and every pull request.
- **Manual setup (if WSL2 Ubuntu is fresh):** Install `uv` inside Ubuntu (`curl -LsSf https://astral.sh/uv/install.sh | sh`) once; `uv sync --locked --python 3.12` will automatically download Python 3.12 and install locked dependencies.

On Render or a similar host, build `backend/Dockerfile` with the repository root as context.
