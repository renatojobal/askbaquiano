"""Generates landing.html (the page source) for the ren-design build.

Diagrams are written as static SVG so the page works without JavaScript; pulses use SMIL and are
hidden under prefers-reduced-motion. Build:
  python3 docs/design/src/gen_landing.py
  python3 ~/.claude/skills/ren-design/scripts/design_tools.py build docs/design/src/landing.html site/index.html
"""
from html import escape as esc
from pathlib import Path

HERE = Path(__file__).parent
REPO_URL = "https://github.com/renatojobal/askbaquiano"
PR = "https://github.com/sqldelight/sqldelight/pull/"

ICON = {
    "github": '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/></svg>',
    "arrow": '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>',
}


def node(x, y, title, sub, w=112, hot=False):
    return (f'<rect class="m-node{" hot" if hot else ""}" x="{x}" y="{y}" width="{w}" height="46" rx="3"/>'
            f'<text class="m-t" x="{x + 12}" y="{y + 20}">{title}</text>'
            f'<text class="m-s" x="{x + 12}" y="{y + 35}">{sub}</text>')


def pulses(uid, paths, slow=(1, 2, 3, 4)):
    return "".join(
        f'<circle class="m-pulse" r="3"><animateMotion dur="{1.6 if i in slow else 1.2}s" '
        f'begin="{(i * 0.35) % 2.4:.2f}s" repeatCount="indefinite"><mpath href="#{uid}{i}"/></animateMotion></circle>'
        for i in paths)


def edges(uid, paths, dashed=()):
    return "".join(f'<path id="{uid}{i}" class="m-edge{" q" if i in dashed else ""}" d="{d}"/>' for i, d in paths.items())


def ring(cx, cy):
    return (f'<circle class="m-ring" cx="{cx}" cy="{cy}" r="34"><animate attributeName="r" values="28;44;28" dur="3.2s" '
            f'repeatCount="indefinite"/><animate attributeName="opacity" values=".55;0;.55" dur="3.2s" repeatCount="indefinite"/></circle>')


def map_horizontal():
    p = {1: "M132 73H168", 2: "M280 73H316", 3: "M428 73H464", 4: "M520 96V160",
         5: "M464 186H330V280", 6: "M132 303H168", 7: "M280 303H316", 8: "M428 303H464", 9: "M576 303H598"}
    return f'''<svg class="map h" viewBox="0 0 660 360" role="img" aria-label="System map. Ingest, once: repository, chunk, enrich, index, into Postgres with Qdrant and Elasticsearch. Question, every time: search, rerank, Claude, cited answer, reading from the stores.">
<text class="m-lane" x="20" y="34">INGEST · ONCE</text><text class="m-lane" x="20" y="264">QUESTION · EVERY TIME</text>
{edges("h", p, dashed=(5,))}
{node(20, 50, "REPO", "PRs · issues")}{node(168, 50, "CHUNK", "tree-sitter")}{node(316, 50, "ENRICH", "Sonnet · Opus")}{node(464, 50, "INDEX", "voyage-code-4")}
<rect class="m-store" x="464" y="162" width="176" height="50" rx="3"/><text class="m-t" x="478" y="183">POSTGRES</text><text class="m-s" x="478" y="199">+ Qdrant · Elasticsearch</text>
{ring(552, 187)}
{node(20, 280, "QUESTION", "why …?")}{node(168, 280, "SEARCH", "vector + BM25", hot=True)}{node(316, 280, "RERANK", "Cohere 40→10", hot=True)}{node(464, 280, "CLAUDE", "Opus · cites [n]", hot=True)}
<text class="m-s" x="604" y="300">cited</text><text class="m-s" x="604" y="313">answer</text>
{pulses("h", p)}
</svg>'''


