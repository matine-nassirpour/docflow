# DocFlow Backend

Python REST API and distributed document processing engine for [DocFlow](../README.md).

The backend uses a modular monolithic architecture: FastAPI and Celery execute as separate processes while sharing the same application codebase. Business job state is persisted in PostgreSQL independently of Celery's technical result state in Redis.

## Architecture

```text
src/backend/
├── api/                      # Routes, schemas, dependencies, middleware and errors
├── application/
│   ├── jobs/                 # Submission, lifecycle, processing and queries
│   └── processing/           # Excel, PDF and image processors
├── core/                     # Settings and structured logging
├── domain/                   # Business enums and exceptions
├── infrastructure/
│   ├── database/             # SQLAlchemy models, repositories, sessions and locks
│   ├── messaging/            # Celery configuration, producers and tasks
│   ├── monitoring/           # Infrastructure readiness checks
│   └── storage/              # Local storage and file validation
└── main.py                   # FastAPI application factory
```

The API layer handles HTTP contracts and dependency injection. Application services coordinate persistence, validation, publication and processing. Infrastructure modules provide concrete database, messaging and storage implementations. Alembic migrations manage the database schema.

## Persistence and processing lifecycle

The `documents` table records original filenames, storage keys, formats, MIME types, sizes and creation timestamps. The `processing_jobs` table records document references, parent jobs, Celery task IDs, status, attempts, worker identity, timestamps, duration, JSON results and business diagnostics.

```mermaid
flowchart LR
    Q[QUEUED] --> P[PROCESSING]
    P --> S[SUCCEEDED]
    P --> R[REJECTED]
    P --> F[FAILED]
    P --> T[RETRYING]
    T --> P
    F -->|Manual retry: new or existing child| C[Child job]
```

| Status | Meaning |
| --- | --- |
| `QUEUED` | Job persisted and awaiting processing |
| `PROCESSING` | A worker has claimed an attempt |
| `RETRYING` | Temporary processing failure; another attempt is requested |
| `SUCCEEDED` | Processing result persisted successfully |
| `FAILED` | Technical failure or exhausted attempt budget |
| `REJECTED` | Document violates processing rules |

`SUCCEEDED`, `FAILED` and `REJECTED` are terminal. Timestamps and duration describe the persisted job and its latest attempt, not a complete transition history.

## Document processing

Uploads are streamed into bounded temporary storage and validated before being moved into their final location. Stored files use generated identifiers rather than user-supplied paths. Filename checks, binary signatures, XLSX archive structure and decompression limits are enforced server-side.

| Processor | Implementation |
| --- | --- |
| Excel | OpenPyXL in read-only mode; worksheet names, non-empty rows and used columns; bounded scanning |
| PDF | pypdf; strict parsing, rejection of encrypted PDFs, page count, bounded metadata and text preview; no OCR |
| Image | Pillow; image verification, pixel limit, original dimensions and mode, orientation-aware PNG thumbnail |

### Default limits

| Setting | Default |
| --- | ---: |
| `STORAGE_MAX_UPLOAD_SIZE_BYTES` | 10 MiB |
| `STORAGE_MAX_XLSX_UNCOMPRESSED_SIZE_BYTES` | 50 MiB |
| `STORAGE_MAX_XLSX_ENTRIES` | 2,000 |
| `STORAGE_CHUNK_SIZE_BYTES` | 64 KiB |
| `PROCESSING_MAX_EXCEL_ROWS` | 10,000 |
| `PROCESSING_MAX_EXCEL_COLUMNS` | 256 |
| `PROCESSING_MAX_EXCEL_CELLS` | 1,000,000 |
| `PROCESSING_MAX_PDF_PAGES` | 100 |
| `PROCESSING_MAX_PDF_PREVIEW_CHARS` | 5,000 |
| `PROCESSING_MAX_PDF_METADATA_CHARS` | 1,000 |
| `PROCESSING_MAX_IMAGE_PIXELS` | 20,000,000 |
| `PROCESSING_THUMBNAIL_SIZE` | 256 px |

These values are configurable through the root `.env` file. The frontend has a matching default upload size limit and must be aligned if that setting changes.

## Distributed execution and recovery

- A durable `documents` queue is shared by two Celery workers with concurrency and prefetch multiplier set to one.
- Document tasks carry a job identifier; workers retrieve the persisted document and its storage key.
- PostgreSQL advisory locking serializes attempts for the same job. Terminal jobs are not processed again by duplicate deliveries.
- Document tasks use late acknowledgements and worker-loss rejection. These settings support redelivery but do not guarantee exactly-once processing or recovery from every failure mode.
- Temporary storage failures can be retried up to three times (four attempts in total), with backoff of 2, 4 and 8 seconds. Permanent failures and business rejections are not blindly retried.
- The document task has soft and hard execution time limits of 100 and 120 seconds.
- A manual retry of a failed job creates a linked child or returns its existing direct child. The original job remains unchanged.
- Republication sends the same non-terminal job again without creating another document or job.

The database commit precedes broker publication. If publication cannot be confirmed, the API can return `JOB_PUBLICATION_UNCONFIRMED` with the persisted job ID. Use that ID to inspect or republish the existing job rather than uploading the document again. There is no transactional outbox or automatic reconciliation process.

