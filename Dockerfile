FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.6.17 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ src/
RUN uv sync --locked --no-dev
COPY frontend/ frontend/
COPY migrations/ migrations/
ENV PYTHONPATH=/app/src
USER 10001:10001
HEALTHCHECK --interval=30s --timeout=6s --start-period=10s CMD ["/app/.venv/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.getenv('PLATFORM_PORT', '8766'), timeout=5)"]

CMD ["/app/.venv/bin/python", "-m", "discovery.platform_web"]
