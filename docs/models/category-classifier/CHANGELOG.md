# Changelog — category-classifier
Owner: samguercho
Task: Assign one of 12 main categories to a comparable product from its name and manufacturer (TF-IDF + Linear SVM, ADR 0006).
Depends on:
Next step: Retrain as 1.0.1 on the home server (same labels, fixed order); then review a larger sample of predictions (a 40-product review suggested 75–80 % on unlabeled products, below the held-out score); retrain as 1.1.0 when labels or corrections change, or when scikit-learn is upgraded.

## 1.0.1 — 2026-11-28 — stage: released
- **Change:** one change: the labels are read in a fixed order (`ORDER BY item_code` in `LABELS_SQL`). Same labels, features and model.
- **Why:** 1.0.0 scored 0.8683 locally and 0.8866 on the home server with the same 5,465 labels. The held-out split and the fitted model depend on row order, which PostgreSQL does not guarantee without `ORDER BY`: on the same labels, file order, sorted and shuffled orders gave 0.839, 0.8695 and 0.8683. Training was therefore not reproducible across databases.
- **Evaluation:** 5,465 labels, ordered by barcode: held-out accuracy 0.8695, macro-F1 0.8546 (n=820), identical on every database holding the same labels.
- **Findings:** a single 820-product split varies by about ±2–3 points with the split alone; differences below that between versions are noise.
- **Decision / next:** retrain on the home server as 1.0.1 (`classify train --version 1.0.1`); its metadata should show 0.8695 / 0.8546.

## 1.0.0 — 2026-11-28 — stage: released
- **Change:** first saved model. Trained once from the labels in `grocery.product_classification` (method `supercompare_silver`, `include_in_analysis` true) with `python -m src.database_loader.classify train --version 1.0.0`, saved to the `models` volume (`data/models/category_classifier`, model + `metadata.json`). Every refresh loads it and classifies only comparable products without a category; it never retrains. Model and labels stay out of the public repository and image.
- **Why:** the home server had no categories; retraining at each refresh would change the model silently every day.
- **Data:** 5,465 labels (5,482 SuperCompare labels with `manual_category_corrections.csv` applied, minus 17 excluded from analysis); features: recovered full item names (after the per-chain name fix) + manufacturer. scikit-learn 1.9.0.
- **Evaluation:** stratified 70/15/15 split, scored on the untouched 15 %: accuracy 0.8683, macro-F1 0.8544 (n=820) locally; the model actually saved on the home server (21:37 UTC) scored 0.8866 / 0.8725 on the same labels, because the label order differed (fixed in 1.0.1). ADR 0006 baseline on cut names: 0.8706 / 0.8622.
- **Findings:** on the 8,884 unlabeled comparable products the error rate looks higher than held-out (a 40-product review: about 8–10 mistakes, e.g. mustard → Household, Powerade → Dairy, candles → Frozen, bread → Pantry). Unlabeled products differ from the mainstream products SuperCompare labels.
- **Decision / next:** in use for unlabeled products, marked `tfidf_linear_svm` so they can be filtered; labels always win over predictions. Next: a larger review and label corrections, then 1.1.0.
