from __future__ import annotations

import re
from dataclasses import dataclass

from src.data_extraction.models import PriceFullProduct, Promotion, Store
from src.database_loader.connection import get_connection
from src.database_loader.product_names import ChainItemName, choose_item_names

# item_code is a BIGINT key. Some feeds publish codes that are not numbers
# (Mahsanei HaShuk: "S2S5S7G9J7H2", "5ץ99", "*"); one such row would make the
# database reject its whole batch, so those rows are skipped. 18 digits always
# fit in a BIGINT (max 9,223,372,036,854,775,807).
NUMERIC_ITEM_CODE = re.compile(r"[0-9]{1,18}")
SKIPPED_ITEM_CODES_MESSAGE = (
    "Skipped {count} row(s) whose item code is not a number (e.g. {examples})."
)
SKIPPED_EXAMPLES = 3


def numeric_item_code(value: str | None) -> str | None:
    """Return the item code stripped if it is a plain number that fits a BIGINT, else None."""

    if value is None:
        return None
    code = value.strip()
    return code if NUMERIC_ITEM_CODE.fullmatch(code) else None


def load_products_to_staging(products: list[PriceFullProduct]) -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE grocery.products_staging;")
        usable = [
            (code, product)
            for product in products
            if (code := numeric_item_code(product.item_code)) is not None
        ]
        if len(usable) < len(products):
            examples = sorted(
                {
                    repr(product.item_code)
                    for product in products
                    if numeric_item_code(product.item_code) is None
                }
            )[:SKIPPED_EXAMPLES]
            print(
                SKIPPED_ITEM_CODES_MESSAGE.format(
                    count=len(products) - len(usable), examples=", ".join(examples)
                ),
                flush=True,
            )
        # Convert all PriceFullProduct objects into tuples
        rows = [
            (
                code,
                product.item_name,
                product.manufacture_name,
                product.manufacture_country,
                product.manufacture_item_description,
                product.unit_qty,
                product.quantity,
                product.unit_of_measure,
                product.is_weighted,
                product.qty_in_package,
                product.item_price,
                product.unit_of_measure_price,
                product.allow_discount,
                product.item_status,
                product.price_update_time,
                product.last_sale_date_time,
                product.item_type,
                product.store_id,
                product.chain_id,
                product.sub_chain_id,
                product.source_file,
                product.extraction_date,
            )
            for code, product in usable
        ]
        cur.executemany(
            """
                INSERT INTO grocery.products_staging (
                    item_code,
                    item_name,
                    manufacture_name,
                    manufacture_country,
                    manufacture_item_description,
                    unit_qty,
                    quantity,
                    unit_of_measure,
                    is_weighted,
                    qty_in_package,
                    item_price,
                    unit_of_measure_price,
                    allow_discount,
                    item_status,
                    price_update_time,
                    last_sale_date_time,
                    item_type,
                    store_id,
                    chain_id,
                    sub_chain_id,
                    source_file,
                    extraction_date
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                );
                """,
            rows,
        )

        cur.execute(
            """
                SELECT COUNT(*)
                FROM grocery.products_staging;
                """
        )

        row_count = cur.fetchone()[0]

        print(f"Inserted {row_count} rows into staging.")


