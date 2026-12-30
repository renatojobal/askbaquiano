"""The ranking math, the citation rules and the eval metric, without any network call."""
from datetime import UTC, datetime

from askbaquiano.ask import cited, describe
from askbaquiano.evaluate.__main__ import first_hit
from askbaquiano.index import content_hash, embed_input
from askbaquiano.search import Searcher, citation


def row(type_, key, **extra):
    return {"type": type_, "key": key, "links": {"prs": [], "commits": []}, **extra}


def test_rrf_rewards_agreement_and_weights_bm25_lower():
    vector = [("a", 0.9), ("b", 0.8), ("c", 0.7)]
    bm25 = [("c", 12.0), ("a", 11.0), ("d", 3.0)]
    fused = [cid for cid, _ in Searcher.fuse({"vector": vector, "bm25": bm25})]
    assert fused[0] == "a"            # high in both lists
    assert fused.index("b") < fused.index("d")   # vector-only beats bm25-only at weight 0.25


def test_only_prs_decisions_and_issues_are_citable():
    assert citation(row("decision", "pr-34-decision")) == ("pr", 34)
    assert citation(row("pr", "pr-109")) == ("pr", 109)
    assert citation(row("issue", "issue-75")) == ("issue", 75)
    assert citation(row("code", "Main.kt#Main")) is None


def test_answer_citations_are_deduplicated_and_bounded():
    assert cited("Because [2] and [1][2], see [7] and [0].", n_sources=5) == [1, 2]


def test_source_labels():
    when = datetime(2026, 9, 29, tzinfo=UTC)
    links = {"prs": [109], "commits": ["6081dc3cabc"]}
    pr = describe(row("decision", "pr-109-decision", date=when, url="u", links=links))
    assert pr["label"] == "PR #109" and pr["date"] == "2026-09-29" and pr["commits"] == ["6081dc3c"]
    code = describe(row("code", "x", path="src/Main.kt", start_line=3, end_line=9,
                        date=None, url=None, commit_sha=None))
    assert code["label"] == "src/Main.kt:3-9"


def test_pass_at_k_counts_the_first_citable_hit():
    rows = {"c1": row("code", "Main.kt"), "p1": row("pr", "pr-34"), "i1": row("issue", "issue-75")}
    q = {"answer_prs": [34], "answer_issues": []}
    assert first_hit(["c1", "p1"], rows, q) == 2          # code is never a hit
    assert first_hit(["i1"], rows, {"answer_prs": [1], "answer_issues": [75]}) == 1
    assert first_hit(["c1"], rows, q) is None


def test_embedding_input_and_hash_follow_contextual_retrieval():
    chunk = {"header": "Main.kt › fun main", "context": "Entry point.", "text": "fun main() {}"}
    assert embed_input(chunk) == "Main.kt › fun main\n\nEntry point.\n\nfun main() {}"
    assert content_hash(chunk) != content_hash({**chunk, "context": "Changed."})
