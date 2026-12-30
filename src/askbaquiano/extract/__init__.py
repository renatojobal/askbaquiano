
"""Step 2: extract the raw material (PRs, issues, diffs, commits, files)."""
import json
import subprocess
import tomllib
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

DATA_RAW = Path("data/raw")


@dataclass
class RepoConfig:
    name: str
    github: str                 # "owner/repo"
    path: Path                  # local clone
    ref: str = "origin/main"
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    # Large repos: keep only the most recent merged PRs, skip bots, and fetch only the
    # issues those PRs close. Unset = every PR and issue (fine for small repos).
    max_prs: int | None = None
    skip_authors: list[str] = field(default_factory=list)
    issues: str = "all"         # "all" | "linked"
    examples: list[str] = field(default_factory=list)   # questions the chat page offers to try

    def wants(self, path: str) -> bool:
        if any(fnmatch(path, p) for p in self.exclude):
            return False
        return any(fnmatch(path, p) for p in self.include)

    def is_excluded(self, path: str) -> bool:
        return any(fnmatch(path, p) for p in self.exclude)


def load_repos(config_file: Path = Path("repos.toml")) -> list[RepoConfig]:
    data = tomllib.loads(config_file.read_text())
    return [
        RepoConfig(**{**repo, "path": Path(repo["path"]).expanduser()})
        for repo in data["repo"]
    ]


def run(cmd: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])}… failed: {result.stderr.strip()}")
    return result.stdout


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