def load_products() -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
                INSERT INTO grocery.products (
                    item_code,
                    item_name,
                    manufacture_name,
                    manufacture_country,
                    manufacture_item_description,
                    unit_qty,
                    quantity,
                    unit_of_measure,
                    is_weighted,
                    qty_in_package,
                    item_type
                )
                SELECT DISTINCT ON (item_code)
                    item_code,
                    item_name,
                    manufacture_name,
                    manufacture_country,
                    manufacture_item_description,
                    unit_qty,
                    quantity,
                    unit_of_measure,
                    is_weighted,
                    qty_in_package,
                    item_type
                FROM grocery.products_staging
                WHERE item_code IS NOT NULL
                ORDER BY item_code, extraction_date DESC
                ON CONFLICT (item_code)
                DO UPDATE SET
                    -- item_name is chosen across chains by refresh_product_names
                    manufacture_name = EXCLUDED.manufacture_name,
                    manufacture_country = EXCLUDED.manufacture_country,
                    manufacture_item_description = EXCLUDED.manufacture_item_description,
                    unit_qty = EXCLUDED.unit_qty,
                    quantity = EXCLUDED.quantity,
                    unit_of_measure = EXCLUDED.unit_of_measure,
                    is_weighted = EXCLUDED.is_weighted,
                    qty_in_package = EXCLUDED.qty_in_package,
                    item_type = EXCLUDED.item_type;
                """
        )
        load_product_chain_names(cur)
        refresh_product_names(cur)
        cur.execute(
            """
                SELECT COUNT(*)
                FROM grocery.products;
                """
        )
        row_count = cur.fetchone()[0]
        print(f"Products table now contains {row_count} products.")


def load_product_chain_names(cur) -> None:
    """Keep the latest name each chain publishes for each item_code.

    Within one chain and extraction date, stores can disagree; the longest
    name wins so a cut-off copy never hides a full one.
    """

    cur.execute(
        """
            INSERT INTO grocery.product_chain_names (
                item_code,
                chain_id,
                item_name,
                extraction_date
            )
            SELECT DISTINCT ON (item_code, chain_id)
                item_code,
                chain_id,
                TRIM(item_name),
                extraction_date
            FROM grocery.products_staging
            WHERE item_code IS NOT NULL
              AND chain_id IS NOT NULL
              AND NULLIF(TRIM(item_name), '') IS NOT NULL
            ORDER BY item_code, chain_id, extraction_date DESC,
                     LENGTH(TRIM(item_name)) DESC, TRIM(item_name)
            ON CONFLICT (item_code, chain_id)
            DO UPDATE SET
                item_name = EXCLUDED.item_name,
                extraction_date = EXCLUDED.extraction_date
            WHERE EXCLUDED.extraction_date >= grocery.product_chain_names.extraction_date;
            """
    )


def refresh_product_names(cur) -> int:
    """Set products.item_name for the staged item_codes from every chain's name.

    The rule is in product_names.py. A product sold by several chains is
    recomputed in each chain's batch, so after a full refresh its name has
    seen every chain. Returns the number of products updated.
    """

    cur.execute(
        """
            SELECT item_code, chain_id, item_name, extraction_date
            FROM grocery.product_chain_names
            WHERE item_code IN (SELECT DISTINCT item_code FROM grocery.products_staging);
            """
    )
    candidates = [
        ChainItemName(
            item_code=int(item_code),
            chain_id=str(chain_id),
            item_name=item_name,
            extraction_date=extraction_date,
        )
        for item_code, chain_id, item_name, extraction_date in cur.fetchall()
    ]
    choices = choose_item_names(candidates)
    cur.executemany(
        """
            UPDATE grocery.products
            SET item_name = %s,
                item_name_chain_id = %s,
                item_name_match = %s
            WHERE item_code = %s;
            """,
        [
            (choice.item_name, int(choice.chain_id), choice.match.value, choice.item_code)
            for choice in choices
        ],
    )
    return len(choices)


# Price history: a new row in grocery.price_history only when a price changes.
# Each batch's staged prices are applied one file date at a time, oldest first.
STAGED_PRICE_DATES_SQL = """
SELECT DISTINCT extraction_date
FROM grocery.products_staging
WHERE item_code IS NOT NULL AND store_id IS NOT NULL AND chain_id IS NOT NULL
  AND extraction_date IS NOT NULL
ORDER BY extraction_date
"""
# One price per product and store for that date (the newest file wins).
INCOMING_PRICES_SQL = """
CREATE TEMP TABLE incoming_prices ON COMMIT DROP AS
SELECT DISTINCT ON (chain_id, store_id, item_code)
    chain_id, store_id, item_code, extraction_date AS seen_on,
    item_price, unit_of_measure_price, price_update_time, last_sale_date_time,
    item_status, allow_discount, sub_chain_id, source_file
FROM grocery.products_staging
WHERE extraction_date = %s
  AND item_code IS NOT NULL AND store_id IS NOT NULL AND chain_id IS NOT NULL