Redis result expiration is configurable (default 3,600 seconds). A technical Celery success does not necessarily mean business success: a task may complete normally after persisting a rejected or failed business outcome.

## REST API

Interactive documentation: <http://localhost:8000/docs>.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/documents` | Submit one multipart file; returns HTTP 202 |
| GET | `/api/v1/jobs` | Paginated and filtered job history |
| GET | `/api/v1/jobs/stats` | Global PostgreSQL job statistics |
| GET | `/api/v1/jobs/{job_id}` | Job metadata, result and diagnostics |
| POST | `/api/v1/jobs/{job_id}/retry` | Create or retrieve a retry child; returns HTTP 202 |
| POST | `/api/v1/jobs/{job_id}/republish` | Republish the same job; returns HTTP 202 |
| GET | `/api/v1/jobs/{job_id}/thumbnail` | Generated PNG thumbnail for a successful image job |
| GET | `/health` or `/health/live` | Application liveness |
| GET | `/health/ready` | Infrastructure readiness; HTTP 503 when degraded |

Job listing supports `page` (one-based), `page_size` (default 20, maximum 100), `status`, `document_type` and `search` (filename). Statistics include counts by state, document count, mean successful-job duration and the success percentage among terminal jobs.

### Example workflow

With the stack running and a synthetic `report.pdf` in your current directory:

```bash
curl --fail-with-body -F 'file=@report.pdf' \
  http://localhost:8000/api/v1/documents
```

The response contains `job_id` and `status_url`. Copy the returned UUID:

```bash
JOB_ID='<returned-job-uuid>'
curl --fail-with-body "http://localhost:8000/api/v1/jobs/$JOB_ID"
curl --fail-with-body 'http://localhost:8000/api/v1/jobs?page=1&page_size=20'
```

API errors use a structured representation with `code`, `message` and nullable `job_id`. Validation failures can return HTTP 400, 413, 415 or 422; missing resources return 404, invalid job actions return 409, and unavailable infrastructure or unconfirmed publication can return 503. Readiness has its own response contract.

## Local development

Follow the [root quick start](../README.md#quick-start) to configure `.env`, start Docker Compose and apply migrations.

From the repository root:

```bash
make -C backend sync
make db-current
make db-check
```

The Python environment is managed by uv and `uv.lock`. For local API development, stop the containerized API to free port 8000, leaving the infrastructure running:

```bash
docker compose stop backend
make backend-dev
```

The local API uses the host settings in `.env` and local filesystem storage. It does **not** automatically share the Docker workers' document volume. Use the containerized backend (`make up`) for complete document workflows unless storage and connectivity have been explicitly aligned.

## Observability

The ASGI middleware generates a request UUID, returns it through `X-Request-ID`, measures request execution duration and logs route templates instead of raw URL values. Correlation context is propagated to Celery document tasks. Lifecycle logs identify persisted jobs, claims, attempts and outcomes.

```bash
make readiness
make workers-status
make workers-queues
make workers-logs
make flower-logs
```

Liveness indicates that the API responds. Readiness checks PostgreSQL, RabbitMQ, Redis and storage, not worker capacity or schema migration state. Flower is available on port 5555 and provides worker/task monitoring.

## Testing and quality

Unit tests cover configuration, validation, storage, document processing, API behavior, lifecycle rules and observability. Integration tests exercise real PostgreSQL, Celery, RabbitMQ, Redis, HTTP workflows and Docker services.

```bash
make -C backend sync
make -C backend lint
make -C backend format-check
make -C backend typecheck
make -C backend test-unit
```

For integration tests, start the containerized stack, apply migrations and create the dedicated database used by database fixtures (once per fresh PostgreSQL volume):

```bash
make up
make db-migrate
docker compose exec postgres sh -c 'createdb -U "$POSTGRES_USER" docflow_test'
make -C backend test-integration
```

If `docflow_test` already exists, skip its creation. Run the full suite only in a disposable local environment: some distributed and HTTP tests use the development stack, exercise dependency outages or retain synthetic data.

| Command (from repository root) | Purpose |
| --- | --- |
| `make -C backend test-celery` | Celery integration tests |
| `make -C backend test-lifecycle` | Persistent job lifecycle tests |
| `make -C backend test-workflow` | Distributed document workflows |
| `make -C backend test-api` | REST API tests |
| `make -C backend test-observability` | Logging, health and monitoring tests |
| `make -C backend coverage` | Full suite with branch coverage |
| `make backend-check` | Lint, formatting, strict typing and coverage gate |
| `make -C backend audit` | Dependency vulnerability audit |
| `make -C backend secrets` | Secret detection |

The coverage gate is configured at 80%. Ruff and strict Pyright are configured in `pyproject.toml`. Husky orchestrates repository hooks; Python pre-commit acts as a validation engine rather than installing separate hooks.

## Security and scope

The Docker backend runs as a non-root user. Storage uses generated filenames, restricted permissions and validation of storage keys. ZIP expansion and image processing limits mitigate resource-exhaustion risks. Thumbnail responses use `nosniff` and `no-store` headers.

This is a local MVP, not a hardened public service. Authentication, authorization, production-grade storage isolation, retention policies and automatic publication reconciliation are not implemented. Image results currently include an internal thumbnail storage key; clients should use the HTTP thumbnail endpoint. Do not process sensitive documents or expose the service publicly.
