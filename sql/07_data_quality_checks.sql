-- Smart Grocery Platform
-- Data quality checks


-- 1. Count unique products

SELECT COUNT(*) AS total_products
FROM grocery.products;


-- 2. Count price records (one per price period)

SELECT COUNT(*) AS total_price_records
FROM grocery.price_history;


-- 3. Check for duplicate products

SELECT
    item_code,
    COUNT(*) AS row_count
FROM grocery.products
GROUP BY item_code
HAVING COUNT(*) > 1;


-- 4. Check for overlapping price periods (should return nothing)

SELECT a.chain_id, a.store_id, a.item_code, a.valid_from, b.valid_from AS overlaps_from
FROM grocery.price_history AS a
JOIN grocery.price_history AS b
    ON b.chain_id = a.chain_id AND b.store_id = a.store_id AND b.item_code = a.item_code
   AND b.valid_from > a.valid_from
   AND (a.valid_to IS NULL OR b.valid_from < a.valid_to);


-- 5. Check for prices without a matching product (the foreign key prevents it)

SELECT COUNT(*) AS prices_without_product
FROM grocery.price_history ph
LEFT JOIN grocery.products p
    ON ph.item_code = p.item_code
WHERE p.item_code IS NULL;


-- 6. Check for missing essential values

SELECT COUNT(*) AS rows_with_missing_values
FROM grocery.price_history
WHERE item_code IS NULL
   OR store_id IS NULL
   OR valid_from IS NULL
   OR item_price IS NULL;