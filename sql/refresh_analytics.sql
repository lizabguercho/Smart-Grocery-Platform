-- ==========================================
-- Rebuild the analytical tables from the latest prices
-- ==========================================
--
-- In one transaction so readers never see an empty table. Run after each ETL
-- load (src/database_loader/refresh.py does).

BEGIN;

TRUNCATE TABLE grocery.price_comparison, grocery.chain_prices;

-- chain_prices: one median price per product and chain, for every loaded
-- chain. A product counts when at least two chains sell it.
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

-- price_comparison: one row per comparable product, across every chain.
-- Prices are compared after rounding to agorot (chain_prices.median_price),
-- so equal shelf prices tie.
WITH per_product AS (
    SELECT
        item_code,
        COUNT(*) AS chain_count,
        MIN(median_price) AS cheapest_price,
        -- Legacy columns, still read by the labeling scripts.
        MAX(median_price) FILTER (WHERE chain_id = 7290027600007) AS shufersal_price,
        MAX(median_price) FILTER (WHERE chain_id = 7290058140886) AS rami_levy_price,
        MAX(median_price) FILTER (WHERE chain_id = 7290696200003) AS victory_price
    FROM grocery.chain_prices
    GROUP BY item_code
),
cheapest AS (
    SELECT
        cp.item_code,
        array_agg(cp.chain_id ORDER BY c.sort_order NULLS LAST, cp.chain_id) AS chain_ids,
        string_agg(
            COALESCE(c.display_name, cp.chain_id::text), ' & '
            ORDER BY c.sort_order NULLS LAST, cp.chain_id
        ) AS label
    FROM grocery.chain_prices AS cp
    JOIN per_product AS pp
        ON pp.item_code = cp.item_code AND cp.median_price = pp.cheapest_price
    LEFT JOIN grocery.chains AS c ON c.chain_id = cp.chain_id
    GROUP BY cp.item_code
)
INSERT INTO grocery.price_comparison (
    item_code, shufersal_price, rami_levy_price, victory_price,
    cheapest_price, cheapest_chain, chain_count, cheapest_chain_ids
)
SELECT
    pp.item_code,
    pp.shufersal_price,
    pp.rami_levy_price,
    pp.victory_price,
    pp.cheapest_price,
    ch.label,
    pp.chain_count,
    ch.chain_ids
FROM per_product AS pp
JOIN cheapest AS ch ON ch.item_code = pp.item_code;

INSERT INTO grocery.refresh_log (latest_extraction_date, comparable_products)
SELECT
    (SELECT MAX(last_seen) FROM grocery.price_history),
    (SELECT COUNT(*) FROM grocery.price_comparison);

COMMIT;
