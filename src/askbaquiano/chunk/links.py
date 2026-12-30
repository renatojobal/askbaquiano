"""Code ↔ history links: which commits, PRs and issues touched these lines.

`git log -L start,end:path` follows those lines back through history,
even across refactors. That way a chunk from today reaches the PR where it was
decided, even if someone reformatted it later.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tqdm import tqdm

from askbaquiano.chunk import Chunk
from askbaquiano.extract import run


class History:
    def __init__(self, commits: list[dict], prs: list[dict]):
        self.commit_pr = {c["sha"]: c["pr"] for c in commits if c["pr"]}
        self.commit_issues = {c["sha"]: c["closes_issues"] for c in commits}
        self.commit_date = {c["sha"]: c["date"] for c in commits}
        self.pr_issues = {p["number"]: p["closes_issues"] for p in prs}

    def links_for_commits(self, shas: list[str]) -> dict:
        prs = sorted({self.commit_pr[s] for s in shas if s in self.commit_pr})
        issues = {i for s in shas for i in self.commit_issues.get(s, [])}
        issues |= {i for pr in prs for i in self.pr_issues.get(pr, [])}
        return {"prs": prs, "issues": sorted(issues), "commits": shas}

    def latest_date(self, shas: list[str]) -> str | None:
        dates = [self.commit_date[s] for s in shas if s in self.commit_date]
        return max(dates) if dates else None


def _commits_touching(repo_path: Path, ref: str, chunk: Chunk) -> list[str]:
    out = run(["git", "log", ref, "--no-patch", "--format=%H",
               "-L", f"{chunk.start_line},{chunk.end_line}:{chunk.path}"], cwd=repo_path)
    return [line for line in out.split("\n") if line]


def link_file_chunks(chunks: list[Chunk], repo_path: Path, ref: str, history: History) -> None:
    """Fills in links and date for code/doc chunks (in parallel: ~70 ms per chunk)."""
    def work(chunk: Chunk):
        shas = _commits_touching(repo_path, ref, chunk)
        chunk.links = history.links_for_commits(shas)
        chunk.date = history.latest_date(shas) or chunk.date

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(tqdm(pool.map(work, chunks), total=len(chunks), desc="git log -L"))
