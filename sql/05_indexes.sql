-- ==========================================
-- Smart Grocery Platform
-- Database Indexes
-- ==========================================

-- Speed up price history searches by product (all chains and stores)
CREATE INDEX IF NOT EXISTS idx_price_history_item_code
ON grocery.price_history (item_code, valid_from);

-- Speed up promotion searches by store
CREATE INDEX IF NOT EXISTS idx_promotions_store_id
ON grocery.promotions (store_id);

-- Speed up promotion searches by extraction date
CREATE INDEX IF NOT EXISTS idx_promotions_extraction_date
ON grocery.promotions (extraction_date);

-- Speed up promotion item searches by product
CREATE INDEX IF NOT EXISTS idx_promotion_items_item_code
ON grocery.promotion_items (item_code);