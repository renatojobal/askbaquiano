"""Usage:
  uv run python -m askbaquiano.ask --repo sqldelight "Why does the compiler expand SELECT *?"
  uv run python -m askbaquiano.ask                        # interactive: ask, read, rate, repeat
  uv run python -m askbaquiano.ask --eval manual          # every question in eval/<repo>/manual.json
  uv run python -m askbaquiano.ask --rate 12 up "cited the right PR"
  uv run python -m askbaquiano.ask --rated                # show rated answers

After each answer you can rate it: y = 👍, n = 👎, Enter = skip; then an optional note.
"""
import argparse
import json
import sys

from askbaquiano.ask import Asker, logs, render_sources
from askbaquiano.evaluate import EVAL_DIR
from askbaquiano.extract import load_repos
from askbaquiano.index import postgres


def show(asker: Asker, conn, question: str, rate: bool) -> None:
    print(f"\n❓ {question}\n")
    a = asker.ask(question, on_text=lambda t: print(t, end="", flush=True))
    print("\n\n📎 Sources")
    for line in render_sources(a):
        print(line)
    log_id = logs.save(conn, asker.repo, a)
    print(f"\n⏱️  search {a.search_ms} ms · answer {a.answer_ms} ms · {a.model} · ${a.usd:.4f} · log #{log_id}")
    if rate and sys.stdin.isatty():
        verdict = input("Rate (y = 👍, n = 👎, Enter = skip): ").strip().lower()
        if verdict in ("y", "n"):
            note = input("Note (optional): ").strip()
            logs.rate(conn, log_id, 1 if verdict == "y" else -1, note)
            print("Saved.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask why the code is the way it is")
    parser.add_argument("question", nargs="?")
    parser.add_argument("--repo", default=None)
    parser.add_argument("--eval", choices=["manual", "generated"], help="ask every question in that set")
    parser.add_argument("--no-rate", action="store_true")
    parser.add_argument("--rate", nargs="+", metavar=("LOG_ID", "up|down"), help="rate a logged answer")
    parser.add_argument("--rated", action="store_true", help="list rated answers")
    args = parser.parse_args()

    repo = args.repo or load_repos()[0].name
    with postgres.connect() as conn:
        logs.ensure_schema(conn)
        conn.commit()

        if args.rate:
            log_id, verdict, *note = args.rate
            ok = logs.rate(conn, int(log_id), 1 if verdict in ("up", "y", "+") else -1, " ".join(note))
            print("Saved." if ok else f"No log #{log_id}.")
            return
        if args.rated:
            for r in conn.execute("SELECT id, rating, question, note FROM logs WHERE rating IS NOT NULL "
                                  "AND repo = %s ORDER BY id", (repo,)).fetchall():
                print(f"#{r['id']} {'👍' if r['rating'] > 0 else '👎'} {r['question']}"
                      + (f"\n    {r['note']}" if r["note"] else ""))
            return

        asker = Asker(repo)
        if args.eval:
            questions = json.loads((EVAL_DIR / repo / f"{args.eval}.json").read_text(encoding="utf-8"))
            for q in questions:
                show(asker, conn, q["question"], rate=not args.no_rate)
        elif args.question:
            show(asker, conn, args.question, rate=not args.no_rate)
        else:
            while (q := input("\nQuestion (empty to quit): ").strip()):
                show(asker, conn, q, rate=not args.no_rate)


if __name__ == "__main__":
    main()
