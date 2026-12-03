"""Run the chat question set against a chat service, or compare two runs.

Run (the service must already be listening):

    PYTHONPATH=. uv run python scripts/run_chat_eval.py run \
        --base-url http://127.0.0.1:8000 --label branch --split dev --repetitions 3

Compare:

    PYTHONPATH=. uv run python scripts/run_chat_eval.py compare \
        data/evaluation/chat_results/main.jsonl data/evaluation/chat_results/branch.jsonl

Results go to data/evaluation/chat_results/ (not versioned). Each run calls
the model once per turn and costs API tokens.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from src.agent_platform.evaluation.questions import load_questions
from src.agent_platform.evaluation.report import compare_markdown, load_rows
from src.agent_platform.evaluation.runner import run_evaluation

RESULTS_DIR = Path(__file__).resolve().parents[1] / "data" / "evaluation" / "chat_results"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="ask the questions and record results")
    run.add_argument("--base-url", default="http://127.0.0.1:8000")
    run.add_argument("--label", required=True, help="version name, e.g. main or branch")
    run.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    run.add_argument("--ids", nargs="*", help="only these question ids")
    run.add_argument("--limit", type=int, help="only the first N questions")
    run.add_argument("--repetitions", type=int, default=1)
    run.add_argument("--concurrency", type=int, default=4)
    run.add_argument("--output", type=Path, help="JSONL to append to")

    compare = commands.add_parser("compare", help="before/after report of two runs")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--output", type=Path, help="write the Markdown report here")

    args = parser.parse_args()
    if args.command == "run":
        questions = load_questions()
        if args.split != "all":
            questions = [q for q in questions if q.split.value == args.split]
        if args.ids:
            questions = [q for q in questions if q.id in set(args.ids)]
        if args.limit:
            questions = questions[: args.limit]
        output = args.output or RESULTS_DIR / f"{args.label}.jsonl"
        print(f"Asking {len(questions)} questions × {args.repetitions} → {output}")
        asyncio.run(
            run_evaluation(
                args.base_url, questions, output=output, label=args.label,
                repetitions=args.repetitions, concurrency=args.concurrency,
            )
        )
    else:
        report = compare_markdown(load_rows(args.baseline), load_rows(args.candidate))
        if args.output:
            args.output.write_text(report, encoding="utf-8")
        print(report)


if __name__ == "__main__":
    main()
