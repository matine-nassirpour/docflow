FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./

RUN uv sync \
    --locked \
    --no-dev \
    --no-install-project

COPY README.md ./
COPY src/ ./src/

RUN uv sync \
    --locked \
    --no-dev \
    --no-editable

COPY alembic.ini ./
COPY migrations/ ./migrations/

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app \
    && install -d -m 0700 -o app -g app /app/storage

USER app

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
