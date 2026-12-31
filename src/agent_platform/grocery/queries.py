"""SQL used by the grocery tools.

Every statement is a named constant and every value is passed as a `%s`
parameter, per docs/client-server-architecture.md. There is no free-form SQL
tool, so the agent can only run the statements defined here.

Prices are read per chain from `grocery.chain_prices` (one row per product and
chain, every loaded chain). `price_comparison` holds one row per comparable
product: `chain_count` and `cheapest_chain_ids` (every chain at the lowest
price, so ties are explicit). Its `cheapest_chain` column is a display label
and its three per-chain price columns (Shufersal, Rami Levy, Victory) are
legacy; the tools use neither.
"""

from __future__ import annotations

# Letters and marks that Hebrew spelling adds or drops in the same word, so names
# and patterns are compared without them: the model writes "אוסם" for the
# catalogue's "אסם", and stores write both "קוטג'" and "קוטג".
_OPTIONAL_CHARACTERS = "'וי`\"׳״'''"

# Parameters: ILIKE patterns (a name must match all of them, in any order),
# "whole word" regex, "whole phrase" regex, "word starts the name" regex (all
# from search_rank_patterns), limit. ILIKE finds every name containing the
# words; the order puts the product the user most likely meant first: names
# where the word stands alone, spelled as searched (milk before "חלבה" halva,
# diapers before cat litter, "חתולים"), then comparable products, then names
# with the words together ("שמן זית" before canola oil by the brand "עץ הזית"),
# then names starting with the word, then products sold in more chains.
_MATCH_AND_RANK_NAMES = f"""
WHERE translate(p.item_name, {_OPTIONAL_CHARACTERS}, '') ILIKE ALL(
    ARRAY(SELECT translate(term, {_OPTIONAL_CHARACTERS}, '') FROM unnest(%s::text[]) AS term)
)
ORDER BY
    (p.item_name ~* %s) DESC,
    (pc.item_code IS NOT NULL) DESC,
    (p.item_name ~* %s) DESC,
    (p.item_name ~* %s) DESC,
    pc.chain_count DESC NULLS LAST,
    length(p.item_name),
    p.item_name
LIMIT %s
"""

FIND_PRODUCTS_SQL = """
SELECT
    p.item_code,
    p.item_name,
    p.manufacture_name,
    (pc.item_code IS NOT NULL) AS is_comparable,
    pc.chain_count
FROM grocery.products AS p
LEFT JOIN grocery.price_comparison AS pc
    ON pc.item_code = p.item_code
""" + _MATCH_AND_RANK_NAMES

COMPARE_PRODUCT_PRICES_SQL = """
SELECT
    pc.item_code,
    p.item_name,
    p.manufacture_name,
    cp.chain_id,
    cp.median_price
FROM grocery.price_comparison AS pc
LEFT JOIN grocery.products AS p
    ON p.item_code = pc.item_code
JOIN grocery.chain_prices AS cp
    ON cp.item_code = pc.item_code
WHERE pc.item_code = %s
ORDER BY cp.chain_id
"""

# One row per (basket barcode, chain that prices it). Barcodes outside
# price_comparison return no rows, so the basket reports them as missing.
COMPARE_BASKET_PRICES_SQL = """
SELECT
    pc.item_code,
    p.item_name,
    p.manufacture_name,
    cp.chain_id,
    cp.median_price
FROM grocery.chain_prices AS cp
JOIN grocery.price_comparison AS pc
    ON pc.item_code = cp.item_code
LEFT JOIN grocery.products AS p
    ON p.item_code = pc.item_code
WHERE pc.item_code = ANY(%s)
ORDER BY pc.item_code, cp.chain_id
"""

CHEAPEST_CHAIN_SUMMARY_SQL = """
WITH considered AS (
    SELECT item_code, cheapest_chain_ids, cardinality(cheapest_chain_ids) AS winners
    FROM grocery.price_comparison
    WHERE chain_count >= %s
      AND cheapest_price IS NOT NULL
)
SELECT
    (SELECT COUNT(*) FROM considered) AS products,
    (SELECT COUNT(*) FROM considered WHERE winners > 1) AS tied_products,
    cp.chain_id,
    COUNT(*) AS products_priced,
    COUNT(*) FILTER (
        WHERE c.winners = 1 AND cp.chain_id = ANY (c.cheapest_chain_ids)
    ) AS outright_wins,
    COUNT(*) FILTER (WHERE cp.chain_id = ANY (c.cheapest_chain_ids)) AS best_or_tied
FROM considered AS c
JOIN grocery.chain_prices AS cp
    ON cp.item_code = c.item_code
GROUP BY cp.chain_id
ORDER BY cp.chain_id
"""

