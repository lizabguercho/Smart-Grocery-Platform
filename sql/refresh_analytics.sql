-- ==========================================
-- Rebuild the analytical tables from the latest prices
-- ==========================================
--
-- Same logic as sql/analysis/create_chain_prices.sql and
-- create_price_comparison.sql, in one transaction so readers never see an
-- empty table. Run after each ETL load (src/database_loader/refresh.py does).

BEGIN;

TRUNCATE TABLE grocery.price_comparison, grocery.chain_prices;

-- chain_prices: one median per product and chain, for every loaded chain
-- (a product counts when at least two chains sell it).
WITH comparable_products AS (
    SELECT item_code
    FROM grocery.latest_product_prices
    WHERE item_price > 0
    GROUP BY item_code
    HAVING COUNT(DISTINCT chain_id) >= 2
)
INSERT INTO grocery.chain_prices (item_code, chain_id, median_price)
SELECT
    lp.item_code,
    lp.chain_id,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY lp.item_price)
FROM grocery.latest_product_prices AS lp
JOIN comparable_products AS cp ON cp.item_code = lp.item_code
WHERE lp.item_price > 0
GROUP BY lp.item_code, lp.chain_id;

WITH pivoted AS (
    SELECT
        item_code,
        MAX(median_price) FILTER (WHERE chain_id = 7290027600007) AS shufersal_price,
        MAX(median_price) FILTER (WHERE chain_id = 7290058140886) AS rami_levy_price,
        MAX(median_price) FILTER (WHERE chain_id = 7290696200003) AS victory_price
    FROM grocery.chain_prices
    GROUP BY item_code
),
with_cheapest AS (
    SELECT *, LEAST(shufersal_price, rami_levy_price, victory_price) AS cheapest_price
    FROM pivoted
)
INSERT INTO grocery.price_comparison (
    item_code, shufersal_price, rami_levy_price, victory_price, cheapest_price, cheapest_chain
)
SELECT
    item_code,
    shufersal_price,
    rami_levy_price,
    victory_price,
    cheapest_price,
    CASE
        WHEN shufersal_price = cheapest_price AND rami_levy_price = cheapest_price
             AND victory_price = cheapest_price THEN 'All three'
        WHEN shufersal_price = cheapest_price AND rami_levy_price = cheapest_price THEN 'Shufersal & Rami Levy'
        WHEN shufersal_price = cheapest_price AND victory_price = cheapest_price THEN 'Shufersal & Victory'
        WHEN rami_levy_price = cheapest_price AND victory_price = cheapest_price THEN 'Rami Levy & Victory'
        WHEN shufersal_price = cheapest_price THEN 'Shufersal'
        WHEN rami_levy_price = cheapest_price THEN 'Rami Levy'
        WHEN victory_price = cheapest_price THEN 'Victory'
    END
FROM with_cheapest
-- price_comparison has columns for these three chains only, so a product is
-- comparable here when at least two of them price it. Products shared only
-- with the other chains (Yochananof, Osher Ad, ...) stay in chain_prices.
WHERE num_nonnulls(shufersal_price, rami_levy_price, victory_price) >= 2;

INSERT INTO grocery.refresh_log (latest_extraction_date, comparable_products)
SELECT
    (SELECT MAX(last_seen) FROM grocery.price_history),
    (SELECT COUNT(*) FROM grocery.price_comparison);

COMMIT;