def map_vertical():
    x, w = 96, 176
    ys = [36, 100, 164, 228]
    p = {1: f"M{x + w / 2} 82V100", 2: f"M{x + w / 2} 146V164", 3: f"M{x + w / 2} 210V228",
         4: f"M{x + w / 2} 274V296", 5: f"M{x + w / 2} 346V384", 6: "M80 407H96",
         7: f"M{x + w / 2} 430V448", 8: f"M{x + w / 2} 494V512", 9: f"M{x + w / 2} 558V580"}
    ing = "".join(node(x, y, t, s, w) for y, (t, s) in zip(ys, [("REPO", "PRs · issues"), ("CHUNK", "tree-sitter"), ("ENRICH", "Sonnet · Opus"), ("INDEX", "voyage-code-4")]))
    q = "".join(node(x, y, t, s, w, hot=True) for y, (t, s) in zip([384, 448, 512], [("SEARCH", "vector + BM25"), ("RERANK", "Cohere 40→10"), ("CLAUDE", "Opus · cites [n]")]))
    return f'''<svg class="map v" viewBox="0 0 300 610" role="img" aria-label="System map. Ingest, once: repository, chunk, enrich, index, into Postgres with Qdrant and Elasticsearch. Question, every time: search, rerank, Claude, cited answer.">
<text class="m-lane" x="{x}" y="24">INGEST · ONCE</text>
{edges("v", p, dashed=(5,))}
{ing}
<rect class="m-store" x="{x}" y="296" width="{w}" height="50" rx="3"/><text class="m-t" x="{x + 12}" y="317">POSTGRES</text><text class="m-s" x="{x + 12}" y="333">+ Qdrant · Elasticsearch</text>
{ring(x + w / 2, 321)}
<text class="m-lane" x="{x}" y="372">QUESTION · EVERY TIME</text>
<rect class="m-node" x="8" y="386" width="72" height="42" rx="3"/><text class="m-t" x="16" y="404">ASK</text><text class="m-s" x="16" y="418">why …?</text>
{q}
<text class="m-s" x="{x}" y="598">→ cited answer</text>
{pulses("v", p, slow=(1, 2, 3, 4))}
</svg>'''


LANES = [("You", "chat page"), ("API", "FastAPI"), ("Voyage AI", "embeddings"), ("Qdrant", "vectors"),
         ("Elasticsearch", "BM25"), ("Postgres", "chunks + logs"), ("Cohere", "rerank"), ("Claude", "Opus 5.5")]
MSGS = [(0, 1, 128, "1 question", "req"), (1, 2, 178, "2 question text", "req"), (2, 1, 208, "vector of 1,024 numbers", "ret"),
        (1, 3, 256, "3a vector, top 50", "req"), (1, 4, 278, "3b text, top 50", "req"), (3, 1, 318, "50 ids + scores", "ret"),
        (4, 1, 346, "50 ids + scores", "ret"), (1, 1, 394, "4 RRF fusion, BM25 at 0.25", "self"),
        (1, 5, 446, "5 rows of the top 40 + PRs linked to the code", "req"),
        (5, 1, 478, "chunks: header + context + text + decision records", "hot"),
        (1, 6, 528, "6 question + 40 candidates", "req"), (6, 1, 558, "top 10 + scores", "ret"),
        (1, 0, 604, "7 SSE: sources", "req"), (1, 7, 650, "8 question + 10 numbered sources", "req"),
        (7, 1, 680, "answer streamed with [n] citations", "ret"), (1, 0, 726, "9 SSE: delta … done", "req"),
        (1, 5, 776, "10 INSERT INTO logs", "req"), (0, 1, 830, "11 rating, later", "req")]