CATEGORY_PRICE_SUMMARY_SQL = """
WITH scoped AS (
    SELECT
        pcl.category,
        pc.item_code,
        pc.cheapest_price,
        pc.cheapest_chain_ids
    FROM grocery.price_comparison AS pc
    JOIN grocery.product_classification AS pcl
        ON pcl.item_code = pc.item_code
    WHERE pcl.include_in_analysis
      AND pcl.category IS NOT NULL
      AND pc.cheapest_price IS NOT NULL
      AND (%s::text IS NULL OR pcl.category = %s::text)
),
top_categories AS (
    SELECT
        category,
        COUNT(*) AS products,
        ROUND(AVG(cheapest_price), 2) AS average_cheapest_price
    FROM scoped
    GROUP BY category
    ORDER BY products DESC, category
    LIMIT %s
),
winners AS (
    SELECT category, unnest(cheapest_chain_ids) AS chain_id
    FROM scoped
)
SELECT
    t.category,
    t.products,
    t.average_cheapest_price,
    w.chain_id,
    COUNT(w.chain_id) AS best_or_tied
FROM top_categories AS t
LEFT JOIN winners AS w
    ON w.category = t.category
GROUP BY t.category, t.products, t.average_cheapest_price, w.chain_id
ORDER BY t.products DESC, t.category, w.chain_id
"""

DATABASE_OVERVIEW_SQL = """
SELECT
    (SELECT COUNT(*) FROM grocery.products) AS products,
    (SELECT COUNT(*) FROM grocery.price_comparison) AS comparable_products,
    (
        SELECT COUNT(*)
        FROM grocery.price_comparison
        WHERE chain_count >= %s
    ) AS products_in_many_chains,
    (
        SELECT COUNT(*)
        FROM grocery.product_classification
        WHERE include_in_analysis
    ) AS classified_products,
    (SELECT COUNT(*) FROM grocery.stores) AS stores
"""

AVAILABLE_CATEGORIES_SQL = """
SELECT DISTINCT category
FROM grocery.product_classification
WHERE include_in_analysis
  AND category IS NOT NULL
ORDER BY category
"""

# --- Web app (read-only, same rules as the tools) -------------------------

_PRODUCT_WITH_PRICES_SELECT = """
SELECT
    p.item_code,
    p.item_name,
    p.item_name_en,
    p.manufacture_name,
    pc.cheapest_price,
    COALESCE(
        (
            SELECT json_agg(json_build_array(cp.chain_id, cp.median_price) ORDER BY cp.chain_id)
            FROM grocery.chain_prices AS cp
            WHERE cp.item_code = p.item_code
        ),
        '[]'::json
    ) AS chain_prices
FROM grocery.products AS p
LEFT JOIN grocery.price_comparison AS pc
    ON pc.item_code = p.item_code
"""

# Same parameters and order as FIND_PRODUCTS_SQL.
SEARCH_PRODUCTS_WITH_PRICES_SQL = _PRODUCT_WITH_PRICES_SELECT + _MATCH_AND_RANK_NAMES

# Fresh fruit and vegetables, with the middle price and the chain's own name for the
# product in every chain that sells it, one chain being enough. (Loose produce has a
# barcode per grower or per chain, so most of it is not in chain_prices.) Columns as in
# SEARCH_PRODUCTS_WITH_PRICES_SQL, except that chain_prices holds [chain, price, name].
# First parameter: fresh_days, as in NEARBY_ITEM_PRICES_SQL.
_FRESH_PRODUCE_SELECT = """
SELECT
    p.item_code,
    p.item_name,
    p.item_name_en,
    p.manufacture_name,
    NULL::numeric AS cheapest_price,
    sold.chain_prices
FROM grocery.products AS p
CROSS JOIN LATERAL (SELECT btrim(translate(p.item_name, '"''`׳״.', '')) AS plain) AS n
CROSS JOIN LATERAL (
    SELECT json_agg(json_build_array(c.chain_id, c.price, c.item_name) ORDER BY c.chain_id) AS chain_prices
    FROM (
        SELECT
            lp.chain_id,
            cn.item_name,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY lp.item_price)::numeric, 2) AS price
        FROM grocery.latest_product_prices AS lp
        JOIN grocery.product_chain_names AS cn
            ON cn.item_code = lp.item_code AND cn.chain_id = lp.chain_id
        WHERE lp.item_code = p.item_code
          AND lp.item_price > 0
          AND lp.extraction_date >= COALESCE(
              (SELECT MAX(latest_extraction_date) FROM grocery.refresh_log) - %s::int,
              '-infinity'::date
          )
        GROUP BY lp.chain_id, cn.item_name
    ) AS c
) AS sold
"""

# Next parameters (fresh_produce_search): regex a name starts with, regex of a bare name,
# regex of what is not fresh, ILIKE patterns for the other words; then limit. Names are
# compared without quote marks and dots. A bare name ("ברוקולי") counts as fresh even when
# the chain sells it by the unit.
SEARCH_FRESH_PRODUCE_SQL = _FRESH_PRODUCE_SELECT + """
WHERE n.plain ~ %s
  AND ((p.is_weighted AND concat(p.unit_qty, p.unit_of_measure) LIKE '%%קילו%%') OR n.plain ~ %s)
  AND concat(n.plain, ' ') !~ %s
  AND n.plain ILIKE ALL(%s::text[])
  AND sold.chain_prices IS NOT NULL
ORDER BY length(p.item_name), p.item_name
LIMIT %s
"""

