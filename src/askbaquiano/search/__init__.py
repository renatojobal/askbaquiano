"""Search: Voyage → Qdrant ∥ Elasticsearch → RRF fusion → link expansion → Cohere rerank.

`Searcher.search()` returns the final ranking; `Searcher.stages()` returns the ranking of
every stage so the evaluation can measure how much each one adds.
"""
import re
from dataclasses import dataclass, field

import cohere
from qdrant_client import models

from askbaquiano.config import settings
from askbaquiano.enrich import DiskCache, cache_key
from askbaquiano.index import COLLECTION, ES_INDEX, mirrors, postgres
from askbaquiano.index.embed import embed_query
from askbaquiano.index.embed import make_client as make_voyage

CANDIDATES = 50          # per engine
RRF_K = 60               # standard Reciprocal Rank Fusion constant
RRF_WEIGHTS = {"vector": 1.0, "bm25": 0.25}   # measured: 0.25 beats 1.0 (final P@1 92.1% vs 87.3%)
EXPAND_PARENTS = 20      # code/doc chunks from the fused top whose PRs are pulled in
EXPAND_PER_PR = 3        # decision records per PR pulled in by link
RERANK_MODEL = "rerank-v5.0-pro"
RERANK_INPUT = 40        # candidates Cohere sees
RERANK_DOC_TOKENS = 2048
TOP_K = 10

CITABLE = {"pr", "decision", "issue"}   # chunks that contain a citable "why"
_NUM = re.compile(r"^(pr|issue)-(\d+)")


def citation(row: dict) -> tuple[str, int] | None:
    """('pr', 34) for PR/decision chunks, ('issue', 75) for issues; None if not citable."""
    if row["type"] not in CITABLE:
        return None
    m = _NUM.match(row["key"])
    return (m.group(1), int(m.group(2))) if m else None


def rerank_text(row: dict) -> str:
    parts = [row.get("header") or "", row.get("context") or "", row["text"]]
    return "\n\n".join(p for p in parts if p)


