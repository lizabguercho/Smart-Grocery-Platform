-- ==========================================
-- Smart Grocery Platform
-- Create Tables
-- ==========================================

-- ==========================================
-- Products
-- One row per unique product
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.products (
    item_code BIGINT PRIMARY KEY,
    item_name TEXT,
    item_name_en TEXT,
    manufacture_name TEXT,
    manufacture_country TEXT,
    manufacture_item_description TEXT,
    unit_qty TEXT,
    quantity NUMERIC,
    unit_of_measure TEXT,
    is_weighted BOOLEAN,
    qty_in_package INTEGER,
    item_type INTEGER,
    item_name_chain_id BIGINT,
    item_name_match TEXT
);

-- ==========================================
-- Product Chain Names
-- The latest name each chain publishes for a
-- product; products.item_name is chosen from
-- these (src/database_loader/product_names.py)
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.product_chain_names (
    item_code BIGINT NOT NULL,
    chain_id BIGINT NOT NULL,
    item_name TEXT NOT NULL,
    extraction_date DATE,

    CONSTRAINT product_chain_names_pk PRIMARY KEY (item_code, chain_id),
    CONSTRAINT product_chain_names_product_fk
        FOREIGN KEY (item_code) REFERENCES grocery.products(item_code)
);

-- ==========================================
-- Price History
-- One row per price period of a product in a store: a new row only when the
-- price changes. [valid_from, valid_to) is the period; valid_to NULL = the
-- current price. last_seen = the newest file that still showed this price.
-- (Replaces the old product_prices table, which kept a full copy every day:
-- sql/12_price_history.sql converts it.)
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.price_history (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    item_code BIGINT NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE,
    last_seen DATE NOT NULL,
    item_price NUMERIC(10,2),
    unit_of_measure_price NUMERIC(10,2),
    price_update_time TIMESTAMP,
    last_sale_date_time TIMESTAMP,
    item_status INTEGER,
    allow_discount BOOLEAN,
    sub_chain_id INTEGER,
    source_file TEXT,

    CONSTRAINT price_history_pk
        PRIMARY KEY (chain_id, store_id, item_code, valid_from),

    CONSTRAINT price_history_period_check
        CHECK (valid_to IS NULL OR valid_to > valid_from),

    CONSTRAINT price_history_product_fk
        FOREIGN KEY (item_code)
        REFERENCES grocery.products(item_code)
);

-- At most one current price per product and store (also the loader's lookup).
CREATE UNIQUE INDEX IF NOT EXISTS price_history_current_idx
ON grocery.price_history (chain_id, store_id, item_code)
WHERE valid_to IS NULL;

-- ==========================================
-- Shufersal Staging
-- Raw data imported directly from Shufersal
-- XML files before cleaning and normalization
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.products_staging (
    item_code BIGINT,
    item_name TEXT,
    manufacture_name TEXT,
    manufacture_country TEXT,
    manufacture_item_description TEXT,
    unit_qty TEXT,
    quantity NUMERIC,
    unit_of_measure TEXT,
    is_weighted BOOLEAN,
    qty_in_package INTEGER,
    item_price NUMERIC(10,2),
    unit_of_measure_price NUMERIC(10,2),
    allow_discount BOOLEAN,
    item_status INTEGER,
    price_update_time TIMESTAMP,
    last_sale_date_time TIMESTAMP,
    item_type INTEGER,
    store_id INTEGER,
    chain_id BIGINT,
    sub_chain_id INTEGER,
    source_file TEXT,
    extraction_date DATE
);

-- ==========================================
-- Stores
-- Latest known metadata for each store in a
-- chain. Re-runs update the existing row.
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.stores (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    chain_name TEXT,
    sub_chain_id INTEGER,
    sub_chain_name TEXT,
    bikoret_no INTEGER,
    store_type INTEGER,
    store_name TEXT,
    address TEXT,
    city TEXT,
    zip_code TEXT,
    source_file TEXT,
    extraction_date DATE,

    CONSTRAINT stores_pk
        PRIMARY KEY (chain_id, store_id)
);


-- ==========================================
-- Promotions
-- One promotion in one store on one
-- extraction date. Re-runs update the row.
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.promotions (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    promotion_id TEXT NOT NULL,
    extraction_date DATE NOT NULL,
    sub_chain_id INTEGER,
    bikoret_no INTEGER,
    promotion_description TEXT,
    promotion_start_date_time TIMESTAMP,
    promotion_end_date_time TIMESTAMP,
    promotion_start_hour TEXT,
    promotion_end_hour TEXT,
    promotion_update_time TIMESTAMP,
    allow_multiple_discounts BOOLEAN,
    club_id TEXT,
    min_no_of_item_offered NUMERIC,
    redemption_limit INTEGER,
    is_gift_item TEXT,
    additional_is_coupon BOOLEAN,
    additional_restrictions TEXT,
    remarks TEXT,
    promotion_days TEXT,
    source_file TEXT,

    CONSTRAINT promotions_pk
        PRIMARY KEY (chain_id, store_id, promotion_id, extraction_date)
);


-- ==========================================
-- Promotion Groups
-- One group inside a promotion. Group fields
-- such as MinPurchaseAmount live here.
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.promotion_groups (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    promotion_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    extraction_date DATE NOT NULL,
    min_purchase_amount NUMERIC,
    discount_type TEXT,

    CONSTRAINT promotion_groups_pk
        PRIMARY KEY (chain_id, store_id, promotion_id, group_id, extraction_date),

    CONSTRAINT promotion_groups_promotion_fk
        FOREIGN KEY (chain_id, store_id, promotion_id, extraction_date)
        REFERENCES grocery.promotions (
            chain_id,
            store_id,
            promotion_id,
            extraction_date
        )
);


-- ==========================================
-- Promotion Items
-- Products mapped to a promotion group.
-- Item-level reward fields live here.
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.promotion_items (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    promotion_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    item_code BIGINT NOT NULL,
    extraction_date DATE NOT NULL,
    item_type INTEGER,
    is_weighted BOOLEAN,
    reward_type TEXT,
    min_qty NUMERIC,
    max_qty NUMERIC,
    discounted_price NUMERIC(10,2),
    discounted_price_per_mida NUMERIC(10,2),
    discount_rate NUMERIC,

    CONSTRAINT promotion_items_pk
        PRIMARY KEY (
            chain_id,
            store_id,
            promotion_id,
            group_id,
            item_code,
            extraction_date
        ),

    CONSTRAINT promotion_items_group_fk
        FOREIGN KEY (
            chain_id,
            store_id,
            promotion_id,
            group_id,
            extraction_date
        )
        REFERENCES grocery.promotion_groups (
            chain_id,
            store_id,
            promotion_id,
            group_id,
            extraction_date
        )
);


