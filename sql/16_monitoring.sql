-- ==========================================
-- Smart Grocery Platform
-- Monitoring: what the home server reports, and refreshes asked for from the Admin page
-- ==========================================
--
-- host_status is written by deploy/home-server/update.ps1 (every 15 minutes,
-- as the owner, through psql): the PC's scheduled tasks and the last line of
-- each script's log. The app cannot see the PC itself, so this is how the
-- Admin page knows when the next refresh and backup will run.
--
-- refresh_requests is the Admin page's "Refresh data" button. The app's role
-- is read-only: it cannot insert rows, only call request_refresh() below,
-- which adds at most one waiting request. deploy/home-server/run-requests.ps1
-- (every minute) runs refresh-data.ps1 for it and records the outcome.
-- Safe to run more than once.

CREATE TABLE IF NOT EXISTS grocery.host_status (
    name TEXT PRIMARY KEY,                      -- 'pc'
    payload JSONB NOT NULL,
    reported_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS grocery.refresh_requests (
    request_id BIGSERIAL PRIMARY KEY,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'pending',     -- pending | started | succeeded | failed
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    exit_code INTEGER,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_refresh_requests_status
    ON grocery.refresh_requests (status) WHERE status IN ('pending', 'started');

-- Queues a full refresh unless one is already running or waiting.
-- outcome: 'queued' (new request), 'waiting' (one is already queued or
-- started) or 'running' (a refresh is loading now, e.g. the 05:00 one).
-- SECURITY DEFINER: runs as the owner, so the read-only role needs only
-- EXECUTE on this function, never INSERT on the table.
CREATE OR REPLACE FUNCTION grocery.request_refresh()
RETURNS TABLE (outcome TEXT, request_id BIGINT, run_id BIGINT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = grocery, pg_temp
AS $$
DECLARE
    open_request BIGINT;
    running_run BIGINT;
BEGIN
    -- One button press at a time, even from two browsers.
    PERFORM pg_advisory_xact_lock(hashtext('grocery.request_refresh'));

    SELECT r.request_id INTO open_request
    FROM grocery.refresh_requests AS r
    WHERE r.status IN ('pending', 'started')
    ORDER BY r.request_id
    LIMIT 1;
    IF open_request IS NOT NULL THEN
        RETURN QUERY SELECT 'waiting'::TEXT, open_request, NULL::BIGINT;
        RETURN;
    END IF;

    -- A run left 'running' by a crash is not a refresh in progress.
    SELECT e.run_id INTO running_run
    FROM grocery.etl_runs AS e
    WHERE e.status = 'running' AND e.started_at > now() - INTERVAL '6 hours'
    ORDER BY e.run_id DESC
    LIMIT 1;
    IF running_run IS NOT NULL THEN
        RETURN QUERY SELECT 'running'::TEXT, NULL::BIGINT, running_run;
        RETURN;
    END IF;

    INSERT INTO grocery.refresh_requests DEFAULT VALUES
    RETURNING refresh_requests.request_id INTO open_request;
    RETURN QUERY SELECT 'queued'::TEXT, open_request, NULL::BIGINT;
END
$$;

REVOKE ALL ON FUNCTION grocery.request_refresh() FROM PUBLIC;
