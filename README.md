# DocExtract

A full-stack app that extracts structured data from PDF invoices and receipts using OCR and an LLM, then lets users review and correct the results.

> Work in progress. Built in phases following [PLAN.md](PLAN.md).

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Postgres, Pydantic v2
- **Frontend:** React 18, TypeScript (strict), Vite, TanStack Query, React Router

## Local setup

### Prerequisites

- Docker (for Postgres)
- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 20+

### 1. Start Postgres

```bash
docker compose up -d
```

Postgres is exposed on host port **5433** (not the default 5432) so it doesn't clash with a locally installed Postgres.

### 2. Backend

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload
```

Check it: http://localhost:8000/health should return `{"status": "ok"}`. Interactive API docs are at http://localhost:8000/docs.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Running checks

Backend (from `backend/`, with Postgres running):

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Frontend (from `frontend/`):

```bash
npm run lint
npm run format:check
npm run typecheck
npm run build
```
