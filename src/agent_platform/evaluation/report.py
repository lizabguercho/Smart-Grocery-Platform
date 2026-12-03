"""Compare two evaluation runs question-for-question.

Pass rates are compared only on questions both runs answered, and grouped by
change tag and category, so "this change helped" means the tagged questions
moved while `control` stayed put.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median


def load_rows(path: Path) -> list[dict]:
    """Read result rows from a runner JSONL file."""

    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@dataclass(frozen=True)
class GroupStats:
    """Aggregates for one slice of one run."""

    questions: int
    runs: int
    pass_rate: float  # share of runs where every check passed
    check_rate: float  # share of individual checks passed
    completed_rate: float
    mean_tokens: float
    median_latency_s: float


def group_stats(rows: Iterable[dict]) -> GroupStats:
    rows = list(rows)
    checks = [value for row in rows for value in row["checks"].values()]
    return GroupStats(
        questions=len({row["question_id"] for row in rows}),
        runs=len(rows),
        pass_rate=mean(row["all_checks_passed"] for row in rows),
        check_rate=mean(checks) if checks else 0.0,
        completed_rate=mean(row["status"] == "completed" for row in rows),
        mean_tokens=mean(row["input_tokens"] + row["output_tokens"] for row in rows),
        median_latency_s=median(row["latency_ms"] for row in rows) / 1000,
    )


def _slices(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped["ALL"].append(row)
        for tag in row["change_tags"]:
            grouped[f"tag:{tag}"].append(row)
        grouped[f"category:{row['category']}"].append(row)
    return grouped


def per_check_rates(rows: list[dict]) -> dict[str, float]:
    """Pass rate of each check across every row that uses it."""

    values: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        for name, passed in row["checks"].items():
            values[name].append(passed)
    return {name: mean(passed) for name, passed in sorted(values.items())}


def question_flips(baseline: list[dict], candidate: list[dict]) -> list[tuple[str, float, float]]:
    """Questions whose all-checks pass rate moved, largest move first."""

    def rates(rows: list[dict]) -> dict[str, float]:
        by_question: dict[str, list[bool]] = defaultdict(list)
        for row in rows:
            by_question[row["question_id"]].append(row["all_checks_passed"])
        return {qid: mean(values) for qid, values in by_question.items()}

    base, cand = rates(baseline), rates(candidate)
    moved = [
        (qid, base[qid], cand[qid]) for qid in base.keys() & cand.keys() if base[qid] != cand[qid]
    ]
    return sorted(moved, key=lambda item: abs(item[2] - item[1]), reverse=True)


def compare_markdown(baseline: list[dict], candidate: list[dict]) -> str:
    """Render a Markdown before/after report of two runs."""

    shared = {row["question_id"] for row in baseline} & {row["question_id"] for row in candidate}
    baseline = [row for row in baseline if row["question_id"] in shared]
    candidate = [row for row in candidate if row["question_id"] in shared]
    base_label = baseline[0]["label"] if baseline else "baseline"
    cand_label = candidate[0]["label"] if candidate else "candidate"

    lines = [
        f"# Chat evaluation: {base_label} → {cand_label}",
        "",
        (
            f"{len(shared)} shared questions; {len(baseline)} baseline runs, "
            f"{len(candidate)} candidate runs."
        ),
        "",
        "## By slice",
        "",
        (
            "| Slice | Questions | All checks pass | Δ | Checks passed | Δ | Completed | "
            "Mean tokens | Δ | Median latency (s) |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    base_slices, cand_slices = _slices(baseline), _slices(candidate)
    order = sorted(base_slices, key=lambda key: (key != "ALL", not key.startswith("tag:"), key))
    for key in order:
        if key not in cand_slices:
            continue
        before, after = group_stats(base_slices[key]), group_stats(cand_slices[key])
        lines.append(
            f"| {key} | {after.questions} | {after.pass_rate:.0%} | "
            f"{after.pass_rate - before.pass_rate:+.0%} | {after.check_rate:.0%} | "
            f"{after.check_rate - before.check_rate:+.0%} | {after.completed_rate:.0%} | "
            f"{after.mean_tokens:,.0f} | {after.mean_tokens - before.mean_tokens:+,.0f} | "
            f"{before.median_latency_s:.1f} → {after.median_latency_s:.1f} |"
        )

    lines += ["", "## By check", "", "| Check | Baseline | Candidate | Δ |", "|---|---:|---:|---:|"]
    base_checks, cand_checks = per_check_rates(baseline), per_check_rates(candidate)
    for name in sorted(base_checks.keys() | cand_checks.keys()):
        before, after = base_checks.get(name), cand_checks.get(name)
        if before is None or after is None:
            continue
        lines.append(f"| {name} | {before:.0%} | {after:.0%} | {after - before:+.0%} |")

    flips = question_flips(baseline, candidate)
    lines += ["", f"## Questions that changed ({len(flips)})", "",
              "| Question | Baseline | Candidate |", "|---|---:|---:|"]
    lines += [f"| {qid} | {before:.0%} | {after:.0%} |" for qid, before, after in flips]
    return "\n".join(lines) + "\n"