ORDER BY chain_id, store_id, item_code, source_file DESC
"""
DROP_INCOMING_PRICES_SQL = "DROP TABLE IF EXISTS incoming_prices"
_CURRENT_ROW = """
    h.chain_id = i.chain_id AND h.store_id = i.store_id AND h.item_code = i.item_code
    AND h.valid_to IS NULL"""
_SAME_PRICE = """
    h.item_price IS NOT DISTINCT FROM i.item_price
    AND h.unit_of_measure_price IS NOT DISTINCT FROM i.unit_of_measure_price"""
_LATEST_ATTRIBUTES = """
    price_update_time = i.price_update_time,
    last_sale_date_time = i.last_sale_date_time,
    item_status = i.item_status,
    allow_discount = i.allow_discount,
    sub_chain_id = i.sub_chain_id,
    source_file = i.source_file"""
# Same price as the current period: it lasts longer.
UNCHANGED_PRICES_SQL = f"""
UPDATE grocery.price_history AS h
SET last_seen = i.seen_on,{_LATEST_ATTRIBUTES}
FROM incoming_prices AS i
WHERE {_CURRENT_ROW} AND {_SAME_PRICE}
  AND h.last_seen <= i.seen_on
"""
# A different price on the day the current period started (a reload of that day): corrected.
CORRECTED_PRICES_SQL = f"""
UPDATE grocery.price_history AS h
SET item_price = i.item_price,
    unit_of_measure_price = i.unit_of_measure_price,
    last_seen = i.seen_on,{_LATEST_ATTRIBUTES}
FROM incoming_prices AS i
WHERE {_CURRENT_ROW} AND NOT ({_SAME_PRICE})
  AND h.valid_from = i.seen_on AND h.last_seen = i.seen_on
"""
# A different price on a later day: the current period ends; OPENED_PRICES_SQL starts the next.
# (A file older than the current period's last day is out of order and changes nothing.)
CLOSED_PRICES_SQL = f"""
UPDATE grocery.price_history AS h
SET valid_to = i.seen_on
FROM incoming_prices AS i
WHERE {_CURRENT_ROW} AND NOT ({_SAME_PRICE})
  AND h.valid_from < i.seen_on AND h.last_seen <= i.seen_on
"""
# New period for every product and store without a current price (new, or just closed).
OPENED_PRICES_SQL = """
INSERT INTO grocery.price_history (
    chain_id, store_id, item_code, valid_from, valid_to, last_seen,
    item_price, unit_of_measure_price, price_update_time, last_sale_date_time,
    item_status, allow_discount, sub_chain_id, source_file
)
SELECT
    i.chain_id, i.store_id, i.item_code, i.seen_on, NULL, i.seen_on,
    i.item_price, i.unit_of_measure_price, i.price_update_time, i.last_sale_date_time,
    i.item_status, i.allow_discount, i.sub_chain_id, i.source_file
