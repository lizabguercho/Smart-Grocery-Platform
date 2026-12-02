from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Self
from unittest.mock import patch

import pytest

from src.data_extraction.models import (
    PriceFullProduct,
    Promotion,
    PromotionGroup,
    PromotionItem,
    Store,
)

ANYIO_BACKEND = "asyncio"


@pytest.fixture
def anyio_backend() -> str:
    """Run `@pytest.mark.anyio` tests on asyncio only.

    anyio's pytest plugin ships with the project already, so async tests need
    no extra dependency.
    """

    return ANYIO_BACKEND


@dataclass
class FakeGroceryDatabase:
    """Stands in for `AsyncGroceryDatabase` without a live database.

    `rows` is keyed by a recognizable fragment of each SQL statement, so a
    test states which query it is answering without embedding the whole
    statement.
    """

    rows: dict[str, list[tuple[Any, ...]]] = field(default_factory=dict)
    executed: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)
    options: list[dict[str, Any]] = field(default_factory=list)
    opened: bool = False

    async def open(self) -> None:
        self.opened = True

    async def close(self) -> None:
        self.opened = False

    async def fetch_all(
        self, sql: str, params: tuple[Any, ...] = (), **options: Any
    ) -> list[tuple[Any, ...]]:
        self.executed.append((sql, tuple(params)))
        self.options.append(options)
        for fragment, rows in self.rows.items():
            if fragment in sql:
                return rows
        return []

    async def fetch_one(
        self, sql: str, params: tuple[Any, ...] = (), **options: Any
    ) -> tuple[Any, ...] | None:
        rows = await self.fetch_all(sql, params, **options)
        return rows[0] if rows else None

    def params_for(self, fragment: str) -> tuple[Any, ...]:
        """Return the parameters passed to the query matching `fragment`."""

        for sql, params in self.executed:
            if fragment in sql:
                return params
        raise AssertionError(f"No executed query contained {fragment!r}.")


@dataclass
class StubRunContext:
    """The only part of `RunContext` the grocery tools use."""

    deps: Any


class FakeCursor:
    def __init__(self, fetchone_value: object = (0,), fetchall_value: list[tuple] | None = None) -> None:
        self.fetchone_value = fetchone_value
        self.fetchall_value: list[tuple] = list(fetchall_value or [])
        self.rowcount = 0
        self.executed: list[tuple[str, object]] = []

    def execute(self, sql: str, params: object = None) -> None:
        self.executed.append((sql, params))

    def executemany(self, sql: str, seq_of_params: object) -> None:
        self.executed.append((sql, seq_of_params))

    def fetchone(self) -> object:
        return self.fetchone_value

    def fetchall(self) -> list[tuple]:
        return self.fetchall_value

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor

    def cursor(self) -> FakeCursor:
        return self._cursor

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


@pytest.fixture
def product() -> PriceFullProduct:
    return PriceFullProduct(
        item_code="7290001",
        item_name="Milk 3%",
        manufacture_name="Tnuva",
        manufacture_country="IL",
        manufacture_item_description="Milk",
        unit_qty="1",
        quantity="1",
        unit_of_measure="liter",
        is_weighted="0",
        qty_in_package="1",
        item_price="7.90",
        unit_of_measure_price="7.90",
        allow_discount="1",
        item_status="1",
        price_update_time="2026-07-22 03:00:00",
        last_sale_date_time=None,
        item_type="1",
        store_id="001",
        chain_id="7290027600007",
        sub_chain_id="001",
        source_file="PriceFull7290027600007-001-001-20260722-030000.gz",
        extraction_date="2026-07-22",
    )


@pytest.fixture
def store() -> Store:
    return Store(
        chain_id="7290027600007",
        chain_name="Shufersal",
        sub_chain_id="1",
        sub_chain_name="Shufersal Sheli",
        store_id="756",
        bikoret_no="7",
        store_type="1",
        store_name="Sheli Beer Yaakov",
        address="17 Yitzhak Shamir",
        city="2530",
        zip_code="7030336",
        source_file="Stores7290027600007-000-20260816-020.gz",
        extraction_date="2026-08-16",
    )


