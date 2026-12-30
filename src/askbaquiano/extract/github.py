"""PRs, issues and diffs from GitHub with the `gh` CLI."""
import json
import re

from tqdm import tqdm

from askbaquiano.extract import RepoConfig, run
from askbaquiano.secrets import is_secret_path, redact

PR_FIELDS = (
    "number,title,body,state,url,author,createdAt,mergedAt,closedAt,"
    "baseRefName,headRefName,labels,closingIssuesReferences,commits,"
    "mergeCommit,files,comments,reviews"
)
ISSUE_FIELDS = (
    "number,title,body,state,stateReason,url,author,createdAt,closedAt,labels,comments"
)

SKIP_DIFF_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico", ".ttf", ".otf",
    ".wav", ".mp3", ".mp4", ".jar", ".aar", ".so", ".a", ".zip", ".pdf", ".lock",
}
MAX_PATCH_CHARS = 12_000        # per file: a huge diff explains nothing more


class Redactor:
    """Redacts secrets and keeps count for the final summary."""

    def __init__(self):
        self.count = 0

    def __call__(self, text: str | None) -> str:
        clean, n = redact(text)
        self.count += n
        return clean


def _gh(args: list[str]):
    return json.loads(run(["gh", *args]))


def _login(author: dict | None) -> str | None:
    return (author or {}).get("login")


def _comments(raw: list[dict], clean: Redactor) -> list[dict]:
    return [
        {"author": _login(c.get("author")), "created_at": c.get("createdAt"),
         "body": clean(c.get("body"))}
        for c in raw
        if (c.get("body") or "").strip()
    ]


def _review_comments(repo: RepoConfig, number: int, clean: Redactor) -> list[dict]:
    """Inline review comments (gh pr view does not return them)."""
    pages = _gh(["api", "--paginate", "--slurp",
                 f"repos/{repo.github}/pulls/{number}/comments"])
    return [
        {"author": _login(c.get("user")), "created_at": c.get("created_at"),
         "path": c.get("path"), "line": c.get("line") or c.get("original_line"),
         "diff_hunk": clean(c.get("diff_hunk")), "body": clean(c.get("body"))}
        for page in pages for c in page
    ]


def _is_bot(author: dict | None, skip: list[str]) -> bool:
    login = _login(author) or ""
    return bool((author or {}).get("is_bot")) or login in skip or login.endswith("[bot]")


def _pr_numbers(repo: RepoConfig) -> list[int]:
    if repo.max_prs is None:
        return [p["number"] for p in _gh(
            ["pr", "list", "--repo", repo.github, "--state", "all",
             "--limit", "1000", "--json", "number"])]
    # Capped: the newest merged PRs written by people (bots carry no "why")
    listed = _gh(["pr", "list", "--repo", repo.github, "--state", "merged",
                  "--limit", str(repo.max_prs * 4), "--json", "number,author,mergedAt"])
    human = [p for p in listed if not _is_bot(p.get("author"), repo.skip_authors)]
    human.sort(key=lambda p: p["mergedAt"], reverse=True)
    return [p["number"] for p in human[:repo.max_prs]]


def extract_prs(repo: RepoConfig) -> tuple[list[dict], int]:
    clean = Redactor()
    # The list only fetches numbers: asking for every PR's commits/files at once
    # exceeds the node limit of GitHub's GraphQL API.
    numbers = _pr_numbers(repo)

    prs = []
    for number in tqdm(sorted(numbers), desc="PRs"):
        p = _gh(["pr", "view", str(number), "--repo", repo.github, "--json", PR_FIELDS])
        prs.append({
            "repo": repo.name,
            "number": p["number"],
            "url": p["url"],
            "title": clean(p["title"]),
            "body": clean(p["body"]),
            "state": p["state"],
            "author": _login(p.get("author")),
            "created_at": p["createdAt"],
            "merged_at": p.get("mergedAt"),
            "closed_at": p.get("closedAt"),
            "base": p["baseRefName"],
            "head": p["headRefName"],
            "labels": [label["name"] for label in p.get("labels", [])],
            "closes_issues": [i["number"] for i in p.get("closingIssuesReferences", [])],
            "commit_shas": [c["oid"] for c in p.get("commits", [])],
            "merge_commit": (p.get("mergeCommit") or {}).get("oid"),
            "files": [f["path"] for f in p.get("files", [])
                      if not is_secret_path(f["path"])],
            "comments": _comments(p.get("comments", []), clean),
            "reviews": [
                {"author": _login(r.get("author")), "state": r.get("state"),
                 "submitted_at": r.get("submittedAt"), "body": clean(r.get("body"))}
                for r in p.get("reviews", []) if (r.get("body") or "").strip()
            ],
            "review_comments": _review_comments(repo, number, clean),
        })
    return prs, clean.count


