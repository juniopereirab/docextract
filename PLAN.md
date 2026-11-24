# DocExtract — Project Plan

A full-stack app that extracts structured data from PDF documents (invoices and receipts) using OCR and an LLM, then lets users review and correct the results.

Backend: Python, FastAPI, SQLAlchemy, Alembic, Postgres.
Frontend: React, TypeScript, Vite, TanStack Query.

---

## 0. Instructions for Claude Code

Read this whole file before writing any code.

- Implement the project **one phase at a time**, in order (section 9). Do not start a phase until the previous one meets its acceptance criteria.
- After each phase: run the tests and linters, fix failures, then stop and summarize what was built, what decisions were made, and anything I should understand before moving on.
- Keep commits small and descriptive (one logical change per commit).
- Prefer simple, readable code over clever code. No unnecessary abstractions or extra libraries beyond the ones listed here. If you think a different library is needed, ask first.
- Never commit secrets. All keys go in `.env` (git-ignored), with placeholders in `.env.example`.
- Phase 6 intentionally builds a slow version of an endpoint first, then measures and fixes it. Do not skip straight to the optimized version.
- When a phase includes a **Learning checkpoint**, explain the listed concepts to me in plain language using the actual code we wrote.

---

## 1. Goals

1. Build a small but real product that works end to end.
2. Demonstrate specific skills clearly in the code and README:
   - FastAPI with dependency injection and background tasks
   - SQLAlchemy 2.0 models, relationships and a repository layer
   - Alembic migrations
   - Pydantic validation of untrusted LLM output
   - Diagnosing and fixing an N+1 query problem, plus indexing
   - React + TypeScript with TanStack Query
   - TypeScript types generated from the backend's OpenAPI schema
   - Tests on both sides and CI with GitHub Actions
3. Keep the scope small enough to finish in one or two weekends.

**Out of scope:** user accounts and authentication, multi-tenancy, cloud deployment, a separate job queue (Celery, Redis). These can be listed in the README as "next steps."

---

## 2. Architecture

```
React app (Vite)
   │  HTTP (JSON), polling for status
   ▼
FastAPI
   ├── routes (thin)          → validate input, call services
   ├── services               → business logic, processing pipeline
   ├── repositories           → all database access (SQLAlchemy)
   ├── extraction
   │     ├── text.py          → get text from PDF (text layer first, OCR fallback)
   │     └── llm.py           → LLM call returning JSON
   └── background task        → process document after upload
   ▼
Postgres (via docker compose)        Local file storage (./storage)
```

### Processing flow

1. `POST /documents` saves the PDF to `./storage`, creates a `Document` row with status `pending`, schedules a background task, and returns immediately with the document id.
2. The background task sets status to `processing`, then:
   1. Extracts text. If the PDF has a text layer, use it (fast). If not (scanned PDF), run OCR with PaddleOCR.
   2. Sends the text to the LLM with instructions to return JSON matching the extraction schema.
   3. Validates the JSON with Pydantic.
3. Outcome:
   - Valid output → save an `ExtractionResult`, status `completed`.
   - Invalid or incomplete output → save the raw output and validation errors, status `needs_review`.
   - Unexpected error (OCR crash, LLM timeout) → save the error message, status `failed`.
4. The frontend polls the document until the status is no longer `pending` or `processing`.

### Status values

`pending` → `processing` → `completed` | `needs_review` | `failed`

Processing must be **idempotent**: re-processing a document (`POST /documents/{id}/reprocess`) replaces its extraction result safely instead of creating duplicates or mixed data.

---

## 3. Tech stack

### Backend
- Python 3.12
- FastAPI, Uvicorn
- SQLAlchemy 2.0 (typed `Mapped[]` style, sync engine is fine)
- Alembic
- Pydantic v2, pydantic-settings
- psycopg (Postgres driver)
- pypdf (text layer extraction)
- PaddleOCR + pdf2image (OCR fallback for scanned PDFs)
- Anthropic Python SDK (LLM calls)
- pytest, httpx (tests)
- ruff (lint and format)
- Dependency management: `uv` (or pip with `requirements.txt` if uv is unavailable)

### Frontend
- React 18 + TypeScript (strict mode)
- Vite
- TanStack Query
- React Router
- openapi-typescript (generate types from the backend schema)
- Vitest + React Testing Library
- ESLint + Prettier
- Plain CSS or CSS modules (no UI library needed)

