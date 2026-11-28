-- ==========================================
-- Smart Grocery Platform
-- ETL monitoring: what each data refresh did, batch by batch
-- ==========================================
--
-- Written by src/database_loader/progress.py while a refresh runs; read by the
-- web app's Admin page (progress, ETA, live curve of rows, errors).
-- Safe to run more than once.

-- One refresh (src/database_loader/refresh.py).
CREATE TABLE IF NOT EXISTS grocery.etl_runs (
    run_id BIGSERIAL PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'running',     -- running | succeeded | failed
    mode TEXT NOT NULL,                         -- full | sample | analytics-only
    steps_total INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

-- One chain + dataset within a run (e.g. shufersal / prices_full).
CREATE TABLE IF NOT EXISTS grocery.etl_steps (
    step_id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES grocery.etl_runs(run_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,                  -- 1-based order within the run
    chain TEXT NOT NULL,
    extract_type TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    extracted_at TIMESTAMPTZ,                   -- downloads done, batches known
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'extracting',  -- extracting | loading | succeeded | failed
    files INTEGER,
    batches_total INTEGER,
    rows_loaded BIGINT NOT NULL DEFAULT 0,
    error TEXT
);

-- One batch of files parsed and loaded together.
CREATE TABLE IF NOT EXISTS grocery.etl_batches (
    step_id BIGINT NOT NULL REFERENCES grocery.etl_steps(step_id) ON DELETE CASCADE,
    batch_index INTEGER NOT NULL,
    files INTEGER NOT NULL,
    first_file TEXT,
    last_file TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'running',     -- running | succeeded | failed
    rows_parsed INTEGER,
    -- table sizes right after the batch: the points of the "data added" curve
    products_total BIGINT,
    prices_total BIGINT,
    error TEXT,

    CONSTRAINT etl_batches_pk PRIMARY KEY (step_id, batch_index)
);

CREATE INDEX IF NOT EXISTS idx_etl_steps_run_id ON grocery.etl_steps (run_id);
CREATE INDEX IF NOT EXISTS idx_etl_runs_started_at ON grocery.etl_runs (started_at DESC);
