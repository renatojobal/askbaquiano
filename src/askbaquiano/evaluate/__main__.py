"""Usage: uv run python -m askbaquiano.evaluate [--repo sqldelight]

Measures Pass@k per search stage. A question passes at k if the first k results
include a citable chunk (PR, decision or issue) from the right PR/issue. Code does
not count: it says what the software does, not why.

Query embeddings and reranks are cached: re-evaluating is free as long as the
questions and the candidates do not change.
"""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

from askbaquiano.enrich import DiskCache
from askbaquiano.evaluate import EVAL_DIR, load_questions
from askbaquiano.extract import load_repos
from askbaquiano.search import RERANK_MODEL, Searcher, citation

KS = (1, 5, 10)
DATA_EVAL = Path("data/eval")


def is_hit(row: dict, q: dict) -> bool:
    c = citation(row)
    return bool(c) and ((c[0] == "pr" and c[1] in q["answer_prs"]) or
                        (c[0] == "issue" and c[1] in q.get("answer_issues", [])))


def first_hit(ranking: list[str], rows: dict[str, dict], q: dict) -> int | None:
    for rank, cid in enumerate(ranking, 1):
        if cid in rows and is_hit(rows[cid], q):
            return rank
    return None


def table(results: list[dict], stages: list[str]) -> str:
    head = "| Stage | " + " | ".join(f"Pass@{k}" for k in KS) + " | MRR@10 |"
    lines = [head, "|" + "---|" * (len(KS) + 2)]
    for s in stages:
        ranks = [r["first_hit"][s] for r in results]
        cells = [f"{sum(1 for x in ranks if x and x <= k) / len(ranks):.1%}" for k in KS]
        mrr = sum(1 / x for x in ranks if x and x <= 10) / len(ranks)
        lines.append(f"| {s} | " + " | ".join(cells) + f" | {mrr:.3f} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate search with Pass@k")
    parser.add_argument("--repo")
    args = parser.parse_args()

    for repo in [r for r in load_repos() if args.repo in (None, r.name)]:
        questions = [q for q in load_questions(repo.name, include_unreviewed=False)
                     if q["answerable"] is not False and q["answer_prs"]]
        searcher = Searcher(repo.name, cache=DiskCache(DATA_EVAL / repo.name / "cache.jsonl"))
        results, stage_names = [], []
        for q in tqdm(questions, desc=f"eval {repo.name}"):
            stages = searcher.stages(q["question"])
            stage_names = list(stages)
            top = {cid for ranking in stages.values() for cid in ranking[:10]}
            rows = searcher.rows(list(top))
            results.append({
                "id": q["id"], "question": q["question"], "lang": q["lang"], "source": q["source"],
                "answer_prs": q["answer_prs"],
                "first_hit": {s: first_hit(r[:10], rows, q) for s, r in stages.items()},
                "final_top5": [rows[c]["header"][:100] for c in stages[stage_names[-1]][:5] if c in rows],
            })

        final = stage_names[-1]
        report = [f"# Search evaluation: {repo.name}",
                  f"_{datetime.now():%Y-%m-%d %H:%M} · {len(results)} questions · rerank {RERANK_MODEL}_",
                  "", "## All", "", table(results, stage_names)]
        for label, key in [("By language", "lang"), ("By source", "source")]:
            groups = defaultdict(list)
            for r in results:
                groups[r[key]].append(r)
            for name, group in sorted(groups.items()):
                report += ["", f"## {label}: {name} ({len(group)})", "", table(group, stage_names)]
        misses = [r for r in results if not (r["first_hit"][final] and r["first_hit"][final] <= 5)]
        report += ["", f"## Pass@5 misses for `{final}` ({len(misses)})", ""]
        for r in misses:
            report.append(f"- **{r['id']}** ({r['lang']}, PR {r['answer_prs']}, first hit: "
                          f"{r['first_hit'][final] or '—'}) {r['question']}")
            report += [f"  - {h}" for h in r["final_top5"][:3]]

        text = "\n".join(report) + "\n"
        (EVAL_DIR / repo.name / "results.md").write_text(text, encoding="utf-8")
        DATA_EVAL.joinpath(repo.name).mkdir(parents=True, exist_ok=True)
        (DATA_EVAL / repo.name / "last_run.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
