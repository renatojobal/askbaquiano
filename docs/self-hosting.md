# Self-hosting AskBaquiano

AskBaquiano has no public demo: you run it with your own API keys, on your machine or a server.

## What you need

- Docker (Postgres 18, Qdrant and Elasticsearch run in containers)
- [uv](https://docs.astral.sh/uv/) and Python 3.13
- The [GitHub CLI](https://cli.github.com/) (`gh auth login`), to read pull requests and issues
- API keys for [Anthropic](https://console.anthropic.com/), [Voyage AI](https://www.voyageai.com/) and
  [Cohere](https://dashboard.cohere.com/)

```sh
cp .env.example .env      # fill in the three keys and a Postgres password
docker compose up -d      # services bound to 127.0.0.1 only
uv sync
```

## 1. Point it at a repository

Repositories live in `repos.toml`, one `[[repo]]` block each. Clone the repo locally with its full history
(`git log -L` needs it), then describe it:

```toml
[[repo]]
name = "sqldelight"
github = "sqldelight/sqldelight"
path = "~/code/sqldelight"
ref = "origin/main"            # read without checkout
max_prs = 100                  # newest merged PRs by people; omit to take every PR
skip_authors = ["renovate"]    # bots carry no "why"
issues = "linked"              # only the issues those PRs close; "all" for small repos
include = ["*/src/main/*.kt", "README.md", "docs/*.md"]
exclude = ["*/test/*", "*Test/*", "CHANGELOG.md"]
```

In `include` and `exclude`, `*` also matches across folders. Code chunking understands Kotlin (tree-sitter)
and Markdown; other files are split by lines. Adding a language means adding a tree-sitter chunker next to
`src/askbaquiano/chunk/kotlin.py`.

## 2. Ingest

```sh
uv run python -m askbaquiano.extract --repo NAME   # GitHub + git → data/raw/NAME/*.jsonl (free)
uv run python -m askbaquiano.chunk   --repo NAME   # → data/chunks/NAME/chunks.jsonl (free)
uv run python -m askbaquiano.enrich  --repo NAME   # Claude context + decision records (paid)
uv run python -m askbaquiano.index   --repo NAME   # Voyage embeddings → Postgres → Qdrant + ES
```

**Try the paid step on a sample first.** `enrich --context-docs 8 --prs 101 102 103` enriches 8 documents and
3 PRs; every call is cached under `data/enriched/NAME/cache/`, so the full run never pays for them again. As a
guide, SQLDelight (1,203 chunks, 100 PRs) cost $6.32 for context with Sonnet 5.5 and $5.57 for decision
records with Opus 5.5.

Rerunning any step is safe: chunk ids are deterministic, paid calls are cached, and `index` only embeds and
mirrors what changed. To rebuild Qdrant and Elasticsearch from Postgres alone (free):

```sh
uv run python -m askbaquiano.index --from-postgres --rebuild-mirrors
```

## 3. Ask

```sh
uv run python -m askbaquiano.ask --repo NAME "Why does …?"   # one question, streamed, with sources
uv run python -m askbaquiano.ask --repo NAME                  # interactive: ask, read, rate y/n + note
uv run python -m askbaquiano.ask --rated                      # your ratings
uv run uvicorn askbaquiano.api:app --reload                   # chat page at http://localhost:8000
```

Each answer costs about $0.06, almost all of it Claude Opus.

## 4. Evaluate

```sh
uv run python -m askbaquiano.evaluate.generate --repo NAME    # ~60 questions from the decision records (~$0.70)
uv run python -m askbaquiano.evaluate --repo NAME             # Pass@1/5/10 and MRR per search stage
```

Questions land in `eval/NAME/generated.json`. Review them and set `"drop": true` on bad ones; add your own and
trap questions with no answer to `eval/NAME/manual.json`. Embeddings and reranks are cached, so re-evaluating
is free until the questions or the candidates change.

## 5. Deploy

`docker-compose.prod.yml` runs the API with its own Postgres, Qdrant and Elasticsearch, with memory limits, for
a Coolify (or any Compose) host behind a TLS proxy. Notes from running it:

- Set `API_TOKEN`; with `REQUIRE_API_TOKEN=true` the API answers 503 instead of opening up when it's missing,
  and hides `/docs`.
- Keep secrets out of the build: if your platform passes environment variables as Docker build arguments,
  BuildKit writes their values into the image history. Turn that off for every secret.
- Load data by copying Postgres, not by re-enriching:
  `pg_dump -Fc -t chunks -t logs` locally, `pg_restore --clean --if-exists` on the server, then rebuild the
  mirrors with the command above.
- Elasticsearch needs about 1.25 GB with a 512 MB heap; the whole stack runs in about 1.5 GB.
