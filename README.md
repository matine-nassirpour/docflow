# DocFlow

**Full-stack asynchronous document processing platform built with Python, FastAPI, Angular and Celery.**

DocFlow is a personal technical portfolio project demonstrating how a web application can accept binary documents, validate their contents, distribute processing across background workers and present persistent results through a responsive user interface.

The project is a functional MVP designed around a modular Python monolith, explicit business rules, typed interfaces and a reproducible local development environment.

## Features

- Upload Excel, PDF, PNG and JPEG files through an Angular application.
- Validate file names, sizes, binary signatures and document-specific constraints.
- Execute asynchronous processing tasks through RabbitMQ and two Celery workers.
- Persist documents, job history, processing results, errors and retry relationships in PostgreSQL.
- Browse job history with server-side pagination, filename search and status/type filters.
- Monitor individual jobs through automatic polling, with terminal-state detection and manual refresh.
- Display spreadsheet statistics, PDF metadata and extracted text, and generated image thumbnails.
- Recover failed jobs through manual retry or republish existing jobs after uncertain broker publication.
- Observe processing through Flower, structured JSON logs, request correlation and infrastructure health checks.

## Supported documents

| Format | Processing output |
| --- | --- |
| Excel (`.xlsx`) | Worksheet names, non-empty row counts and used column counts |
| PDF (`.pdf`) | Page count, metadata and bounded extracted text preview |
| PNG / JPEG (`.png`, `.jpg`, `.jpeg`) | Image format, original dimensions, color mode and PNG thumbnail |

The default upload limit is 10 MiB. Additional document-specific limits are enforced by the backend.

## Architecture

```mermaid
flowchart LR
    Browser[Browser] --> Angular[Angular SPA / dev server]
    Angular -->|HTTP proxy| API[FastAPI]
    API -->|Persist jobs| DB[(PostgreSQL)]
    API -->|Save documents| Storage[(Shared file volume)]
    API -->|Publish job IDs| Broker[RabbitMQ]
    Broker --> W1[Celery worker 1]
    Broker --> W2[Celery worker 2]
    W1 --> DB
    W2 --> DB
    W1 --> Storage
    W2 --> Storage
    W1 --> Redis[(Redis)]
    W2 --> Redis
    Broker --> Flower[Flower]
```

FastAPI and the Celery workers share a single Python codebase and Docker image. RabbitMQ delivers tasks, Redis holds technical Celery results, and PostgreSQL is the source of truth for business-level job states and results. The workers share the same document storage volume; binary documents are not embedded in broker messages.

### Processing workflow

1. Angular submits a single file as multipart form data.
2. FastAPI validates and stores the file, then persists a document and a queued job.
3. The API publishes the job identifier to RabbitMQ and returns HTTP `202 Accepted` when publication is confirmed.
4. An available Celery worker processes the document and persists the outcome.
5. Angular retrieves the current job state every two seconds until it reaches a terminal state.
6. The user can inspect the result, diagnostics and related retry jobs.

## Technology stack

| Area | Technologies |
| --- | --- |
| Backend | Python 3.13, FastAPI, Pydantic, Uvicorn, uv |
| Frontend | Angular 22, TypeScript 6, Angular Material, SCSS, Signals, RxJS, Reactive Forms, pnpm |
| Distributed execution | Celery, RabbitMQ, Redis |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Document processing | OpenPyXL, pypdf, Pillow, defusedxml |
| Observability | Flower, structured JSON logs, ASGI request middleware, liveness and readiness probes |
| Testing | Pytest, pytest-cov, Vitest, jsdom, Angular HTTP testing utilities |
| Quality | Ruff, Pyright strict, ESLint, Stylelint, Prettier, pip-audit, detect-secrets |
| Development infrastructure | Docker Compose, GNU Make, Husky, pre-commit, lint-staged |

Dependency declarations and lockfiles are maintained in each application directory.

## Quick start

### Prerequisites

- Git, GNU Make and Docker with the Compose plugin
- Node.js compatible with `^24.18` and pnpm `12.26.0`
- Python 3.13 and uv for local backend development and quality checks
- curl and OpenSSL for the commands below

### 1. Configure the environment

```bash
git clone https://github.com/matine-nassirpour/docflow.git
cd docflow
cp .env.example .env
```

