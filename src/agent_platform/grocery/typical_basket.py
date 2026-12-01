"""Curated illustrative Israeli weekly basket for the chat agent.

Built for the Israeli grocery market with local catalogue barcodes (for
example Tnuva, Osem, Sugat). The line list comes from the offline study of
Shufersal, Rami Levy and Victory (`docs/weekly_basket_results.md` /
`docs/weekly_basket_coverage.md`); in chat, `compare_basket_prices` prices
these barcodes at every chain that sells them.

Chat MVP totals only lines that share one barcode across chains. Produce that
uses chain-specific PLUs, and excluded staples (potatoes, chicken), are listed
for transparency but omitted from `compare_basket_prices`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TypicalBasketLine:
    """One line of the illustrative weekly household basket."""

    line_number: int
    name_en: str
    name_he: str
    quantity: float
    quantity_label: str
    item_code: int | None
    include_in_chat_total: bool
    note: str | None = None


@dataclass(frozen=True)
class TypicalWeeklyBasket:
    """The curated basket definition the agent can load without guessing SKUs."""

    name: str
    description: str
    source: str
    lines: list[TypicalBasketLine]
    chat_total_lines: int
    excluded_from_chat_total: list[str] = field(default_factory=list)
    note: str = ""


TYPICAL_WEEKLY_BASKET_LINES: tuple[TypicalBasketLine, ...] = (
    TypicalBasketLine(
        line_number=1,
        name_en="Milk 3% 1 L carton",
        name_he="חלב בקרטון 3% שומן 1 ל",
        quantity=2,
        quantity_label="2 × 1 L",
        item_code=7290004131074,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=2,
        name_en="Eggs 12 L farm",
        name_he="ביצים L 12",
        quantity=1,
        quantity_label="1 × 12 carton",
        item_code=7290001201589,
        include_in_chat_total=True,
        note="Basket-only egg exception in the offline study; still one shared GTIN.",
    ),
    TypicalBasketLine(
        line_number=3,
        name_en="Sliced bread 750 g",
        name_he="לחם פרוס",
        quantity=2,
        quantity_label="2 × ~750 g",
        item_code=7290000497112,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=4,
        name_en="Sugat Thai rice 1 kg",
        name_he='אורז תאילנדי סוגת 1 ק"ג',
        quantity=1,
        quantity_label="1 × 1 kg",
        item_code=7290000211169,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=5,
        name_en="Osem spaghetti 500 g",
        name_he="ספגטי אסם 500 ג",
        quantity=1,
        quantity_label="1 × 500 g",
        item_code=7290000060880,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=6,
        name_en="Loose tomatoes",
        name_he="עגבניות",
        quantity=1,
        quantity_label="1 kg",
        item_code=None,
        include_in_chat_total=False,
        note="Chain-specific PLUs in the offline basket; not one shared barcode.",
    ),
    TypicalBasketLine(
        line_number=7,
        name_en="Cucumbers",
        name_he="מלפפונים",
        quantity=1,
        quantity_label="1 kg",
        item_code=None,
        include_in_chat_total=False,
        note="Chain-specific PLUs in the offline basket; not one shared barcode.",
    ),
    TypicalBasketLine(
        line_number=8,
        name_en="Bananas",
        name_he="בננות",
        quantity=1,
        quantity_label="1 kg",
        item_code=None,
        include_in_chat_total=False,
        note="Chain-specific PLUs in the offline basket; not one shared barcode.",
    ),
    TypicalBasketLine(
        line_number=9,
        name_en="Tnuva bio yogurt 1.5% 200 g",
        name_he="יוגורט ביו תנובה 1.5%",
        quantity=4,
        quantity_label="4 × 200 g",
        item_code=7290000057132,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=10,
        name_en="Palmolive lemon dish soap 1 L",
        name_he="פלמוליב לימון 1 ל",
        quantity=1,
        quantity_label="1 × 1 L",
        item_code=7290004078270,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=11,
        name_en="Touch toilet paper 24 rolls",
        name_he="נייר טואלט",
        quantity=1,
        quantity_label="1 × 24 rolls",
        item_code=7290103704766,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=12,
        name_en="Starkist tuna in water 4×160 g",
        name_he="טונה במים",
        quantity=1,
        quantity_label="1 multipack",
        item_code=7290005287930,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=13,
        name_en="Mia green lentils 1 kg",
        name_he='עדשים ירוקות 1 ק"ג',
        quantity=1,
        quantity_label="1 × 1 kg",
        item_code=7290001041208,
        include_in_chat_total=True,
    ),
    TypicalBasketLine(
        line_number=14,
        name_en="Fresh chicken breast",
        name_he="חזה עוף טרי",
        quantity=1,
        quantity_label="~1 kg",
        item_code=None,
        include_in_chat_total=False,
        note="Excluded from the offline money comparison (not like-for-like across chains).",
    ),
    TypicalBasketLine(
        line_number=15,
        name_en="Potatoes",
        name_he="תפוחי אדמה",
        quantity=1,
        quantity_label="~1 kg",
        item_code=None,
        include_in_chat_total=False,
        note="Excluded from the offline money comparison (no Victory equivalent).",
    ),
)

TYPICAL_WEEKLY_BASKET_NOTE = (
    "Illustrative Israeli small-household weekly basket "
    "(docs/weekly_basket_results.md). Not a national consumption survey. "
    "Chat totals use only shared-barcode lines, priced at every chain that "
    "sells them. Produce "
    "PLUs, potatoes, and chicken are listed but omitted from "
    "compare_basket_prices until chain-specific matching exists in chat."
)


def get_typical_weekly_basket() -> TypicalWeeklyBasket:
    """Return the curated Israeli weekly basket definition."""

    lines = list(TYPICAL_WEEKLY_BASKET_LINES)
    chat_lines = [line for line in lines if line.include_in_chat_total]
    excluded = [
        f"{line.name_en} ({line.note})" if line.note else line.name_en
        for line in lines
        if not line.include_in_chat_total
    ]
    return TypicalWeeklyBasket(
        name="israeli_typical_weekly_basket",
        description=(
            "Illustrative weekly grocery basket for a small Israeli household: "
            "Tnuva milk, farm eggs, "
            "sliced bread, Sugat Thai rice, Osem spaghetti, Tnuva bio yogurt, "
            "dish soap, toilet paper, tuna, lentils, plus Israeli produce / "
            "chicken / potatoes noted separately when barcodes are not shared."
        ),
        source="docs/weekly_basket_results.md",
        lines=lines,
        chat_total_lines=len(chat_lines),
        excluded_from_chat_total=excluded,
        note=TYPICAL_WEEKLY_BASKET_NOTE,
    )


def chat_total_basket_items() -> list[tuple[int, float]]:
    """Barcode + quantity pairs safe to pass to compare_basket_prices."""

    return [
        (line.item_code, line.quantity)
        for line in TYPICAL_WEEKLY_BASKET_LINES
        if line.include_in_chat_total and line.item_code is not None
    ]


def english_name_for_item_code(item_code: int) -> str | None:
    """Return the curated English label for a known basket barcode, if any."""

    for line in TYPICAL_WEEKLY_BASKET_LINES:
        if line.item_code == item_code:
            return line.name_en
    return None