def sequence():
    X = lambda i: 72 + i * 151
    s = ['<svg class="seq" viewBox="0 0 1200 870" role="img" aria-label="Sequence diagram of one question: the API embeds it with Voyage, searches Qdrant and Elasticsearch in parallel, fuses the rankings, reads the chunk rows and linked decision records from Postgres, has Cohere rerank 40 candidates to 10, sends the sources to the browser, lets Claude write the cited answer, streams it, and logs it in Postgres.">',
         '<defs><marker id="sq-a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="arrow-req" d="M0 0L10 5L0 10z"/></marker>'
         '<marker id="sq-r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="arrow-ret" d="M0 0L10 5L0 10z"/></marker></defs>']
    for i, (n, sub) in enumerate(LANES):
        x = X(i)
        s.append(f'<line class="s-lane" x1="{x}" y1="78" x2="{x}" y2="856"/>')
        s.append(f'<rect class="s-box{" api" if i == 1 else ""}" x="{x - 62}" y="18" width="124" height="58" rx="3"/>')
        s.append(f'<text class="s-t" x="{x}" y="43" text-anchor="middle">{n}</text><text class="s-sub" x="{x}" y="62" text-anchor="middle">{sub}</text>')
    s.append(f'<rect class="s-bar" x="{X(1) - 6}" y="122" width="12" height="664" rx="2"/>')
    s.append(f'<rect class="s-par" x="{X(1) + 14}" y="238" width="{X(4) - X(1) + 26}" height="122" rx="3"/>')
    s.append(f'<text class="s-note" x="{X(4) + 46}" y="256">IN PARALLEL</text>')
    s.append(f'<text class="s-note" x="{X(1) + 18}" y="596">SEARCH ≈ 1–2 S</text>')
    s.append(f'<text class="s-note" x="{X(1) + 18}" y="718">ANSWER ≈ 5–11 S</text>')
    for a, b, y, t, k in MSGS:
        if k == "self":
            x = X(1) + 6
            s.append(f'<path class="s-req" fill="none" d="M{x} {y - 14} h44 v28 h-40" marker-end="url(#sq-a)"/>')
            s.append(f'<text class="s-lab" x="{x + 54}" y="{y + 5}">{esc(t)}</text>')
            continue
        d = 1 if b > a else -1
        x1, x2 = X(a) + d * (6 if a == 1 else 0), X(b) - d * (8 if b == 1 else 2)
        cls = {"req": "s-req", "ret": "s-ret", "hot": "s-hot"}[k]
        mk = "sq-r" if k == "ret" else "sq-a"
        s.append(f'<line class="{cls}" x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" marker-end="url(#{mk})"/>')
        lab = {"req": "s-lab", "ret": "s-lab ret", "hot": "s-lab hot"}[k]
        s.append(f'<text class="{lab}" x="{x1 + 10 if d > 0 else x2 + 12}" y="{y - 7}">{esc(t)}</text>')
    s.append("</svg>")
    return "\n".join(s)


def ingest():
    boxes = [(20, "REPOSITORY", "GitHub API + git"), (186, "EXTRACT", "raw JSONL, redacted"), (352, "CHUNK", "tree-sitter + links"),
             (518, "ENRICH", "context + decisions"), (684, "INDEX", "voyage-code-4")]
    p = {1: "M152 190H186", 2: "M318 190H352", 3: "M484 190H518", 4: "M650 190H684", 5: "M816 190H860",
         6: "M584 160V96", 7: "M750 160V96", 8: "M937 220V262", 9: "M1089 220V262"}
    out = ['<svg class="ing" viewBox="0 0 1200 340" role="img" aria-label="Ingest pipeline: repository through extract, chunk, enrich with Claude, index with Voyage, into Postgres; Qdrant and Elasticsearch are rebuilt from Postgres.">']
    out.append(edges("g", p, dashed=(8, 9)))
    for x, t, s in boxes:
        out.append(node(x, 166, t, s, w=132, hot=(t == "ENRICH")))
    out.append(node(518, 50, "CLAUDE", "Sonnet · Opus", w=132))
    out.append(node(684, 50, "VOYAGE", "1,024-dim vectors", w=132))
    out.append('<rect class="m-store" x="860" y="164" width="300" height="56" rx="3"/><text class="m-t" x="876" y="187">POSTGRES · MASTER COPY</text><text class="m-s" x="876" y="204">text · context · vector · hashes</text>')
    out.append(ring(1010, 192))
    out.append(node(872, 264, "QDRANT", "rebuild · $0", w=130))
    out.append(node(1018, 264, "ELASTICSEARCH", "rebuild · $0", w=142))
    out.append('<text class="m-lane" x="20" y="34">FLOW 1 · INGEST · CACHED BY CONTENT HASH</text>')
    out.append(pulses("g", p, slow=(1, 2, 3, 4, 5)))
    out.append("</svg>")
    return "\n".join(out)


