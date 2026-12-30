"""Phase 2: HTTP API over the same Asker the CLI uses.

  GET  /health                     liveness + Postgres/Qdrant/Elasticsearch checks
  GET  /api/repos                  indexed repos with what is in them
  POST /api/ask                    {question, repo?} -> Server-Sent Events:
                                     sources (list) · delta ({text}) · done ({log_id, ...}) · error ({message})
  GET  /api/logs/{id}              a logged answer
  POST /api/logs/{id}/rating       {rating: 1 | -1, note?}
  GET  /                           chat UI (static/index.html)

Run: uv run uvicorn askbaquiano.api:app --reload   (then open http://localhost:8000)
"""
import hmac
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from askbaquiano.ask import Asker, describe, logs
from askbaquiano.config import settings
from askbaquiano.extract import load_repos
from askbaquiano.index import COLLECTION, ES_INDEX, mirrors, postgres

log = logging.getLogger("askbaquiano.api")
STATIC = Path(__file__).parent / "static"
askers: dict[str, Asker] = {}
examples: dict[str, list[str]] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    with postgres.pool().connection() as conn:
        logs.ensure_schema(conn)
    for repo in load_repos():
        askers[repo.name] = Asker(repo.name)
        examples[repo.name] = repo.examples
    yield
    postgres.close_pool()


# Interactive docs only where the API is open (local dev); production hides its schema
_docs = not settings.require_api_token
app = FastAPI(title="AskBaquiano", version="0.3.0", lifespan=lifespan,
              docs_url="/docs" if _docs else None, redoc_url=None,
              openapi_url="/openapi.json" if _docs else None)


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    if not settings.api_token:
        if settings.require_api_token:
            raise HTTPException(503, "API_TOKEN is not configured on this server")
        return
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token, settings.api_token):
        raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})


Auth = [Depends(require_token)]


# ------------------------------------------------------------------ models

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    repo: str | None = None


class Source(BaseModel):
    n: int
    label: str
    kind: str
    date: str | None
    url: str | None
    commits: list[str]
    title: str


class Done(BaseModel):
    log_id: int
    model: str
    citations: list[int]
    stop_reason: str | None
    usd: float
    search_ms: int
    answer_ms: int


class RatingRequest(BaseModel):
    rating: Literal[1, -1]
    note: str | None = Field(default=None, max_length=2000)


# ------------------------------------------------------------------ routes

@app.get("/health")
def health() -> dict:
    checks = {}
    try:
        with postgres.pool().connection() as conn:
            conn.execute("SELECT 1")
        checks["postgres"] = "ok"
    except Exception as e:  # noqa: BLE001 - report, don't crash the probe
        checks["postgres"] = f"error: {type(e).__name__}"
    try:
        mirrors.qdrant().get_collection(COLLECTION)
        checks["qdrant"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["qdrant"] = f"error: {type(e).__name__}"
    try:
        checks["elasticsearch"] = "ok" if mirrors.elastic().indices.exists(index=ES_INDEX) else "missing index"
    except Exception as e:  # noqa: BLE001
        checks["elasticsearch"] = f"error: {type(e).__name__}"
    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": status, **checks}


@app.get("/api/repos", dependencies=Auth)
def repos() -> list[dict]:
    with postgres.pool().connection() as conn:
        rows = conn.execute(
            "SELECT repo, count(*) AS chunks, "
            "count(*) FILTER (WHERE type = 'decision') AS decisions, "
            "count(DISTINCT key) FILTER (WHERE type = 'pr') AS prs, "
            "count(DISTINCT key) FILTER (WHERE type = 'issue') AS issues, "
            "max(date) FILTER (WHERE type IN ('pr', 'decision')) AS latest "
            "FROM chunks WHERE repo = ANY(%s) GROUP BY repo", (list(askers),)).fetchall()
    stats = {r["repo"]: r for r in rows}
    return [{"name": name, "examples": examples.get(name, []),
             **{k: v for k, v in stats.get(name, {}).items() if k != "repo"}}
            for name in askers]


def asker_for(body: AskRequest) -> Asker:
    """A dependency, so it runs before the stream starts: a bad repo is a plain 404.
    (A generator's body only runs once the response has begun, too late for a status code.)"""
    name = body.repo or next(iter(askers))
    if name not in askers:
        raise HTTPException(404, f"Unknown repo: {name}")
    return askers[name]


@app.post("/api/ask", response_class=EventSourceResponse, dependencies=Auth)
def ask(body: AskRequest, asker: Annotated[Asker, Depends(asker_for)]) -> Iterator[ServerSentEvent]:
    def events() -> Iterator[ServerSentEvent]:
        try:
            for kind, value in asker.stream(body.question):
                if kind == "sources":
                    yield ServerSentEvent(event="sources", data=[
                        Source(n=i, title=h["header"], **describe(h)).model_dump()
                        for i, h in enumerate(value.hits, 1)])
                elif kind == "text":
                    yield ServerSentEvent(event="delta", data={"text": value})
                elif kind == "done":
                    with postgres.pool().connection() as conn:
                        log_id = logs.save(conn, asker.repo, value)
                    yield ServerSentEvent(event="done", data=Done(
                        log_id=log_id, model=value.model, citations=value.citations,
                        stop_reason=value.stop_reason, usd=round(value.usd, 5),
                        search_ms=value.search_ms, answer_ms=value.answer_ms).model_dump())
        except Exception:
            log.exception("ask failed")
            yield ServerSentEvent(event="error", data={"message": "Something went wrong answering this question."})

    yield from events()


@app.get("/api/logs/{log_id}", dependencies=Auth)
def get_log(log_id: int) -> dict:
    with postgres.pool().connection() as conn:
        row = conn.execute("SELECT id, created_at, repo, question, answer, cited, model, usd, rating, note "
                           "FROM logs WHERE id = %s", (log_id,)).fetchone()
    if not row:
        raise HTTPException(404, "No such log")
    return row


@app.post("/api/logs/{log_id}/rating", dependencies=Auth)
def rate(log_id: int, body: RatingRequest) -> dict:
    with postgres.pool().connection() as conn:
        if not logs.rate(conn, log_id, body.rating, body.note):
            raise HTTPException(404, "No such log")
    return {"ok": True}


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
