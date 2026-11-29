"""SQL for the Admin page's monitoring: schema, data checks, the PC, refresh requests.

Everything here is read-only except `REQUEST_REFRESH_SQL`, which calls the one
function the reader may execute (sql/16_monitoring.sql).
"""

from __future__ import annotations

SCHEMA_NAME = "grocery"

# Every table and view with its columns, and PostgreSQL's own statistics from
# the last ANALYZE: share of NULLs and number of distinct values. Instant, and
# close enough on tables of millions of rows; NULL statistics = never analyzed
# (an empty table, or a view).
COLUMNS_SQL = """
SELECT
    cl.relname,
    CASE cl.relkind WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialized view' ELSE 'table' END,
    GREATEST(cl.reltuples, 0)::bigint AS estimated_rows,
    pg_total_relation_size(cl.oid) AS size_bytes,
    a.attname,
    format_type(a.atttypid, a.atttypmod),
    a.attnotnull,
    s.null_frac,
    s.n_distinct
FROM pg_class AS cl
JOIN pg_namespace AS n ON n.oid = cl.relnamespace AND n.nspname = %s
JOIN pg_attribute AS a ON a.attrelid = cl.oid AND a.attnum > 0 AND NOT a.attisdropped
LEFT JOIN pg_stats AS s
    ON s.schemaname = n.nspname AND s.tablename = cl.relname AND s.attname = a.attname
WHERE cl.relkind IN ('r', 'p', 'v', 'm')
ORDER BY cl.relname, a.attnum
"""

# Primary keys, unique constraints and foreign keys, columns in key order.
CONSTRAINTS_SQL = """
SELECT
    src.relname,
    c.contype,
    c.conname,
    ARRAY(
        SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
        JOIN pg_attribute AS a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
        ORDER BY k.ord
    ) AS columns,
    dst.relname AS references_table,
    ARRAY(
        SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, ord)
        JOIN pg_attribute AS a ON a.attrelid = c.confrelid AND a.attnum = k.attnum
        ORDER BY k.ord
    ) AS references_columns
FROM pg_constraint AS c
JOIN pg_class AS src ON src.oid = c.conrelid
JOIN pg_namespace AS n ON n.oid = c.connamespace AND n.nspname = %s
LEFT JOIN pg_class AS dst ON dst.oid = c.confrelid
WHERE c.contype IN ('p', 'u', 'f')
ORDER BY src.relname, c.contype, c.conname
"""

# Rows of {table} whose {columns} have no match in {target}: a key that
# points nowhere. Built from catalog names only (quoted), never from input.
ORPHANS_SQL_TEMPLATE = """
SELECT COUNT(*) FROM {schema}.{table} AS t
WHERE {not_null} AND NOT EXISTS (
    SELECT 1 FROM {schema}.{target} AS r WHERE {join}
)
"""

# Rows of {target} that at least one row of {table} points at: "812 of 830
# stores have prices". An index probe per target row on the big tables (their
# keys lead with these columns), so it stays fast on millions of rows.
REFERENCED_SQL_TEMPLATE = """
SELECT COUNT(*) FROM {schema}.{target} AS r
WHERE EXISTS (SELECT 1 FROM {schema}.{table} AS t WHERE {join})
"""

# Products: names, cut names, categories, where the chosen name came from.
# Cut = the chosen name is exactly as long as its chain's cut length (the
# caps come from src/database_loader/product_names.py, passed as two arrays).
PRODUCT_CHECKS_SQL = """
WITH caps AS (
    SELECT * FROM unnest(%s::bigint[], %s::int[]) AS c(chain_id, cap)
),
p AS (
    SELECT
        p.item_code,
        p.item_name,
        p.item_name_chain_id,
        length(regexp_replace(btrim(p.item_name), '\\s+', ' ', 'g')) AS name_length
    FROM grocery.products AS p
)
SELECT
    (SELECT COUNT(*) FROM p) AS products,
    (SELECT COUNT(*) FROM p WHERE item_name IS NULL OR btrim(item_name) = '') AS without_name,
    (SELECT COUNT(*) FROM p JOIN caps AS c ON c.chain_id = p.item_name_chain_id
     WHERE p.name_length = c.cap) AS cut_names,
    (SELECT COUNT(*) FROM grocery.price_comparison) AS comparable,
    (SELECT COUNT(*) FROM grocery.price_comparison AS pc
     JOIN p ON p.item_code = pc.item_code
     JOIN caps AS c ON c.chain_id = p.item_name_chain_id
     WHERE p.name_length = c.cap) AS comparable_cut_names,
    (SELECT COUNT(*) FROM grocery.price_comparison AS pc
     WHERE NOT EXISTS (SELECT 1 FROM grocery.product_classification AS pcl
                       WHERE pcl.item_code = pc.item_code)) AS comparable_without_category,
    (SELECT COUNT(*) FROM grocery.products WHERE item_name_en IS NOT NULL) AS with_english_name
"""

