"""Analyze potential cross-chain savings on the verified three-chain catalog.

Reads prices from PostgreSQL (read-only) and keeps only barcodes marked
``valid`` in ``data/processed/comparability_audit.csv``. Does not create or
modify any database tables.

Savings formula (same idea as the agent ``percent_saving`` tool)::

    (max_price - min_price) / max_price * 100

Statistical outliers on that percentage are removed with the Tukey IQR rule
(values above Q3 + 1.5 * IQR) so headline CV metrics stay reliable.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.database_loader.connection import get_connection

ROOT = Path(__file__).resolve().parents[1]
AUDIT_CSV = ROOT / "data" / "processed" / "comparability_audit.csv"
PRODUCTS_CSV = ROOT / "data" / "processed" / "potential_savings_by_product.csv"
SUMMARY_CSV = ROOT / "data" / "processed" / "potential_savings_summary.csv"
TOP10_CSV = ROOT / "data" / "processed" / "potential_savings_top10.csv"

CHAIN_COLUMNS = {
    "shufersal_price": "Shufersal",
    "rami_levy_price": "Rami Levy",
    "victory_price": "Victory",
}


def fetch_three_chain_prices() -> pd.DataFrame:
    """Load three-chain, analysis-eligible rows from the existing view."""

    query = """
        SELECT
            item_code,
            item_name,
            manufacture_name,
            category,
            subcategory,
            shufersal_price,
            rami_levy_price,
            victory_price,
            cheapest_chain,
            cheapest_price,
            highest_price
        FROM grocery.v_price_comparison_with_categories
        WHERE include_in_analysis IS TRUE
          AND (
                CASE WHEN shufersal_price > 0 THEN 1 ELSE 0 END
              + CASE WHEN rami_levy_price > 0 THEN 1 ELSE 0 END
              + CASE WHEN victory_price > 0 THEN 1 ELSE 0 END
              ) = 3
        ORDER BY item_code
    """
    columns = [
        "item_code",
        "item_name",
        "manufacture_name",
        "category",
        "subcategory",
        "shufersal_price",
        "rami_levy_price",
        "victory_price",
        "cheapest_chain",
        "cheapest_price",
        "highest_price",
    ]
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query)
            rows = cursor.fetchall()

    frame = pd.DataFrame(rows, columns=columns)
    for column in CHAIN_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["item_code"] = frame["item_code"].astype(str)
    return frame


def load_audit_valid_codes() -> set[str]:
    """Return barcodes the comparability audit marked as valid."""

    audit = pd.read_csv(
        AUDIT_CSV,
        dtype={"item_code": str},
        usecols=["item_code", "proposed_status", "chains_compared"],
    )
    valid = audit[
        (audit["proposed_status"] == "valid") & (audit["chains_compared"] == 3)
    ]
    return set(valid["item_code"].astype(str))


def chain_for_price(row: pd.Series, target_price: float) -> str:
    """Return the chain name(s) that match a min or max price."""

    matches = [
        name
        for column, name in CHAIN_COLUMNS.items()
        if pd.notna(row[column]) and float(row[column]) == float(target_price)
    ]
    return " / ".join(matches) if matches else ""


def build_savings_table(prices: pd.DataFrame, valid_codes: set[str]) -> pd.DataFrame:
    """Filter to audit-valid rows and compute savings percentages."""

    work = prices[prices["item_code"].isin(valid_codes)].copy()

    # Drop missing / non-positive prices (should already be filtered by SQL).
    complete = (
        work["shufersal_price"].gt(0)
        & work["rami_levy_price"].gt(0)
        & work["victory_price"].gt(0)
    )
    work = work.loc[complete].copy()

    price_matrix = work[list(CHAIN_COLUMNS.keys())]
    work["min_price"] = price_matrix.min(axis=1)
    work["max_price"] = price_matrix.max(axis=1)
    work["absolute_saving"] = (work["max_price"] - work["min_price"]).round(2)
    work["savings_pct"] = (
        (work["max_price"] - work["min_price"]) / work["max_price"] * 100
    ).round(4)
    work["cheapest_chains"] = work.apply(
        lambda row: chain_for_price(row, row["min_price"]), axis=1
    )
    work["most_expensive_chains"] = work.apply(
        lambda row: chain_for_price(row, row["max_price"]), axis=1
    )
    return work.reset_index(drop=True)


def mark_iqr_outliers(frame: pd.DataFrame) -> tuple[pd.DataFrame, float, float, float]:
    """Flag Tukey IQR outliers on savings_pct (upper fence only)."""

    q1 = float(frame["savings_pct"].quantile(0.25))
    q3 = float(frame["savings_pct"].quantile(0.75))
    iqr = q3 - q1
    upper_fence = q3 + 1.5 * iqr
    marked = frame.copy()
    marked["is_outlier"] = marked["savings_pct"] > upper_fence
    return marked, q1, q3, upper_fence


def summarize(frame: pd.DataFrame, label: str) -> dict[str, float | int | str]:
    """Compute max / mean / median / 95th percentile savings."""

    series = frame["savings_pct"]
    return {
        "dataset": label,
        "product_count": int(len(frame)),
        "max_savings_pct": round(float(series.max()), 2),
        "avg_savings_pct": round(float(series.mean()), 2),
        "median_savings_pct": round(float(series.median()), 2),
        "p95_savings_pct": round(float(series.quantile(0.95)), 2),
    }


def main() -> None:
    print("Loading three-chain prices from grocery.v_price_comparison_with_categories...")
    prices = fetch_three_chain_prices()
    print(f"  DB three-chain include_in_analysis rows: {len(prices):,}")

    print(f"Loading audit-valid barcodes from {AUDIT_CSV.name}...")
    valid_codes = load_audit_valid_codes()
    print(f"  Audit-valid three-chain barcodes: {len(valid_codes):,}")

    savings = build_savings_table(prices, valid_codes)
    print(f"  Products after valid + complete-price filter: {len(savings):,}")

    marked, q1, q3, upper_fence = mark_iqr_outliers(savings)
    reliable = marked.loc[~marked["is_outlier"]].copy()
    print(
        f"  IQR fence: Q1={q1:.2f}, Q3={q3:.2f}, upper={upper_fence:.2f} "
        f"→ removed {int(marked['is_outlier'].sum())} outliers, "
        f"kept {len(reliable):,}"
    )

    summary_rows = [
        summarize(marked, "verified_three_chains_before_outlier_filter"),
        summarize(reliable, "verified_three_chains_iqr_trimmed"),
    ]
    summary = pd.DataFrame(summary_rows)

    product_columns = [
        "item_code",
        "item_name",
        "manufacture_name",
        "category",
        "shufersal_price",
        "rami_levy_price",
        "victory_price",
        "min_price",
        "max_price",
        "absolute_saving",
        "savings_pct",
        "cheapest_chains",
        "most_expensive_chains",
        "is_outlier",
    ]
    products_out = marked[product_columns].sort_values(
        "savings_pct", ascending=False
    )
    top10 = (
        reliable.sort_values("savings_pct", ascending=False)
        .head(10)[product_columns]
        .copy()
    )

    PRODUCTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    products_out.to_csv(PRODUCTS_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)
    top10.to_csv(TOP10_CSV, index=False)

    print("\n=== Summary (savings % = (max - min) / max * 100) ===")
    print(summary.to_string(index=False))
    print("\n=== Top 10 (IQR-trimmed, highest savings %) ===")
    print(
        top10[
            [
                "item_code",
                "item_name",
                "shufersal_price",
                "rami_levy_price",
                "victory_price",
                "savings_pct",
                "cheapest_chains",
                "most_expensive_chains",
            ]
        ].to_string(index=False)
    )
    print(f"\nWrote {PRODUCTS_CSV}")
    print(f"Wrote {SUMMARY_CSV}")
    print(f"Wrote {TOP10_CSV}")
    print(
        "\nCV-ready headline (IQR-trimmed): "
        f"avg {summary_rows[1]['avg_savings_pct']}% | "
        f"median {summary_rows[1]['median_savings_pct']}% | "
        f"p95 {summary_rows[1]['p95_savings_pct']}% | "
        f"max {summary_rows[1]['max_savings_pct']}% "
        f"(n={summary_rows[1]['product_count']:,})"
    )


if __name__ == "__main__":
    main()
