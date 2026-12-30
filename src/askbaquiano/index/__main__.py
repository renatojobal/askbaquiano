"""Usage:
  uv run python -m askbaquiano.index                  # everything (only pays for what changed)
  uv run python -m askbaquiano.index --limit 20       # trial with 20 chunks
  uv run python -m askbaquiano.index --rebuild-mirrors  # rebuilds Qdrant and ES from Postgres
  uv run python -m askbaquiano.index --from-postgres --rebuild-mirrors
      # mirrors only, no data/ (server: Postgres restored from a dump)

Input: data/enriched/<repo>/chunks.jsonl. Postgres first, then the mirrors.
"""
import argparse

from askbaquiano.chunk import read_jsonl
from askbaquiano.enrich import DATA_ENRICHED
from askbaquiano.extract import load_repos
from askbaquiano.index import EMBED_MODEL, content_hash, embed_input, mirrors, postgres
from askbaquiano.index.embed import embed

VOYAGE_PRICE = 0.12  # USD per million tokens (voyage-code-4)


def main() -> None:
    parser = argparse.ArgumentParser(description="Index chunks into Postgres, Qdrant and Elasticsearch")
    parser.add_argument("--repo")
    parser.add_argument("--limit", type=int, help="only the first N chunks (trial)")
    parser.add_argument("--rebuild-mirrors", action="store_true")
    parser.add_argument("--from-postgres", action="store_true",
                        help="skip data/ and embeddings: only sync the mirrors from Postgres")
    args = parser.parse_args()

    qd, es = mirrors.qdrant(), mirrors.elastic()
    new_qdrant, new_es = mirrors.ensure_qdrant(qd), mirrors.ensure_es(es)

    with postgres.connect() as conn:
        postgres.ensure_schema(conn)
        for repo in [r for r in load_repos() if args.repo in (None, r.name)]:
            gone: list[str] = []
            if args.from_postgres:
                print(f"\n📚 {repo.name}: mirrors only, from Postgres")
            else:
                chunks = read_jsonl(DATA_ENRICHED / repo.name / "chunks.jsonl")
                if args.limit:
                    chunks = chunks[:args.limit]
                print(f"\n📚 {repo.name}: {len(chunks)} chunks")

                # 1. Embeddings only for what is new or changed
                hashes = {c["id"]: content_hash(c) for c in chunks}
                known = postgres.existing_hashes(conn, repo.name)
                todo = [c for c in chunks if known.get(c["id"]) != hashes[c["id"]]]
                vectors, tokens = {}, 0
                if todo:
                    vecs, tokens = embed([embed_input(c) for c in todo])
                    vectors = {c["id"]: v for c, v in zip(todo, vecs, strict=True)}
                print(f"🧮 embeddings: {len(todo)} new/changed, {len(chunks) - len(todo)} reused, "
                      f"{tokens:,} tokens ≈ ${tokens / 1e6 * VOYAGE_PRICE:.4f}")

                # 2. Master copy
                postgres.upsert(conn, chunks, hashes, vectors, EMBED_MODEL)
                gone = [] if args.limit else postgres.delete_missing(conn, repo.name, set(hashes))
                conn.commit()
                print(f"🐘 postgres: {len(chunks)} upserts, {len(gone)} deleted")

            # 3. Mirrors: what is pending (or everything if the mirror is new or a rebuild was asked)
            for name, fresh, sync, delete, client in [
                ("qdrant", new_qdrant, mirrors.sync_qdrant, mirrors.delete_qdrant, qd),
                ("es", new_es, mirrors.sync_es, mirrors.delete_es, es),
            ]:
                if fresh or args.rebuild_mirrors:
                    postgres.reset_mirror(conn, repo.name, name)
                delete(client, gone)
                rows = postgres.pending(conn, repo.name, name)
                postgres.mark_synced(conn, name, sync(client, rows))
                conn.commit()
                print(f"🪞 {name}: {len(rows)} written, {len(gone)} deleted")

            # 4. Check: the three stores must hold the same chunks
            n_pg = conn.execute("SELECT count(*) AS n FROM chunks WHERE repo = %s",
                                (repo.name,)).fetchone()["n"]
            n_qd = qd.count(mirrors.COLLECTION, exact=True, count_filter=mirrors.models.Filter(
                must=[mirrors.models.FieldCondition(key="repo",
                                                    match=mirrors.models.MatchValue(value=repo.name))]
            )).count
            n_es = es.count(index=mirrors.ES_INDEX, query={"term": {"repo": repo.name}})["count"]
            status = "✅" if n_pg == n_qd == n_es else "❌"
            print(f"{status} postgres={n_pg} qdrant={n_qd} elasticsearch={n_es}")


if __name__ == "__main__":
    main()
