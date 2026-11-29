**English** · [Português](README.pt-BR.md)

# DocExtract

**Turn PDF invoices and receipts into structured, reviewable data with OCR and an LLM.**

![Status: in progress](https://img.shields.io/badge/status-in%20progress-f59e0b)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React + TypeScript](https://img.shields.io/badge/React%20%2B%20TypeScript-3178c6)
![Postgres](https://img.shields.io/badge/Postgres-16-4169e1)

## Goal

This is a learning project. I'm using it to learn **FastAPI** and how a production-style Python backend is organized, and to practice the pattern behind most LLM features in real products: **treat model output as untrusted input, validate it, and keep a human in the loop.**

The product is small on purpose, but it works end to end. You upload a PDF, the backend extracts its text and asks an LLM for structured fields (vendor, date, totals, line items), Pydantic validates the result, and the user reviews and corrects it.

## How it works

1. `POST /documents` saves the PDF, creates a `pending` document and returns right away.
2. A background task extracts the text. It uses the PDF's text layer when there is one and falls back to OCR for scanned files.
3. The LLM returns JSON for the extraction schema, and **Pydantic validates it**.
4. The status ends as `completed`, `needs_review` (invalid or incomplete output, kept for the user to fix) or `failed`.
5. The React app polls until processing finishes, then shows the fields for review and editing.

Reprocessing is **idempotent**: running a document again replaces its result instead of duplicating it.

```
React (Vite, TanStack Query) ──HTTP──▶ FastAPI
                                        ├── routes        thin: validate, delegate
                                        ├── services      processing pipeline
                                        ├── repositories  all SQLAlchemy access
                                        └── extraction    text layer → OCR → LLM → Pydantic
                                        ▼
                                  Postgres 16 · local file storage
```

## Progress

- [x] **1. Project setup:** monorepo, Postgres in Docker, FastAPI `/health`, Vite + React + strict TS, linters
- [x] **2. Database layer:** SQLAlchemy 2.0 models, Alembic migrations, repository layer, per-request sessions, DB tests
- [ ] **3. Upload and document endpoints**
- [ ] **4. Processing pipeline:** text/OCR, LLM call, validation, `needs_review` flow
- [ ] **5. Frontend:** documents list and review page, types generated from OpenAPI
- [ ] **6. Performance:** reproduce an N+1 query, measure it with `EXPLAIN ANALYZE`, fix it
- [ ] **7. CI and polish:** GitHub Actions, screenshots, sample PDFs

## What I've learned so far

- **Session lifecycle per request:** a `get_db` dependency yields one SQLAlchemy session per request and always closes it, so the request owns its unit of work.
- **Repositories over queries in routes:** all database access lives in `repositories/`, which keeps routes thin and makes the data layer testable on its own.
- **Alembic migrations:** autogenerating, reviewing and applying schema changes, plus a test that checks the migrations build the same schema as the models.
- **Idempotent upserts:** saving an extraction result replaces the old one safely, which is what makes reprocessing safe.
- **Realistic DB tests:** tests run against a real Postgres test database rebuilt from migrations, and each test is rolled back afterwards.

**Still to learn here:** treating LLM output as untrusted, the limits of FastAPI `BackgroundTasks` and what to use instead, TanStack Query caching, and N+1 diagnosis (`selectinload` vs `joinedload`).

## Built with AI

I build this with **Claude Code**, using a deliberate workflow rather than "generate the app":

- [PLAN.md](PLAN.md) is the spec: architecture, data model, API, and phases with acceptance criteria.
- Claude implements **one phase at a time**, runs the tests and linters, then stops and explains what it built.
- Phases end with **learning checkpoints**, where the concepts are explained to me using the code we just wrote.
- Tests never call the real LLM or OCR; they use fakes, so the suite is fast and deterministic.

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Postgres, Pydantic v2, uv, ruff, pytest
- **Frontend:** React 18, TypeScript (strict), Vite, TanStack Query, React Router

## Run locally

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
uv run alembic upgrade head   # create/update the database tables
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

Tests use a separate database, `docextract_test`, on the same Postgres server. It is created automatically, rebuilt from the Alembic migrations on every run, and each test is rolled back afterwards. Set `TEST_DATABASE_URL` to point tests elsewhere.

### Database migrations

After changing `app/models.py`:

```bash
uv run alembic revision --autogenerate -m "describe the change"   # then review the generated file
uv run alembic upgrade head
```

Frontend (from `frontend/`):

```bash
npm run lint
npm run format:check
npm run typecheck
npm run build
```

## Next steps

After the 7 phases, DocExtract becomes the base for the next learning projects:
- an **eval suite** that gates CI on extraction quality
- an **MCP server and agent** on top of the documents
- an **AWS deployment** with a queue and a Go worker
- **retrieval** over extracted documents

Out of scope for now: authentication, multi-tenancy and a separate job queue.
