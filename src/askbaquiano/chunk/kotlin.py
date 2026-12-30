"""Kotlin → chunks per class / function, using the tree-sitter AST.

Rules:
- A class that fits in MAX_CHARS is a single chunk (it reads better whole).
- A large class is split: each large function or nested class is its own
  chunk; consecutive small members (properties, init, short functions)
  are grouped. The class signature goes with the first group.
- Every chunk is a CONTIGUOUS slice of the file: that way start_line/end_line
  are real and work for `git log -L` and for linking to GitHub.
- Comments right above a declaration travel with it (that is usually where
  the "why" lives).
- Whatever still does not fit is split by lines.
"""
from dataclasses import dataclass

from tree_sitter import Node, Parser
from tree_sitter_language_pack import get_language

from askbaquiano.chunk import MAX_CHARS, split_lines

_parser = Parser(get_language("kotlin"))

CONTAINERS = {"class_declaration", "object_declaration", "companion_object"}
COMMENTS = {"line_comment", "multiline_comment"}
SKIP_TOP_LEVEL = {"package_header", "import_list", "shebang_line"}
OWN_CHUNK_CHARS = MAX_CHARS // 4    # a member over ~1,000 chars goes on its own


@dataclass
class Piece:
    """A finalized slice of code, before it becomes a Chunk."""
    text: str
    start_line: int
    end_line: int
    symbol: str | None
    kind: str


def _kind(node: Node) -> str:
    if node.type == "function_declaration":
        return "function"
    if node.type == "property_declaration":
        return "property"
    if node.type in ("object_declaration", "companion_object"):
        return "object"
    if node.type != "class_declaration":
        return "top-level"
    keywords = {child.type for child in node.children}
    if "interface" in keywords:
        return "interface"
    if "enum" in keywords:
        return "enum"
    return "class"


def _name(node: Node) -> str | None:
    if node.type == "companion_object":
        named = next((c for c in node.children if c.type == "type_identifier"), None)
        return named.text.decode() if named else "Companion"
    if node.type == "property_declaration":
        node = next((c for c in node.children if c.type == "variable_declaration"), node)
    for child in node.children:
        if child.type in ("type_identifier", "simple_identifier"):
            return child.text.decode()
    return None


def _body(node: Node) -> Node | None:
    return next((c for c in node.children if c.type in ("class_body", "enum_class_body")), None)


def _with_comments(nodes: list[Node]) -> list[tuple[Node, Node]]:
    """Pairs each node with the first comment attached right above it."""
    pairs, pending = [], None
    for node in nodes:
        if node.type in COMMENTS:
            pending = pending or node
            continue
        pairs.append((pending or node, node))
        pending = None
    return pairs


def _line(node: Node) -> int:
    return node.start_point.row + 1


def _split_big(text: str, start_line: int, symbol: str | None, kind: str) -> list[Piece]:
    if len(text) <= MAX_CHARS:
        return [Piece(text, start_line, start_line + text.count("\n"), symbol, kind)]
    return [Piece(t, s, e, symbol, kind) for t, s, e in split_lines(text, start_line)]


class _Group:
    """Accumulates consecutive small members as a single contiguous slice."""

    def __init__(self, source: bytes, symbol: str | None, kind: str, out: list[Piece]):
        self.source, self.symbol, self.kind, self.out = source, symbol, kind, out
        self.start: tuple[int, int] | None = None   # (byte, line)
        self.end_byte = 0

    def add(self, first: Node, node: Node) -> None:
        if self.start and node.end_byte - self.start[0] > MAX_CHARS:
            self.flush()
        if self.start is None:
            self.start = (first.start_byte, _line(first))
        self.end_byte = node.end_byte

    def open_at(self, byte: int, line: int, end_byte: int) -> None:
        self.start, self.end_byte = (byte, line), end_byte

    def flush(self) -> None:
        if self.start:
            text = self.source[self.start[0]:self.end_byte].decode()
            if text.strip():
                self.out.extend(_split_big(text, self.start[1], self.symbol, self.kind))
        self.start = None


def _container(source: bytes, start: Node, node: Node, prefix: str | None) -> list[Piece]:
    name = _name(node)
    symbol = f"{prefix}.{name}" if prefix else name
    kind = _kind(node)
    text = source[start.start_byte:node.end_byte].decode()
    if len(text) <= MAX_CHARS:
        return [Piece(text, _line(start), node.end_point.row + 1, symbol, kind)]

    body = _body(node)
    if body is None:
        return _split_big(text, _line(start), symbol, kind)

    pieces: list[Piece] = []
    group = _Group(source, symbol, kind, pieces)
    group.open_at(start.start_byte, _line(start), body.start_byte + 1)  # signature + "{"

    for member_start, member in _with_comments(body.named_children):
        size = member.end_byte - member_start.start_byte
        if member.type in CONTAINERS and (size > OWN_CHUNK_CHARS or member.type != "companion_object"):
            group.flush()
            pieces.extend(_container(source, member_start, member, symbol))
        elif member.type == "function_declaration" and size > OWN_CHUNK_CHARS:
            group.flush()
            fn_text = source[member_start.start_byte:member.end_byte].decode()
            pieces.extend(_split_big(fn_text, _line(member_start), f"{symbol}.{_name(member)}", "function"))
        else:
            group.add(member_start, member)
    group.flush()
    return pieces


def chunk_kotlin(source_text: str) -> list[Piece]:
    source = source_text.encode()
    tree = _parser.parse(source)
    pieces: list[Piece] = []
    loose = _Group(source, None, "top-level", pieces)   # small loose declarations

    nodes = [n for n in tree.root_node.named_children if n.type not in SKIP_TOP_LEVEL]
    for start, node in _with_comments(nodes):
        size = node.end_byte - start.start_byte
        if node.type in CONTAINERS:
            loose.flush()
            pieces.extend(_container(source, start, node, None))
        elif node.type == "function_declaration" and size > MAX_CHARS // 8:
            loose.flush()
            text = source[start.start_byte:node.end_byte].decode()
            pieces.extend(_split_big(text, _line(start), _name(node), "function"))
        else:
            loose.add(start, node)
    loose.flush()

    if not pieces:  # file with no declarations (only imports, ...)
        pieces = [Piece(t, s, e, None, "lines") for t, s, e in split_lines(source_text)]
    return pieces


def package_of(source_text: str) -> str | None:
    tree = _parser.parse(source_text.encode())
    header = next((c for c in tree.root_node.children if c.type == "package_header"), None)
    if header is None:
        return None
    ident = next((c for c in header.children if c.type == "identifier"), None)
    return ident.text.decode() if ident else None
