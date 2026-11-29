# 0008. Nearby stores: store-level prices and offline geocoding

## Status

Accepted

Related: [ADR 0002](0002-three-chains-and-extraction.md) ·
[ADR 0007](0007-agent-platform-chat-service.md) ·
[Project roadmap](../project-roadmap.md)

## Context

Shoppers choose between the stores they can reach, not between chains
nationally. Comparable apps (SuperCompare) let you set a location and a
radius and price a whole basket in every branch in range. Ours showed
one median price per chain.

The database already keeps the current price of every product in every
store (`grocery.latest_product_prices`). What was missing is **where the
stores are**: the chains' Stores files give an address and a city (some
chains give the CBS locality code, e.g. Shufersal `<City>2530</City>`),
never coordinates.

The project uses only zero-risk data sources: mandated files and openly
licensed datasets, downloaded once, no per-request services that could
rate-limit or block the home connection.

## Decision

1. **Geocode offline, once, and commit the result.**
   `scripts/geocode_stores.py` reads the store list from the app's
   read-only `/api/stores`, an OpenStreetMap extract of Israel
   (Geofabrik, ODbL) and the CBS localities list (data.gov.il), and
   writes `data/reference/store_locations.csv`. No geocoding API.
   Each row has a `precision`: `address`, `street` or `city` (locality
   centre). The UI marks city-level locations as approximate.
2. **`migrate` loads the CSV** into `grocery.store_locations` on every
   deployment (one transaction, the file replaces the table). A store
   with no row is left out of nearby search; the Admin page counts them.
3. **Distance in plain SQL** (haversine). With a few hundred stores this
   needs no PostGIS and no spatial index.
4. **Ranking is simple on purpose:** the radius is a filter: walking
   range (200 m, 500 m, 1 km), then 5/10/15/30 km. Below 5 km, stores
   placed only at their town's centre are left out, since their distance
   would be a guess. You can hide whole chains or single stores; that is
   kept on your device and applied in the page; stores that sell the whole basket come first, cheapest total
   first; then stores missing items (fewest missing, then total). Ties
   go to the nearer store. Travel cost and split baskets come later.
5. **Only fresh prices count:** a price must be published within 3 days
   of the newest load, so a store that stopped publishing drops out
   instead of showing old prices.
6. **Map:** Leaflet, vendored in `web/vendor/leaflet` (no CDN at run
   time), with OpenStreetMap tiles and attribution.

### How stores are matched

Streets are not filed under a town in advance (OSM rarely says which town
a street is in). The store's town gives a centre; its street is looked for
among streets within 10 km, keeping only points nearer to that town than to
any other (or within 2.5 km of its centre). Names are compared after
normalising punctuation, dashes, quote marks and doubled vowel letters
(קריית / קרית), then by close spelling, then by one name's words inside the
other's (Jabotinsky / Zeev Jabotinsky). When a chain gives no city (code
`0`), the town is taken from the store's name, then from the address.

First run, 29 November 2026 (991 stores, 11 chains): 240 at the address
(24%), 399 on the street (40%), 319 at the town centre (32%), 33 not placed
(online-only stores, "unknown" addresses, neighbourhood-only names). House
numbers are sparse in OSM for Israel, so most stores land on their street,
not their door.

## Consequences

- New branches have no location until the script is re-run and the CSV
  committed; the Admin "stores without a location" count shows when.
- City-level locations can be several km off in large cities; distances
  for those stores are marked "≈".
- The OSM extract and CBS list are downloaded by hand into
  `data/raw/geo/` (git-ignored); pyosmium is used only by this script
  (`uv run --with osmium`), not added to the app's dependencies.
