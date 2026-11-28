-- ==========================================
-- Smart Grocery Platform
-- One-off conversion: product_prices (a full copy of every price, every day)
-- -> price_history (a row only when a price changes).
-- ==========================================
--
-- Runs at every start like the other schema files, but only does something
-- while the old table still exists: it groups each product's consecutive days
-- at the same price into one period, then drops the old table.
-- Runs after 10_analytics_layer.sql, which already points the views at
-- price_history.

DO $$
BEGIN
    IF to_regclass('grocery.product_prices') IS NULL THEN
        RETURN;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM grocery.price_history) THEN
        WITH days AS (
            SELECT
                pp.*,
                CASE
                    WHEN LAG(pp.extraction_date) OVER w IS NULL THEN 1
                    WHEN LAG(pp.item_price) OVER w IS DISTINCT FROM pp.item_price THEN 1
                    WHEN LAG(pp.unit_of_measure_price) OVER w
                        IS DISTINCT FROM pp.unit_of_measure_price THEN 1
                    ELSE 0
                END AS is_change
            FROM grocery.product_prices AS pp
            WINDOW w AS (PARTITION BY pp.chain_id, pp.store_id, pp.item_code
                         ORDER BY pp.extraction_date)
        ),
        numbered AS (
            SELECT
                days.*,
                SUM(is_change) OVER (
                    PARTITION BY chain_id, store_id, item_code ORDER BY extraction_date
                ) AS period
            FROM days
        ),
        periods AS (
            -- Each period keeps the attributes of its newest day.
            SELECT DISTINCT ON (chain_id, store_id, item_code, period)
                chain_id, store_id, item_code, period, item_price, unit_of_measure_price,
                price_update_time, last_sale_date_time, item_status, allow_discount,
                sub_chain_id, source_file,
                MIN(extraction_date) OVER p AS valid_from,
                MAX(extraction_date) OVER p AS last_seen
            FROM numbered
            WINDOW p AS (PARTITION BY chain_id, store_id, item_code, period)
            ORDER BY chain_id, store_id, item_code, period, extraction_date DESC
        )
        INSERT INTO grocery.price_history (
            chain_id, store_id, item_code, valid_from, valid_to, last_seen,
            item_price, unit_of_measure_price, price_update_time, last_sale_date_time,
            item_status, allow_discount, sub_chain_id, source_file
        )
        SELECT
            chain_id, store_id, item_code, valid_from,
            LEAD(valid_from) OVER (PARTITION BY chain_id, store_id, item_code
                                   ORDER BY valid_from),
            last_seen,
            item_price, unit_of_measure_price, price_update_time, last_sale_date_time,
            item_status, allow_discount, sub_chain_id, source_file
        FROM periods;
    END IF;

    DROP TABLE grocery.product_prices CASCADE;
END
$$;