# Next parameter: item code.
FRESH_PRODUCE_BY_CODE_SQL = _FRESH_PRODUCE_SELECT + """
WHERE p.item_code = %s AND sold.chain_prices IS NOT NULL
"""

# Parameters: regexes that each match the start of a word, limit.
SEARCH_ENGLISH_NAMES_SQL = _PRODUCT_WITH_PRICES_SELECT + """
WHERE p.item_name_en ~* ALL(%s::text[])
ORDER BY (pc.item_code IS NOT NULL) DESC, pc.chain_count DESC NULLS LAST, length(p.item_name_en), p.item_name
LIMIT %s
"""

# One product by its barcode (item_code, leading zeros already dropped).
PRODUCT_BY_CODE_SQL = _PRODUCT_WITH_PRICES_SELECT + """
WHERE p.item_code = %s
"""

LAST_REFRESH_SQL = """
SELECT refreshed_at, latest_extraction_date
FROM grocery.refresh_log
ORDER BY refreshed_at DESC
LIMIT 1
"""

# --- Stores and nearby search (web app) ------------------------------------
#
# Distance is the haversine formula in plain SQL: there are only a few hundred
# stores, so no spatial index or PostGIS is needed. Every nearby statement
# starts with the same CTE and takes (latitude, longitude, radius_km) first.

ALL_STORES_SQL = """
SELECT
    s.chain_id,
    s.store_id,
    s.chain_name,
    s.sub_chain_name,
    s.store_name,
    s.address,
    s.city,
    s.zip_code,
    l.latitude,
    l.longitude,
    l.precision
FROM grocery.stores AS s
LEFT JOIN grocery.store_locations AS l
    ON l.chain_id = s.chain_id AND l.store_id = s.store_id
ORDER BY s.chain_id, s.store_id
"""

_NEARBY_STORES_CTE = """
WITH here AS (
    SELECT %s::float8 AS lat, %s::float8 AS lon
),
located AS (
    SELECT
        s.chain_id,
        s.store_id,
        s.chain_name,
        s.sub_chain_name,
        s.store_name,
        s.address,
        s.city,
        l.latitude,
        l.longitude,
        l.precision,
        6371.0 * 2 * ASIN(SQRT(
            POWER(SIN(RADIANS(l.latitude - here.lat) / 2), 2)
            + COS(RADIANS(here.lat)) * COS(RADIANS(l.latitude))
              * POWER(SIN(RADIANS(l.longitude - here.lon) / 2), 2)
        )) AS distance_km
    FROM grocery.store_locations AS l
    JOIN grocery.stores AS s
        ON s.chain_id = l.chain_id AND s.store_id = l.store_id
    CROSS JOIN here
),
nearby AS (
    SELECT * FROM located WHERE distance_km <= %s
)
"""

NEARBY_STORES_SQL = _NEARBY_STORES_CTE + """
SELECT
    chain_id,
    store_id,
    chain_name,
    sub_chain_name,
    store_name,
    address,
    city,
    latitude,
    longitude,
    precision,
    distance_km
FROM nearby
ORDER BY distance_km, chain_id, store_id
"""

# Current price of each wanted product in each nearby store. A price counts
# only if the store published it within `fresh_days` of the newest load, so a
# store that stopped publishing drops out instead of showing old prices.
# Params: latitude, longitude, radius_km, item codes (bigint[]), fresh_days.
NEARBY_ITEM_PRICES_SQL = _NEARBY_STORES_CTE + """
SELECT
    lp.chain_id,
    lp.store_id,
    lp.item_code,
    lp.item_price
FROM nearby AS n
JOIN grocery.latest_product_prices AS lp
    ON lp.chain_id = n.chain_id AND lp.store_id = n.store_id
WHERE lp.item_code = ANY(%s::bigint[])
  AND lp.item_price > 0
  AND lp.extraction_date >= COALESCE(
      (SELECT MAX(latest_extraction_date) FROM grocery.refresh_log) - %s::int,
      '-infinity'::date
  )
"""

# How each product is sold, and its picture from Open Food Facts. Params: item codes (bigint[]).
PRODUCT_DETAILS_SQL = """
SELECT
    p.item_code,
    p.unit_qty,
    p.unit_of_measure,
    p.is_weighted,
    p.quantity,
    (
        SELECT e.image_url
        FROM grocery.product_external_data AS e
        WHERE e.item_code = p.item_code AND e.image_url IS NOT NULL
        ORDER BY e.source DESC  -- openfoodfacts before openbeautyfacts
        LIMIT 1
    ) AS image_url
FROM grocery.products AS p
WHERE p.item_code = ANY(%s::bigint[])
"""

PRODUCT_NAMES_SQL = """
SELECT item_code, item_name, item_name_en, manufacture_name
FROM grocery.products
WHERE item_code = ANY(%s::bigint[])
"""
