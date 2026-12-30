"""Mirrors of the `chunks` table: Qdrant (vector + payload) and Elasticsearch (BM25)."""
from datetime import datetime

from elasticsearch import Elasticsearch, helpers
from qdrant_client import QdrantClient, models

from askbaquiano.config import settings
from askbaquiano.index import COLLECTION, EMBED_DIM, ES_INDEX
from askbaquiano.index.postgres import PAYLOAD_COLUMNS

BATCH = 256


def payload(row: dict) -> dict:
    """Postgres row -> JSON document (without the vector)."""
    out = {}
    for k in PAYLOAD_COLUMNS:
        v = row[k]
        if k == "id":
            v = str(v)
        elif isinstance(v, datetime):
            v = v.isoformat()
        out[k] = v
    return out


# ---------------------------------------------------------------- Qdrant

def qdrant() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url)


def ensure_qdrant(client: QdrantClient) -> bool:
    """Creates the collection if missing. Returns True if it was just created."""
    if client.collection_exists(COLLECTION):
        return False
    client.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=EMBED_DIM, distance=models.Distance.COSINE),
    )
    for field, schema in [("repo", models.PayloadSchemaType.KEYWORD),
                          ("type", models.PayloadSchemaType.KEYWORD),
                          ("path", models.PayloadSchemaType.KEYWORD),
                          ("is_test", models.PayloadSchemaType.BOOL),
                          ("links.prs[]", models.PayloadSchemaType.INTEGER),
                          ("date", models.PayloadSchemaType.DATETIME)]:
        client.create_payload_index(COLLECTION, field_name=field, field_schema=schema)
    return True


def sync_qdrant(client: QdrantClient, rows: list[dict]) -> list[tuple[str, str]]:
    done = []
    for i in range(0, len(rows), BATCH):
        batch = rows[i:i + BATCH]
        client.upsert(COLLECTION, wait=True, points=[
            models.PointStruct(id=str(r["id"]), vector=list(r["embedding"]), payload=payload(r))
            for r in batch])
        done += [(str(r["id"]), r["content_hash"]) for r in batch]
    return done


def delete_qdrant(client: QdrantClient, ids: list[str]) -> None:
    if ids:
        client.delete(COLLECTION, points_selector=models.PointIdsList(points=ids), wait=True)


# ---------------------------------------------------------------- Elasticsearch

ES_SETTINGS = {
    "analysis": {
        "filter": {
            # attachBaseContext -> attach, base, context (+ the original); same for snake_case
            "code_split": {"type": "word_delimiter_graph", "preserve_original": True,
                           "split_on_case_change": True, "split_on_numerics": False,
                           "stem_english_possessive": True},
            "light_english": {"type": "stemmer", "language": "light_english"},
        },
        "analyzer": {
            "code": {"type": "custom", "tokenizer": "standard",
                     "filter": ["code_split", "flatten_graph", "lowercase", "light_english"]},
        },
    },
}

ES_MAPPINGS = {
    "dynamic": False,
    "properties": {
        "id": {"type": "keyword"},
        "repo": {"type": "keyword"},
        "type": {"type": "keyword"},
        "key": {"type": "keyword"},
        "kind": {"type": "keyword"},
        "language": {"type": "keyword"},
        "is_test": {"type": "boolean"},
        "date": {"type": "date"},
        "path": {"type": "keyword", "fields": {"text": {"type": "text", "analyzer": "code"}}},
        "symbol": {"type": "text", "analyzer": "code"},
        "header": {"type": "text", "analyzer": "code"},
        "text": {"type": "text", "analyzer": "code"},
        "context": {"type": "text", "analyzer": "english"},
        "links": {"properties": {"prs": {"type": "integer"}, "issues": {"type": "integer"}}},
    },
}


def elastic() -> Elasticsearch:
    return Elasticsearch(settings.elasticsearch_url)


def ensure_es(es: Elasticsearch) -> bool:
    if es.indices.exists(index=ES_INDEX):
        return False
    es.indices.create(index=ES_INDEX, settings=ES_SETTINGS, mappings=ES_MAPPINGS)
    return True


def sync_es(es: Elasticsearch, rows: list[dict]) -> list[tuple[str, str]]:
    actions = ({"_op_type": "index", "_index": ES_INDEX, "_id": str(r["id"]), "_source": payload(r)}
               for r in rows)
    ok, errors = helpers.bulk(es, actions, chunk_size=BATCH, raise_on_error=False)
    if errors:
        raise RuntimeError(f"Elasticsearch rejected {len(errors)} documents: {errors[:2]}")
    es.indices.refresh(index=ES_INDEX)
    return [(str(r["id"]), r["content_hash"]) for r in rows]


def delete_es(es: Elasticsearch, ids: list[str]) -> None:
    if ids:
        helpers.bulk(es, ({"_op_type": "delete", "_index": ES_INDEX, "_id": i} for i in ids),
                     raise_on_error=False)
        es.indices.refresh(index=ES_INDEX)