STEPS = [
    ("You ask", "The chat page POSTs the question; behind a deploy the API also checks a bearer token.", '{ "question": "Why does the compiler still expand SELECT *?" }'),
    ("The question becomes a vector", "Voyage, same model as the chunks, asked for a query vector so both land in the same space.", '"Why does the compiler…" → [0.018, -0.041, …]  (1,024 numbers)'),
    ("Two searches at once", "Qdrant by meaning, Elasticsearch by words with BM25. Identifiers are split (expandSelectStar → expand, select, star); context and symbols weigh double.", "50 + 50 × { id, score }"),
    ("Fuse the rankings", "Reciprocal Rank Fusion: a chunk high in both lists wins. BM25 counts at 0.25 of the vector weight, the setting that measured best.", "100 results → one ranked list"),
    ("The enriched chunks arrive", "Rows for the top 40 from Postgres. For the top 20 code and doc chunks, also the decision records of the PRs that last touched those lines.", "{ type, key, header, context, text, date, url, links: { prs, issues, commits } }"),
    ("Rerank", "A Cohere cross-encoder reads the question next to each candidate and keeps the 10 most relevant.", "40 candidates → the 10 best"),
    ("Sources first", "The browser gets the sources before any answer text, so it can list what was found while the answer streams.", 'event: sources → [{ n, label: "PR #5813", kind, date, url, commits }]'),
    ("Claude writes the answer", "Numbered sources with type, PR or issue, date and commits. The rules: cite every claim as [n], date each decision, keep inference apart from record, say “not recorded” when nothing states the reason, correct a false premise.", "~9k tokens in → ~1.2k tokens out, streamed"),
    ("You read it as it is written", "Each piece of text is one server-sent event; the last one carries the log id, cost and timings.", "event: delta { text } … event: done { log_id, citations, usd }"),
    ("A log row", "After the last word. A question never changes the chunks.", "{ question, answer, sources, cited, model, usage, usd, search_ms, answer_ms }"),
    ("You rate it", "Yes or no plus a note. Rated answers become the real-world evaluation set.", "POST /api/logs/{id}/rating { rating: 1 | -1, note }"),
]

STORES = [
    ("Postgres", "Source of truth + history", "chunks keeps what was expensive to make, with its vector, a content hash and one hash per mirror, so a resync only rewrites what changed. logs keeps every answer and rating.",
     "chunks\nid           7b0d00f8-c3e5-55b2-…\ntype, key    decision, pr-5813-decision\nheader       'PR #5813: Add flag …'\ncontext      'Decision record from …'\nlinks        {prs: [5813], commits: [6 shas]}\nembedding    real[1024]\ncontent_hash · qdrant_hash · es_hash"),
    ("Qdrant", "Search by meaning", "One point per chunk: the vector and a payload with every column. Questions ask only for ids, filtered by repository.",
     '{\n  "id": "7b0d00f8-c3e5-55b2-af29-…",\n  "vector": [0.012, -0.044, …],\n  "payload": {\n    "repo": "sqldelight",\n    "type": "decision",\n    "links": { "prs": [5813] }, …\n  }\n}'),
    ("Elasticsearch", "Search by words (BM25)", "One document per chunk. A code analyzer splits camelCase and snake_case and stems English, so plain words still reach identifiers.",
     '{\n  "type": "decision",\n  "header": "PR #5813: Add flag …",\n  "context": "Decision record …",\n  "text": "Add opt-out build flag …"\n}\n\n"expandselectstar" → [#7b0d…]\n"expand"           → [#7b0d…, …]'),
]

DECISIONS = [
    ("Decision records, not raw diffs", "Claude Opus reads each PR with its discussion, issues, commits and diff, and writes the decision, the why, the alternatives and verbatim evidence, labeled explicit or inferred."),
    ("Contextual Retrieval", "Every chunk gets one to three sentences of context from Claude Sonnet before it is embedded and indexed, with prompt caching per document."),
    ("Code knows its history", "Chunks are exact line ranges from tree-sitter, so git log -L links each one to the PRs that touched it. Code hits bring those decisions along."),
    ("Hybrid search, measured", "Vector and BM25 results are fused, then a cross-encoder reranks them. Every stage is scored on its own; BM25’s weight was chosen by measurement."),
    ("Postgres as the source of truth", "Text, context and vectors live in one table; the search engines are mirrors that rebuild for free, and paid calls are cached by content hash."),
    ("Honest by construction", "A citation per claim, a date per decision, inference kept apart from record, “not recorded” when nothing says why, and false premises corrected."),
]

BARS = [("Vector only", 88.3), ("BM25 only", 81.7), ("Fusion", 88.3), ("Fusion + rerank", 98.3), ("Fusion + links + rerank", 98.3)]


