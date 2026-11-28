"""Tests for the saved category model and the refresh's classify step (no database)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.database_loader import classify
from src.product_classification import category_model

WORDS = {
    "Dairy & Eggs": ["חלב", "גבינה", "יוגורט", "חמאה", "שמנת"],
    "Beverages": ["מים", "מיץ", "קולה", "סודה", "בירה"],
    "Snacks & Sweets": ["שוקולד", "במבה", "ביסלי", "וופל", "סוכריות"],
}


def labeled_frame(per_word: int = 4) -> pd.DataFrame:
    rows = []
    code = 1
    for category, words in WORDS.items():
        for word in words:
            for size in range(per_word):
                rows.append({
                    "item_code": str(code), "item_name": f"{word} {100 + size} גרם",
                    "manufacture_name": None, "category": category,
                })
                code += 1
    return pd.DataFrame(rows)


@pytest.fixture
def trained(tmp_path: Path):
    pipeline, metadata = category_model.train(labeled_frame(), "1.0.0", {"supercompare_silver": 60})
    directory = tmp_path / "category_classifier"
    category_model.save(pipeline, metadata, directory)
    return directory, metadata


def test_train_records_scores_and_versions(trained) -> None:
    _, metadata = trained
    assert metadata.version == "1.0.0"
    assert metadata.labels == 60
    assert metadata.method == category_model.PREDICTION_METHOD
    assert metadata.categories == sorted(WORDS)
    assert metadata.holdout_size > 0
    assert 0.0 <= metadata.holdout_accuracy <= 1.0
    assert metadata.label_methods == {"supercompare_silver": 60}


def test_saved_model_reloads_and_predicts(trained) -> None:
    directory, _ = trained
    pipeline, metadata = category_model.load(directory)
    frame = pd.DataFrame({"item_name": ["חלב 3% 1 ליטר", "שוקולד מריר"], "manufacture_name": [None, "עלית"]})
    assert list(category_model.predict(pipeline, frame)) == ["Dairy & Eggs", "Snacks & Sweets"]
    assert metadata.version == "1.0.0"


def test_predict_on_nothing_returns_nothing(trained) -> None:
    pipeline, _ = category_model.load(trained[0])
    empty = pd.DataFrame(columns=["item_name", "manufacture_name"])
    assert list(category_model.predict(pipeline, empty)) == []


def test_missing_model_is_reported(tmp_path: Path) -> None:
    with pytest.raises(category_model.ModelNotFoundError):
        category_model.load(tmp_path / "nothing-here")


def test_model_from_another_sklearn_version_is_refused(trained) -> None:
    directory, _ = trained
    path = directory / category_model.METADATA_FILE
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["sklearn_version"] = "0.0.1"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(category_model.IncompatibleModelError, match="retrain"):
        category_model.load(directory)


def test_save_replaces_the_previous_model_and_keeps_one_backup(trained) -> None:
    directory, _ = trained
    pipeline, metadata = category_model.train(labeled_frame(), "1.1.0")
    category_model.save(pipeline, metadata, directory)
    assert category_model.read_metadata(directory).version == "1.1.0"
    previous = directory.with_name(directory.name + ".previous")
    assert category_model.read_metadata(previous).version == "1.0.0"
    assert not directory.with_name(directory.name + ".new").exists()


def test_training_refuses_categories_with_too_few_labels() -> None:
    frame = labeled_frame()
    frame.loc[0, "category"] = "Baby"  # a single label
    with pytest.raises(category_model.CategoryModelError, match="Baby"):
        category_model.train(frame, "1.0.0")


class FakeCursor:
    def __init__(self, results: dict[str, list[tuple]]) -> None:
        self.results = results
        self.last: list[tuple] = []
        self.written: list[tuple] = []

    def execute(self, sql, params=None) -> None:
        self.last = next((rows for key, rows in self.results.items() if key in sql), [])

    def executemany(self, sql, params) -> None:
        self.written.extend(params)

    def fetchall(self):
        return self.last

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor
        self.committed = False

    def cursor(self) -> FakeCursor:
        return self._cursor

    def commit(self) -> None:
        self.committed = True

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


def test_classify_new_products_writes_predictions_for_unclassified_only(trained) -> None:
    cursor = FakeCursor({"LEFT JOIN grocery.product_classification": [
        ("7290000000001", "יוגורט 150 גרם", None),
        ("7290000000002", "מיץ תפוזים 1 ליטר", "פריגת"),
    ]})
    connection = FakeConnection(cursor)

    count = classify.classify_new_products(trained[0], connect=lambda: connection)

    assert count == 2
    assert connection.committed
    assert [(p[0], p[1], p[4]) for p in cursor.written] == [
        (7290000000001, "Dairy & Eggs", "tfidf_linear_svm"),
        (7290000000002, "Beverages", "tfidf_linear_svm"),
    ]


def test_nothing_to_classify_needs_no_model(tmp_path: Path) -> None:
    connection = FakeConnection(FakeCursor({}))  # a fresh database: no comparable products

    assert classify.classify_new_products(tmp_path / "none", connect=lambda: connection) == 0
    assert not connection.committed


def test_classify_without_a_saved_model_writes_nothing(tmp_path: Path) -> None:
    cursor = FakeCursor({"LEFT JOIN grocery.product_classification": [("1", "חלב", None)]})
    with pytest.raises(category_model.ModelNotFoundError):
        classify.classify_new_products(tmp_path / "none", connect=lambda: FakeConnection(cursor))
    assert cursor.written == []


def test_train_model_reads_labels_and_saves(tmp_path: Path) -> None:
    frame = labeled_frame()
    rows = [(r.item_code, r.item_name, r.manufacture_name, r.category, "supercompare_silver")
            for r in frame.itertuples(index=False)]
    cursor = FakeCursor({"FROM grocery.product_classification AS pc": rows})

    metadata = classify.train_model("1.0.0", tmp_path / "model", connect=lambda: FakeConnection(cursor))

    assert metadata.labels == len(frame)
    assert metadata.label_methods == {"supercompare_silver": len(frame)}
    assert category_model.read_metadata(tmp_path / "model").version == "1.0.0"


def test_labels_are_read_in_a_fixed_order() -> None:
    # The held-out split and the fitted model depend on row order (0.839 to 0.887
    # accuracy on the same 5,465 labels): without ORDER BY, two databases differ.
    assert "ORDER BY pc.item_code" in classify.LABELS_SQL


def test_training_is_reproducible_for_the_same_rows() -> None:
    frame = labeled_frame()
    _, first = category_model.train(frame, "1.0.1")
    _, second = category_model.train(frame.copy(), "1.0.1")
    assert (first.holdout_accuracy, first.holdout_macro_f1) == (second.holdout_accuracy, second.holdout_macro_f1)