Generate two independent local passwords using `openssl rand -hex 24` and set `POSTGRES_PASSWORD` and `RABBITMQ_DEFAULT_PASS` in `.env`. Keep this file private and do not commit it.

### 2. Start the backend infrastructure

```bash
make up
make db-migrate
make readiness
make workers-status
```

The Compose stack starts FastAPI, two Celery workers, PostgreSQL, RabbitMQ, Redis and Flower. Database migrations must be applied explicitly on a fresh installation.

### 3. Start the frontend

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend start
```

Open <http://localhost:4200>. The Angular development server proxies API and health requests to FastAPI on port 8000. The frontend is run separately from Docker Compose in this version.

### Local interfaces

| Interface | URL |
| --- | --- |
| DocFlow application | <http://localhost:4200> |
| Dashboard | <http://localhost:4200/dashboard> |
| Document upload | <http://localhost:4200/upload> |
| Swagger UI | <http://localhost:8000/docs> |
| OpenAPI schema | <http://localhost:8000/openapi.json> |
| Infrastructure readiness | <http://localhost:8000/health/ready> |
| Flower | <http://localhost:5555> |
| RabbitMQ Management | <http://localhost:15672> |

Use the RabbitMQ credentials configured in `.env` for its management interface.

### Try the application

Upload a synthetic XLSX spreadsheet, a PDF or a PNG/JPEG image. Follow the processing job, inspect its result, then return to the dashboard to search and filter the job history. Flower provides a separate view of the Celery workers and task activity.

Stop the stack with `make down`. Named volumes are retained by this command.

## Reliability and observability

Job states are `QUEUED`, `PROCESSING`, `RETRYING`, `SUCCEEDED`, `FAILED` and `REJECTED`. The final three are terminal states.

The processing service uses PostgreSQL advisory locks and terminal-state checks to protect against concurrent duplicate processing. Temporary storage failures can trigger bounded automatic retries. Manual retry creates or retrieves a direct child of a failed job; republication keeps the same job identifier and document.

The API generates an `X-Request-ID` for HTTP requests and propagates correlation context into background processing. Structured logs include response durations and processing lifecycle events. Readiness checks cover PostgreSQL, RabbitMQ, Redis and document storage; Flower complements these checks with worker monitoring.

## Repository structure

```text
docflow/
├── backend/       # REST API, business logic, workers, migrations and Pytest tests
├── frontend/      # Angular SPA, typed API client and Vitest tests
├── compose.yaml   # Local backend infrastructure
├── .env.example   # Environment configuration template
├── Makefile       # Runtime and operational commands
└── README.md
```

## Software quality

The repository includes backend unit and infrastructure integration tests, HTTP workflow tests and frontend unit/component tests. Python coverage is configured with branch measurement and an 80% minimum gate. TypeScript and Angular template checking are strict.

```bash
make -C backend sync
make -C backend test-unit
pnpm --dir frontend run check
pnpm --dir frontend run test:ci
pnpm --dir frontend run build
```

For the complete backend suite, follow the [integration test prerequisites](backend/README.md#testing-and-quality). Git hooks coordinate backend and frontend quality checks, including infrastructure-dependent backend tests before push.

## Scope and known limitations

DocFlow is intended for local technical demonstration with synthetic documents, not public production use.

- Authentication, authorization, production deployment and a hosted CI pipeline are outside the current implementation.
- Database persistence and broker publication are separate operations. Uncertain publication is recoverable through explicit republication; there is no transactional outbox or exactly-once execution guarantee.
- Frontend upload locking prevents concurrent submissions within a form instance, not across tabs or sessions.
- Storage uses a shared local Docker volume rather than distributed object storage. There is no automated retention or orphan-file reconciliation process.
- The current integration suite is not fully isolated from the development stack. Some workflow tests leave synthetic records and files behind.
- The frontend uses an Angular development server; a containerized production frontend and browser E2E suite are not included.

Do not expose the services publicly or upload confidential documents.

## Technical documentation

- [Backend documentation](backend/README.md) — architecture, processing rules, REST API, configuration and reliability.
- [Frontend documentation](frontend/README.md) — application structure, reactive state, HTTP integration and development commands.

## Author

[Matine NASSIRPOUR](https://www.linkedin.com/in/matine-nassirpour/)
