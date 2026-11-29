-- ==========================================
-- Store locations
-- Where each store is, for nearby search and the map.
--
-- The chains' Stores files give an address and a city (sometimes a CBS
-- locality code), never coordinates. scripts/geocode_stores.py geocodes them
-- offline (OpenStreetMap extract + CBS localities) into
-- data/reference/store_locations.csv; migrate loads that file here.
--
-- precision says how close the point is:
--   address  the store's street and house number
--   street   somewhere on the store's street
--   city     the centre of the store's locality
-- A store with no row here does not appear in nearby search.
-- ==========================================

CREATE TABLE IF NOT EXISTS grocery.store_locations (
    chain_id BIGINT NOT NULL,
    store_id INTEGER NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    precision TEXT NOT NULL,
    source TEXT,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT store_locations_pk
        PRIMARY KEY (chain_id, store_id),
    CONSTRAINT store_locations_precision_check
        CHECK (precision IN ('address', 'street', 'city')),
    CONSTRAINT store_locations_latitude_check
        CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT store_locations_longitude_check
        CHECK (longitude BETWEEN -180 AND 180)
);
