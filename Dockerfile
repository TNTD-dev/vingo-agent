# Build: cài dependency + package vào /app/.venv. Test chạy ở CI, không chạy lại ở đây.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY README.md ./
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-bookworm
RUN useradd --system --uid 10001 vingo
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
# Migration chạy bằng `docker compose run --rm agent alembic upgrade head` trước khi khởi động.
COPY alembic.ini ./
COPY migrations/ migrations/
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER vingo
EXPOSE 8090
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=4 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8090/health', timeout=4)"
# Chỉ mạng nội bộ compose gọi vào (backend chat), Caddy không chuyển route nào tới đây.
CMD ["uvicorn", "vingo_agent.api.app:app", "--host", "0.0.0.0", "--port", "8090", "--no-access-log"]
