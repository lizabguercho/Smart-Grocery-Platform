-- ==========================================
-- Smart Grocery Platform
-- Chains, and price_comparison for any number of them
-- ==========================================
--
-- grocery.chains names every chain the ETL loads, so SQL can label a chain
-- without hard-coding ids. The rows mirror CHAIN_PROFILES in
-- src/agent_platform/grocery/chains.py (a unit test keeps them equal).
--
-- price_comparison gains two columns that cover every chain:
--   chain_count         how many chains price the product
--   cheapest_chain_ids  every chain at the lowest price (ties included)
-- Per-chain prices are read from grocery.chain_prices (one row per product
-- and chain). The shufersal/rami_levy/victory_price columns are still filled
-- for the labeling scripts; the app no longer reads them.
-- Safe to run more than once.

CREATE TABLE IF NOT EXISTS grocery.chains (
    chain_id BIGINT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    sort_order INTEGER NOT NULL
);

INSERT INTO grocery.chains (chain_id, slug, display_name, sort_order) VALUES
    (7290027600007, 'shufersal', 'Shufersal', 1),
    (7290058140886, 'rami_levy', 'Rami Levy', 2),
    (7290696200003, 'victory', 'Victory', 3),
    (7290803800003, 'yochananof', 'Yochananof', 4),
    (7290103152017, 'osher_ad', 'Osher Ad', 5),
    (7290873255550, 'tiv_taam', 'Tiv Taam', 6),
    (7290785400000, 'keshet_teamim', 'Keshet Teamim', 7),
    (7290661400001, 'mahsanei_hashuk', 'Mahsanei HaShuk', 8),
    (7290055700007, 'carrefour', 'Carrefour', 9),
    (7290875100001, 'super_bareket', 'Super Bareket', 10),
    (7290700100008, 'hatzi_hinam', 'Hatzi Hinam', 11)
ON CONFLICT (chain_id) DO UPDATE SET
    slug = EXCLUDED.slug,
    display_name = EXCLUDED.display_name,
    sort_order = EXCLUDED.sort_order;

ALTER TABLE grocery.price_comparison
    ADD COLUMN IF NOT EXISTS chain_count INTEGER,
    ADD COLUMN IF NOT EXISTS cheapest_chain_ids BIGINT[];

-- Fill the new columns on an existing table, so the app works before the next
-- refresh rebuilds it (sql/refresh_analytics.sql). No-op once filled.
WITH per_product AS (
    SELECT item_code, COUNT(*) AS chain_count, MIN(median_price) AS cheapest_price
    FROM grocery.chain_prices
    GROUP BY item_code
),
cheapest AS (
    SELECT
        cp.item_code,
        pp.chain_count,
        array_agg(cp.chain_id ORDER BY c.sort_order NULLS LAST, cp.chain_id) AS chain_ids
    FROM grocery.chain_prices AS cp
    JOIN per_product AS pp
        ON pp.item_code = cp.item_code AND cp.median_price = pp.cheapest_price
    LEFT JOIN grocery.chains AS c ON c.chain_id = cp.chain_id
    GROUP BY cp.item_code, pp.chain_count
)
UPDATE grocery.price_comparison AS pc
SET chain_count = ch.chain_count,
    cheapest_chain_ids = ch.chain_ids
FROM cheapest AS ch
WHERE ch.item_code = pc.item_code
  AND pc.chain_count IS NULL;

-- Per-chain reads by product (compare one product, search results).
CREATE INDEX IF NOT EXISTS chain_prices_item_code_idx ON grocery.chain_prices (item_code);
