"""Every answer is logged in Postgres (`logs`), with room for Ren's 👍/👎 and a note.

Rated rows become the real-world eval set: questions people actually asked, with a human verdict.
"""
import json

import psycopg

from askbaquiano.ask import PROMPT_VERSION, Answer

SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
    id            bigserial PRIMARY KEY,
    created_at    timestamptz NOT NULL DEFAULT now(),
    repo          text NOT NULL,
    question      text NOT NULL,
    answer        text NOT NULL,
    sources       jsonb NOT NULL,        -- [{n, id, type, key, score}] in prompt order
    cited         int[] NOT NULL,        -- source numbers the answer cited
    model         text NOT NULL,
    prompt_version text NOT NULL,
    stop_reason   text,
    usage         jsonb,
    usd           numeric(10, 5),
    search_ms     int,
    answer_ms     int,
    rating        smallint CHECK (rating IN (-1, 1)),   -- -1 = 👎, 1 = 👍, NULL = unrated
    note          text,
    rated_at      timestamptz
);
CREATE INDEX IF NOT EXISTS logs_repo_created ON logs (repo, created_at DESC);
"""


def ensure_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA)


def save(conn: psycopg.Connection, repo: str, a: Answer) -> int:
    sources = [{"n": i, "id": h["id"], "type": h["type"], "key": h["key"], "score": round(h["score"], 4)}
               for i, h in enumerate(a.hits, 1)]
    row = conn.execute(
        "INSERT INTO logs (repo, question, answer, sources, cited, model, prompt_version, stop_reason, "
        "usage, usd, search_ms, answer_ms) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "RETURNING id",
        (repo, a.question, a.text, json.dumps(sources), a.citations, a.model, PROMPT_VERSION,
         a.stop_reason, json.dumps(a.usage), a.usd, a.search_ms, a.answer_ms)).fetchone()
    conn.commit()
    return row["id"]


def rate(conn: psycopg.Connection, log_id: int, rating: int, note: str | None = None) -> bool:
    cur = conn.execute("UPDATE logs SET rating = %s, note = %s, rated_at = now() WHERE id = %s",
                       (rating, note or None, log_id))
    conn.commit()
    return cur.rowcount == 1