### Infrastructure
- Docker Compose for Postgres (and optionally the backend)
- GitHub Actions for CI

---

## 4. Repository structure

```
docextract/
├── README.md
├── PLAN.md
├── docker-compose.yml
├── .github/workflows/ci.yml
├── docs/
│   ├── PERFORMANCE.md        # N+1 investigation, with before/after query counts
│   └── screenshots/
├── samples/                  # 3–5 sample PDFs (fake data only), text-based and scanned
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── alembic.ini
│   ├── alembic/versions/
│   ├── app/
│   │   ├── main.py           # app factory, routers, CORS
│   │   ├── config.py         # settings from env (pydantic-settings)
│   │   ├── db.py             # engine, SessionLocal, get_db dependency
│   │   ├── models.py         # SQLAlchemy models
│   │   ├── schemas.py        # Pydantic request/response + extraction schemas
│   │   ├── repositories/
│   │   │   └── documents.py
│   │   ├── services/
│   │   │   └── processing.py # the pipeline, called by the background task
│   │   ├── extraction/
│   │   │   ├── text.py
│   │   │   └── llm.py
│   │   └── routes/
│   │       └── documents.py
│   └── tests/
│       ├── conftest.py       # test DB, client, fakes for OCR and LLM
│       ├── test_documents_api.py
│       ├── test_processing.py
│       └── test_query_counts.py
└── frontend/
    ├── package.json
    ├── src/
    │   ├── api/
    │   │   ├── schema.d.ts   # generated, do not edit by hand
    │   │   ├── client.ts     # small fetch wrapper using generated types
    │   │   └── queries.ts    # TanStack Query hooks
    │   ├── pages/
    │   │   ├── DocumentsPage.tsx
    │   │   └── ReviewPage.tsx
    │   ├── components/
    │   │   ├── UploadForm.tsx
    │   │   ├── DocumentTable.tsx
    │   │   ├── StatusBadge.tsx
    │   │   ├── PdfViewer.tsx
    │   │   └── FieldEditor.tsx
    │   └── main.tsx
    └── tests/
```

---

## 5. Data model

### `documents`
| Column | Type | Notes |
|---|---|---|
| id | UUID, PK | |
| filename | text | original name |
| storage_path | text | path under `./storage` |
| content_type | text | must be `application/pdf` |
| size_bytes | integer | |
| status | text (enum values above) | **indexed** (added in Phase 6) |
| error_message | text, nullable | set when `failed` |
| created_at | timestamptz | default now |
| updated_at | timestamptz | updated on change |

### `extraction_results` (one per document)
| Column | Type | Notes |
|---|---|---|
| id | UUID, PK | |
| document_id | UUID, FK → documents.id, **unique** | one-to-one, cascade delete |
| raw_text_source | text | `text_layer` or `ocr` |
| raw_llm_output | JSONB | exactly what the LLM returned |
| fields | JSONB, nullable | validated fields, null if invalid |
| validation_errors | JSONB, nullable | list of Pydantic errors |
| created_at | timestamptz | |

### `review_edits`
| Column | Type | Notes |
|---|---|---|
| id | UUID, PK | |
| document_id | UUID, FK → documents.id | cascade delete |
| field_name | text | |
| old_value | text, nullable | |
| new_value | text, nullable | |
| created_at | timestamptz | |

Relationships: `Document.extraction` (one-to-one), `Document.edits` (one-to-many).

---

## 6. Extraction schema (Pydantic)

```python
class LineItem(BaseModel):
    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

class InvoiceFields(BaseModel):
    vendor_name: str
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str = Field(min_length=3, max_length=3)  # ISO 4217, e.g. "USD"
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal
    line_items: list[LineItem] = []
```

