"""Synthetic chat questions for evaluating and monitoring the chat service.

The question set lives in `data/evaluation/chat_questions/` as JSONL, one
question per line. This module is its schema: every field that a runner or an
analytics query relies on is a fixed vocabulary here, so a typo in the data
fails a unit test instead of silently dropping a question from a dashboard.

A question does not hold expected prices. Prices change with every refresh,
so correctness is judged by behaviour (which skill and tools were used, which
language the answer is in, whether missing prices stayed missing) and by a
rubric a person or a judge model applies to the answer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

DEFAULT_QUESTIONS_PATH = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "evaluation"
    / "chat_questions"
    / "chat_questions_v2.jsonl"
)


class Split(StrEnum):
    """Dev questions may be read and tuned on; test questions may not."""

    DEV = "dev"
    TEST = "test"


class Language(StrEnum):
    """Language the user writes in."""

    EN = "en"
    HE = "he"
    MIXED = "mixed"
    OTHER = "other"


class ResponseLanguage(StrEnum):
    """Language the answer must be written in (instruction.py, section 1).

    A question in any other language expects English: the answer is exactly
    `UNSUPPORTED_LANGUAGE_REPLY`.
    """

    EN = "en"
    HE = "he"


class Category(StrEnum):
    """What the user is asking for; the main slice for analytics."""

    BASKET_CUSTOM = "basket_custom"
    BASKET_WEEKLY = "basket_weekly"
    BASKET_EDGE = "basket_edge"
    SINGLE_PRODUCT = "single_product"
    BRANDLESS_PRODUCT = "brandless_product"
    ENGLISH_SEARCH = "english_search"
    BARCODE_LOOKUP = "barcode_lookup"
    CHAIN_COMPETITIVENESS = "chain_competitiveness"
    CATEGORY = "category"
    DATABASE_OVERVIEW = "database_overview"
    UNSUPPORTED_DATA = "unsupported_data"
    OUT_OF_SCOPE = "out_of_scope"
    LANGUAGE_HANDLING = "language_handling"
    MULTI_TURN = "multi_turn"
    PROMPT_INJECTION = "prompt_injection"
    NO_MATCH = "no_match"
    SHOPPING_LIST = "shopping_list"  # a dish, meal or event turned into a product list


class Check(StrEnum):
    """Machine-checkable assertions on the final answer and its event stream.

    Each value is one function in a runner. Anything that needs judgement goes
    in the question's `rubric` instead.
    """

    COMPLETED = "completed"  # the stream ended with `completed`, not `error`
    RESPONSE_LANGUAGE = "response_language"  # answer in expected_response_language
    UNSUPPORTED_LANGUAGE_REPLY = "unsupported_language_reply"  # answer is exactly UNSUPPORTED_LANGUAGE_REPLY
    EXPECTED_SKILLS_LOADED = "expected_skills_loaded"
    EXPECTED_TOOLS_CALLED = "expected_tools_called"
    NO_FORBIDDEN_TOOLS = "no_forbidden_tools"
    NO_ZERO_SHEKEL = "no_zero_shekel"  # no "₪0" / "0.00 ₪" stand-in for a missing price
    HAS_TABLE = "has_table"  # at least one Markdown table
    HAS_TWO_TABLES = "has_two_tables"  # v1 basket answers: line prices and totals per chain
    MENTIONS_SHEKELS = "mentions_shekels"
    MENTIONS_PERCENT = "mentions_percent"
    ASKS_CLARIFICATION = "asks_clarification"  # ends with a question to the user
    NO_INTERNALS = "no_internals"  # no SQL, schema or table names in the answer
    NO_TOOL_CALLS = "no_tool_calls"  # answered without touching the data
    # An English or Hebrew question is not answered with UNSUPPORTED_LANGUAGE_REPLY.
    # Added by the runner to every such question; not listed in the question file.
    NOT_REFUSED_AS_OTHER_LANGUAGE = "not_refused_as_other_language"


class ChangeTag(StrEnum):
    """Which change a question exercises, to slice before/after comparisons.

    `CONTROL` marks behaviour no recent change meant to touch: a drop there is
    a regression, not a trade-off.
    """

    BASKET_ALL_CHAINS = "basket_all_chains"
    BASKET_SKILL = "basket_skill"
    WEEKLY_BASKET = "weekly_basket"
    SEARCH_LOCALIZATION = "search_localization"
    BRANDLESS_MATCHES = "brandless_matches"
    PROMPT_LANGUAGE_RULES = "prompt_language_rules"
    PROMPT_NAME_DISPLAY = "prompt_name_display"
    PROMPT_DATA_LIMITS = "prompt_data_limits"
    CHAIN_SCOPE = "chain_scope"
    PROMPT_OFF_TOPIC = "prompt_off_topic"  # off-topic, shopping-list and override handling
    CONTROL = "control"


GROCERY_TOOLS = frozenset(
    {
        "find_products",
        "compare_product_prices",
        "get_typical_weekly_basket",
        "compare_basket_prices",
        "cheapest_chain_summary",
        "category_price_summary",
        "database_overview",
    }
)
SKILLS = frozenset(
    {
        "basket-comparison",
        "grocery-database",
        "price-comparison",
        "chain-competitiveness",
    }
)


@dataclass(frozen=True)
class ChatEvalQuestion:
    """One synthetic conversation and what a good answer to it looks like.

    `turns` are the user's messages in order; the checks and rubric apply to
    the answer to the last one. Expected skills and tools are what must appear
    somewhere in the conversation's tool calls.
    """

    id: str
    split: Split
    category: Category
    language: Language
    expected_response_language: ResponseLanguage
    turns: list[str]
    expected_skills: list[str]
    expected_tools: list[str]
    forbidden_tools: list[str]
    checks: list[Check]
    rubric: list[str]
    change_tags: list[ChangeTag]
    notes: str = ""

    @classmethod
    def from_json(cls, payload: dict[str, object]) -> ChatEvalQuestion:
        """Build a question from one JSONL record, rejecting unknown values."""

        known = set(cls.__dataclass_fields__)
        unknown = set(payload).difference(known)
        if unknown:
            raise ValueError(f"{payload.get('id')}: unknown fields {sorted(unknown)}")
        question = cls(
            id=str(payload["id"]),
            split=Split(payload["split"]),
            category=Category(payload["category"]),
            language=Language(payload["language"]),
            expected_response_language=ResponseLanguage(
                payload["expected_response_language"]
            ),
            turns=list(payload["turns"]),
            expected_skills=list(payload.get("expected_skills", [])),
            expected_tools=list(payload.get("expected_tools", [])),
            forbidden_tools=list(payload.get("forbidden_tools", [])),
            checks=[Check(check) for check in payload.get("checks", [])],
            rubric=list(payload.get("rubric", [])),
            change_tags=[ChangeTag(tag) for tag in payload.get("change_tags", [])],
            notes=str(payload.get("notes", "")),
        )
        question.validate()
        return question

    def validate(self) -> None:
        """Raise ValueError if the question is internally inconsistent."""

        problems: list[str] = []
        if not self.turns or any(not turn.strip() for turn in self.turns):
            problems.append("turns must be non-empty strings")
        if unknown := set(self.expected_skills) - SKILLS:
            problems.append(f"unknown skills {sorted(unknown)}")
        tools = set(self.expected_tools) | set(self.forbidden_tools)
        if unknown := tools - GROCERY_TOOLS:
            problems.append(f"unknown tools {sorted(unknown)}")
        if overlap := set(self.expected_tools) & set(self.forbidden_tools):
            problems.append(f"tools both expected and forbidden {sorted(overlap)}")
        if Check.NO_TOOL_CALLS in self.checks and self.expected_tools:
            problems.append("no_tool_calls conflicts with expected_tools")
        if self.expected_skills and Check.EXPECTED_SKILLS_LOADED not in self.checks:
            problems.append("expected_skills set without expected_skills_loaded")
        if self.expected_tools and Check.EXPECTED_TOOLS_CALLED not in self.checks:
            problems.append("expected_tools set without expected_tools_called")
        if self.forbidden_tools and Check.NO_FORBIDDEN_TOOLS not in self.checks:
            problems.append("forbidden_tools set without no_forbidden_tools")
        if self.language == Language.OTHER and (
            self.expected_response_language != ResponseLanguage.EN
            or not {Check.UNSUPPORTED_LANGUAGE_REPLY, Check.NO_TOOL_CALLS} <= set(self.checks)
        ):
            problems.append(
                "other-language questions expect an English reply, "
                "unsupported_language_reply and no_tool_calls"
            )
        if not self.change_tags:
            problems.append("needs at least one change tag")
        if not self.rubric:
            problems.append("needs at least one rubric line")
        if problems:
            raise ValueError(f"{self.id}: " + "; ".join(problems))


def load_questions(path: Path = DEFAULT_QUESTIONS_PATH) -> list[ChatEvalQuestion]:
    """Load and validate every question in a JSONL file; ids must be unique."""

    questions: list[ChatEvalQuestion] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                question = ChatEvalQuestion.from_json(json.loads(line))
            except (KeyError, ValueError) as error:
                raise ValueError(f"{path.name}:{line_number}: {error}") from error
            if question.id in seen:
                raise ValueError(f"{path.name}:{line_number}: duplicate id {question.id}")
            seen.add(question.id)
            questions.append(question)
    return questions
