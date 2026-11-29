# Smart Grocery Platform: chat service + web app + ETL, in one image.
# The same image runs three ways (see deploy/home-server/compose.yaml):
#   app      python -m src.agent_platform           (default)
#   migrate  python -m src.database_loader.migrate  (schema, at each start)
#   etl      python -m src.database_loader.refresh  (download + load + analytics)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

WORKDIR /app
# Dependencies first (cached until uv.lock changes); no dev / ML groups
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY sql ./sql
COPY web ./web
# Store coordinates, loaded by migrate (scripts/geocode_stores.py writes the file)
COPY data/reference ./data/reference

# Unprivileged user; downloaded supermarket files and the saved category model live in volumes
RUN useradd --create-home --uid 10001 app \
 && mkdir -p /app/data/raw /app/data/models \
 && chown -R app:app /app/data
USER app
VOLUME ["/app/data/raw", "/app/data/models"]

ENV AGENT_SERVER_HOST=0.0.0.0 \
    AGENT_SERVER_PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# Which commit this image was built from (CI passes it; shown on /health). Last, so it only rebuilds this layer.
ARG GROCERY_COMMIT=""
ARG GROCERY_COMMIT_MESSAGE=""
ENV GROCERY_COMMIT=$GROCERY_COMMIT \
    GROCERY_COMMIT_MESSAGE=$GROCERY_COMMIT_MESSAGE

CMD ["python", "-m", "src.agent_platform"]