def page():
    steps = "".join(
        f'<li class="{"hot" if i == 5 else ""}"><span class="n">{i:02d}</span><div><h3>{esc(t)}</h3><p>{esc(d)}</p></div>'
        f'<div class="payload">{esc(pl)}</div></li>' for i, (t, d, pl) in enumerate(STEPS, 1))
    stores = "".join(f'<div class="panel"><p class="label">{esc(r)}</p><h3>{esc(n)}</h3><p>{esc(d)}</p><pre>{esc(c)}</pre></div>' for n, r, d, c in STORES)
    decisions = "".join(f'<div class="panel"><h3>{esc(t)}</h3><p>{esc(d)}</p></div>' for t, d in DECISIONS)
    bars = "".join(f'<div class="bar{" final" if i == len(BARS) - 1 else ""}"><span>{esc(n)}</span><div class="track"><div class="fill" style="width:{v}%"></div></div><b>{v}%</b></div>'
                   for i, (n, v) in enumerate(BARS))
    return f'''<title>AskBaquiano · Ask why the code is the way it is</title>
<!-- tokens: ../tokens.json -->
<meta name="description" content="Open-source retrieval system that answers why a codebase is the way it is, citing the pull request, issue or commit where each decision was made.">
<meta property="og:title" content="AskBaquiano · Ask why the code is the way it is">
<meta property="og:description" content="Answers “why” questions about a codebase from its PRs, issues and commits, with a citation for every claim. Open source, MIT.">
<meta property="og:type" content="website"><meta property="og:url" content="https://askbaquiano.renatojobal.com/">
<script>document.documentElement.dataset.theme = "dark";</script>
<style><!-- include: landing.css --></style>
<div class="page" data-theme="dark">

<header class="top"><div class="wrap">
<a class="logo" href="#top" aria-label="AskBaquiano, back to top"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19 12 4l7 15M8 13h8"/></svg>AskBaquiano</a>
<nav aria-label="Sections"><a href="#question">How it works</a><a href="#results">Results</a><a href="#run">Run it</a></nav>
<a class="btn ghost" href="{REPO_URL}">{ICON["github"]}GitHub</a>
</div></header>

<main id="top">
<section class="hero"><div class="wrap">
<div>
<p class="label">T+00:00 · <span class="sig">Open source · RAG for code history</span></p>
<h1>Ask why the code is the way it is.</h1>
<p class="lead">Answers from the code, pull requests, issues and commits, with a citation for every claim. When the reason was never written down, it says so.</p>
<div class="cta"><a class="btn" href="{REPO_URL}">{ICON["github"]}View the source</a><a class="btn text" href="#question">How it works{ICON["arrow"]}</a></div>
<dl class="figs">
<div><dt>Pass@1 · SQLDelight</dt><dd>98.3%</dd></div>
<div><dt>Quotes found verbatim</dt><dd>474/474</dd></div>
<div><dt>Trap questions honest</dt><dd>6/6</dd></div>
<div><dt>Per answer</dt><dd>$0.06</dd></div>
</dl>
</div>
<div class="side">
<div class="frame">{map_horizontal()}{map_vertical()}</div>
<div class="console" aria-label="A real answer">
<div class="console-head"><span class="label">Query · sqldelight</span><span class="label sig">● 2.1 s search · 10.1 s answer</span></div>
<p class="q">Why does the compiler still expand <code>SELECT *</code> into explicit columns by default?</p>
<p class="a"><b>For backward compatibility.</b> The compiler has rewritten <code>SELECT *</code> since PR #5054 (2.0.2); existing schemas rely on it, so a false default would break them <a class="cite" href="{PR}5813">1</a><a class="cite" href="{PR}5813">3</a>. PR #5813 added the <code>expandSelectStar</code> flag, default true: a compromise, not the preferred design, since the author said SQLDelight shouldn’t rewrite user SQL <a class="cite" href="{PR}5813">1</a>.</p>
<p class="src"><a href="{PR}5813">[1][3] PR #5813 · 2026-03-10</a><span>[6] docs/common/gradle.md</span><a href="{PR}6156">[10] PR #6156</a></p>
</div>
</div>
</div></section>

<section class="band" id="question"><div class="wrap">
<p class="label"><span class="sig">Trace</span> · flow 2 · every question</p>
<h2>The path of one question, top to bottom</h2>
<p class="lead">Each column is a component and each arrow a message between them; time runs downward. Solid arrows are requests, dashed ones replies. The bold dashed arrow is the moment the enriched chunks arrive, from Postgres, because the two search engines only return ids.</p>
<figure class="diagram"><div class="scroll">{sequence()}</div><p class="hint">Swipe the diagram sideways.</p></figure>
<ol class="steps">{steps}</ol>
</div></section>

<section class="band" id="ingest"><div class="wrap">
<p class="label"><span class="sig">Build</span> · flow 1 · once per change</p>
<h2>Knowledge is built once, then mirrored for search</h2>
<p class="lead">Each step is a command that writes what the next one reads, and every paid call is cached by content hash, so a rerun only pays for what changed. SQLDelight’s 100 pull requests cost $12, once.</p>
<figure class="diagram"><div class="scroll">{ingest()}</div><p class="hint">Swipe the diagram sideways.</p>
<figcaption>Postgres is written first; Qdrant and Elasticsearch are copies of it. Changing the embedding model or the BM25 analyzer means a rebuild from Postgres, never paying Claude again.</figcaption></figure>
</div></section>

<section class="band" id="data"><div class="wrap">
<p class="label"><span class="sig">Storage</span> · three copies, one truth</p>
<h2>Where each piece of data lives</h2>
<p class="lead">Each enriched chunk is stored in three places: Postgres keeps the master copy with its vector; Qdrant and Elasticsearch hold copies built for searching.</p>
<div class="grid3">{stores}</div>
</div></section>

<section class="band" id="results"><div class="wrap">
<p class="label"><span class="sig">Telemetry</span> · 60 questions · SQLDelight</p>
<h2>Rerank is the largest single jump</h2>
<p class="lead">Pass@1 by stage: the share of questions whose first result is a chunk of the right pull request, decision record or issue. Code chunks don’t count: code says what, the PR says why.</p>
<div class="bars">{bars}<div class="ticks" aria-hidden="true"><span></span><div><span>0</span><span>25</span><span>50</span><span>75</span><span>100</span></div><span></span></div></div>
<p class="note"><b>Read with care:</b> Claude Opus wrote the questions from the same decision records that are indexed, with rules against copying their wording, so these scores are optimistic. Trap questions and answers rated by hand are the harder test. On a private app with 63 pull requests, the full pipeline scores 92.1%.</p>
</div></section>

<section class="band" id="decisions"><div class="wrap">
<p class="label"><span class="sig">Design</span> · why the answers hold up</p>
<h2>Six decisions behind trustworthy answers</h2>
<div class="grid3">{decisions}</div>
</div></section>

<section class="band" id="run"><div class="wrap">
<p class="label"><span class="sig">Launch</span> · self-hosted</p>
<h2>Run it on your own repository</h2>
<p class="lead">There is no public demo: indexing and answering use your own Anthropic, Voyage and Cohere keys. With Docker and uv:</p>
<div class="term"><div class="bar-top"><span class="label">Terminal</span><button class="copy" type="button" id="copy">Copy</button></div>
<pre id="cmds">cp .env.example .env               <span class="c"># three API keys + a Postgres password</span>
docker compose up -d               <span class="c"># Postgres, Qdrant, Elasticsearch</span>
uv sync
uv run python -m askbaquiano.extract --repo sqldelight
uv run python -m askbaquiano.chunk   --repo sqldelight
uv run python -m askbaquiano.enrich  --repo sqldelight   <span class="c"># the paid step, ~$12 here</span>
uv run python -m askbaquiano.index   --repo sqldelight
uv run uvicorn askbaquiano.api:app  <span class="c"># chat at http://localhost:8000</span></pre></div>
<div class="cta" style="margin-top:var(--space-8)"><a class="btn" href="{REPO_URL}">{ICON["github"]}Source and self-hosting guide</a></div>
</div></section>
</main>

<footer><div class="wrap">
<p>Built by Renato Jobal with Python, FastAPI, Postgres, Qdrant, Elasticsearch, Voyage AI, Cohere and Claude. <i>Baquiano</i>: Latin American Spanish for the guide who knows every trail of a territory. MIT licensed.</p>
</div></footer>
</div>
<script>
{{
  const b = document.getElementById("copy"), pre = document.getElementById("cmds");
  b.addEventListener("click", async () => {{
    const text = pre.innerText.split("\\n").map(l => l.replace(/\\s+#.*$/, "")).join("\\n");
    try {{ await navigator.clipboard.writeText(text); b.textContent = "Copied"; }}
    catch {{ b.textContent = "Select and copy"; }}
    setTimeout(() => (b.textContent = "Copy"), 2000);
  }});
}}
</script>'''


(HERE / "landing.html").write_text(page())
print("landing.html written")
