"""Chunks are contiguous slices of their source, so `git log -L` on their lines is meaningful."""
from askbaquiano.chunk import MAX_CHARS, split_lines
from askbaquiano.chunk.github_docs import MAX_LINE, _trim
from askbaquiano.chunk.kotlin import chunk_kotlin
from askbaquiano.chunk.markdown import chunk_markdown

KOTLIN = """package com.example.cache

import java.util.Locale

/** Keeps recently used thumbnails in memory. */
class ThumbnailCache(private val store: Store) {
    init {
        require(store.isOpen)
    }

    // Evict before inserting so the size limit always holds
    fun put(key: String) {
        evict()
        store.save(key)
    }

    private fun evict() = Unit
}

fun Locale.isRtl(): Boolean = language in setOf("ar", "he")
"""


def test_split_lines_respects_the_limit_and_numbers_lines():
    text = "\n".join(f"line {i}" for i in range(1, 2001))
    windows = split_lines(text, first_line=10, max_chars=500)
    assert all(len(w) <= 500 for w, _, _ in windows)
    assert windows[0][1] == 10
    assert windows[-1][2] == 10 + 2000 - 1


def test_split_lines_cuts_a_single_huge_line():
    windows = split_lines("x" * 12_000, max_chars=4_000)
    assert len(windows) == 3 and all(len(w) <= 4_000 for w, _, _ in windows)


def test_kotlin_chunks_are_exact_slices_of_the_file():
    lines = KOTLIN.split("\n")
    pieces = chunk_kotlin(KOTLIN)
    assert pieces
    for p in pieces:
        assert p.text == "\n".join(lines[p.start_line - 1:p.end_line]), p.symbol
        assert len(p.text) <= MAX_CHARS


def test_kotlin_keeps_comments_with_their_declaration_and_skips_imports():
    pieces = chunk_kotlin(KOTLIN)
    cache = next(p for p in pieces if p.symbol == "ThumbnailCache")
    assert cache.text.startswith("/** Keeps recently used thumbnails")
    assert "Evict before inserting" in cache.text
    assert all("import java.util" not in p.text for p in pieces)
    # Small top-level declarations are grouped into one "top-level" piece, not one chunk each
    top = next(p for p in pieces if p.kind == "top-level")
    assert "fun Locale.isRtl()" in top.text


def test_markdown_sections_carry_their_heading_path():
    md = "# Guide\n\nIntro " + "a" * 500 + "\n\n## Setup\n\n" + "b" * 500 + "\n\n### iOS\n\n" + "c" * 500
    sections = chunk_markdown(md)
    assert [s.path for s in sections][-1] == ["Guide", "Setup", "iOS"]


def test_pasted_stack_traces_are_trimmed():
    out = _trim("why we did it\n" + "Caused by: " + "z" * 30_000)
    first, second = out.split("\n")
    assert first == "why we did it"
    assert len(second) < MAX_LINE + 40 and "chars cut" in second
