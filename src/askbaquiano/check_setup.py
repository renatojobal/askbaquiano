
"""Step 1: checks that the 3 databases respond and that the keys exist."""
import psycopg
from elasticsearch import Elasticsearch
from qdrant_client import QdrantClient

from askbaquiano.config import settings


def check_postgres() -> str:
    with psycopg.connect(settings.postgres_dsn, connect_timeout=5) as conn:
        version = conn.execute("SHOW server_version").fetchone()[0]
    return f"Postgres {version}"


def check_qdrant() -> str:
    client = QdrantClient(url=settings.qdrant_url, timeout=5)
    collections = client.get_collections().collections
    return f"Qdrant OK ({len(collections)} collections)"


def check_elasticsearch() -> str:
    es = Elasticsearch(settings.elasticsearch_url, request_timeout=5)
    info = es.info()
    health = es.cluster.health()["status"]
    return f"Elasticsearch {info['version']['number']} (status: {health})"


def check_keys() -> str:
    keys = {
        "ANTHROPIC_API_KEY": settings.anthropic_api_key,
        "VOYAGE_API_KEY": settings.voyage_api_key,
        "COHERE_API_KEY": settings.cohere_api_key,
    }
    missing = [name for name, value in keys.items() if not value]
    if missing:
        raise RuntimeError(f"missing in .env: {', '.join(missing)}")
    return "API keys present"


def main() -> None:
    checks = [check_postgres, check_qdrant, check_elasticsearch, check_keys]
    failed = 0
    for check in checks:
        try:
            print(f"✅ {check()}")
        except Exception as e:  # we want to see every failure, not just the first
            failed += 1
            print(f"❌ {check.__name__}: {e}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