@pytest.fixture
def promotion() -> Promotion:
    return Promotion(
        chain_id="7290027600007",
        sub_chain_id="001",
        store_id="001",
        bikoret_no="1",
        source_file="PromoFull7290027600007-001-001-20260816-030000.gz",
        extraction_date="2026-08-16",
        promotion_id="100",
        promotion_description="Buy 2 get 1",
        promotion_start_date_time="2026-08-01 00:00:00",
        promotion_end_date_time="2026-08-31 23:59:00",
        promotion_start_hour="0000",
        promotion_end_hour="2359",
        promotion_update_time="2026-08-16 03:00:00",
        allow_multiple_discounts="1",
        club_id="0",
        min_no_of_item_offered="1",
        redemption_limit="0",
        is_gift_item="0",
        additional_is_coupon="0",
        additional_restrictions=None,
        remarks=None,
        promotion_days="1111111",
        groups=[
            PromotionGroup(
                group_id="1",
                min_purchase_amount="20",
                discount_type="1",
                items=[
                    PromotionItem(
                        item_code="123",
                        item_type="1",
                        is_weighted="0",
                        reward_type="1",
                        min_qty="1",
                        max_qty="10",
                        discounted_price="5.90",
                        discounted_price_per_mida="5.90",
                        discount_rate="10",
                    )
                ],
            )
        ],
    )


@pytest.fixture
def fake_db() -> tuple[FakeConnection, FakeCursor]:
    cursor = FakeCursor(fetchone_value=(0,))
    return FakeConnection(cursor), cursor


@pytest.fixture
def patch_loader_connection(
    fake_db: tuple[FakeConnection, FakeCursor],
) -> Iterator[tuple[FakeConnection, FakeCursor]]:
    connection, cursor = fake_db
    with patch(
        "src.database_loader.loader.get_connection",
        return_value=connection,
    ):
        yield connection, cursor


@pytest.fixture
def patch_validation_connection(
    fake_db: tuple[FakeConnection, FakeCursor],
) -> Iterator[tuple[FakeConnection, FakeCursor]]:
    connection, cursor = fake_db
    with patch(
        "src.database_loader.validation.get_connection",
        return_value=connection,
    ):
        yield connection, cursor


def skill_then_tool_model(
    skill: str,
    tool: str,
    answer: str,
    tool_args: dict[str, Any] | None = None,
    keep_calling: bool = False,
) -> Any:
    """A fake model that behaves well: load `skill`, call `tool`, then answer.

    `TestModel` calls tools without loading a skill first, which the chat
    service now refuses (`SkillFirstToolset`). With `keep_calling`, it calls
    the tool again on every step, to exhaust the tool's retry budget.
    """

    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import DeltaToolCall, FunctionModel

    def next_step(messages: list) -> TextPart | ToolCallPart:
        called = {
            part.tool_name
            for message in messages
            if isinstance(message, ModelResponse)
            for part in message.parts
            if isinstance(part, ToolCallPart)
        }
        if "load_skill" not in called:
            return ToolCallPart("load_skill", {"skill_name": skill})
        if keep_calling or tool not in called:
            return ToolCallPart(tool, tool_args or {})
        return TextPart(answer)

    def respond(messages: list, info: Any) -> ModelResponse:
        return ModelResponse(parts=[next_step(messages)])

    async def stream(messages: list, info: Any):
        step = next_step(messages)
        if isinstance(step, TextPart):
            words = step.content.split(" ")
            for index, word in enumerate(words):
                yield word if index == 0 else " " + word
        else:
            yield {0: DeltaToolCall(name=step.tool_name, json_args=step.args_as_json_str())}

    return FunctionModel(respond, stream_function=stream)
