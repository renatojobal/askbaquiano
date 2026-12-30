"""Step 5: index. Postgres is the master copy; Qdrant and Elasticsearch are mirrors.

Each chunk stores `content_hash` (what was embedded) and, per mirror, the hash that
mirror already has (`qdrant_hash`, `es_hash`). That way a re-ingest only pays for
embeddings and mirror writes of what changed, and a deleted mirror rebuilds itself
from Postgres.
"""
import hashlib

EMBED_MODEL = "voyage-code-4"   # code + natural text; $0.12/M tokens, 32K context
EMBED_DIM = 1024
COLLECTION = "chunks"           # Qdrant: one collection, filtered by `repo`
ES_INDEX = "chunks"             # Elasticsearch: one index, filtered by `repo`


def embed_input(chunk: dict) -> str:
    """What Voyage sees: breadcrumbs + Claude context + text (Contextual Retrieval)."""
    parts = [chunk.get("header") or "", chunk.get("context") or "", chunk["text"]]
    return "\n\n".join(p for p in parts if p)


def content_hash(chunk: dict) -> str:
    return hashlib.sha256(f"{EMBED_MODEL}\x1f{embed_input(chunk)}".encode()).hexdigest()[:32]
