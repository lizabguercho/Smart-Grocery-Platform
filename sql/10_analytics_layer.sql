-- ==========================================
-- Smart Grocery Platform
-- Analytical layer: the tables the chat service and the web app read
-- ==========================================
--
-- Until now these objects only existed in the hosted Supabase database (created
-- by hand from sql/analysis/). Defining them here lets a brand-new database be
-- built from the repository alone. Safe to run more than once.
-- Their content is rebuilt from the latest prices by sql/refresh_analytics.sql.

-- Latest price of each product in each store: the current period of the price history.
-- extraction_date = the newest file that showed it (same columns as before the history).
CREATE OR REPLACE VIEW grocery.latest_product_prices AS
SELECT
    ph.item_code,
    ph.store_id,
    ph.chain_id,
    ph.item_price,
    ph.unit_of_measure_price,
    ph.price_update_time,
    ph.last_seen AS extraction_date
FROM grocery.price_history AS ph
WHERE ph.valid_to IS NULL;

-- One representative (median store) price per comparable product and chain.
CREATE TABLE IF NOT EXISTS grocery.chain_prices (
    item_code BIGINT NOT NULL,
    chain_id BIGINT NOT NULL,
    median_price NUMERIC(10,2),

    CONSTRAINT chain_prices_pk PRIMARY KEY (item_code, chain_id),
    CONSTRAINT chain_prices_product_fk
        FOREIGN KEY (item_code) REFERENCES grocery.products(item_code)
);

-- One row per comparable product, one price column per chain.
CREATE TABLE IF NOT EXISTS grocery.price_comparison (
    item_code BIGINT PRIMARY KEY,
    shufersal_price NUMERIC(10,2),
    rami_levy_price NUMERIC(10,2),
    victory_price NUMERIC(10,2),
    cheapest_price NUMERIC(10,2),
    cheapest_chain TEXT
);

-- Accepted category per product (one label per barcode).
CREATE TABLE IF NOT EXISTS grocery.product_classification (
    item_code BIGINT PRIMARY KEY,
    category VARCHAR(100),
    subcategory VARCHAR(100),
    include_in_analysis BOOLEAN NOT NULL DEFAULT TRUE,
    classification_method VARCHAR(50),
    classification_confidence NUMERIC(4,3)
);

-- When the analytical tables were last rebuilt (shown in the web app).
CREATE TABLE IF NOT EXISTS grocery.refresh_log (
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    latest_extraction_date DATE,
    comparable_products INTEGER
);

-- Product search in the web app and the chat tools (ILIKE '%...%').
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_products_item_name_trgm
ON grocery.products USING gin (item_name gin_trgm_ops);