def extract_issues(repo: RepoConfig, prs: list[dict] | None = None) -> tuple[list[dict], int]:
    clean = Redactor()
    if repo.issues == "linked":
        # Only the issues the selected PRs close: the rest has no decision to explain
        wanted = sorted({n for pr in prs or [] for n in pr["closes_issues"]})
        raw = []
        for n in tqdm(wanted, desc="issues"):
            try:
                raw.append(_gh(["issue", "view", str(n), "--repo", repo.github, "--json", ISSUE_FIELDS]))
            except RuntimeError:
                pass    # a closing reference to another repo, or a deleted issue
    else:
        raw = _gh(["issue", "list", "--repo", repo.github, "--state", "all",
                   "--limit", "1000", "--json", ISSUE_FIELDS])
    issues = [
        {
            "repo": repo.name,
            "number": i["number"],
            "url": i["url"],
            "title": clean(i["title"]),
            "body": clean(i["body"]),
            "state": i["state"],
            "state_reason": i.get("stateReason"),
            "author": _login(i.get("author")),
            "created_at": i["createdAt"],
            "closed_at": i.get("closedAt"),
            "labels": [label["name"] for label in i.get("labels", [])],
            "comments": _comments(i.get("comments", []), clean),
        }
        for i in raw
    ]
    return sorted(issues, key=lambda i: i["number"]), clean.count


def _split_diff(diff: str) -> list[tuple[str, str]]:
    """Splits a unified diff into (path, patch) per file."""
    files = []
    for block in re.split(r"(?m)^diff --git ", diff):
        if not block.strip():
            continue
        header = block.split("\n", 1)[0]
        match = re.match(r"a/(.+?) b/(.+)$", header)
        path = match.group(2) if match else header
        files.append((path, "diff --git " + block))
    return files


def _omit_reason(repo: RepoConfig, path: str, patch: str) -> str | None:
    if is_secret_path(path):
        return "secret"
    if repo.is_excluded(path):
        return "excluded"
    if any(path.lower().endswith(ext) for ext in SKIP_DIFF_EXTENSIONS):
        return "binary"
    if "\nBinary files " in patch or "GIT binary patch" in patch:
        return "binary"
    return None


def extract_diffs(repo: RepoConfig, prs: list[dict]) -> tuple[list[dict], int]:
    clean = Redactor()
    rows = []
    for pr in tqdm(prs, desc="Diffs"):
        row = {"repo": repo.name, "pr": pr["number"], "files": [], "omitted": []}
        try:
            diff = run(["gh", "pr", "diff", str(pr["number"]), "--repo", repo.github])
        except RuntimeError as e:          # e.g. PRs too large for the API
            row["error"] = str(e)
            rows.append(row)
            continue
        for path, patch in _split_diff(diff):
            reason = _omit_reason(repo, path, patch)
            if reason:
                row["omitted"].append({"path": path, "reason": reason})
                continue
            truncated = len(patch) > MAX_PATCH_CHARS
            row["files"].append({
                "path": path,
                "patch": clean(patch[:MAX_PATCH_CHARS]),
                "truncated": truncated,
            })
        rows.append(row)
    return rows, clean.count
