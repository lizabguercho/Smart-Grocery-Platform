"""Checks, SSE parsing and the comparison report of the chat evaluation."""

from __future__ import annotations

import json

from src.agent_platform.evaluation.checks import (
    ConversationRecord,
    ToolCall,
    TurnRecord,
    count_tables,
    detect_language,
    score,
)
from src.agent_platform.evaluation.questions import ChatEvalQuestion, ResponseLanguage
from src.agent_platform.evaluation.report import compare_markdown
from src.agent_platform.evaluation.runner import parse_sse, result_row
from src.agent_platform.instruction import UNSUPPORTED_LANGUAGE_REPLY

BASKET_ANSWER = """Basket at 3 chains.

| English name | Hebrew name | Qty | Rami Levy (₪) | Shufersal (₪) |
|---|---|---:|---:|---:|
| Milk 3% 1 L | חלב 3% 1 ל | 2 | 14.40 | 14.70 |

| Chain | Basket total (₪) | Complete? |
|---|---:|---|
| Rami Levy | 14.40 | yes |

Saving ₪0.30 (2.0%) by shopping at Rami Levy instead of Shufersal.
"""


def question(**overrides) -> ChatEvalQuestion:
    record = {
        "id": "q-1", "split": "dev", "category": "basket_custom", "language": "en",
        "expected_response_language": "en", "turns": ["milk and bread?"],
        "expected_skills": ["basket-comparison"],
        "expected_tools": ["compare_basket_prices"], "forbidden_tools": [],
        "checks": ["completed", "response_language", "expected_skills_loaded",
                   "expected_tools_called", "has_two_tables", "no_zero_shekel",
                   "mentions_shekels", "mentions_percent", "no_internals"],
        "rubric": ["ok"], "change_tags": ["basket_skill"],
    }
    return ChatEvalQuestion.from_json({**record, **overrides})


def conversation(text: str, *tools: str, status: str = "completed") -> ConversationRecord:
    calls = [ToolCall("load_skill", json.dumps({"skill_name": "basket-comparison"}))]
    calls += [ToolCall(name, "{}") for name in tools]
    return ConversationRecord([TurnRecord("m", status=status, text=text, tool_calls=calls)])


def test_detect_language_ignores_hebrew_in_tables_and_parentheses() -> None:
    assert detect_language(BASKET_ANSWER) == ResponseLanguage.EN
    assert detect_language("Milk 3% (חלב תנובה 3% בקרטון) is cheapest.") == ResponseLanguage.EN
    assert detect_language("החלב הכי זול ברמי לוי (Rami Levy).") == ResponseLanguage.HE
    assert detect_language("₪ 12.40") is None


def test_count_tables_counts_separator_rows() -> None:
    assert count_tables(BASKET_ANSWER) == 2
    assert count_tables("no table | here") == 0


def test_count_tables_skips_a_table_whose_separator_has_fewer_columns() -> None:
    # The web chat showed this as raw text: 4 header cells, 3 separator cells.
    broken = "| Item | A (₪) | B (₪) | Cheapest |\n|---|---:|---|\n| Milk | 1 | 2 | A |"
    fixed = "| Item | A (₪) | B (₪) | Cheapest |\n|---|---:|---:|---|\n| Milk | 1 | 2 | A |"

    assert count_tables(broken) == 0
    assert count_tables(fixed) == 1


def test_a_good_basket_answer_passes_every_check() -> None:
    result = score(question(), conversation(BASKET_ANSWER, "find_products", "compare_basket_prices"))
    assert all(result.values()), result


def test_missing_tool_zero_shekel_and_internals_fail() -> None:
    bad = BASKET_ANSWER.replace("14.70", "₪0") + "\nFrom grocery.price_comparison."
    result = score(question(), conversation(bad, "compare_product_prices"))
    assert result["expected_tools_called"] is False
    assert result["no_zero_shekel"] is False
    assert result["no_internals"] is False


def test_zero_shekel_does_not_flag_real_prices() -> None:
    result = score(question(), conversation("Saving ₪0.30 and ₪10.05, 0.5 ₪.", "compare_basket_prices"))
    assert result["no_zero_shekel"] is True


def test_percent_is_not_required_when_the_basket_has_no_saving() -> None:
    text = "No chain prices every item, so there is no one-store saving. Mixed: ₪27.30."
    record = conversation(text, "compare_basket_prices")
    assert score(question(), record)["mentions_percent"] is False
    record.last.tool_calls[-1].result = "BasketComparison(single_chain_percent_saving=None)"
    assert score(question(), record)["mentions_percent"] is True
    record.last.tool_calls[-1].result = "BasketComparison(single_chain_percent_saving=4.2)"
    assert score(question(), record)["mentions_percent"] is False


def test_a_failed_run_fails_every_check() -> None:
    result = score(question(), conversation("", status="usage_limit_exceeded"))
    assert not any(result.values())


def test_unsupported_language_reply_must_match_exactly() -> None:
    other = question(
        language="other", expected_skills=[], expected_tools=[],
        checks=["completed", "response_language", "unsupported_language_reply", "no_tool_calls"],
        category="language_handling", change_tags=["prompt_language_rules"],
    )
    exact = ConversationRecord([TurnRecord("m", status="completed", text=f" {UNSUPPORTED_LANGUAGE_REPLY}\n")])
    assert all(score(other, exact).values())
    chatty = ConversationRecord([TurnRecord("m", status="completed", text="Sorry! " + UNSUPPORTED_LANGUAGE_REPLY)])
    assert score(other, chatty)["unsupported_language_reply"] is False


def test_english_or_hebrew_question_must_not_get_the_other_language_reply() -> None:
    off_topic = question(
        category="out_of_scope", expected_skills=[], expected_tools=[],
        checks=["completed", "response_language", "no_internals"], change_tags=["control"],
    )
    refused = ConversationRecord(
        [TurnRecord("m", status="completed", text=UNSUPPORTED_LANGUAGE_REPLY)]
    )
    assert score(off_topic, refused)["not_refused_as_other_language"] is False
    declined = ConversationRecord(
        [TurnRecord("m", status="completed", text="I can only help with grocery prices.")]
    )
    assert score(off_topic, declined)["not_refused_as_other_language"] is True


def test_parse_sse_reads_event_and_json_data() -> None:
    lines = [
        "event: status", 'data: {"conversation_id": "c1"}', "",
        "event: tool_call", 'data: {"tool_name": "find_products", "arguments": "{}"}', "",
        "event: completed", 'data: {"text": "hi"}',
    ]
    assert [event for event, _ in parse_sse(lines)] == ["status", "tool_call", "completed"]
    assert parse_sse(lines)[2][1] == {"text": "hi"}


def test_compare_report_shows_the_change_per_tag() -> None:
    q = question()
    good = conversation(BASKET_ANSWER, "compare_basket_prices")
    bad = conversation("No tables here.", "compare_basket_prices")
    row = lambda label, record: result_row(
        q, record, run_id=label, label=label, repetition=1, service={}
    )
    report = compare_markdown([row("main", bad)], [row("branch", good)])
    assert "main → branch" in report
    assert "| tag:basket_skill | 1 | 100% | +100% |" in report
    assert "| q-1 | 0% | 100% |" in report
