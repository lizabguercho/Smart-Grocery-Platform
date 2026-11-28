# Changelog — category-classifier
Owner: samguercho
Task: Assign one of 12 main categories to a comparable product from its name and manufacturer (TF-IDF + Linear SVM, ADR 0006).
Depends on:
Next step: Review a larger sample of predictions (a 40-product review suggested 75–80 % on unlabeled products, below the held-out score); retrain as 1.1.0 when labels or corrections change, or when scikit-learn is upgraded.

## 1.0.0 — 2026-11-28 — stage: released
- **Change:** first saved model. Trained once from the labels in `grocery.product_classification` (method `supercompare_silver`, `include_in_analysis` true) with `python -m src.database_loader.classify train --version 1.0.0`, saved to the `models` volume (`data/models/category_classifier`, model + `metadata.json`). Every refresh loads it and classifies only comparable products without a category; it never retrains. Model and labels stay out of the public repository and image.
- **Why:** the home server had no categories; retraining at each refresh would change the model silently every day.
- **Data:** 5,465 labels (5,482 SuperCompare labels with `manual_category_corrections.csv` applied, minus 17 excluded from analysis); features: recovered full item names (after the per-chain name fix) + manufacturer. scikit-learn 1.9.0.
- **Evaluation:** stratified 70/15/15 split, scored on the untouched 15 %: accuracy 0.8683, macro-F1 0.8544 (n=820). ADR 0006 baseline on cut names: 0.8706 / 0.8622, the same within noise.
- **Findings:** on the 8,884 unlabeled comparable products the error rate looks higher than held-out (a 40-product review: about 8–10 mistakes, e.g. mustard → Household, Powerade → Dairy, candles → Frozen, bread → Pantry). Unlabeled products differ from the mainstream products SuperCompare labels.
- **Decision / next:** in use for unlabeled products, marked `tfidf_linear_svm` so they can be filtered; labels always win over predictions. Next: a larger review and label corrections, then 1.1.0.
