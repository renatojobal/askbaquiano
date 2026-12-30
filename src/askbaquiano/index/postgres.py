"""Master copy in Postgres: the `chunks` table (with the embedding as real[])."""
import atexit
import json
import threading

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from askbaquiano.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id           uuid PRIMARY KEY,
    repo         text NOT NULL,
    type         text NOT NULL,          -- code | doc | pr | issue | decision
    key          text NOT NULL,
    part         int  NOT NULL DEFAULT 0,
    path         text,
    symbol       text,
    kind         text,
    language     text,
    start_line   int,
    end_line     int,
    is_test      boolean NOT NULL DEFAULT false,
    commit_sha   text,
    date         timestamptz,
    url          text,
    header       text NOT NULL,
    text         text NOT NULL,
    context      text,
    links        jsonb NOT NULL DEFAULT '{}',
    embed_model  text,
    content_hash text NOT NULL,
    embedding    real[],
    qdrant_hash  text,                   -- hash already in Qdrant (NULL = pending)
    es_hash      text,                   -- hash already in Elasticsearch
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chunks_repo_type ON chunks (repo, type);
CREATE INDEX IF NOT EXISTS chunks_repo_path ON chunks (repo, path);
CREATE INDEX IF NOT EXISTS chunks_links_prs ON chunks USING gin ((links -> 'prs'));
"""

COLUMNS = ["id", "repo", "type", "key", "part", "path", "symbol", "kind", "language",
           "start_line", "end_line", "is_test", "commit_sha", "date", "url", "header",
           "text", "context", "links"]

# Everything except the vector and the sync bookkeeping: goes into the mirrors
PAYLOAD_COLUMNS = COLUMNS


def connect() -> psycopg.Connection:
    return psycopg.connect(settings.postgres_dsn, row_factory=dict_row)


_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def pool() -> ConnectionPool:
    """Shared pool for concurrent readers (the API); batch jobs keep using connect()."""
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(settings.postgres_dsn, min_size=1, max_size=10,
                                   kwargs={"row_factory": dict_row}, open=True)
            atexit.register(close_pool)
        return _pool


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


def ensure_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA)


def existing_hashes(conn: psycopg.Connection, repo: str) -> dict[str, str]:
    rows = conn.execute("SELECT id::text, content_hash FROM chunks WHERE repo = %s "
                        "AND embedding IS NOT NULL", (repo,)).fetchall()
    return {r["id"]: r["content_hash"] for r in rows}


def upsert(conn: psycopg.Connection, chunks: list[dict], hashes: dict[str, str],
           vectors: dict[str, list[float]], model: str) -> None:
    """Inserts/updates. If the hash changed it arrives with a new vector and the mirrors
    become pending; if not, only the metadata is refreshed."""
    cols = COLUMNS + ["embed_model", "content_hash", "embedding"]
    placeholders = ", ".join(["%s"] * len(cols))
    sql = f"""
        INSERT INTO chunks ({", ".join(cols)}) VALUES ({placeholders})
        ON CONFLICT (id) DO UPDATE SET
            {", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS[1:])},
            embed_model  = COALESCE(EXCLUDED.embed_model, chunks.embed_model),
            embedding    = COALESCE(EXCLUDED.embedding, chunks.embedding),
            qdrant_hash  = CASE WHEN chunks.content_hash = EXCLUDED.content_hash
                                THEN chunks.qdrant_hash END,
            es_hash      = CASE WHEN chunks.content_hash = EXCLUDED.content_hash
                                THEN chunks.es_hash END,
            content_hash = EXCLUDED.content_hash,
            updated_at   = now()
    """
    rows = []
    for c in chunks:
        vec = vectors.get(c["id"])
        rows.append([c.get(k) if k != "links" else json.dumps(c.get("links") or {})
                     for k in COLUMNS] + [model if vec else None, hashes[c["id"]], vec])
    with conn.cursor() as cur:
        cur.executemany(sql, rows)


def delete_missing(conn: psycopg.Connection, repo: str, keep: set[str]) -> list[str]:
    """Deletes the repo's chunks that no longer exist (deleted file, rewritten PR...)."""
    rows = conn.execute("SELECT id::text FROM chunks WHERE repo = %s", (repo,)).fetchall()
    gone = [r["id"] for r in rows if r["id"] not in keep]
    if gone:
        conn.execute("DELETE FROM chunks WHERE id = ANY(%s::uuid[])", (gone,))
    return gone


def pending(conn: psycopg.Connection, repo: str, mirror: str) -> list[dict]:
    """Rows whose mirror (`qdrant` | `es`) does not have the current content."""
    col = {"qdrant": "qdrant_hash", "es": "es_hash"}[mirror]
    return conn.execute(
        f"SELECT {', '.join(PAYLOAD_COLUMNS)}, content_hash, embedding FROM chunks "
        f"WHERE repo = %s AND embedding IS NOT NULL "
        f"AND {col} IS DISTINCT FROM content_hash", (repo,)).fetchall()


def mark_synced(conn: psycopg.Connection, mirror: str, done: list[tuple[str, str]]) -> None:
    col = {"qdrant": "qdrant_hash", "es": "es_hash"}[mirror]
    with conn.cursor() as cur:
        cur.executemany(f"UPDATE chunks SET {col} = %s WHERE id = %s::uuid",
                        [(h, i) for i, h in done])


def reset_mirror(conn: psycopg.Connection, repo: str, mirror: str) -> None:
    col = {"qdrant": "qdrant_hash", "es": "es_hash"}[mirror]
    conn.execute(f"UPDATE chunks SET {col} = NULL WHERE repo = %s", (repo,))
