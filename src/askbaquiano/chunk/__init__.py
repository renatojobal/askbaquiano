"""Step 3: split the raw material into chunks with metadata and links."""
import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

DATA_CHUNKS = Path("data/chunks")

MAX_CHARS = 4_000     # ~1,000 tokens: fits easily in Voyage and in the Cohere rerank
MIN_CHARS = 400       # smaller sections are merged with the next one

# Fixed namespace: the same chunk always gets the same UUID
_NAMESPACE = uuid.UUID("6f2a4c1e-9b7d-4e1a-8c3f-2d5b7a9e0f11")


@dataclass
class Chunk:
    repo: str
    type: str                     # code | doc | pr | issue
    key: str                      # stable identity: path+symbol, "pr-12", ...
    text: str
    header: str                   # readable breadcrumbs: "Repo.kt › class Repo › fun get"
    path: str | None = None
    symbol: str | None = None     # "Repo.get"
    kind: str | None = None       # class | interface | object | function | section | ...
    language: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    is_test: bool = False
    commit_sha: str | None = None
    date: str | None = None
    url: str | None = None
    part: int = 0
    links: dict = field(default_factory=lambda: {"prs": [], "issues": [], "commits": []})

    @property
    def id(self) -> str:
        return str(uuid.uuid5(_NAMESPACE, f"{self.repo}:{self.type}:{self.key}:{self.part}"))

    def to_dict(self) -> dict:
        return {"id": self.id, **asdict(self)}


def split_lines(text: str, first_line: int = 1, max_chars: int = MAX_CHARS) -> list[tuple[str, int, int]]:
    """Last resort: windows of whole lines of up to max_chars.

    Returns (text, start_line, end_line), 1-based.
    """
    windows, buffer, start = [], [], first_line
    size = 0
    lines = []
    for offset, line in enumerate(text.split("\n")):
        # A single line longer than a window (a pasted stack trace) is cut into pieces
        # that share its line number, so no window can exceed max_chars
        lines += [(offset, line[i:i + max_chars]) for i in range(0, max(len(line), 1), max_chars)]
    for offset, line in lines:
        line_no = first_line + offset
        if buffer and size + len(line) + 1 > max_chars:
            windows.append(("\n".join(buffer), start, line_no - 1))
            buffer, size, start = [], 0, line_no
        buffer.append(line)
        size += len(line) + 1
    if buffer and "".join(buffer).strip():
        windows.append(("\n".join(buffer), start, start + len(buffer) - 1))
    return windows


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def write_jsonl(path: Path, chunks: list[Chunk]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
