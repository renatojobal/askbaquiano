# AskBaquiano

**Ask why the code is the way it is. Get the pull request where it was decided.**

AskBaquiano is a retrieval-augmented system that answers *"why"* questions about a codebase from its code,
commits, pull requests and issues, and cites the PR, issue or commit behind every claim. When the reason
was never written down, it says so instead of inventing one.

*Baquiano* is Latin American Spanish for the guide who knows every trail of a territory.

→ **How it works, with diagrams:** [askbaquiano.renatojobal.com](https://askbaquiano.renatojobal.com)

## An example

Indexed: the last 100 human-written pull requests of [SQLDelight](https://github.com/sqldelight/sqldelight)
(Kotlin, Apache-2.0), their linked issues, and its non-test source.

> **Why does the compiler still expand `SELECT *` into explicit columns by default?**
>
> **Expansion stays on by default for backward compatibility.** The compiler has rewritten `SELECT *` into
> explicit columns since PR #5054, released in 2.0.2. Some existing schemas rely on this so that new columns
> can be added without changing queries, so turning it off by default would be a breaking change [1][3].
> PR #5813 (merged 2026-03-10) added the `expandSelectStar` flag, defaulting to `true` [1][5]. The default
> is a compromise, not the preferred design: the PR author said SQLDelight shouldn't rewrite user SQL,
> because "the Sql you see, is the Sql that is executed at run-time" [1][3]. …
>
> 📎 [1][2][3][4][5][7][8] [PR #5813](https://github.com/sqldelight/sqldelight/pull/5813) · [6] docs/common/gradle.md:262-293 · [10] [PR #6156](https://github.com/sqldelight/sqldelight/pull/6156)

It also pushes back on wrong premises: asked *"why is a Postgres COALESCE nullable even when one argument is
NOT NULL?"*, it answers that the rule is the reverse (nullable only when **every** argument is) and traces the
actual change to PR #6192 and issue #6191. Asked *"why does SQLDelight run on top of Room?"*, it says it
doesn't.

## How it works

Two flows that never run at the same time.

**Ingest** builds enriched chunks once, and again only for what changed:

```mermaid
flowchart LR
    GH[GitHub: PRs, reviews, issues, diffs] --> X[extract<br/>raw JSONL, secrets redacted]
    GIT[git history + files] --> X
    X --> C[chunk<br/>tree-sitter Kotlin, Markdown,<br/>PR/issue text, git log -L links]
    C --> E[enrich<br/>Sonnet: context per chunk<br/>Opus: decision records per PR]
    E --> I[index<br/>voyage-code-4]
    I --> PG[(Postgres<br/>master copy)]
    PG -. rebuild, free .-> Q[(Qdrant)]
    PG -. rebuild, free .-> ES[(Elasticsearch)]
```

**A question** reads them:

```mermaid
sequenceDiagram
    participant U as You
    participant A as API (FastAPI)
    participant V as Voyage
    participant Q as Qdrant
    participant E as Elasticsearch
    participant P as Postgres
    participant C as Cohere
    participant L as Claude Opus
    U->>A: question
    A->>V: embed question
    par
        A->>Q: top 50 by meaning
        A->>E: top 50 by BM25
    end
    A->>A: Reciprocal Rank Fusion (BM25 at 0.25)
    A->>P: rows + decisions of the PRs that touched the code found
    A->>C: rerank 40 → 10
    A-->>U: SSE: sources
    A->>L: question + 10 numbered sources
    L-->>A: streamed answer with [n] citations
    A-->>U: SSE: answer, then done
    A->>P: log row (rating comes later)
```

## Results

Pass@k: the share of questions whose top k results include a chunk of the right PR, decision record or issue.
Code chunks don't count: code says *what*, the PR says *why*.

| Stage | SQLDelight Pass@1 | RetroJournal Pass@1 |
|---|---|---|
| Vector (voyage-code-4) | 88.3% | 74.6% |
| BM25 | 81.7% | 49.2% |
| Fusion | 88.3% | 82.5% |
| Fusion + rerank | 98.3% | 90.5% |
| **Fusion + links + rerank** | **98.3%** | **92.1%** |
| Pass@5, full pipeline | 100% | 100% |

- SQLDelight: 60 questions over 58 PRs ([eval set](eval/sqldelight/generated.json), [report](eval/sqldelight/results.md)).
  RetroJournal is a private app of mine: 63 questions, numbers only.
- The questions are written by Claude Opus from the decision records, with rules against copying their wording,
  so these scores are optimistic. Answers are also rated by hand (👍/👎 + note), which is the harder test.
- Traps with no answer in the repo (false premises, undocumented choices): 6 of 6 answered honestly.
- Every quote in SQLDelight's 193 decision records was checked against the source text: 474 of 474 found verbatim.

## Design decisions

- **Decision records, not raw diffs.** Claude Opus reads each PR with its discussion, linked issues, commits and
  diff, and writes structured records: decision, why, alternatives, constraints, files, symbols, and verbatim
  evidence quotes. Each is labeled `explicit` (a person wrote the reason) or `inferred`, and PRs with no stated
  reason get none. Raw diffs are never indexed.
- **Contextual Retrieval.** Every chunk gets one to three sentences of context from Claude Sonnet, prepended
  before embedding and BM25 indexing (Anthropic's technique, with prompt caching per document).
- **Code knows its history.** Chunks are exact line ranges of their file (tree-sitter), so `git log -L` links each
  one to the commits and PRs that touched those lines. At query time, code hits pull in those PRs' decisions.
- **Hybrid search, measured.** BM25 helps only at a quarter of the vector weight; at equal weight it added noise.
  The rerank is the largest single gain.
- **Postgres is the source of truth.** Chunks, context and vectors live there; Qdrant and Elasticsearch are
  mirrors that rebuild from it at no cost. Changing the embedding model or the BM25 analyzer never re-pays Claude.
- **Honest answers by construction.** Sources carry type, PR, date and commits; the prompt requires a citation per
  claim, dates on decisions, inference kept apart from record, and "not recorded" when nothing states the reason.
- **Cheap to rerun.** Every paid call is cached on disk by content hash, and each mirror tracks which hash it holds.

## Cost

| | SQLDelight (100 PRs) | RetroJournal (63 PRs) |
|---|---|---|
| Context (Claude Sonnet 5.5) | $6.32 | $8.32 |
| Decision records (Claude Opus 5.5) | $5.57 | $8.16 |
| Embeddings (Voyage) | $0.07 | $0.10 |
| Per question (search + Opus answer) | ~$0.06 | ~$0.06 |

## Run it yourself

There is no public demo: indexing and answering use your own API keys. With Docker and
[uv](https://docs.astral.sh/uv/):

```sh
cp .env.example .env                 # add Anthropic, Voyage and Cohere keys
docker compose up -d                 # Postgres, Qdrant, Elasticsearch on localhost
uv sync
uv run python -m askbaquiano.extract --repo sqldelight
uv run python -m askbaquiano.chunk   --repo sqldelight
uv run python -m askbaquiano.enrich  --repo sqldelight   # the paid step, ~$12 for this corpus
uv run python -m askbaquiano.index   --repo sqldelight
uv run uvicorn askbaquiano.api:app   # chat at http://localhost:8000
```

See [docs/self-hosting.md](docs/self-hosting.md) for your own repo, the evaluation, the CLI and a production
deploy.

## Project layout

```
src/askbaquiano/
  extract/    GitHub (gh CLI) + local git → raw JSONL, with secret redaction
  chunk/      tree-sitter Kotlin, Markdown, PR/issue chunks, git log -L links
  enrich/     Claude context per chunk, Claude decision records per PR
  index/      Voyage embeddings → Postgres → Qdrant + Elasticsearch
  search/     hybrid search, fusion, link expansion, Cohere rerank
  ask/        cited answers from Claude, logs and ratings (CLI)
  api/        FastAPI + server-sent events + the chat page
  evaluate/   question generation and Pass@k per stage
eval/sqldelight/   evaluation set and latest report
```

Built with Python 3.13, FastAPI, Postgres 18, Qdrant, Elasticsearch, Voyage AI, Cohere and Claude.

## License

[MIT](LICENSE) © 2026 Renato Jobal
