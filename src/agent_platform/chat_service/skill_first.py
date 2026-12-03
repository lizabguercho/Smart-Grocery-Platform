"""Make the model load the matching skill before it calls a data tool.

The prompt tells the model to call `load_skill` first, and it skipped it in
about a third of the dev answers (on main too). Without the skill it misses the
rules the skill carries: the right tool for a basket, the two-table answer,
several matches for a brandless product. On dev, answers that loaded the skill
passed every other check 89% of the time; answers that skipped it, 50%.

`SkillFirstToolset` wraps the grocery tools. A data tool called before any of
its skills was loaded in the conversation does not run: it returns a retry
naming the skill to load, and the model tries again. That costs one extra
model step, only when the skill was skipped.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.toolsets import ToolsetTool, WrapperToolset

from src.agent_platform.grocery.deps import AgentDeps

LOAD_SKILL_TOOL = "load_skill"

BASKET = "basket-comparison"
CHAINS = "chain-competitiveness"
DATABASE = "grocery-database"
PRICE = "price-comparison"

# The skills that cover each data tool. `find_products` is the first step of
# both product skills and is used in any of them, so any loaded skill will do.
SKILLS_FOR_TOOL: dict[str, frozenset[str]] = {
    "find_products": frozenset({PRICE, BASKET, CHAINS, DATABASE}),
    "compare_product_prices": frozenset({PRICE}),
    "get_typical_weekly_basket": frozenset({BASKET}),
    "compare_basket_prices": frozenset({BASKET}),
    "cheapest_chain_summary": frozenset({CHAINS}),
    "category_price_summary": frozenset({CHAINS}),
    "database_overview": frozenset({DATABASE, CHAINS}),
}

SKILL_HINT = {
    PRICE: "price-comparison: one product, or a few products priced one by one",
    BASKET: "basket-comparison: the total of several products, or the weekly basket",
    CHAINS: "chain-competitiveness: which chain is cheapest overall or in a category",
    DATABASE: "grocery-database: what the data covers",
}

LOAD_FIRST_MESSAGE = (
    "{tool} did not run: load the skill for this question first. Call "
    "load_skill with one of these skill_name values, follow its procedure, "
    "then call {tool} again.\n{options}"
)


def loaded_skills(messages: Iterable[ModelMessage]) -> set[str]:
    """Skill names passed to `load_skill` so far in the conversation."""

    skills: set[str] = set()
    for message in messages:
        if not isinstance(message, ModelResponse):
            continue
        for part in message.parts:
            if isinstance(part, ToolCallPart) and part.tool_name == LOAD_SKILL_TOOL:
                name = _skill_name(part)
                if name:
                    skills.add(name)
    return skills


def _skill_name(part: ToolCallPart) -> str | None:
    args: Any = part.args
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return None
    if isinstance(args, dict):
        name = args.get("skill_name")
        return name if isinstance(name, str) else None
    return None


class SkillFirstToolset(WrapperToolset[AgentDeps]):
    """Refuses a data tool until a skill that covers it has been loaded."""

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[AgentDeps],
        tool: ToolsetTool[AgentDeps],
    ) -> Any:
        skills = SKILLS_FOR_TOOL.get(name)
        if skills is not None and not skills & loaded_skills(ctx.messages):
            options = "\n".join(
                f"- {SKILL_HINT[skill]}" for skill in SKILL_HINT if skill in skills
            )
            raise ModelRetry(LOAD_FIRST_MESSAGE.format(tool=name, options=options))
        return await super().call_tool(name, tool_args, ctx, tool)
