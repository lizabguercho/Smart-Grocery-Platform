-- Keep every chain's own product name, and record which one products.item_name uses.
--
-- Why: products holds one row per item_code, and the loader used to overwrite
-- item_name with whichever chain's file was loaded last. Shufersal cuts names
-- at 24 characters, so a full Rami Levy / Victory name was thrown away.
-- The display name is now chosen by src/database_loader/product_names.py.
-- Applied by src/database_loader/migrate.py; safe to run more than once (IF NOT EXISTS).
-- Names fill in with the next refresh (each chain's batch writes its names).

CREATE TABLE IF NOT EXISTS grocery.product_chain_names (
    item_code BIGINT NOT NULL,
    chain_id BIGINT NOT NULL,
    item_name TEXT NOT NULL,
    extraction_date DATE,

    CONSTRAINT product_chain_names_pk PRIMARY KEY (item_code, chain_id),
    CONSTRAINT product_chain_names_product_fk
        FOREIGN KEY (item_code) REFERENCES grocery.products(item_code)
);

ALTER TABLE grocery.products
    ADD COLUMN IF NOT EXISTS item_name_chain_id BIGINT,   -- chain whose name is shown
    ADD COLUMN IF NOT EXISTS item_name_match TEXT;        -- single | identical | prefix | conflict
