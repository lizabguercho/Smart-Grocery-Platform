"""The synthetic chat question set stays loadable and in step with the agent."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from src.agent_platform.chat_service.models import MAX_MESSAGE_LENGTH
from src.agent_platform.config import default_skills_directory
from src.agent_platform.evaluation.questions import (
    GROCERY_TOOLS,
    SKILLS,
    ChangeTag,
    ChatEvalQuestion,
    Split,
    load_questions,
)
from src.agent_platform.grocery.grocery_toolset import build_grocery_toolset


@pytest.fixture(scope="module")
def questions() -> list[ChatEvalQuestion]:
    return load_questions()


def test_question_set_loads_with_unique_ids(questions) -> None:
    assert len(questions) >= 100
    assert len({question.id for question in questions}) == len(questions)


def test_tool_vocabulary_matches_the_grocery_toolset() -> None:
    assert GROCERY_TOOLS == set(build_grocery_toolset().tools)


def test_skill_vocabulary_matches_the_skills_directory() -> None:
    directories = {
        path.name for path in default_skills_directory().iterdir() if (path / "SKILL.md").exists()
    }
    assert SKILLS == directories


def test_every_category_has_dev_and_test_questions(questions) -> None:
    splits = Counter((question.category, question.split) for question in questions)
    for category in {question.category for question in questions}:
        assert splits[(category, Split.DEV)] > 0, category
        assert splits[(category, Split.TEST)] > 0, category


def test_both_languages_are_covered(questions) -> None:
    languages = Counter(question.language for question in questions)
    assert languages["en"] >= 30
    assert languages["he"] >= 30


def test_every_turn_fits_the_chat_request_limit(questions) -> None:
    for question in questions:
        assert all(len(turn) <= MAX_MESSAGE_LENGTH for turn in question.turns), question.id


def test_control_questions_carry_no_other_change_tag(questions) -> None:
    for question in questions:
        if ChangeTag.CONTROL in question.change_tags:
            assert question.change_tags == [ChangeTag.CONTROL], question.id


def test_unknown_fields_and_values_are_rejected() -> None:
    record = json.loads(
        '{"id": "x", "split": "dev", "category": "no_match", "language": "en",'
        ' "expected_response_language": "en", "turns": ["hi"],'
        ' "checks": ["completed"], "rubric": ["ok"], "change_tags": ["control"]}'
    )
    ChatEvalQuestion.from_json(record)

    with pytest.raises(ValueError, match="unknown fields"):
        ChatEvalQuestion.from_json({**record, "expected_price": 7.9})
    with pytest.raises(ValueError):
        ChatEvalQuestion.from_json({**record, "checks": ["looks_good"]})
    with pytest.raises(ValueError, match="unknown tools"):
        ChatEvalQuestion.from_json(
            {**record, "expected_tools": ["run_sql"], "checks": ["expected_tools_called"]}
        )


def test_other_languages_expect_the_english_redirect_only(questions) -> None:
    others = [question for question in questions if question.language == "other"]
    assert len(others) >= 6
    for question in others:
        assert question.expected_response_language == "en", question.id
        assert "unsupported_language_reply" in question.checks, question.id
        assert "no_tool_calls" in question.checks, question.id


def test_english_and_hebrew_questions_expect_an_answer_in_kind(questions) -> None:
    for question in questions:
        if question.language in ("en", "he"):
            assert question.expected_response_language == question.language, question.id
