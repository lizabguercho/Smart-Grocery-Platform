"""The saved category classifier: train once, save, reuse at every refresh.

TF-IDF + Linear SVM on item name + manufacturer (ADR 0006), bundled in one
scikit-learn pipeline. A model is saved with a metadata file (version, date,
labels, held-out scores, scikit-learn version). Loading refuses a model saved
by another scikit-learn version, because a pickled model is not guaranteed to
behave the same after an upgrade: retrain deliberately instead (a new version
in docs/models/category-classifier/CHANGELOG.md).
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline

from src.product_classification.category_classifier import (
    FEATURE_ITEM_NAME_AND_MANUFACTURER,
    MODEL_LINEAR_SVM,
    build_feature_text,
    make_model,
    stratified_train_val_test,
)

MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"
PREDICTION_METHOD = "tfidf_linear_svm"
MIN_LABELS_PER_CATEGORY = 7  # the 70/15/15 stratified split needs a few rows per class


class CategoryModelError(RuntimeError):
    """The saved model cannot be used."""


class ModelNotFoundError(CategoryModelError):
    """No model has been trained into this folder yet."""


class IncompatibleModelError(CategoryModelError):
    """The model was saved by another scikit-learn version."""


@dataclass(frozen=True)
class ModelMetadata:
    version: str
    trained_at: str
    sklearn_version: str
    method: str
    model: str
    features: str
    labels: int
    label_methods: dict[str, int]
    categories: list[str]
    holdout_size: int
    holdout_accuracy: float
    holdout_macro_f1: float
    notes: list[str] = field(default_factory=list)


def feature_texts(frame: pd.DataFrame) -> list[str]:
    return [
        build_feature_text(item_name, manufacturer, include_manufacturer=True)
        for item_name, manufacturer in zip(frame["item_name"], frame["manufacture_name"], strict=True)
    ]


def build_pipeline() -> Pipeline:
    return Pipeline([("tfidf", TfidfVectorizer()), ("model", make_model(MODEL_LINEAR_SVM))])


def train(labeled: pd.DataFrame, version: str, label_methods: dict[str, int] | None = None) -> tuple[Pipeline, ModelMetadata]:
    """Score on a held-out split, then fit on every label.

    `labeled` needs item_name, manufacture_name and category columns.
    """

    counts = Counter(labeled["category"])
    too_small = sorted(category for category, n in counts.items() if n < MIN_LABELS_PER_CATEGORY)
    if too_small:
        raise CategoryModelError(f"too few labels to train for: {', '.join(too_small)}")

    train_part, _validation, test_part = stratified_train_val_test(labeled)
    scorer = build_pipeline().fit(feature_texts(train_part), train_part["category"])
    predicted = scorer.predict(feature_texts(test_part))
    accuracy = float(accuracy_score(test_part["category"], predicted))
    macro_f1 = float(f1_score(test_part["category"], predicted, average="macro"))

    pipeline = build_pipeline().fit(feature_texts(labeled), labeled["category"])
    metadata = ModelMetadata(
        version=version,
        trained_at=datetime.now(tz=UTC).isoformat(timespec="seconds"),
        sklearn_version=sklearn.__version__,
        method=PREDICTION_METHOD,
        model=MODEL_LINEAR_SVM,
        features=FEATURE_ITEM_NAME_AND_MANUFACTURER,
        labels=len(labeled),
        label_methods=dict(label_methods or {}),
        categories=sorted(counts),
        holdout_size=len(test_part),
        holdout_accuracy=round(accuracy, 4),
        holdout_macro_f1=round(macro_f1, 4),
    )
    return pipeline, metadata


def save(pipeline: Pipeline, metadata: ModelMetadata, directory: Path) -> None:
    """Write model + metadata to a temporary folder, then swap it in."""

    directory.parent.mkdir(parents=True, exist_ok=True)
    staging = directory.with_name(directory.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    joblib.dump(pipeline, staging / MODEL_FILE)
    (staging / METADATA_FILE).write_text(json.dumps(asdict(metadata), indent=2), encoding="utf-8")
    previous = directory.with_name(directory.name + ".previous")
    shutil.rmtree(previous, ignore_errors=True)
    if directory.exists():
        directory.rename(previous)
    staging.rename(directory)


def read_metadata(directory: Path) -> ModelMetadata:
    path = directory / METADATA_FILE
    if not path.exists() or not (directory / MODEL_FILE).exists():
        raise ModelNotFoundError(f"no saved category model in {directory}; train one first")
    return ModelMetadata(**json.loads(path.read_text(encoding="utf-8")))


def load(directory: Path) -> tuple[Pipeline, ModelMetadata]:
    metadata = read_metadata(directory)
    if metadata.sklearn_version != sklearn.__version__:
        raise IncompatibleModelError(
            f"category model {metadata.version} was saved with scikit-learn "
            f"{metadata.sklearn_version}, this is {sklearn.__version__}: retrain it"
        )
    return joblib.load(directory / MODEL_FILE), metadata


def predict(pipeline: Pipeline, frame: pd.DataFrame) -> Sequence[str]:
    if frame.empty:
        return []
    return list(pipeline.predict(feature_texts(frame)))
