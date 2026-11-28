"""Load product categories from a CSV file into grocery.product_classification.

    uv run python -m src.database_loader.categories <product_classification.csv>

On the home server (the file sits next to compose.yaml):
    docker compose --profile tools run --rm -v "${PWD}\\product_classification.csv:/tmp/product_classification.csv:ro" --entrypoint python etl -m src.database_loader.categories /tmp/product_classification.csv

The file has one row per barcode with the columns of the table: item_code,
category, subcategory, include_in_analysis, classification_method,
classification_confidence. It is built outside the image (the labels come from
SuperCompare and stay out of this public repository; predictions come from the
category classifier, ADR 0006).

A model prediction never replaces a label: a row whose method is a model method
only overwrites another prediction. Labels (any other method) always win.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from src.database_loader.connection import get_connection

LOGGER = logging.getLogger(__name__)

# Methods whose rows are model output; every other method is treated as a label.
MODEL_METHODS = ("tfidf_linear_svm",)
TRUE_VALUES = frozenset({"true", "t", "1", "yes"})
FALSE_VALUES = frozenset({"false", "f", "0", "no"})
REQUIRED_COLUMNS = ("item_code", "category", "classification_method")

UPSERT_SQL = """
INSERT INTO grocery.product_classification (
    item_code, category, subcategory, include_in_analysis,
    classification_method, classification_confidence
)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (item_code) DO UPDATE SET
    category = EXCLUDED.category,
    subcategory = EXCLUDED.subcategory,
    include_in_analysis = EXCLUDED.include_in_analysis,
    classification_method = EXCLUDED.classification_method,
    classification_confidence = EXCLUDED.classification_confidence
WHERE EXCLUDED.classification_method <> ALL(%s)
   OR grocery.product_classification.classification_method = ANY(%s)
"""
COUNT_SQL = """
SELECT classification_method, count(*)
FROM grocery.product_classification
GROUP BY 1 ORDER BY 2 DESC
"""


class CategoryFileError(ValueError):
    """The categories file is missing a column or has an unusable row."""


@dataclass(frozen=True)
class CategoryRow:
    item_code: int
    category: str
    subcategory: str | None
    include_in_analysis: bool
    classification_method: str
    classification_confidence: float | None

    def as_params(self) -> tuple:
        return (
            self.item_code, self.category, self.subcategory, self.include_in_analysis,
            self.classification_method, self.classification_confidence,
            list(MODEL_METHODS), list(MODEL_METHODS),
        )


def _text(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _bool(value: str | None, line: int) -> bool:
    text = (value or "").strip().lower()
    if not text or text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise CategoryFileError(f"line {line}: include_in_analysis is not a boolean: {value!r}")


def _confidence(value: str | None, line: int) -> float | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as error:
        raise CategoryFileError(f"line {line}: classification_confidence is not a number: {value!r}") from error


def read_rows(lines: Iterable[str]) -> Iterator[CategoryRow]:
    """Parse and validate the file; raises CategoryFileError on the first bad row."""

    reader = csv.DictReader(lines)
    missing = [column for column in REQUIRED_COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise CategoryFileError(f"missing column(s): {', '.join(missing)}")
    seen: set[int] = set()
    for line, row in enumerate(reader, start=2):
        code = (row.get("item_code") or "").strip()
        if not code.isdigit():
            raise CategoryFileError(f"line {line}: item_code is not a barcode: {code!r}")
        item_code = int(code)
        if item_code in seen:
            raise CategoryFileError(f"line {line}: duplicate item_code {item_code}")
        seen.add(item_code)
        category = _text(row.get("category"))
        method = _text(row.get("classification_method"))
        if category is None or method is None:
            raise CategoryFileError(f"line {line}: category and classification_method are required")
        yield CategoryRow(
            item_code=item_code,
            category=category,
            subcategory=_text(row.get("subcategory")),
            include_in_analysis=_bool(row.get("include_in_analysis"), line),
            classification_method=method,
            classification_confidence=_confidence(row.get("classification_confidence"), line),
        )


def load_rows(connection, rows: Iterable[CategoryRow]) -> int:
    """Upsert the rows (one transaction); returns how many were sent."""

    params = [row.as_params() for row in rows]
    with connection.cursor() as cursor:
        cursor.executemany(UPSERT_SQL, params)
    return len(params)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="CSV file of categories, one row per barcode.")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    with args.path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(read_rows(handle))  # validate the whole file before writing anything
    LOGGER.info("%d rows in %s: %s", len(rows), args.path,
                dict(Counter(row.classification_method for row in rows)))
    with get_connection() as connection:
        sent = load_rows(connection, rows)
        connection.commit()
        with connection.cursor() as cursor:
            cursor.execute(COUNT_SQL)
            totals = cursor.fetchall()
    LOGGER.info("sent %d rows; product_classification now: %s", sent, dict(totals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