Add one cross-field check with a `model_validator`: if `line_items` is not empty, their totals should add up to `subtotal` (or `total` if there's no subtotal) within a small tolerance. If not, the document goes to `needs_review`. This shows that validation goes beyond types.

Use `Decimal` for money, never `float`.

### LLM call rules (`extraction/llm.py`)
- Model and API key come from settings (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, default `claude-sonnet-5-5`).
- The prompt includes the JSON schema generated from `InvoiceFields.model_json_schema()` and asks for JSON only.
- Strip code fences if present before parsing.
- Set a timeout. On timeout or API error, raise a clear exception that the pipeline turns into `failed`.
- Keep the LLM behind a small interface (`extract_fields(text: str) -> dict`) so tests can replace it with a fake.

---

## 7. API

All responses use Pydantic response models so the OpenAPI schema is complete and accurate.

| Method | Path | Description |
|---|---|---|
| POST | `/documents` | Multipart upload. Validate type (PDF only) and size (max 10 MB). Returns `201` with the document. Schedules processing. |
| GET | `/documents` | Paginated list (`limit`, default 50, max 100; `offset`), optional `status` filter. Each item includes status and a short extraction summary (vendor and total). |
| GET | `/documents/{id}` | Document with full extraction result and edits. |
| GET | `/documents/{id}/file` | Returns the PDF for the viewer. |
| PATCH | `/documents/{id}/fields` | Body: field corrections. Validates the corrected data with `InvoiceFields`, saves it, records `ReviewEdit` rows, and sets status to `completed` if valid. Returns `422` with errors if still invalid. |
| POST | `/documents/{id}/reprocess` | Re-runs the pipeline (idempotent). |
| GET | `/health` | Returns `{"status": "ok"}` and checks the DB connection. |

Error format: use FastAPI's default `{"detail": ...}` consistently. `404` for unknown ids.

---

## 8. Frontend

### Pages
1. **Documents page** (`/`)
   - Upload form (drag and drop or file picker), PDF only, shows upload progress or a loading state.
   - Table of documents: filename, status badge, vendor, total, created date.
   - Status filter.
   - While any document is `pending` or `processing`, poll the list every 2 seconds using TanStack Query's `refetchInterval`. Stop polling when nothing is in progress.
2. **Review page** (`/documents/:id`)
   - Left: PDF viewer (an `<iframe>` or `<object>` pointing to `/documents/{id}/file` is enough).
   - Right: editable fields, with validation errors shown next to the related field.
   - Save button sends `PATCH /documents/{id}/fields`. Use a TanStack Query mutation and invalidate the document and list queries on success.
   - Reprocess button.

### Data layer rules
- Generate `src/api/schema.d.ts` with openapi-typescript from the running backend (`/openapi.json`). Add an npm script: `"generate:api": "openapi-typescript http://localhost:8000/openapi.json -o src/api/schema.d.ts"`.
- All API types come from the generated file. No hand-written duplicates of backend types.
- All server data goes through TanStack Query hooks in `queries.ts`. Components never call `fetch` directly.
- Local UI state (form inputs, filters) stays in component state.

### UX details
- Clear empty, loading and error states on every page.
- Status badge colors: pending/processing (neutral), completed (green), needs_review (amber), failed (red).
- Accessible labels on inputs and buttons.

---

## 9. Phases

### Phase 1 — Project setup
- Monorepo structure from section 4.
- `docker-compose.yml` with Postgres 16.
- Backend: FastAPI app with `/health`, settings via pydantic-settings, ruff configured.
- Frontend: Vite + React + TS (strict), ESLint, Prettier, TanStack Query and React Router installed.
- `.gitignore`, `.env.example`, a minimal README with setup steps.

**Acceptance:** `docker compose up -d` starts Postgres, `uvicorn` serves `/health` with a DB check, `npm run dev` shows a placeholder page.

### Phase 2 — Database layer
- SQLAlchemy models from section 5 (without the status index for now).
- `db.py` with engine, `SessionLocal` and a `get_db` dependency that yields a session and always closes it.
- Alembic configured, first migration created and applied.
- Repository functions in `repositories/documents.py`: create, get by id, list (paginated, optional status filter), save extraction result (upsert, for idempotency), add edits, update status.

**Acceptance:** migration applies cleanly on an empty database; repository tests pass against a test database.

**Learning checkpoint:** session lifecycle per request, why queries live in repositories instead of routes, how Alembic migrations work.

### Phase 3 — Upload and document endpoints
- `POST /documents` with type and size validation, file saved to `./storage`.
- `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/file`.
- Background task is scheduled but can be a stub that only sets status to `processing` and then `completed`.

**Acceptance:** API tests cover upload success, wrong file type, too large, list with filter, and 404.

### Phase 4 — Processing pipeline
- `extraction/text.py`: text layer first with pypdf; if the extracted text is empty or very short, fall back to OCR with PaddleOCR (render pages with pdf2image).
- `extraction/llm.py` as described in section 6.
- `services/processing.py`: the full flow from section 2, including status transitions, `needs_review` on validation failure, `failed` on errors, and idempotent re-processing.
- Wire the real pipeline into the background task. Add `POST /documents/{id}/reprocess` and `PATCH /documents/{id}/fields`.

**Acceptance:** tests with fake OCR and a fake LLM cover: valid output → completed; malformed JSON → needs_review; line items that don't add up → needs_review; LLM error → failed; reprocessing twice leaves exactly one extraction result. A manual run with a real sample PDF works end to end.

**Learning checkpoint:** why LLM output is treated as untrusted, how the Pydantic validators work, why processing must be idempotent, limitations of FastAPI's `BackgroundTasks` (runs in the same process, lost on restart) and what a production version would use instead.

### Phase 5 — Frontend
- Generate API types.
- Documents page and Review page from section 8.
- Polling, mutations and cache invalidation with TanStack Query.

**Acceptance:** I can upload a sample PDF, watch it move through statuses without refreshing, open it, correct a field, save, and see the status change. Component tests cover the status badge, the upload form validation, and the field editor showing errors.

**Learning checkpoint:** query keys, `refetchInterval`, mutations and invalidation, and how the generated types keep frontend and backend in sync.

### Phase 6 — Performance: N+1 investigation (do this in order)
1. Make sure the list endpoint loads each document's extraction summary through the relationship **without** eager loading (this is the naive version).
2. Seed the database with at least 200 documents with extraction results (add a `scripts/seed.py`).
3. Enable SQLAlchemy echo or add a query counter, call `GET /documents?limit=50`, and record the number of queries (expected: 51).
4. Fix it with `selectinload(Document.extraction)` and record the new count (expected: 2).
5. Add an index on `documents.status` through a new Alembic migration. Compare `EXPLAIN ANALYZE` for the status filter query before and after, with enough rows for the difference to show (seed more if needed).
6. Write `docs/PERFORMANCE.md` with the before/after numbers, the query plans, and a short explanation.
7. Add `tests/test_query_counts.py` that asserts the list endpoint runs a fixed number of queries regardless of page size, so the problem can't come back silently.

**Acceptance:** query count test passes; `PERFORMANCE.md` shows real measured numbers.

**Learning checkpoint:** what N+1 is, `selectinload` vs `joinedload` and when to use each, how to read the important parts of `EXPLAIN ANALYZE`.

### Phase 7 — CI and polish
- GitHub Actions: backend job (ruff, pytest with a Postgres service container) and frontend job (lint, type check, tests, build).
- README (section 10), screenshots in `docs/screenshots/`.
- 3–5 sample PDFs in `samples/` with fake data only, including at least one scanned PDF.

**Acceptance:** CI is green on a fresh clone; someone can follow the README and run the app locally in under 10 minutes.

---

## 10. README contents

1. One-paragraph description and a screenshot or short GIF.
2. Features list.
3. Architecture diagram (can reuse section 2) and processing flow.
4. Tech stack.
5. Local setup: prerequisites, `.env`, `docker compose up -d`, migrations, backend and frontend commands, `npm run generate:api`.
6. Running tests.
7. Key technical decisions, with one or two sentences each:
   - Background processing instead of processing during the request
   - Treating LLM output as untrusted until it passes Pydantic validation
   - Text layer first, OCR only as a fallback
   - Repository layer and session-per-request
   - Generated TypeScript types instead of hand-written ones
   - TanStack Query for all server state
8. Performance notes, linking to `docs/PERFORMANCE.md`.
9. Next steps: a real job queue, authentication, cloud storage, more document types, an evaluation set to measure extraction accuracy.

---

## 11. Security and quality basics

- Accept only PDFs, check both the content type and the file's first bytes (`%PDF`), and enforce the size limit.
- Store files with generated names (the document id), never the user's filename, to avoid path traversal.
- Secrets only in `.env`. `.env.example` has placeholders.
- Sample PDFs contain fake data only. Never commit real documents.
- Type hints everywhere in Python; strict mode in TypeScript.
- Tests never call the real LLM or real OCR; they use fakes.