FROM incoming_prices AS i
WHERE NOT EXISTS (
    SELECT 1 FROM grocery.price_history AS h
    WHERE h.chain_id = i.chain_id AND h.store_id = i.store_id
      AND h.item_code = i.item_code AND h.valid_to IS NULL
)
ON CONFLICT (chain_id, store_id, item_code, valid_from) DO NOTHING
"""


@dataclass
class PriceChanges:
    """What one load did to the price history."""

    unchanged: int = 0
    changed: int = 0
    corrected: int = 0
    new: int = 0

    def add(self, other: PriceChanges) -> None:
        self.unchanged += other.unchanged
        self.changed += other.changed
        self.corrected += other.corrected
        self.new += other.new


def load_product_prices() -> PriceChanges:
    """Apply the staged prices to grocery.price_history, recording only changes."""

    total = PriceChanges()
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(STAGED_PRICE_DATES_SQL)
        for (seen_on,) in cur.fetchall():
            cur.execute(DROP_INCOMING_PRICES_SQL)
            cur.execute(INCOMING_PRICES_SQL, (seen_on,))
            cur.execute(UNCHANGED_PRICES_SQL)
            unchanged = cur.rowcount
            cur.execute(CORRECTED_PRICES_SQL)
            corrected = cur.rowcount
            cur.execute(CLOSED_PRICES_SQL)
            closed = cur.rowcount
            cur.execute(OPENED_PRICES_SQL)
            opened = cur.rowcount
            total.add(PriceChanges(
                unchanged=unchanged, changed=closed, corrected=corrected,
                new=max(opened - closed, 0),
            ))
            cur.execute(DROP_INCOMING_PRICES_SQL)
    print(
        f"Prices: {total.changed} changed, {total.new} new in a store, "
        f"{total.corrected} corrected, {total.unchanged} unchanged."
    )
    return total


def load_stores(stores: list[Store]) -> None:
    rows = [
        (
            store.chain_id,
            store.store_id,
            store.chain_name,
            store.sub_chain_id,
            store.sub_chain_name,
            store.bikoret_no,
            store.store_type,
            store.store_name,
            store.address,
            store.city,
            store.zip_code,
            store.source_file,
            store.extraction_date,
        )
        for store in stores
        if store.chain_id is not None and store.store_id is not None
    ]
    skipped = len(stores) - len(rows)
    if skipped:
        print(f"Skipped {skipped} store(s) missing chain_id or store_id.", flush=True)

    with get_connection() as conn, conn.cursor() as cur:
        cur.executemany(
            """
                INSERT INTO grocery.stores (
                    chain_id,
                    store_id,
                    chain_name,
                    sub_chain_id,
                    sub_chain_name,
                    bikoret_no,
                    store_type,
                    store_name,
                    address,
                    city,
                    zip_code,
                    source_file,
                    extraction_date
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (chain_id, store_id)
                DO UPDATE SET
                    chain_name = EXCLUDED.chain_name,
                    sub_chain_id = EXCLUDED.sub_chain_id,
                    sub_chain_name = EXCLUDED.sub_chain_name,
                    bikoret_no = EXCLUDED.bikoret_no,
                    store_type = EXCLUDED.store_type,
                    store_name = EXCLUDED.store_name,
                    address = EXCLUDED.address,
                    city = EXCLUDED.city,
                    zip_code = EXCLUDED.zip_code,
                    source_file = EXCLUDED.source_file,
                    extraction_date = EXCLUDED.extraction_date;
                """,
            rows,
        )
        cur.execute(
            """
                SELECT COUNT(*)
                FROM grocery.stores;
                """
        )
        row_count = cur.fetchone()[0]
        print(f"Stores table now contains {row_count} stores.")


def load_promotions(promotions: list[Promotion]) -> None:
    promotion_rows = []
    group_rows = []
    item_rows = []
    skipped = 0

    for promotion in promotions:
        if (
            promotion.chain_id is None
            or promotion.store_id is None
            or promotion.promotion_id is None
        ):
            skipped += 1
            continue

        promotion_rows.append(
            (
                promotion.chain_id,
                promotion.store_id,
                promotion.promotion_id,
                promotion.extraction_date,
                promotion.sub_chain_id,
                promotion.bikoret_no,
                promotion.promotion_description,
                promotion.promotion_start_date_time,
                promotion.promotion_end_date_time,
                promotion.promotion_start_hour,
                promotion.promotion_end_hour,
                promotion.promotion_update_time,
                promotion.allow_multiple_discounts,
                promotion.club_id,
                promotion.min_no_of_item_offered,
                promotion.redemption_limit,
                promotion.is_gift_item,
                promotion.additional_is_coupon,
                promotion.additional_restrictions,
                promotion.remarks,
                promotion.promotion_days,
                promotion.source_file,
            )
        )

        for group in promotion.groups:
            if group.group_id is None:
                continue

            group_rows.append(
                (
                    promotion.chain_id,
                    promotion.store_id,
                    promotion.promotion_id,
                    group.group_id,
                    promotion.extraction_date,
                    group.min_purchase_amount,
                    group.discount_type,
                )
            )

            for item in group.items:
                if item.item_code is None:
                    continue

                item_rows.append(
                    (
                        promotion.chain_id,
                        promotion.store_id,
                        promotion.promotion_id,
                        group.group_id,
                        item.item_code,
                        promotion.extraction_date,
                        item.item_type,
                        item.is_weighted,
                        item.reward_type,
                        item.min_qty,
                        item.max_qty,
                        item.discounted_price,
                        item.discounted_price_per_mida,
                        item.discount_rate,
                    )
                )

    if skipped:
        print(
            f"Skipped {skipped} promotion(s) missing chain_id, store_id, or promotion_id.",
            flush=True,
        )

    with get_connection() as conn, conn.cursor() as cur:
        cur.executemany(
            """
                INSERT INTO grocery.promotions (
                    chain_id,
                    store_id,
                    promotion_id,
                    extraction_date,
                    sub_chain_id,
                    bikoret_no,
                    promotion_description,
                    promotion_start_date_time,
                    promotion_end_date_time,
                    promotion_start_hour,
                    promotion_end_hour,
                    promotion_update_time,
                    allow_multiple_discounts,
                    club_id,
                    min_no_of_item_offered,
                    redemption_limit,
                    is_gift_item,
                    additional_is_coupon,
                    additional_restrictions,
                    remarks,
                    promotion_days,
                    source_file
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (chain_id, store_id, promotion_id, extraction_date)
                DO UPDATE SET
                    sub_chain_id = EXCLUDED.sub_chain_id,
                    bikoret_no = EXCLUDED.bikoret_no,
                    promotion_description = EXCLUDED.promotion_description,
                    promotion_start_date_time = EXCLUDED.promotion_start_date_time,
                    promotion_end_date_time = EXCLUDED.promotion_end_date_time,
                    promotion_start_hour = EXCLUDED.promotion_start_hour,
                    promotion_end_hour = EXCLUDED.promotion_end_hour,
                    promotion_update_time = EXCLUDED.promotion_update_time,
                    allow_multiple_discounts = EXCLUDED.allow_multiple_discounts,
                    club_id = EXCLUDED.club_id,
                    min_no_of_item_offered = EXCLUDED.min_no_of_item_offered,
                    redemption_limit = EXCLUDED.redemption_limit,
                    is_gift_item = EXCLUDED.is_gift_item,
                    additional_is_coupon = EXCLUDED.additional_is_coupon,
                    additional_restrictions = EXCLUDED.additional_restrictions,
                    remarks = EXCLUDED.remarks,
                    promotion_days = EXCLUDED.promotion_days,
                    source_file = EXCLUDED.source_file;
                """,
            promotion_rows,
        )
        cur.executemany(
            """
                INSERT INTO grocery.promotion_groups (
                    chain_id,
                    store_id,
                    promotion_id,
                    group_id,
                    extraction_date,
                    min_purchase_amount,
                    discount_type
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (
                    chain_id,
                    store_id,
                    promotion_id,
                    group_id,
                    extraction_date
                )
                DO UPDATE SET
                    min_purchase_amount = EXCLUDED.min_purchase_amount,
                    discount_type = EXCLUDED.discount_type;
                """,
            group_rows,
        )
        cur.executemany(
            """
                INSERT INTO grocery.promotion_items (
                    chain_id,
                    store_id,
                    promotion_id,
                    group_id,
                    item_code,
                    extraction_date,
                    item_type,
                    is_weighted,
                    reward_type,
                    min_qty,
                    max_qty,
                    discounted_price,
                    discounted_price_per_mida,
                    discount_rate
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (
                    chain_id,
                    store_id,
                    promotion_id,
                    group_id,
                    item_code,
                    extraction_date
                )
                DO UPDATE SET
                    item_type = EXCLUDED.item_type,
                    is_weighted = EXCLUDED.is_weighted,
                    reward_type = EXCLUDED.reward_type,
                    min_qty = EXCLUDED.min_qty,
                    max_qty = EXCLUDED.max_qty,
                    discounted_price = EXCLUDED.discounted_price,
                    discounted_price_per_mida = EXCLUDED.discounted_price_per_mida,
                    discount_rate = EXCLUDED.discount_rate;
                """,
            item_rows,
        )
        cur.execute(
            """
                SELECT COUNT(*)
                FROM grocery.promotions;
                """
        )
        row_count = cur.fetchone()[0]
        print(f"Promotions table now contains {row_count} promotions.")


def clear_staging() -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE grocery.products_staging;")

    print("Staging table cleared.")
