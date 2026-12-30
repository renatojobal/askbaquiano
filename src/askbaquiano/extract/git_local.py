"""Commits and files from the local clone, read from `ref` without a checkout."""
import re

from tqdm import tqdm

from askbaquiano.extract import RepoConfig, run
from askbaquiano.secrets import is_secret_path, redact

# ASCII separators that never appear in commit messages
RECORD, FIELD, FILES = "\x1e", "\x1f", "\x1d"

TRAILERS = re.compile(r"(?im)^(co-authored-by|claude-session|signed-off-by):.*\n?")
MERGE_PR = re.compile(r"Merge pull request #(\d+)")
SQUASH_PR = re.compile(r"\(#(\d+)\)\s*$")
CLOSES = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)")

MAX_FILE_BYTES = 200_000
LANGUAGES = {".kt": "kotlin", ".kts": "kotlin", ".md": "markdown",
             ".sq": "sql", ".toml": "toml", ".swift": "swift"}


def resolve_ref(repo: RepoConfig) -> str:
    return run(["git", "rev-parse", repo.ref], cwd=repo.path).strip()


def extract_commits(repo: RepoConfig, prs: list[dict]) -> tuple[list[dict], int]:
    # sha → PR, using GitHub's data (the most reliable source)
    sha_to_pr = {}
    for pr in prs:
        for sha in pr["commit_shas"]:
            sha_to_pr[sha] = pr["number"]
        if pr["merge_commit"]:
            sha_to_pr[pr["merge_commit"]] = pr["number"]

    fmt = f"{RECORD}%H{FIELD}%P{FIELD}%an{FIELD}%aI{FIELD}%s{FIELD}%b{FILES}"
    out = run(["git", "log", repo.ref, f"--format={fmt}", "--name-only"], cwd=repo.path)

    commits, redactions = [], 0
    for record in out.split(RECORD)[1:]:
        meta, _, files_part = record.partition(FILES)
        sha, parents, author, date, subject, body = meta.split(FIELD)
        body, n = redact(TRAILERS.sub("", body).strip())
        redactions += n
        files = [f for f in files_part.split("\n")
                 if f.strip() and not is_secret_path(f)]

        pr = sha_to_pr.get(sha)
        if pr is None:   # fallback: the number is in the message
            match = MERGE_PR.search(subject) or SQUASH_PR.search(subject)
            pr = int(match.group(1)) if match else None

        commits.append({
            "repo": repo.name,
            "sha": sha,
            "parents": parents.split(),
            "is_merge": len(parents.split()) > 1,
            "author": author,
            "date": date,
            "subject": subject,
            "body": body,
            "files": files,
            "pr": pr,
            "closes_issues": sorted({int(n) for n in CLOSES.findall(f"{subject}\n{body}")}),
        })
    return commits, redactions


def _last_commit(repo: RepoConfig, path: str) -> tuple[str, str]:
    out = run(["git", "log", "-1", f"--format=%H{FIELD}%aI", repo.ref, "--", path],
              cwd=repo.path).strip()
    sha, date = out.split(FIELD)
    return sha, date


def extract_files(repo: RepoConfig) -> tuple[list[dict], int, dict]:
    """Code and docs as they are at `ref`."""
    listing = run(["git", "ls-tree", "-r", "-l", repo.ref], cwd=repo.path)
    candidates, skipped = [], {"secret": 0, "too_big": 0}
    for line in listing.splitlines():
        meta, path = line.split("\t", 1)
        _mode, kind, _blob, size = meta.split()
        if kind != "blob" or not repo.wants(path):
            continue
        if is_secret_path(path):
            skipped["secret"] += 1
        elif int(size) > MAX_FILE_BYTES:
            skipped["too_big"] += 1
        else:
            candidates.append(path)

    files, redactions = [], 0
    for path in tqdm(candidates, desc="Files"):
        content = run(["git", "show", f"{repo.ref}:{path}"], cwd=repo.path)
        content, n = redact(content)
        redactions += n
        sha, date = _last_commit(repo, path)
        ext = "." + path.rsplit(".", 1)[-1] if "." in path else ""
        files.append({
            "repo": repo.name,
            "path": path,
            "type": "doc" if ext == ".md" else "code",
            "language": LANGUAGES.get(ext, "text"),
            "last_commit_sha": sha,
            "last_commit_date": date,
            "lines": content.count("\n") + 1,
            "content": content,
        })
    return files, redactions, skipped
