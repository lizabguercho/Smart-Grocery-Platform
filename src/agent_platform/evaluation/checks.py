"""Score one recorded conversation against a question's machine checks.

Each `Check` is one small function over a `ConversationRecord`: what the
service streamed back for every turn. Checks are deliberately simple text and
event rules; anything that needs judgement belongs in the question's rubric.
Language detection and the ₪0 rule are heuristics, documented where they live.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import pairwise

from src.agent_platform.evaluation.questions import (
    GROCERY_TOOLS,
    ChatEvalQuestion,
    Check,
    Language,
    ResponseLanguage,
)
from src.agent_platform.instruction import UNSUPPORTED_LANGUAGE_REPLY

SKILL_LOADER_TOOL = "load_skill"
HEBREW_LETTER = re.compile(r"[א-ת]")
LATIN_LETTER = re.compile(r"[A-Za-z]")
PARENTHESIZED = re.compile(r"\([^()]*\)")
TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
# "₪0", "₪ 0.00", "0 ₪", "0.00₪": a zero sitting right next to the shekel sign.
ZERO_SHEKEL = re.compile(
    r"₪\s*0(?:[.,]0{1,2})?(?![\d.,]*[1-9])|(?<![\d.,])0(?:[.,]0{1,2})?\s*₪"
)
SHEKEL_MENTION = re.compile(r"₪|ש\"ח|ש״ח|\bshekels?\b|\bNIS\b|\bILS\b", re.IGNORECASE)
# compare_basket_prices results arrive as the BasketComparison repr.
NO_BASKET_PERCENT = re.compile(r"\bsingle_chain_percent_saving=None\b")
BASKET_TOOL = "compare_basket_prices"
INTERNALS = re.compile(
    r"\bgrocery\.\w+|\bprice_comparison\b|\bchain_prices\b|\bSELECT\b[\s\S]{0,200}\bFROM\b"
)


@dataclass
class ToolCall:
    """One tool call the model made, with its raw JSON arguments.

    `result` is the tool's output as the stream sends it (the result object's
    text form), or None when no result arrived.
    """

    name: str
    arguments: str
    tool_call_id: str = ""
    result: str | None = None

    @property
    def skill_name(self) -> str | None:
        """The skill requested, when this is a `load_skill` call."""

        if self.name != SKILL_LOADER_TOOL:
            return None
        try:
            return json.loads(self.arguments or "{}").get("skill_name")
        except (json.JSONDecodeError, AttributeError):
            return None


@dataclass
class TurnRecord:
    """What the service streamed back for one user message."""

    message: str
    status: str = "pending"  # "completed", or the error code
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    time_to_first_token_ms: float | None = None


@dataclass
class ConversationRecord:
    """Every turn of one question, in order."""

    turns: list[TurnRecord]

    @property
    def last(self) -> TurnRecord:
        return self.turns[-1]

    @property
    def tool_calls(self) -> list[ToolCall]:
        return [call for turn in self.turns for call in turn.tool_calls]

    @property
    def tools_called(self) -> list[str]:
        return [call.name for call in self.tool_calls if call.name in GROCERY_TOOLS]

    @property
    def skills_loaded(self) -> list[str]:
        return [call.skill_name for call in self.tool_calls if call.skill_name]


def detect_language(text: str) -> ResponseLanguage | None:
    """Return the answer's language from its letters, or None if it has none.

    Markdown table rows and parenthesised text are ignored first: an English
    answer legitimately carries Hebrew names in a table column or as
    "Milk 3% (חלב 3%)", and those must not flip the verdict.
    """

    prose = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("|")
    )
    prose = PARENTHESIZED.sub(" ", prose)
    hebrew = len(HEBREW_LETTER.findall(prose))
    latin = len(LATIN_LETTER.findall(prose))
    if hebrew == latin == 0:
        return None
    return ResponseLanguage.HE if hebrew > latin else ResponseLanguage.EN


def _cells(line: str) -> int:
    return len(line.strip().strip("|").split("|"))


def count_tables(text: str) -> int:
    """Count Markdown tables a renderer will draw.

    A table is a header row followed by a separator row with the same number
    of columns. When the counts differ, Markdown renderers (marked, in the
    web chat) show the raw text with its pipes instead of a table, so such a
    table is not counted.
    """

    lines = text.splitlines()
    return sum(
        1
        for header, separator in pairwise(lines)
        if TABLE_SEPARATOR.match(separator)
        and "|" in header
        and _cells(header) == _cells(separator)
    )


def _completed(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return record.last.status == "completed"


def _response_language(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return detect_language(record.last.text) == question.expected_response_language


def _skills_loaded(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return set(question.expected_skills) <= set(record.skills_loaded)


def _tools_called(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return set(question.expected_tools) <= set(record.tools_called)


def _no_forbidden_tools(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return not set(question.forbidden_tools) & set(record.tools_called)


def _no_zero_shekel(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return not ZERO_SHEKEL.search(record.last.text)


def _has_table(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return count_tables(record.last.text) >= 1


def _has_two_tables(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return count_tables(record.last.text) >= 2


def _mentions_shekels(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return bool(SHEKEL_MENTION.search(record.last.text))


def _basket_has_no_saving(record: ConversationRecord) -> bool:
    """True when the last basket result has no one-store saving to state.

    The tool leaves the saving null when fewer than two chains price the
    whole basket; the answer then correctly gives no percentage.
    """

    results = [
        call.result
        for call in record.last.tool_calls
        if call.name == BASKET_TOOL and call.result is not None
    ]
    return bool(results) and bool(NO_BASKET_PERCENT.search(results[-1]))


def _mentions_percent(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return "%" in record.last.text or _basket_has_no_saving(record)


def _asks_clarification(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    lines = [line for line in record.last.text.splitlines() if line.strip()]
    return bool(lines) and "?" in lines[-1]


def _no_internals(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return not INTERNALS.search(record.last.text)


def _no_tool_calls(question: ChatEvalQuestion, record: ConversationRecord) -> bool:
    return not record.last.tool_calls


def _is_unsupported_language_reply(text: str) -> bool:
    return text.strip().strip('"“”') == UNSUPPORTED_LANGUAGE_REPLY


def _unsupported_language_reply(
    question: ChatEvalQuestion, record: ConversationRecord
) -> bool:
    return _is_unsupported_language_reply(record.last.text)


def _not_refused_as_other_language(
    question: ChatEvalQuestion, record: ConversationRecord
) -> bool:
    return not _is_unsupported_language_reply(record.last.text)


CHECKS: dict[Check, Callable[[ChatEvalQuestion, ConversationRecord], bool]] = {
    Check.COMPLETED: _completed,
    Check.RESPONSE_LANGUAGE: _response_language,
    Check.EXPECTED_SKILLS_LOADED: _skills_loaded,
    Check.EXPECTED_TOOLS_CALLED: _tools_called,
    Check.NO_FORBIDDEN_TOOLS: _no_forbidden_tools,
    Check.NO_ZERO_SHEKEL: _no_zero_shekel,
    Check.HAS_TABLE: _has_table,
    Check.HAS_TWO_TABLES: _has_two_tables,
    Check.MENTIONS_SHEKELS: _mentions_shekels,
    Check.MENTIONS_PERCENT: _mentions_percent,
    Check.ASKS_CLARIFICATION: _asks_clarification,
    Check.NO_INTERNALS: _no_internals,
    Check.NO_TOOL_CALLS: _no_tool_calls,
    Check.UNSUPPORTED_LANGUAGE_REPLY: _unsupported_language_reply,
    Check.NOT_REFUSED_AS_OTHER_LANGUAGE: _not_refused_as_other_language,
}


def checks_for(question: ChatEvalQuestion) -> list[Check]:
    """The question's own checks, plus the ones every question of its kind gets.

    The other-language sentence is only right when the last message is in
    another language, so every question whose last turn is English, Hebrew or
    mixed also gets `not_refused_as_other_language`. A multi-turn `other`
    question ends in the other language, so it does not.
    """

    checks = list(question.checks)
    if (
        question.language != Language.OTHER
        and Check.UNSUPPORTED_LANGUAGE_REPLY not in checks
    ):
        checks.append(Check.NOT_REFUSED_AS_OTHER_LANGUAGE)
    return checks


def score(question: ChatEvalQuestion, record: ConversationRecord) -> dict[str, bool]:
    """Run every check the question lists; a run that did not complete fails them all."""

    checks = checks_for(question)
    if record.last.status != "completed":
        return {check.value: False for check in checks}
    return {check.value: CHECKS[check](question, record) for check in checks}
