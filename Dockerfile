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
HEALTHCHECK --interval=30s --timeout=6s --start-period=10s CMD ["/app/.venv/bin/python", "-c", "import os, http.client; c = http.client.HTTPConnection('127.0.0.1', int(os.getenv('PLATFORM_HEALTH_PORT', '8767')), timeout=5); c.request('GET', '/healthz'); raise SystemExit(c.getresponse().status != 200)"]

CMD ["/app/.venv/bin/python", "-m", "discovery.platform_web"]