# Per chain: how many products take their name from it, and how many of those are cut.
NAME_SOURCES_SQL = """
WITH caps AS (
    SELECT * FROM unnest(%s::bigint[], %s::int[]) AS c(chain_id, cap)
)
SELECT
    p.item_name_chain_id,
    COALESCE(ch.display_name, p.item_name_chain_id::text, 'unknown'),
    c.cap,
    COUNT(*) AS products,
    COUNT(*) FILTER (
        WHERE length(regexp_replace(btrim(p.item_name), '\\s+', ' ', 'g')) = c.cap
    ) AS cut
FROM grocery.products AS p
LEFT JOIN grocery.chains AS ch ON ch.chain_id = p.item_name_chain_id
LEFT JOIN caps AS c ON c.chain_id = p.item_name_chain_id
GROUP BY p.item_name_chain_id, ch.display_name, c.cap
ORDER BY products DESC
"""

# How the chosen names were picked (src/database_loader/product_names.py).
NAME_MATCHES_SQL = """
SELECT COALESCE(item_name_match, 'not set'), COUNT(*)
FROM grocery.products
GROUP BY 1
ORDER BY 2 DESC
"""

# Current prices that cannot be right, and stores that publish nothing.
PRICE_CHECKS_SQL = """
SELECT
    COUNT(*) FILTER (WHERE item_price IS NULL) AS without_price,
    COUNT(*) FILTER (WHERE item_price <= 0) AS zero_or_negative,
    COUNT(*) FILTER (WHERE item_price > 5000) AS above_5000,
    (SELECT COUNT(*) FROM grocery.stores AS s
     WHERE NOT EXISTS (SELECT 1 FROM grocery.price_history AS ph
                       WHERE ph.chain_id = s.chain_id AND ph.store_id = s.store_id
                         AND ph.valid_to IS NULL)) AS stores_without_prices
FROM grocery.price_history
WHERE valid_to IS NULL
"""

# In how many chains each product has a current price.
CHAIN_COVERAGE_SQL = """
SELECT chains, COUNT(*) AS products
FROM (
    SELECT item_code, COUNT(DISTINCT chain_id) AS chains
    FROM grocery.price_history
    WHERE valid_to IS NULL
    GROUP BY item_code
) AS per_product
GROUP BY chains
ORDER BY chains
"""

HOST_STATUS_SQL = """
SELECT payload, reported_at FROM grocery.host_status WHERE name = %s
"""

LATEST_REQUESTS_SQL = """
SELECT request_id, requested_at, status, started_at, finished_at, exit_code, note
FROM grocery.refresh_requests
ORDER BY request_id DESC
LIMIT %s
"""

# Per chain, the newest file loaded (its snapshot date), for "is there
# anything to refresh?": a chain whose newest file is older than today
# probably has a newer one waiting.
FRESHNESS_SQL = """
SELECT
    c.chain_id,
    c.display_name,
    (SELECT MAX(ph.last_seen) FROM grocery.price_history AS ph WHERE ph.chain_id = c.chain_id),
    (now() AT TIME ZONE 'Asia/Jerusalem')::date AS israel_today
FROM grocery.chains AS c
ORDER BY c.sort_order
"""

LATEST_RUN_SQL = """
SELECT run_id, started_at, finished_at, status, mode
FROM grocery.etl_runs
ORDER BY run_id DESC
LIMIT 1
"""

REQUEST_REFRESH_SQL = "SELECT outcome, request_id, run_id FROM grocery.request_refresh()"
