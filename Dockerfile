# AskBaquiano API (phase 3). Built by Coolify from this repo; see docker-compose.prod.yml.
#
# Two stages on purpose. Coolify passes env vars to the build as ARGs, and an ARG's value
# is written into the image history by every later RUN. Only the builder stage runs
# commands; the final stage is COPY-only, so no secret can end up in its history.

FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first: this layer is reused while only the code changes
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY repos.toml ./
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY --from=builder --chown=10001:10001 /app/.venv /app/.venv
COPY --from=builder --chown=10001:10001 /app/repos.toml /app/repos.toml
USER 10001

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# TLS ends at Traefik: trust its X-Forwarded-* headers
CMD ["uvicorn", "askbaquiano.api:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
