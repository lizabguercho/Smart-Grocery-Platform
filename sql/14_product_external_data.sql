-- Product data from open databases, matched to our products by barcode.
--
-- Today: Open Food Facts and Open Beauty Facts (src/database_loader/open_food_facts.py).
-- Their data is under the Open Database License (ODbL): reuse is allowed, with
-- credit to the source wherever it is shown (see README "Data sources").
--
-- Kept apart from grocery.products on purpose: these are community-entered values,
-- not the chains' feeds, and the names serve as ground truth for later work
-- (name_latin for the English translation, quantity for measurement extraction),
-- so they must never be mixed with machine output such as products.item_name_en.
-- Applied by src/database_loader/migrate.py; safe to run more than once.

CREATE TABLE IF NOT EXISTS grocery.product_external_data (
    item_code BIGINT NOT NULL,
    source TEXT NOT NULL,                 -- openfoodfacts | openbeautyfacts
    name_he TEXT,                         -- product name, when written in Hebrew
    name_latin TEXT,                      -- product name in Latin script: mostly English, not guaranteed
    generic_name TEXT,                    -- the source's generic description
    brands TEXT,
    quantity TEXT,                        -- as entered, e.g. "700 ml", "4x20cl", "33 יחידות"
    product_quantity NUMERIC,             -- the source's parsed amount (grams or millilitres)
    source_last_modified TIMESTAMPTZ,     -- when the product was last edited at the source
    export_date DATE NOT NULL,            -- date of the export file it was loaded from
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT product_external_data_pk PRIMARY KEY (item_code, source),
    CONSTRAINT product_external_data_product_fk
        FOREIGN KEY (item_code) REFERENCES grocery.products(item_code)
);

-- Address of a small front picture at the source. The pictures are under CC BY-SA: credit the source.
ALTER TABLE grocery.product_external_data ADD COLUMN IF NOT EXISTS image_url TEXT;
