"""Step 6: evaluate. Question sets live in eval/<repo>/ (versioned in git).

- generated.json: questions Opus wrote from the decision records (reviewable).
- manual.json:     hand-written questions + unanswerable traps.

Each question: {id, question, lang, answer_prs, answer_issues, answerable, expected_answer, source, ...}
"""
import json
from pathlib import Path

EVAL_DIR = Path("eval")


def load_questions(repo: str, include_unreviewed: bool = True) -> list[dict]:
    rows = []
    for name in ("generated.json", "manual.json"):
        path = EVAL_DIR / repo / name
        if path.exists():
            rows += json.loads(path.read_text(encoding="utf-8"))
    return [r for r in rows if include_unreviewed or not r.get("drop")]


def save_questions(path: Path, rows: list[dict]) -> None:
    """Readable JSON: one question per object and one field per line (lists inline),
    because these files are reviewed and edited by hand."""
    def obj(row: dict) -> str:
        fields = ",\n".join(f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in row.items())
        return "  {\n" + fields + "\n  }"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[\n" + ",\n".join(obj(r) for r in rows) + "\n]\n", encoding="utf-8")
