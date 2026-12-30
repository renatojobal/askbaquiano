"""Markdown → chunks by heading, with the heading path as context."""
import re
from dataclasses import dataclass

from askbaquiano.chunk import MAX_CHARS, MIN_CHARS, split_lines

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass
class Section:
    path: list[str]        # ["README", "Setup", "iOS"]
    text: str
    start_line: int
    end_line: int


def _sections(text: str) -> list[Section]:
    """Cuts at every heading, ignoring '#' inside code blocks."""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    buffer: list[str] = []
    start, in_fence = 1, False

    def flush(end_line: int):
        body = "\n".join(buffer)
        if body.strip():
            sections.append(Section([t for _, t in stack], body, start, end_line))

    for line_no, line in enumerate(text.split("\n"), start=1):
        if FENCE.match(line):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if match:
            flush(line_no - 1)
            level, title = len(match.group(1)), match.group(2)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            buffer, start = [line], line_no
        else:
            buffer.append(line)
    flush(start + len(buffer) - 1)
    return sections


def chunk_markdown(text: str) -> list[Section]:
    """Sections merged up to MAX_CHARS; huge ones are split by lines."""
    merged: list[Section] = []
    for section in _sections(text):
        last = merged[-1] if merged else None
        if last and len(last.text) < MIN_CHARS and len(last.text) + len(section.text) <= MAX_CHARS:
            last.text += "\n" + section.text
            last.end_line = section.end_line
        else:
            merged.append(section)

    result: list[Section] = []
    for section in merged:
        if len(section.text) <= MAX_CHARS:
            result.append(section)
            continue
        for part, s, e in split_lines(section.text, section.start_line):
            result.append(Section(section.path, part, s, e))
    return result
