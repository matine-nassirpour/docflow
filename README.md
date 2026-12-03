# DocFlow

Distributed asynchronous document processing platform built with Python, FastAPI, Angular, Celery, RabbitMQ, Redis, and Docker.

---

## Overview

DocFlow is a full-stack technical portfolio project designed to demonstrate the implementation of a reliable asynchronous document processing workflow, from file upload and validation to distributed task execution, result retrieval, and monitoring.

The project follows a pragmatic modular monolithic architecture, with a single Python backend codebase shared by the REST API and background workers.

The primary objective is to deliver a minimal, functional, tested, and reproducible MVP without unnecessary architectural complexity.

---

## MVP Scope

- Upload and validate Excel (XLSX), PDF, PNG, and JPEG files.
- Process documents asynchronously using Celery and RabbitMQ.
- Distribute processing tasks across multiple workers.
- Store Celery task results in Redis and persist processing history in PostgreSQL.
- Extract document metadata, spreadsheet statistics, PDF text, and image thumbnails.
- Track processing status, errors, rejections, retries, and execution times.
- Provide an Angular dashboard with reactive forms, routing, and state management.
- Expose documented REST APIs with FastAPI and OpenAPI.
- Provide automated tests, structured logging, monitoring, and reproducible containerized execution.

---

## Target Architecture

```mermaid
flowchart TD
    USER[User / Browser] --> WEB[Nginx]
    WEB -->|Serve static assets| UI[Angular SPA]
    WEB -->|Reverse proxy /api| API

    subgraph Backend["Modular Python backend - shared codebase"]
        API[FastAPI]
        W1[Celery worker 1]
        W2[Celery worker 2]
    end

    API -->|Publish tasks| MQ[RabbitMQ]
    MQ -->|Deliver tasks| W1
    MQ -->|Deliver tasks| W2

    API --> DB[(PostgreSQL)]
    API --> FS[(Shared file storage)]

    W1 --> DB
    W2 --> DB
    W1 --> FS
    W2 --> FS

    W1 --> R[(Redis)]
    W2 --> R

    FLOWER[Flower] -.-> MQ

    class USER,UI blue
    class API,W1,W2 green
    class MQ,R orange
    class DB,FS purple
```

RabbitMQ acts as the message broker, Celery executes background tasks, Redis stores task results, and PostgreSQL serves as the persistent source of truth for processing history. FastAPI and Celery workers share the same application code and business logic.

---

## Technology Stack

| Area | Configured or planned technologies |
| --- | --- |
| Backend | Python 3.13, uv, FastAPI, Pydantic |
| Frontend | Angular 22, TypeScript, SCSS, pnpm, Angular Material, Signals, RxJS |
| Asynchronous processing | Celery, RabbitMQ, Redis |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Document processing | OpenPyXL, pypdf, Pillow |
| Testing | Pytest, pytest-cov, Vitest, Playwright |
| Code quality | Ruff, Pyright, ESLint, Prettier, Stylelint |
| Security and Git hooks | pip-audit, detect-secrets, pre-commit, Husky, lint-staged |
| Infrastructure and monitoring | Docker Compose, Nginx, Flower, structured logging |
| Continuous integration | GitHub Actions |

---

## Repository Structure

```text
docflow/
├── backend/       # Python backend and development tooling
│   ├── src/backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   └── Makefile
├── frontend/      # Angular single-page application
│   ├── src/
│   ├── package.json
│   └── pnpm-lock.yaml
└── README.md
```

---

## Getting Started

### Prerequisites

- Git
- Python 3.13 and uv
- Node.js compatible with the frontend's declared engine (`^24.18`)
- pnpm 11.9.0
- GNU Make
- Docker and Docker Compose (required for the planned runtime infrastructure)

### Install Dependencies

From the repository root:

```bash
make -C backend sync
pnpm --dir frontend install --frozen-lockfile
```

### Git Hooks

Git hooks are managed centrally by Husky for the entire repository.

The frontend dependency installation initializes Husky through
the `prepare` script.

Verify the active Git hooks path:

```bash
git config --get core.hooksPath
```

Expected output:

```text
frontend/.husky/_
```

Husky orchestrates backend and frontend quality checks.
Python pre-commit is used as a validation engine and must not
install its own Git hooks independently.

### Start the Angular Development Server

```bash
pnpm --dir frontend start
```

Open `http://localhost:4200` in your browser. At this stage, only the frontend scaffold is available; the document processing backend is not yet implemented.

### Quality Checks

```bash
make -C backend check
pnpm --dir frontend run check
pnpm --dir frontend run test:ci
pnpm --dir frontend run build
```

The backend test suite and its coverage gate require implementation before the complete quality checks can pass. Dependency installation, builds, and test execution have not yet been validated for this initial snapshot.

---

## Design Principles

- Modular monolith over microservices.
- Simple, explicit, and maintainable implementation.
- Framework-independent business logic where practical.
- Automated validation of critical workflows.
- Secure file handling and explicit error management.
- Reproducible development environments with locked dependencies.

---

## Security and Limitations

DocFlow is intended for local technical demonstration with synthetic documents. Authentication and production deployment are outside the initial MVP scope. Do not expose the application publicly or use it to process confidential documents.

---

## Author

[Matine NASSIRPOUR](https://www.linkedin.com/in/matine-nassirpour/)
