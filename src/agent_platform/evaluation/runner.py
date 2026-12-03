"""Send the question set to a running chat service and record one row per run.

The runner is an ordinary HTTP client of `POST /chat/stream`: each question
gets a fresh conversation, its turns are sent in order, and the streamed
events are folded into a `ConversationRecord` that `checks.score` grades.
Point it at any running version of the service (this branch, main in a
worktree, production) to compare them on identical questions.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

from src.agent_platform.evaluation.checks import (
    ConversationRecord,
    ToolCall,
    TurnRecord,
    score,
)
from src.agent_platform.evaluation.questions import ChatEvalQuestion

STREAM_PATH = "/chat/stream"
HEALTH_PATH = "/health"
REQUEST_TIMEOUT_SECONDS = 300.0


def parse_sse(lines: Sequence[str]) -> list[tuple[str, dict]]:
    """Turn raw SSE lines into (event type, JSON data) pairs."""

    events: list[tuple[str, dict]] = []
    event_type = ""
    data_lines: list[str] = []
    for line in [*lines, ""]:
        if line.startswith("event:"):
            event_type = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:"):].strip())
        elif not line.strip() and data_lines:
            events.append((event_type, json.loads("\n".join(data_lines))))
            event_type, data_lines = "", []
    return events


async def run_turn(
    client: httpx.AsyncClient, message: str, conversation_id: str | None
) -> tuple[TurnRecord, str | None]:
    """Send one message and fold its stream into a TurnRecord."""

    turn = TurnRecord(message=message)
    payload: dict[str, str] = {"message": message}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    started = time.perf_counter()
    lines: list[str] = []
    try:
        async with client.stream("POST", STREAM_PATH, json=payload) as response:
            if response.status_code != 200:
                turn.status = f"http_{response.status_code}"
                return turn, conversation_id
            async for line in response.aiter_lines():
                lines.append(line)
                if (
                    turn.time_to_first_token_ms is None
                    and line.startswith("event:")
                    and "text_delta" in line
                ):
                    turn.time_to_first_token_ms = (time.perf_counter() - started) * 1000
    except httpx.HTTPError as error:
        turn.status = f"transport_{type(error).__name__}"
        return turn, conversation_id
    turn.latency_ms = (time.perf_counter() - started) * 1000

    for event_type, data in parse_sse(lines):
        if event_type == "status":
            conversation_id = data.get("conversation_id", conversation_id)
        elif event_type == "tool_call":
            turn.tool_calls.append(
                ToolCall(
                    data["tool_name"],
                    data.get("arguments", ""),
                    tool_call_id=data.get("tool_call_id", ""),
                )
            )
        elif event_type == "tool_result":
            for call in turn.tool_calls:
                if call.tool_call_id == data.get("tool_call_id") and call.result is None:
                    call.result = data.get("result", "")
                    break
        elif event_type == "usage":
            turn.requests = data.get("requests", 0)
            turn.input_tokens = data.get("input_tokens", 0)
            turn.output_tokens = data.get("output_tokens", 0)
        elif event_type == "completed":
            turn.status = "completed"
            turn.text = data.get("text", "")
        elif event_type == "error":
            turn.status = data.get("error", {}).get("code", "error")
    if turn.status == "pending":
        turn.status = "stream_ended_without_result"
    return turn, conversation_id


async def run_question(
    client: httpx.AsyncClient, question: ChatEvalQuestion
) -> ConversationRecord:
    """Ask every turn of one question in a fresh conversation."""

    turns: list[TurnRecord] = []
    conversation_id: str | None = None
    for message in question.turns:
        turn, conversation_id = await run_turn(client, message, conversation_id)
        turns.append(turn)
        if turn.status != "completed":
            break
    return ConversationRecord(turns=turns)


def result_row(
    question: ChatEvalQuestion,
    record: ConversationRecord,
    *,
    run_id: str,
    label: str,
    repetition: int,
    service: dict,
) -> dict:
    """One analytics row: question metadata, behaviour, checks and cost."""

    checks = score(question, record)
    return {
        "run_id": run_id,
        "label": label,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "service_model": service.get("model"),
        "service_skills": service.get("skills"),
        "service_commit": service.get("commit"),
        "question_id": question.id,
        "split": question.split.value,
        "category": question.category.value,
        "language": question.language.value,
        "change_tags": [tag.value for tag in question.change_tags],
        "repetition": repetition,
        "status": record.last.status,
        "skills_loaded": record.skills_loaded,
        "tools_called": record.tools_called,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "all_checks_passed": all(checks.values()),
        "requests": sum(turn.requests for turn in record.turns),
        "input_tokens": sum(turn.input_tokens for turn in record.turns),
        "output_tokens": sum(turn.output_tokens for turn in record.turns),
        "latency_ms": round(sum(turn.latency_ms for turn in record.turns)),
        "time_to_first_token_ms": (
            None
            if record.last.time_to_first_token_ms is None
            else round(record.last.time_to_first_token_ms)
        ),
        "answer_text": record.last.text,
        "turns": [asdict(turn) for turn in record.turns],
    }


async def run_evaluation(
    base_url: str,
    questions: Sequence[ChatEvalQuestion],
    *,
    output: Path,
    label: str,
    repetitions: int = 1,
    concurrency: int = 4,
) -> Path:
    """Run every question `repetitions` times and append rows to `output`."""

    run_id = f"{label}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    output.parent.mkdir(parents=True, exist_ok=True)
    semaphore = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    done = 0
    total = len(questions) * repetitions

    async with httpx.AsyncClient(
        base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS
    ) as client:
        health = (await client.get(HEALTH_PATH)).json()
        service = {
            "model": health.get("model"),
            "skills": health.get("skills"),
            "commit": health.get("commit"),
        }

        async def one(question: ChatEvalQuestion, repetition: int) -> None:
            nonlocal done
            async with semaphore:
                record = await run_question(client, question)
            row = result_row(
                question, record, run_id=run_id, label=label,
                repetition=repetition, service=service,
            )
            async with lock:
                with output.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                done += 1
                mark = "ok " if row["all_checks_passed"] else "FAIL"
                print(f"[{done}/{total}] {mark} {question.id} ({row['status']})", flush=True)

        await asyncio.gather(
            *(
                one(question, repetition)
                for repetition in range(1, repetitions + 1)
                for question in questions
            )
        )
    return output
