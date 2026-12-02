"""The rule that a data tool runs only after a matching skill was loaded."""

from __future__ import annotations

from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)

from src.agent_platform.chat_service.skill_first import (
    SKILL_HINT,
    SKILLS_FOR_TOOL,
    loaded_skills,
)
from src.agent_platform.config import default_skills_directory
from src.agent_platform.grocery.grocery_toolset import build_grocery_toolset


def test_every_data_tool_names_the_skills_that_cover_it() -> None:
    assert set(SKILLS_FOR_TOOL) == set(build_grocery_toolset().tools)


def test_the_skill_names_are_real_skills() -> None:
    real = {path.parent.name for path in default_skills_directory().glob("*/SKILL.md")}
    named = set(SKILL_HINT).union(*SKILLS_FOR_TOOL.values())
    assert named <= real


def test_loaded_skills_reads_load_skill_calls_in_any_argument_form() -> None:
    messages = [
        ModelRequest(parts=[UserPromptPart("milk?")]),
        ModelResponse(
            parts=[ToolCallPart("load_skill", {"skill_name": "price-comparison"})]
        ),
        ModelResponse(
            parts=[ToolCallPart("load_skill", '{"skill_name": "basket-comparison"}')]
        ),
        ModelResponse(parts=[ToolCallPart("load_skill", "not json")]),
        ModelResponse(parts=[ToolCallPart("find_products", {"name_query": "חלב"})]),
    ]
    assert loaded_skills(messages) == {"price-comparison", "basket-comparison"}
