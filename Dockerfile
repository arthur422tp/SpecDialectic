FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.6.17 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY src/ src/
COPY frontend/ frontend/
COPY migrations/ migrations/
ENV PYTHONPATH=/app/src
CMD ["/app/.venv/bin/python", "-m", "discovery.platform_web"]
