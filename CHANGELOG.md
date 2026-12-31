# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The best place to buy near you (web app). Compare prices now asks which product you
  mean, in a short scrolling list narrowed by size, fat and type
  (`src/agent_platform/grocery/product_options.py`), then shows the best, closest and
  cheapest shop, each chain's best price and a map. Without a location it shows the
  usual price in each chain. A farther shop is "best" only if it saves ₪1 or more for
  each extra km (`web/js/best-place.js`), and a shop without an exact location never
  is. One product has its own link (`#/product/…`), and the table of all chains stays
  behind a link
- My basket (`#/basket`): what you chose, with pictures, and the best shop near you for
  all of it, with each product's price there. Loose produce counts whichever grower's
  barcode a shop sells. On phones it takes Overview's place in the tab bar
- Product pictures from Open Food Facts (CC BY-SA), where it has one, in the product
  list, the basket, the scanner and the table of all chains. The app fetches and keeps
  them itself (`/api/products/{code}/picture`, `src/agent_platform/grocery/pictures.py`)
  and uses the public backup when their picture server fails. The loader saves which
  products have one: run it once after this update (deploy/home-server/README.md)
- Drawings for 40 kinds of loose fruit and vegetables, which have no barcode of their own
  and so no photo, in the colour of the variety (`web/js/produce.js`)
- Searching for a fruit or vegetable lists the fresh ones first, with every chain's price.
  They were missing: loose produce has a barcode per grower or chain, so it lost to jars and
  spices and mostly had no price. A chain that uses the same in-store barcode for something
  else no longer counts (`src/agent_platform/grocery/fresh_produce.py`). Fruit names such as
  "peach", "plum" and "kiwi" also work in English
- An Add button beside every product, and the total in My basket: at the shop it sends you
  to, or at usual prices when no location is set
- When the browser blocks the location, the app says how to allow it
- Loose produce sold by weight under a barcode per grower is one product in the
  results (`src/agent_platform/grocery/same_product.py`, new `per_kilogram` and
  `same_product` fields in `/api/products`)
- Supermarket logos in the web app, next to each chain's name (`web/js/chains.js`,
  sources in `web/icons/chains/README.md`)
- One product search for the web app and the chat
  (`src/agent_platform/grocery/product_search.py`). The web app used to list the
  shortest names first and searched English words only as written: "eggs" and
  "bread" found nothing and "milk" found toffees. Now English groceries are
  searched by their Hebrew names (then by `item_name_en`), the product itself
  comes before products that only mention it, and plurals and quote marks
  match ("חיתולים" and "חיתולי", "קוטג'" and "קוטג"). `scripts/check_product_search.py`
  checks 50 everyday groceries in both languages against a running app
- Home page of the web app (`#/`, `web/js/home.js`): why the app exists, what it
  does, how it works, its limits and an icon per chain, with live counts. The app icon and the logo
  open it; the overview moved to `#/overview`. Its food tiles, named in Hebrew and
  English, and its search box open the price comparison
- New look: herb green, terracotta, gold and cream, painted-tile patterns, and a
  smiling basket as logo and app icon. Fonts (Rubik, Secular One, Fredoka) come
  from Google Fonts, with system fonts as fallback

