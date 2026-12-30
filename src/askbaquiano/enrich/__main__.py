"""Usage:
  uv run python -m askbaquiano.enrich                       # everything
  uv run python -m askbaquiano.enrich --context-docs 5      # trial: context for 5 documents
  uv run python -m askbaquiano.enrich --skip-context --prs 34 58   # trial: decisions for 2 PRs

Calls already paid for live in data/enriched/<repo>/cache/ and are never repeated.
Output: data/enriched/<repo>/chunks.jsonl = chunks + `context` field + `decision` chunks.
"""
import argparse
import json
from collections import Counter

from askbaquiano.chunk import DATA_CHUNKS, Chunk, read_jsonl
from askbaquiano.enrich import DATA_ENRICHED, DiskCache
from askbaquiano.enrich.context import contextualize
from askbaquiano.enrich.decisions import extract_decisions
from askbaquiano.extract import DATA_RAW, load_repos


def decision_chunks(repo: str, pr: dict, record: dict) -> list[dict]:
    merged = (pr["merged_at"] or pr["created_at"])[:10]
    rows = []
    for i, d in enumerate(record.get("decisions", [])):
        evidence = "\n".join(f"- [{e['source']}] \"{e['quote']}\"" for e in d["evidence"])
        lines = [
            f"Decision (PR #{pr['number']}, merged {merged}, {d['confidence']}): {d['title']}",
            "", f"Decision: {d['decision']}", f"Why: {d['why']}",
        ]
        if d["alternatives"]:
            lines.append("Alternatives considered: " + "; ".join(d["alternatives"]))
        if d["constraints"]:
            lines.append("Constraints: " + "; ".join(d["constraints"]))
        if d["files"] or d["symbols"]:
            lines.append("Code: " + ", ".join(d["symbols"] + d["files"]))
        lines += ["Evidence:", evidence]
        # " › decisión ›" in the header stays in Spanish: kept for compatibility with existing indexed data
        chunk = Chunk(
            repo=repo, type="decision", key=f"pr-{pr['number']}-decision", part=i,
            kind=d["confidence"], text="\n".join(lines),
            header=f"PR #{pr['number']}: {pr['title']} › decisión › {d['title']}",
            symbol=d["symbols"][0] if d["symbols"] else None,
            path=d["files"][0] if d["files"] else None,
            date=pr["merged_at"] or pr["created_at"], url=pr["url"], commit_sha=pr["merge_commit"],
            links={"prs": [pr["number"]], "issues": pr["closes_issues"], "commits": pr["commit_shas"],
                   "files": d["files"], "symbols": d["symbols"]},
        ).to_dict()
        chunk["context"] = f"Decision record extracted from PR #{pr['number']} ({pr['title']}), merged {merged}."
        rows.append(chunk)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich chunks with Claude")
    parser.add_argument("--repo")
    parser.add_argument("--context-docs", type=int, help="only the first N documents (trial)")
    parser.add_argument("--prs", type=int, nargs="*", help="only these PRs (trial)")
    parser.add_argument("--skip-context", action="store_true")
    parser.add_argument("--skip-decisions", action="store_true")
    args = parser.parse_args()

    for repo in [r for r in load_repos() if args.repo in (None, r.name)]:
        raw, out = DATA_RAW / repo.name, DATA_ENRICHED / repo.name
        chunks = read_jsonl(DATA_CHUNKS / repo.name / "chunks.jsonl")
        files = {f["path"]: f for f in read_jsonl(raw / "files.jsonl")}
        prs = read_jsonl(raw / "prs.jsonl")
        print(f"\n✨ {repo.name}: {len(chunks)} chunks, {len(prs)} PRs")

        contexts = {}
        if not args.skip_context:
            contexts, cost = contextualize(chunks, files, DiskCache(out / "cache" / "context.jsonl"),
                                           limit_docs=args.context_docs)
            print("💵", cost.summary())

        records = {}
        if not args.skip_decisions:
            issues = {i["number"]: i for i in read_jsonl(raw / "issues.jsonl")}
            diffs = {d["pr"]: d for d in read_jsonl(raw / "diffs.jsonl")}
            records, cost = extract_decisions(prs, issues, read_jsonl(raw / "commits.jsonl"), diffs,
                                              DiskCache(out / "cache" / "decisions.jsonl"), only=args.prs)
            print("💵", cost.summary())
            (out / "decisions.json").write_text(json.dumps(
                {str(k): v for k, v in sorted(records.items())}, indent=2, ensure_ascii=False))

        # Assemble: chunks with context + decision chunks
        enriched = [{**c, "context": contexts.get(c["id"], "")} for c in chunks]
        pr_by_number = {p["number"]: p for p in prs}
        for number, record in sorted(records.items()):
            enriched += decision_chunks(repo.name, pr_by_number[number], record)
        out.mkdir(parents=True, exist_ok=True)
        with (out / "chunks.jsonl").open("w", encoding="utf-8") as f:
            for row in enriched:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

        with_context = sum(1 for c in enriched if c["context"])
        decisions = [c for c in enriched if c["type"] == "decision"]
        print(json.dumps({
            "chunks": len(enriched),
            "with_context": f"{with_context}/{len(enriched)}",
            "decisions": len(decisions),
            "decisions_by_confidence": Counter(c["kind"] for c in decisions),
            "prs_without_why": sum(1 for r in records.values() if not r.get("decisions")),
        }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
