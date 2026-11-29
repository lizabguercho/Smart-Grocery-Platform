"""SQL for the Admin page. Read-only; run by the chat service's reader role.

Database statistics need the built-in `pg_monitor` role, which
src/database_loader/migrate.py grants to the reader.
"""

from __future__ import annotations

DATABASE_HEALTH_SQL = """
SELECT
    split_part(version(), ' ', 2) AS version,
    pg_postmaster_start_time() AS started_at,
    pg_database_size(current_database()) AS size_bytes,
    (SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database()) AS connections,
    current_setting('max_connections')::int AS max_connections,
    (SELECT COUNT(*) FROM pg_stat_activity
     WHERE datname = current_database() AND state = 'active') AS active_queries,
    (SELECT ROUND(100.0 * blks_hit / NULLIF(blks_hit + blks_read, 0), 1)
     FROM pg_stat_database WHERE datname = current_database()) AS cache_hit_percent,
    (SELECT COALESCE(MAX(EXTRACT(EPOCH FROM now() - query_start)), 0)
     FROM pg_stat_activity
     WHERE datname = current_database() AND state = 'active'
       AND pid <> pg_backend_pid()) AS longest_query_seconds
"""

# Row counts from the statistics collector (instant; exact enough for a dashboard).
TABLE_SIZES_SQL = """
SELECT
    s.relname,
    s.n_live_tup,
    pg_total_relation_size(s.relid) AS size_bytes,
    s.n_tup_ins,
    s.n_tup_upd,
    GREATEST(s.last_autoanalyze, s.last_analyze) AS last_analyzed
FROM pg_stat_user_tables AS s
WHERE s.schemaname = 'grocery'
ORDER BY pg_total_relation_size(s.relid) DESC
"""

RECENT_RUNS_SQL = """
SELECT
    r.run_id, r.started_at, r.finished_at, r.status, r.mode, r.steps_total, r.error,
    COUNT(s.step_id) FILTER (WHERE s.finished_at IS NOT NULL) AS steps_done,
    COALESCE(SUM(s.rows_loaded), 0) AS rows_loaded
FROM grocery.etl_runs AS r
LEFT JOIN grocery.etl_steps AS s ON s.run_id = r.run_id
GROUP BY r.run_id
ORDER BY r.started_at DESC
LIMIT %s
"""

RUN_SQL = """
SELECT run_id, started_at, finished_at, status, mode, steps_total, error
FROM grocery.etl_runs
WHERE run_id = COALESCE(%s, (SELECT MAX(run_id) FROM grocery.etl_runs))
"""

RUN_STEPS_SQL = """
SELECT
    step_id, position, chain, extract_type, started_at, extracted_at, finished_at,
    status, files, batches_total, rows_loaded, error,
    (SELECT COUNT(*) FROM grocery.etl_batches AS b
     WHERE b.step_id = s.step_id AND b.finished_at IS NOT NULL) AS batches_done,
    (SELECT COUNT(*) FROM grocery.etl_batches AS b
     WHERE b.step_id = s.step_id AND b.status = 'failed') AS batches_failed,
    (SELECT AVG(EXTRACT(EPOCH FROM b.finished_at - b.started_at)) FROM grocery.etl_batches AS b
     WHERE b.step_id = s.step_id AND b.finished_at IS NOT NULL) AS seconds_per_batch
FROM grocery.etl_steps AS s
WHERE run_id = %s
ORDER BY position
"""

RUN_BATCHES_SQL = """
SELECT
    s.chain, s.extract_type, b.batch_index, b.started_at, b.finished_at, b.status,
    b.files, b.rows_parsed, b.products_total, b.prices_total, b.error, b.first_file, b.last_file
FROM grocery.etl_batches AS b
JOIN grocery.etl_steps AS s ON s.step_id = b.step_id
WHERE s.run_id = %s
ORDER BY b.started_at
"""

# How long each step took the last time it succeeded in a run of the same mode:
# the basis of the whole-run ETA (the current step uses its own batch speed).
PREVIOUS_STEP_SECONDS_SQL = """
SELECT DISTINCT ON (s.chain, s.extract_type)
    s.chain, s.extract_type, EXTRACT(EPOCH FROM s.finished_at - s.started_at) AS seconds
FROM grocery.etl_steps AS s
JOIN grocery.etl_runs AS r ON r.run_id = s.run_id
WHERE r.mode = %s AND r.run_id <> %s AND s.status = 'succeeded'
ORDER BY s.chain, s.extract_type, s.finished_at DESC
"""

# What the price rows are: per chain, how many stores, products, current prices
# and recorded price changes. One pass over price_history (a few seconds on
# millions of rows), so the Admin page asks for it once a minute, not every 5 s.
# A closed period (valid_to set) is exactly one recorded price change.
DATA_BREAKDOWN_SQL = """
SELECT
    ph.chain_id,
    COALESCE(
        (SELECT c.display_name FROM grocery.chains AS c WHERE c.chain_id = ph.chain_id),
        ph.chain_id::text
    ) AS chain,
    (SELECT COUNT(*) FROM grocery.stores AS s WHERE s.chain_id = ph.chain_id) AS stores,
    COUNT(DISTINCT ph.store_id) FILTER (WHERE ph.valid_to IS NULL) AS stores_with_prices,
    COUNT(DISTINCT ph.item_code) FILTER (WHERE ph.valid_to IS NULL) AS products,
    COUNT(*) FILTER (WHERE ph.valid_to IS NULL) AS current_prices,
    COUNT(*) FILTER (WHERE ph.valid_to IS NOT NULL) AS price_changes,
    COUNT(*) FILTER (WHERE ph.valid_to >= CURRENT_DATE - 7) AS price_changes_7_days,
    COUNT(*) AS history_records,
    MIN(ph.valid_from) AS history_since,
    MAX(ph.last_seen) AS latest_file
FROM grocery.price_history AS ph
GROUP BY ph.chain_id
ORDER BY current_prices DESC
"""

DATA_TOTALS_SQL = """
SELECT
    (SELECT COUNT(*) FROM grocery.products) AS products,
    (SELECT COUNT(*) FROM grocery.price_comparison) AS comparable_products,
    (SELECT COUNT(*) FROM grocery.price_comparison
     WHERE chain_count >= %s) AS in_three_or_more_chains,
    (SELECT COUNT(*) FROM grocery.stores AS s
     WHERE NOT EXISTS (SELECT 1 FROM grocery.store_locations AS l
                       WHERE l.chain_id = s.chain_id AND l.store_id = s.store_id)
    ) AS stores_without_location
"""