- Admin page monitoring. **Server**: the home PC's scheduled tasks (next and
  last run, result), the last line of each log, free disk space, reported by
  `update.ps1` into `grocery.host_status`. **Refresh data…** button: says which
  chains lack today's files, asks for confirmation, then queues a request
  (`grocery.request_refresh()`, the reader's only write) that the new
  `SmartGrocery-Requests` task runs within a minute (`run-requests.ps1`).
  **Data health**: cut names per source chain, missing names and categories,
  impossible prices, chain coverage, keys that point nowhere, mostly empty
  columns. **Schema**: a graph of the tables and their links (enforced or by
  column name), with each link's join figures on hover, and per column the
  keys and share of NULLs (`/api/admin/schema|quality|host|refresh`,
  `sql/16_monitoring.sql`)
- `update.ps1` pulls the repository (fast-forward only) so new scripts and
  `compose.yaml` reach the PC with each merge, and registers any new scheduled
  task; `refresh-data.ps1` refuses to run twice at once

- Carrefour (its own price site, `prices.carrefour.co.il`), Super Bareket
  (Bina Projects, `superbareket.binaprojects.com`) and Hatzi Hinam (its online
  shop's price page, `shop.hazi-hinam.co.il/Prices`) are extracted, loaded and
  compared: eleven chains in all (`--chain carrefour|super_bareket|hatzi_hinam`).
  Their file selection and download share `src/data_extraction/named_files.py`
  with Cerberus. Carrefour cuts product names at 20 characters, part of Super
  Bareket's feed at 24 (added to `CHAIN_NAME_LENGTH_CAPS`); Hatzi Hinam
  publishes full names

### Fixed

- The installed web app could show the old version for hours after an update. Browsers
  now check for newer files each time (`Cache-Control: no-cache`)
- Mahsanei HaShuk's full price load failed every batch: a few of its items
  have barcodes that are not numbers (`S2S5S7G9J7H2`, `5ץ99`, `*`), and one
  such row made PostgreSQL reject the whole batch. Rows whose item code is
  not a plain number (up to 18 digits) are now skipped and counted in the log

### Changed

- The price comparison covers all eight chains. `grocery.chains` (migration
  `sql/15_chains.sql`, applied by `migrate`) names them; `price_comparison`
  keeps every product any two chains price and gains `chain_count` and
  `cheapest_chain_ids`, and `cheapest_chain` joins the tied chains' names
  (no more `All three`). The three per-chain price columns are still filled
  for the labeling scripts
- The assistant's tools, the web API and the web app read prices per chain
  from `chain_prices`. `/api/products` returns `prices: [{chain, price}]`
  instead of three price fields, `/api/overview` returns a win rate per chain
  and `products_in_many_chains` (3+) instead of `products_in_all_three_chains`,
  and `/api/chains` lists the chains. The compare page shows a column for each
  chain that prices a result; the overview ranks chains by how often they are
  cheapest among the comparable products they sell
- `cheapest_chain_summary` reports `products_priced` and `win_rate_percent`
  per chain, and accepts `minimum_chains` up to 8

### Added

- Five more chains are extracted and loaded: Yochananof, Osher Ad, Tiv Taam
  and Keshet Teamim from the Cerberus published-prices portal (each with its
  public account), and Mahsanei HaShuk from laibcatalog. `refresh` loads them
  with the others (`--chain yochananof|osher_ad|tiv_taam|keshet_teamim|mahsanei_hashuk`
  for one). Their products, names and prices go to `products`,
  `product_chain_names`, `price_history` and `chain_prices`; the comparison
  table, web app and assistant still compare Shufersal, Rami Levy and Victory
- The Cerberus and laibcatalog downloaders take the chain as a `ChainSource`
  (`src/data_extraction/chain_sources.py`); `rami_levy/` and `victory/` became
  `cerberus/` and `laibcatalog/`. Rami Levy and Victory keep their folders and
  file selection
- File names in the short shape (`PriceFull<chain>-<store>-<YYYYMMDDHHMM>.gz`,
  Keshet Teamim) are read, and the alternative tag spellings of those files
  (`ChainId`, `StoreId`, `ManufacturerName`, `PriceUpdateDate`, ...) and their
  flat PromoFull schema are parsed
- Osher Ad, Keshet Teamim and Yochananof cut product names at 20 characters
  (measured on a sample load); their 20-character names count as cut, like
  Rami Levy's

### Fixed

- A Cerberus listing's files of another chain, and files whose date is
  written in a different shape (2024 short names in Yochananof's listing),
  can no longer be picked as the latest snapshot
- A PriceFull file whose name has no readable date is skipped instead of
  stopping its batch

- Product names are no longer taken from whichever chain's file was loaded
  last. Each chain's name is kept in `grocery.product_chain_names`, and
  `products.item_name` is chosen by `src/database_loader/product_names.py`:
  the longest name when the others are cut-off prefixes of it (Shufersal cuts
  names at 24 characters); when chains word it differently, the longest name
  that is not at its chain's length cap. `products.item_name_match` and
  `item_name_chain_id` record the decision. Migration
  `sql/13_product_chain_names.sql` (applied by `migrate`); names fill in with
  the next full refresh
- Rami Levy's feed cuts names at 20 characters (no name longer, 65 % exactly
  20 on the home server); its 20-character names now count as cut, like
  Shufersal's 24, when chains word a product differently

### Added

- Saved category classifier (category-classifier 1.0.0): trained once from
  the labels in the database (`python -m src.database_loader.classify train`),
  stored in the server's `models` volume, and reused by every refresh to
  classify new comparable products. It never retrains on its own, refuses a
  model saved by another scikit-learn version, and never replaces a label

- Product categories loader: `python -m src.database_loader.categories <csv>`
  upserts a categories file into `grocery.product_classification`. A model
  prediction (`tfidf_linear_svm`) never replaces a label; the file is built
  outside the repository, since the SuperCompare labels stay out of this
  public repo. CSV files in `deploy/home-server/` are git-ignored

- Product names, brands and sizes from Open Food Facts and Open Beauty Facts,
  matched by barcode into `grocery.product_external_data`
  (`sql/14_product_external_data.sql`, `python -m src.database_loader.open_food_facts`).
  Each official export is downloaded in one request, only when it changed.
  Names are kept apart from `products.item_name_en` as ground truth:
  `name_he` (Hebrew script) and `name_latin` (Latin script, mostly English).
  Credited under the ODbL in the README and the web app footer

- Admin page: "What's in the database" (`/api/admin/data`): stores, products,
  current prices and price changes per chain

### Changed

- Prices: `grocery.price_history` keeps one row per price period (a new row only
  when a price changes, `valid_from`/`valid_to`/`last_seen`) instead of a full
  copy of every price every day in `grocery.product_prices`; the existing rows
  are converted at the next start (`sql/12_price_history.sql`)
- Measurement extraction: rewrote the zero-shot Qwen prompt (measurement-qwen
  0.2.0, no examples), re-scored the cascade, documented the approach review
  and prompt/dev-set rules (`research/normalization/research_log.md`,
  `docs/model_lifecycle.md`)
- Measurement extraction: second test sample (test2, 100 titles, human-labelled
  under guidelines v2.1), first independent scoring, then error analysis;
  measurement-qwen 0.3.0/0.4.0 (experimental: multi-pack and count+amount
  rules, JSON repair), `units-v2` (alias `ליט`), lenient `counted_item`
  scoring; test2 is now development data (`research/normalization/FROZEN.md`)

### Added

- Added a gpt-4o reference run for the measurement task
  (`scripts/run_gpt4o.py`, results in `research/normalization/research_log.md`)
  and random/targeted strata in `scripts/evaluate.py`

- Added a prompt registry: `/prompt-review` skill, `docs/prompts/**/REVIEWS.md`
  review history and a generated `docs/PROMPT_STATUS.md` (category, model,
  verdict, drift since review), with `scripts/build_prompt_status.py --check`

- Added a conservative Tableau extract of 5,676 audit-valid three-chain
  products (`data/processed/tableau_verified_three_chains.csv`); the
  original extract, classifications, and workbook are unchanged
- Added an illustrative 13-line weekly basket comparison
  (`data/processed/weekly_basket_comparison.csv`,
  `docs/weekly_basket_results.md`); potatoes and chicken excluded;
  audit and workbook unchanged
- Added streaming grocery analytical chat service and web UI

- Added an interactive Web Chat UI served directly by FastAPI at `/` and `/ui`,
  supporting live SSE token streaming, collapsible tool execution and query
  result badges, conversational multi-turn history, Markdown rendering, and
  Hebrew/English text support with zero external frontend dependencies
- Added a streaming chat service (`uv run python -m src.agent_platform`) that
  answers grocery price questions in plain language from the shared analytical
  database, served with FastAPI over Server-Sent Events
- Added a pydantic-ai agent combining a `SkillsToolset` of three `SKILL.md`
  playbooks (`grocery-database`, `price-comparison`, `chain-competitiveness`)
  with a `FunctionToolset` of five read-only SQL tools; there is no free-form
  SQL tool and `run_skill_script` is excluded
- Added read-only database access for the agent: `default_transaction_read_only`
  and `statement_timeout` are set as server-side session options on a pooled
  async connection, so no tool can write or run an unbounded query
- Added explicit context control through a `ProcessHistory` capability that
  trims history by whole conversation turns, preserving `ToolCallPart` and
  `ToolReturnPart` pairing, and audits every outbound model request
- Added `GET /conversations/{id}/context` so the exact payload a next turn
  would send to the model can be inspected
- Added per-conversation token-bucket rate limiting with an injected clock,
  alongside per-run `UsageLimits` for requests, tool calls and tokens
- Added a `ChatServiceError` hierarchy where each error owns its `ErrorCode`
  and HTTP status, with one wire payload shared by HTTP responses and SSE
  `error` events
- Added `docs/agent_platform.md` and ADR 0007 for the chat service
- Added a first 12-class main-category experiment (`item_name` vs
  `item_name` + `manufacture_name`, TF-IDF + Logistic Regression / Linear
  SVM / Naive Bayes) in `product_classifier_experiments.md`, recorded as
  ADR 0006
- Added a Test-set error analysis of the winning Linear SVM
  (`docs/product_classifier_error_analysis.md`)
- Added a manual main-category overlay for 13 approved SuperCompare
  errors (`src/product_classification/manual_category_corrections.csv`);
  cigarettes stay on the existing analysis denylist
- Added a documentation map (`docs/README.md`) and expanded guides for
  the current SuperCompare labeling phase, local vs remote `.env`
  variables, and ADR reading order
- Added Stores and PromoFull ETL for Shufersal, Rami Levy, and Victory
- Added a unified ETL `Pipeline` with Strategy + Factory composition (`python -m src.etl`)
- Added ADR 0001 for pipeline orchestration
- Added `CONTRIBUTING.md` with object-oriented and modeling conventions
- Added review skills, ETL unit tests, and a database connection check
- Added Shufersal Stores extract, parse, and `grocery.stores` load
- Added Rami Levy Stores extract via Cerberus FTP
- Added Victory Stores extract via the laibcatalog HTTP API
- Added a Cursor/VS Code **ETL Pipeline** launcher with chain and extract dropdowns
- Added PromoFull extract, parse, and load for Shufersal, Rami Levy, and Victory

### Changed

- Added `fastapi`, `sse-starlette` and `uvicorn` dependencies, and enabled the
  `pool` extra on `psycopg` for async connection pooling
- Replaced per-chain ETL scripts with a unified `python -m src.etl` Pipeline

- Replaced per-chain `process_*.py` scripts with chain extractors and shared parse/load strategies
- PriceFull load (staging, validation, upserts) now runs inside `PriceFullLoader`

### Fixed

### Removed

- Removed `process_shufersal.py`, `process_rami_levy.py`, `process_victory.py`, and `scripts/run_shufersal_dev.py`
- Removed CSV export from the default ETL run

### Security

- The chat service agent cannot write to the database or compose SQL: every
  statement is a named `%s`-parameterized constant, the connection is read-only
  and statement-timed server-side, skill script execution is disabled, and
  driver errors are wrapped so connection details are never returned to a
  client
