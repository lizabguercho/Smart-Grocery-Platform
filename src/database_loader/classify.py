"""Train the category classifier from the labels in the database, and use it at refresh.

    uv run python -m src.database_loader.classify train --version 1.0.0   # deliberate, then a changelog entry
    uv run python -m src.database_loader.classify predict                 # what the refresh runs

On the home server:
    docker compose --profile tools run --rm --entrypoint python etl -m src.database_loader.classify train --version 1.0.0

Training reads every label in grocery.product_classification (any method that
is not a model method, kept in analysis) and saves the model to
CATEGORY_MODEL_DIR (a Docker volume on the server). Prediction loads that saved
model and classifies only the comparable products that have no category yet;
it never retrains, and never touches an existing label or prediction.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

from src.data_extraction.data_extraction_config import CATEGORY_MODEL_DIR
from src.database_loader.categories import MODEL_METHODS, CategoryRow, load_rows
from src.database_loader.connection import get_connection
from src.product_classification import category_model

LOGGER = logging.getLogger(__name__)

LABELS_SQL = """
SELECT pc.item_code::text, COALESCE(p.item_name, ''), p.manufacture_name,
       pc.category, pc.classification_method
FROM grocery.product_classification AS pc
JOIN grocery.products AS p USING (item_code)
WHERE pc.classification_method <> ALL(%s)
  AND pc.include_in_analysis
ORDER BY pc.item_code  -- a fixed order gives the same split, model and score on every database
"""
UNCLASSIFIED_SQL = """
SELECT c.item_code::text, COALESCE(p.item_name, ''), p.manufacture_name
FROM grocery.price_comparison AS c
JOIN grocery.products AS p USING (item_code)
LEFT JOIN grocery.product_classification AS pc USING (item_code)
WHERE pc.item_code IS NULL
ORDER BY c.item_code
"""
TRAINED_LOG = (
    "Saved category model %s to %s: %d labels, held-out accuracy %.4f, macro-F1 %.4f (n=%d)"
)
PREDICTED_LOG = "Category model %s classified %d new comparable product(s): %s"
NOTHING_TO_CLASSIFY_LOG = "Every comparable product has a category; nothing to classify"


def _fetch(connection, sql: str, params: tuple | None = None) -> list[tuple]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def fetch_labels(connection) -> pd.DataFrame:
    rows = _fetch(connection, LABELS_SQL, (list(MODEL_METHODS),))
    return pd.DataFrame(
        rows, columns=["item_code", "item_name", "manufacture_name", "category", "method"]
    )


def fetch_unclassified(connection) -> pd.DataFrame:
    rows = _fetch(connection, UNCLASSIFIED_SQL)
    return pd.DataFrame(rows, columns=["item_code", "item_name", "manufacture_name"])


def train_model(version: str, model_dir: Path = CATEGORY_MODEL_DIR,
                connect: Callable[[], Any] = get_connection) -> category_model.ModelMetadata:
    """Train from the database labels and save; returns the new model's metadata."""

    with connect() as connection:
        labels = fetch_labels(connection)
    if labels.empty:
        raise category_model.CategoryModelError("no labels in grocery.product_classification")
    pipeline, metadata = category_model.train(
        labels, version, label_methods=dict(Counter(labels["method"]))
    )
    category_model.save(pipeline, metadata, model_dir)
    LOGGER.info(TRAINED_LOG, version, model_dir, metadata.labels, metadata.holdout_accuracy,
                metadata.holdout_macro_f1, metadata.holdout_size)
    return metadata


def classify_new_products(model_dir: Path = CATEGORY_MODEL_DIR,
                          connect: Callable[[], Any] = get_connection) -> int:
    """Classify comparable products without a category with the saved model.

    With nothing to classify (e.g. a fresh database) no model is needed. Otherwise
    raises CategoryModelError when no usable model is saved (never retrains).
    """

    with connect() as connection:
        unclassified = fetch_unclassified(connection)
        if unclassified.empty:
            LOGGER.info(NOTHING_TO_CLASSIFY_LOG)
            return 0
        pipeline, metadata = category_model.load(model_dir)
        categories = category_model.predict(pipeline, unclassified)
        rows = [
            CategoryRow(
                item_code=int(code), category=category, subcategory=None,
                include_in_analysis=True, classification_method=metadata.method,
                classification_confidence=None,
            )
            for code, category in zip(unclassified["item_code"], categories, strict=True)
        ]
        load_rows(connection, rows)
        connection.commit()
    LOGGER.info(PREDICTED_LOG, metadata.version, len(rows), dict(Counter(categories)))
    return len(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("train", help="Train from the database labels and save the model.")
    train.add_argument("--version", required=True, help="Model version, e.g. 1.0.0 (see its changelog).")
    train.add_argument("--model-dir", type=Path, default=CATEGORY_MODEL_DIR)
    predict = commands.add_parser("predict", help="Classify new comparable products with the saved model.")
    predict.add_argument("--model-dir", type=Path, default=CATEGORY_MODEL_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    if args.command == "train":
        train_model(args.version, args.model_dir)
    else:
        classify_new_products(args.model_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
