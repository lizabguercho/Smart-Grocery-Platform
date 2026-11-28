"""Tests for the product-category loader (no database)."""

from __future__ import annotations

import pytest

from src.database_loader import categories

HEADER = "item_code,category,subcategory,include_in_analysis,classification_method,classification_confidence\n"


def rows(*lines: str) -> list[categories.CategoryRow]:
    return list(categories.read_rows([HEADER, *(line + "\n" for line in lines)]))


def test_read_rows_parses_labels_and_predictions() -> None:
    label, prediction = rows(
        "7290000066318,Snacks,Salty Snacks,True,supercompare_silver,",
        "80052760,Snacks,,,tfidf_linear_svm,0.72",
    )
    assert label == categories.CategoryRow(
        7290000066318, "Snacks", "Salty Snacks", True, "supercompare_silver", None
    )
    assert prediction.subcategory is None
    assert prediction.include_in_analysis is True  # empty means included
    assert prediction.classification_confidence == 0.72


def test_include_in_analysis_false_is_kept() -> None:
    (row,) = rows("52070082,Dairy,Milk,False,supercompare_silver,")
    assert row.include_in_analysis is False


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("abc,Snacks,,True,supercompare_silver,", "not a barcode"),
        ("1,,,True,supercompare_silver,", "required"),
        ("1,Snacks,,maybe,supercompare_silver,", "not a boolean"),
        ("1,Snacks,,True,supercompare_silver,high", "not a number"),
    ],
)
def test_bad_rows_are_rejected_with_their_line(line: str, message: str) -> None:
    with pytest.raises(categories.CategoryFileError, match=f"line 2: .*{message}"):
        rows(line)


def test_duplicate_barcode_is_rejected() -> None:
    with pytest.raises(categories.CategoryFileError, match="duplicate"):
        rows("1,Snacks,,True,supercompare_silver,", "1,Dairy,,True,tfidf_linear_svm,")


def test_missing_column_is_rejected() -> None:
    with pytest.raises(categories.CategoryFileError, match="missing column"):
        list(categories.read_rows(["item_code,category\n", "1,Snacks\n"]))


def test_predictions_never_overwrite_labels() -> None:
    # The guard is in SQL: an incoming model row only updates an existing model row.
    sql = categories.UPSERT_SQL
    assert "EXCLUDED.classification_method <> ALL(%s)" in sql
    assert "grocery.product_classification.classification_method = ANY(%s)" in sql
    (row,) = rows("1,Snacks,,True,tfidf_linear_svm,")
    assert row.as_params()[-2:] == (list(categories.MODEL_METHODS), list(categories.MODEL_METHODS))


class FakeCursor:
    def __init__(self) -> None:
        self.executed: list[tuple[str, list]] = []

    def executemany(self, sql, params) -> None:
        self.executed.append((sql, list(params)))

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeConnection:
    def __init__(self) -> None:
        self.cursor_ = FakeCursor()

    def cursor(self) -> FakeCursor:
        return self.cursor_


def test_load_rows_sends_every_row_in_one_call() -> None:
    connection = FakeConnection()
    sent = categories.load_rows(connection, rows(
        "1,Snacks,,True,supercompare_silver,", "2,Dairy,,True,tfidf_linear_svm,"
    ))
    assert sent == 2
    (sql, params), = connection.cursor_.executed
    assert "INSERT INTO grocery.product_classification" in sql
    assert [p[0] for p in params] == [1, 2]
