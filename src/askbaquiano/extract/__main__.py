"""Usage: uv run python -m askbaquiano.extract [--repo sqldelight]"""
import argparse
import json
from datetime import UTC, datetime

from askbaquiano.extract import DATA_RAW, load_repos, write_jsonl
from askbaquiano.extract.git_local import extract_commits, extract_files, resolve_ref
from askbaquiano.extract.github import extract_diffs, extract_issues, extract_prs


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract PRs, issues, diffs, commits and files")
    parser.add_argument("--repo", help="name in repos.toml (default: all)")
    args = parser.parse_args()

    repos = [r for r in load_repos() if args.repo in (None, r.name)]
    if not repos:
        raise SystemExit(f"No repo named {args.repo!r} in repos.toml")

    for repo in repos:
        out = DATA_RAW / repo.name
        ref_sha = resolve_ref(repo)
        print(f"\n📦 {repo.name}  ({repo.ref} = {ref_sha[:8]})")

        prs, r_prs = extract_prs(repo)
        issues, r_issues = extract_issues(repo, prs)
        diffs, r_diffs = extract_diffs(repo, prs)
        commits, r_commits = extract_commits(repo, prs)
        files, r_files, skipped = extract_files(repo)

        write_jsonl(out / "prs.jsonl", prs)
        write_jsonl(out / "issues.jsonl", issues)
        write_jsonl(out / "diffs.jsonl", diffs)
        write_jsonl(out / "commits.jsonl", commits)
        write_jsonl(out / "files.jsonl", files)

        manifest = {
            "repo": repo.name,
            "github": repo.github,
            "ref": repo.ref,
            "ref_sha": ref_sha,
            "extracted_at": datetime.now(UTC).isoformat(),
            "counts": {
                "prs": len(prs),
                "issues": len(issues),
                "diffs_with_error": sum(1 for d in diffs if "error" in d),
                "diff_files": sum(len(d["files"]) for d in diffs),
                "diff_files_omitted": sum(len(d["omitted"]) for d in diffs),
                "commits": len(commits),
                "commits_with_pr": sum(1 for c in commits if c["pr"]),
                "code_files": sum(1 for f in files if f["type"] == "code"),
                "doc_files": sum(1 for f in files if f["type"] == "doc"),
                "files_skipped": skipped,
            },
            "redactions": {"prs": r_prs, "issues": r_issues, "diffs": r_diffs,
                           "commits": r_commits, "files": r_files},
        }
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
        print(json.dumps(manifest["counts"], indent=2))
        print("🔒 secrets redacted:", manifest["redactions"])


if __name__ == "__main__":
    main()

