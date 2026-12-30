"""PRs and issues → chunks. The description is split by headings (it is Markdown);
the discussion (comments and reviews) goes in separate chunks, in date order."""
from askbaquiano.chunk import MAX_CHARS, Chunk, split_lines
from askbaquiano.chunk.markdown import chunk_markdown

MAX_LINE = 1_000    # longer lines are pasted logs and stack traces: noise, not reasons


def _trim(text: str | None) -> str:
    return "\n".join(
        line if len(line) <= MAX_LINE else f"{line[:MAX_LINE]} … [{len(line) - MAX_LINE:,} chars cut]"
        for line in (text or "").split("\n"))


def _description_chunks(base: dict, title_line: str, body: str) -> list[Chunk]:
    chunks = []
    for section in chunk_markdown(_trim(body)) or []:
        heading = " › ".join(section.path)
        chunks.append(Chunk(
            **base, part=len(chunks),
            header=f"{title_line} › {heading}" if heading else title_line,
            text=f"{title_line}\n\n{section.text}",
        ))
    if not chunks:  # no description: at least the title
        chunks.append(Chunk(**base, part=0, header=title_line, text=title_line))
    return chunks


def _discussion_chunks(base: dict, title_line: str, entries: list[dict], first_part: int) -> list[Chunk]:
    entries = sorted(entries, key=lambda e: e.get("date") or "")
    blocks = [f"[{e['date'][:10] if e.get('date') else '?'} · {e['author']}{e['label']}]\n{_trim(e['body'])}"
              for e in entries]
    text = "\n\n".join(blocks)
    if not text.strip():
        return []
    chunks = []
    for window, _, _ in split_lines(text, max_chars=MAX_CHARS - len(title_line) - 20):
        # " › discusión" / " — discusión" stay in Spanish: kept for compatibility
        # with existing indexed data (chunk text and headers are already embedded)
        chunks.append(Chunk(
            **{**base, "kind": "discussion"}, part=first_part + len(chunks),
            header=f"{title_line} › discusión",
            text=f"{title_line} — discusión\n\n{window}",
        ))
    return chunks


def chunk_pr(pr: dict, history_links: dict) -> list[Chunk]:
    title_line = f"PR #{pr['number']}: {pr['title']}"
    base = dict(
        repo=pr["repo"], type="pr", key=f"pr-{pr['number']}", kind="description",
        date=pr["merged_at"] or pr["created_at"], url=pr["url"],
        commit_sha=pr["merge_commit"], links=history_links,
    )
    chunks = _description_chunks(base, title_line, pr["body"])
    # " · en {path}:{line}" stays in Spanish: kept for compatibility with existing indexed data
    entries = (
        [{"date": c["created_at"], "author": c["author"], "label": "", "body": c["body"]}
         for c in pr["comments"]]
        + [{"date": r["submitted_at"], "author": r["author"],
            "label": f" · review {r['state'].lower()}", "body": r["body"]} for r in pr["reviews"]]
        + [{"date": c["created_at"], "author": c["author"],
            "label": f" · en {c['path']}:{c['line']}", "body": c["body"]}
           for c in pr["review_comments"]]
    )
    return chunks + _discussion_chunks(base, title_line, entries, len(chunks))


def chunk_issue(issue: dict, history_links: dict) -> list[Chunk]:
    title_line = f"Issue #{issue['number']}: {issue['title']}"
    base = dict(
        repo=issue["repo"], type="issue", key=f"issue-{issue['number']}", kind="description",
        date=issue["created_at"], url=issue["url"], links=history_links,
    )
    chunks = _description_chunks(base, title_line, issue["body"])
    entries = [{"date": c["created_at"], "author": c["author"], "label": "", "body": c["body"]}
               for c in issue["comments"]]
    return chunks + _discussion_chunks(base, title_line, entries, len(chunks))