@dataclass
class Searcher:
    repo: str
    cache: DiskCache | None = None     # query embeddings and reranks already paid for
    _qd: object = field(default=None, repr=False)
    _es: object = field(default=None, repr=False)
    _co: object = field(default=None, repr=False)
    _vo: object = field(default=None, repr=False)

    def __post_init__(self):
        self._qd, self._es = mirrors.qdrant(), mirrors.elastic()
        self._co = cohere.ClientV2(api_key=settings.cohere_api_key)
        self._vo = make_voyage()

    # ------------------------------------------------------------ engines

    def _cached(self, kind: str, key_parts: tuple, fn):
        if self.cache is None:
            return fn()
        key = cache_key(kind, *key_parts)
        if (hit := self.cache.get(key)) is not None:
            return hit
        value = fn()
        self.cache.put(key, value)
        return value

    def vector(self, query: str, k: int = CANDIDATES) -> list[tuple[str, float]]:
        vec = self._cached("query-embedding", (query,), lambda: embed_query(query, self._vo))
        points = self._qd.query_points(
            COLLECTION, query=vec, limit=k, with_payload=False,
            query_filter=models.Filter(must=[models.FieldCondition(
                key="repo", match=models.MatchValue(value=self.repo))]),
        ).points
        return [(str(p.id), p.score) for p in points]

    def bm25(self, query: str, k: int = CANDIDATES) -> list[tuple[str, float]]:
        r = self._es.search(index=ES_INDEX, size=k, source=False, query={"bool": {
            "filter": [{"term": {"repo": self.repo}}],
            "must": [{"multi_match": {"query": query, "type": "most_fields",
                                      "fields": ["text", "context^2", "header^1.5", "symbol^2", "path.text"]}}],
        }})
        return [(h["_id"], h["_score"]) for h in r["hits"]["hits"]]

    @staticmethod
    def fuse(rankings: dict[str, list[tuple[str, float]]]) -> list[tuple[str, float]]:
        scores: dict[str, float] = {}
        for name, ranking in rankings.items():
            for rank, (cid, _) in enumerate(ranking):
                scores[cid] = scores.get(cid, 0.0) + RRF_WEIGHTS[name] / (RRF_K + rank + 1)
        return sorted(scores.items(), key=lambda x: -x[1])

    # ------------------------------------------------------------ Postgres

    @staticmethod
    def _query(sql: str, params: tuple) -> list[dict]:
        with postgres.pool().connection() as conn:
            return conn.execute(sql, params).fetchall()

    def rows(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        cols = ", ".join(postgres.PAYLOAD_COLUMNS)
        found = self._query(f"SELECT {cols} FROM chunks WHERE id = ANY(%s::uuid[])", (ids,))
        return {str(r["id"]): r for r in found}

    def expand(self, ranked: list[str], rows: dict[str, dict]) -> list[str]:
        """Code ↔ decisions: for each code/doc chunk high in the ranking, pulls in the
        decision records (or the description) of the PRs that touched those lines."""
        prs: list[int] = []
        for cid in ranked[:EXPAND_PARENTS]:
            row = rows.get(cid)
            if row and row["type"] in ("code", "doc"):
                prs += [n for n in row["links"].get("prs", []) if n not in prs]
        if not prs:
            return []
        linked = self._query(
            "SELECT id::text AS id, key, part, type FROM chunks WHERE repo = %s AND "
            "((type = 'decision' AND key = ANY(%s)) OR (type = 'pr' AND key = ANY(%s) AND part = 0)) "
            "ORDER BY type DESC, part",
            (self.repo, [f"pr-{n}-decision" for n in prs], [f"pr-{n}" for n in prs]))
        by_pr: dict[int, list[str]] = {}
        for r in linked:
            n = int(_NUM.match(r["key"]).group(2))
            bucket = by_pr.setdefault(n, [])
            if len(bucket) < EXPAND_PER_PR:
                bucket.append(r["id"])
        seen = set(ranked)
        return [cid for n in prs for cid in by_pr.get(n, []) if cid not in seen]

    def rerank(self, query: str, ids: list[str], rows: dict[str, dict],
               top_n: int = TOP_K) -> list[tuple[str, float]]:
        ids = [i for i in ids if i in rows]

        def call():
            r = self._co.rerank(model=RERANK_MODEL, query=query, top_n=top_n,
                                max_tokens_per_doc=RERANK_DOC_TOKENS,
                                documents=[rerank_text(rows[i]) for i in ids])
            return {"results": [[ids[x.index], x.relevance_score] for x in r.results],
                    "tokens": (r.meta.billed_units.input_tokens or 0) if r.meta and r.meta.billed_units else 0}

        out = self._cached("rerank", (RERANK_MODEL, query, *ids), call)
        return [(cid, score) for cid, score in out["results"]]

    # ------------------------------------------------------------ pipeline

    def _pipeline(self, query: str, ablations: bool) -> tuple[dict[str, list[tuple[str, float]]], dict]:
        vec, bm = self.vector(query), self.bm25(query)
        fused = self.fuse({"vector": vec, "bm25": bm})
        fused_ids = [cid for cid, _ in fused]
        rows = self.rows(fused_ids[:max(RERANK_INPUT, EXPAND_PARENTS)])
        linked = self.expand(fused_ids, rows)
        rows.update(self.rows(linked))
        # Linked chunks replace the tail of the candidates, not the head
        head = fused_ids[:RERANK_INPUT - min(len(linked), RERANK_INPUT // 2)]
        with_links = head + linked[:RERANK_INPUT - len(head)]
        out = {"fusion+links+rerank": self.rerank(query, with_links, rows)}
        if ablations:   # only the evaluation pays for the extra rerank
            out = {"vector": vec, "bm25": bm, "fusion": fused,
                   "fusion+rerank": self.rerank(query, fused_ids[:RERANK_INPUT], rows), **out}
        return out, rows

    def stages(self, query: str) -> dict[str, list[str]]:
        """Ranking of every stage (for the evaluation)."""
        out, _ = self._pipeline(query, ablations=True)
        return {name: [cid for cid, _ in ranking] for name, ranking in out.items()}

    def search(self, query: str, k: int = TOP_K) -> list[dict]:
        """Final ranking: Postgres rows plus `score` (Cohere relevance) and `rank`."""
        out, rows = self._pipeline(query, ablations=False)
        hits = []
        for rank, (cid, score) in enumerate(out["fusion+links+rerank"][:k], 1):
            if cid in rows:
                hits.append({**rows[cid], "id": cid, "score": score, "rank": rank})
        return hits
