"""Usage: uv run python -m askbaquiano.chunk [--repo sqldelight] [--no-links]"""
import argparse
import json
import statistics
from collections import Counter

from tqdm import tqdm

from askbaquiano.chunk import DATA_CHUNKS, Chunk, read_jsonl, split_lines, write_jsonl
from askbaquiano.chunk.github_docs import chunk_issue, chunk_pr
from askbaquiano.chunk.kotlin import chunk_kotlin, package_of
from askbaquiano.chunk.links import History, link_file_chunks
from askbaquiano.chunk.markdown import chunk_markdown
from askbaquiano.extract import DATA_RAW, RepoConfig, load_repos


def _is_test(path: str) -> bool:
    return "Test/" in path or path.endswith("Test.kt")


def chunk_files(repo: RepoConfig, files: list[dict], ref_sha: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for f in tqdm(files, desc="Files"):
        path, name = f["path"], f["path"].rsplit("/", 1)[-1]
        base = dict(repo=repo.name, type=f["type"], path=path, language=f["language"],
                    is_test=_is_test(path), commit_sha=ref_sha, date=f["last_commit_date"])

        if f["language"] == "kotlin" and path.endswith(".kt"):
            package = package_of(f["content"])
            crumbs = [name] + ([f"package {package}"] if package else [])
            for piece in chunk_kotlin(f["content"]):
                label = f"{piece.kind} {piece.symbol}" if piece.symbol else piece.kind
                chunks.append(Chunk(
                    **base, key=f"{path}#{piece.symbol or piece.kind}@{piece.start_line}",
                    text=piece.text, header=" › ".join(crumbs + [label]),
                    symbol=piece.symbol, kind=piece.kind,
                    start_line=piece.start_line, end_line=piece.end_line,
                ))
        elif f["language"] == "markdown":
            for section in chunk_markdown(f["content"]):
                chunks.append(Chunk(
                    **base, key=f"{path}@{section.start_line}", text=section.text,
                    header=" › ".join([name] + section.path), kind="section",
                    symbol=section.path[-1] if section.path else None,
                    start_line=section.start_line, end_line=section.end_line,
                ))
        else:  # .kts, .sq, .toml: by lines
            for text, start, end in split_lines(f["content"]):
                chunks.append(Chunk(
                    **base, key=f"{path}@{start}", text=text, header=name, kind="lines",
                    start_line=start, end_line=end,
                ))

    for c in chunks:
        c.url = f"https://github.com/{repo.github}/blob/{ref_sha}/{c.path}#L{c.start_line}-L{c.end_line}"
    return chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Split the raw material into chunks")
    parser.add_argument("--repo", help="name in repos.toml (default: all)")
    parser.add_argument("--no-links", action="store_true", help="skip git log -L (faster)")
    args = parser.parse_args()

    for repo in [r for r in load_repos() if args.repo in (None, r.name)]:
        raw = DATA_RAW / repo.name
        manifest = json.loads((raw / "manifest.json").read_text())
        prs, issues = read_jsonl(raw / "prs.jsonl"), read_jsonl(raw / "issues.jsonl")
        commits, files = read_jsonl(raw / "commits.jsonl"), read_jsonl(raw / "files.jsonl")
        history = History(commits, prs)
        print(f"\n🧩 {repo.name}  (extracted from {manifest['ref_sha'][:8]})")

        file_chunks = chunk_files(repo, files, manifest["ref_sha"])
        if not args.no_links:
            link_file_chunks(file_chunks, repo.path, manifest["ref_sha"], history)

        # PRs ↔ issues ↔ commits, in both directions
        prs_closing = {}
        for pr in prs:
            for i in pr["closes_issues"]:
                prs_closing.setdefault(i, set()).add(pr["number"])
        for c in commits:
            for i in c["closes_issues"]:
                if c["pr"]:
                    prs_closing.setdefault(i, set()).add(c["pr"])

        doc_chunks: list[Chunk] = []
        for pr in prs:
            links = {"prs": [], "issues": sorted(set(pr["closes_issues"])),
                     "commits": pr["commit_shas"]}
            doc_chunks += chunk_pr(pr, links)
        for issue in issues:
            links = {"prs": sorted(prs_closing.get(issue["number"], [])), "issues": [], "commits": []}
            doc_chunks += chunk_issue(issue, links)

        chunks = file_chunks + doc_chunks
        ids = [c.id for c in chunks]
        assert len(ids) == len(set(ids)), "duplicate chunk IDs"
        write_jsonl(DATA_CHUNKS / repo.name / "chunks.jsonl", chunks)

        sizes = [len(c.text) for c in chunks]
        code = [c for c in file_chunks if c.type == "code"]
        issues_linked = sum(1 for c in doc_chunks if c.type == 'issue' and c.links['prs'] and c.part == 0)
        print(json.dumps({
            "chunks": len(chunks),
            "by_type": Counter(c.type for c in chunks),
            "code_by_kind": Counter(c.kind for c in code),
            "chars_median": statistics.median(sizes),
            "chars_max": max(sizes),
            "code_with_pr": f"{sum(1 for c in code if c.links['prs'])}/{len(code)}",
            "issues_with_pr": f"{issues_linked}/{len(issues)}",
        }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
