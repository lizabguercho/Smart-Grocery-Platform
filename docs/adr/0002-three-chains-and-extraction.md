# 0002. Chains and data extraction

## Status

Accepted

This record will be updated if another chain is added or if the
extract sources change. Updated 2026-11-29: eight more chains are loaded and
compared (see the last three sections).

Related: [etl_pipeline.md](../etl_pipeline.md) ·
[Documentation map](../README.md)

## Context

The project compares grocery prices so a shopper can see where the same
product is cheaper. That requires more than one supermarket. It also
requires a legal, repeatable way to collect prices.

Israeli food retailers publish official price, store, and promotion
files under price-transparency rules. The common artifacts are gzipped
XML dumps:

- PriceFull — store-level product prices
- Stores — store and chain reference data
- PromoFull — promotions

Many chains publish these files. Ingesting all of them would turn the
project into a retailer-coverage exercise. The goal is a Data Analyst
portfolio: a complete pipeline and a cross-chain price analysis, not
every Israeli supermarket.

The three chains also expose files in different ways. Extraction has to
respect that without copying parse and load logic for each retailer
(see [ADR 0001](0001-etl-pipeline-orchestration.md)).

## Decision

### Which chains

Collect data from exactly three chains:

1. **Shufersal** — large national supermarket; prices published over
   HTTP as HTML listing pages with file links
   (`prices.shufersal.co.il`).
2. **Rami Levy** — discount-oriented chain; a useful contrast to
   Shufersal on price. Files come from the Cerberus published-prices
   portal over HTTPS (`url.publishedprices.co.il`); see the 2026-11-28
   update below.
3. **Victory** — another national chain, reached through a JSON file
   catalog API (`laibcatalog.co.il`) plus HTTP download.

Three chains is enough to ask “which chain is cheapest?” including
two-chain products and three-way ties. Two chains would only support a
pairwise comparison. More than three would add extractors and storage
without changing the analysis questions.

The mix is intentional: a full-service chain, a discounter, and a
third national chain, each with a different download transport.

### How to extract

Use the **official published files**, not scraped storefront HTML or
unofficial APIs for shelf prices.

- **Chain-specific extract.** Each chain has its own downloader for
  PriceFull, Stores, and PromoFull.
- **Shared parse and load.** All three publish the same PriceFull XML
  item schema, so one parser and one loader serve every chain.
- **Latest snapshot per store** is what the analytical layer uses
  (median price per chain). Full history stays in the local database.
- **CLI selection** is `python -m src.etl --chain … --extract …`.
  Development runs cap pages/files. `--full` loads without those caps.

| Chain | Transport | Source |
|-------|-----------|--------|
| Shufersal | HTTP HTML listing → file download | `prices.shufersal.co.il` |
| Rami Levy | HTTPS (Cerberus published-prices portal: login → JSON listing → file download) | `url.publishedprices.co.il` |
| Victory | HTTP JSON catalog → file download | `laibcatalog.co.il` |

## Why these three, not others

- They are large enough that many `item_code` values overlap, which is
  required for exact-product comparison.
- They occupy different price positions, so category-level “who is
  cheaper?” questions are meaningful.
- They cover the three common Israeli publish transports (HTTP listing,
  a login portal, catalog API), which is enough to prove the ETL design.
- Other chains (for example Osher Ad, Carrefour, Yochananof) also
  publish files. They are out of scope unless the analysis later needs
  them.

## Rejected alternatives

- **One chain.** No cross-chain comparison.
- **Two chains.** A comparison is possible, but the cheapest-chain
  table and tie logic are less interesting, and overlap is thinner.
- **Every publishing chain.** Too much extract/storage work for a
  portfolio analysis project.
- **Scrape each chain’s e-commerce site.** Fragile, not the regulated
  source, and harder to treat as official prices.
- **Buy a commercial grocery API.** Unnecessary when the statutory
  files exist and are the project’s data-engineering story.
- **A separate pipeline script per chain for parse/load.** That is
  what ADR 0001 removed. Only download transport should differ.

## Consequences

- `grocery.price_comparison` has Shufersal, Rami Levy, and Victory
  price columns. A missing chain is `NULL` (product in two chains, not
  three).
- Adding a fourth chain is an extractor plus columns/joins in the
  analytical tables. Parse/load should not be copied.
- Analysis of “the Israeli grocery market” is limited to these three
  chains. Results should not be stated as covering all retailers.
- Local storage and ETL time are bounded by three PriceFull/Stores/
  PromoFull sources, which keeps the local database usable.

## Update (2026-11-28): Rami Levy over HTTPS instead of FTP

Rami Levy was first downloaded from the Cerberus FTP server
(`url.retail.publishedprices.co.il`). That server only accepts **active**
FTP: it refuses connections to the data ports it advertises in passive
mode. In active mode the server connects back to the client, which works
from a home computer (the router's FTP helper forwards it) but not from a
Docker container, where the ETL now runs on the home server
(`deploy/home-server`).

The same Cerberus system serves the same files through its web portal
(`url.publishedprices.co.il`): sign in with the public `RamiLevi` account,
list the files as JSON, download each one. `rami_levy/portal.py` does
this; file selection is unchanged. Only the transport changed, as this ADR
intends.


## Update (2026-11-29): five more chains on the same two platforms

Five chains are now extracted and loaded, reusing the two shared platforms
the project already supports. No new transport and no new parser:

| Chain | Chain id | Platform | Public account |
|-------|----------|----------|----------------|
| Yochananof | 7290803800003 | Cerberus portal | `yohananof` |
| Osher Ad | 7290103152017 | Cerberus portal | `osherad` |
| Tiv Taam | 7290873255550 | Cerberus portal | `TivTaam` |
| Keshet Teamim | 7290785400000 | Cerberus portal | `Keshet` |
| Mahsanei HaShuk | 7290661400001 | laibcatalog (Matrix) | `edi` = chain id |

These are the statutory price-transparency files, through the same
portals Rami Levy and Victory publish to; the project's rule of official
files only is unchanged.

The Cerberus and laibcatalog downloaders now take the chain as a
`ChainSource` (`src/data_extraction/chain_sources.py`: chain id, public
account, raw-data folders), so a chain on either platform is a few lines
of configuration and a one-line extractor class. Rami Levy and Victory
keep their folders and file selection; the code moved from `rami_levy/`
and `victory/` to `cerberus/` and `laibcatalog/`.

Differences found in the files and handled in the shared code:

- Keshet Teamim names most files in a short shape,
  `PriceFull7290785400000-318-202611280010.gz` (store, then
  `YYYYMMDDHHMM`), next to a few long-shape ones. Its short-named files spell
  root and item tags differently (`ChainId`, `StoreId`, `ManufacturerName`,
  `PriceUpdateDate`) and its PromoFull uses the flat promotion schema
  (no `<Groups>`).
- Yochananof's listing keeps 2024 files next to today's, and Keshet's lists
  another chain's 2024 file. File dates are normalized to `YYYYMMDD` before
  the latest date is picked, and only names starting with the chain's own
  id are considered.
- Osher Ad, Keshet Teamim and Yochananof cut `ItemName` at 20 characters
  (added to `CHAIN_NAME_LENGTH_CAPS`); Tiv Taam and Mahsanei HaShuk do not.

What did not change: `grocery.price_comparison`, the web app and the
assistant still compare Shufersal, Rami Levy and Victory only (one price
column per chain). The new chains' products, names and prices load into
`products`, `product_chain_names`, `price_history` and `chain_prices`.
`price_comparison` keeps only products that at least two of its three
chains price, so products shared only with the new chains do not appear
there with empty prices. Showing the new chains in the comparison is a
separate change: the analytical tables would move from one column per
chain to one row per chain (`chain_prices` already has that shape), and
the queries, web app and assistant would read from it.

## Update (2026-11-29): the comparison covers every chain

The analytical layer, the web app and the assistant now compare all eight
chains:

- `grocery.chains` (`sql/15_chains.sql`) names every chain;
  `CHAIN_PROFILES` in `src/agent_platform/grocery/chains.py` holds the same
  rows, and a unit test keeps them equal.
- `price_comparison` holds every product that any two chains price, with
  `chain_count` and `cheapest_chain_ids` (ties included). Per-chain prices
  are read from `chain_prices`, one row per product and chain. The
  three-chain guard added earlier the same day is gone.
- The Shufersal / Rami Levy / Victory price columns stay, filled as before,
  because the labeling scripts and the analysis CSV still read them. Rows
  that only the other chains price have NULL there.
- "Which chain is cheapest" is reported per chain against the comparable
  products that chain sells (win rate), since the chains' overlap differs a
  lot. The old "among products all three sell" view has no eight-chain
  equivalent worth showing; "sold by 3+ chains" replaces "all three" in
  the counts.

The weekly-basket results and the README's headline numbers were computed on
three chains and are left as they were.

## Update (2026-11-29): Carrefour, Super Bareket and Hatzi Hinam, on three more platforms

Three more chains, each on a platform the project did not support yet.
All three are the chains' legally mandated publication sites, like the
others.

| Chain | Chain id | Source | How it lists files |
|-------|----------|--------|--------------------|
| Carrefour | 7290055700007 | `prices.carrefour.co.il` (its own site) | File names written into the page's script; today's folder only |
| Super Bareket | 7290875100001 | `superbareket.binaprojects.com` (Bina Projects) | JSON per file type and date, at most 1,000 rows; download returns the file's real address first |
| Hatzi Hinam | 7290700100008 | `shop.hazi-hinam.co.il/Prices` (its online shop) | Paged HTML table per file type and date, rows link to the files on Azure storage |

All three hand out file names, like Cerberus, so the selection and download
loop moved to `src/data_extraction/named_files.py` and serves all four.
Their XML uses the same tags as the other chains (Hatzi Hinam names its
Stores file `StoresFull…`). Carrefour cuts `ItemName` at 20 characters and
part of Super Bareket's feed cuts at 24; Hatzi Hinam publishes full names
(up to 100 characters). Hatzi Hinam had a Cerberus account (`HaziHinam`),
which still signs in but lists no files.

Carrefour publishes its PriceFull files around 05:10 and its site shows only
today's folder, so an early run cannot fall back to yesterday. The
extractor fails with "lists no PriceFull files yet" in that case, which the
Admin page shows, rather than loading nothing quietly.

Bina Projects also hosts King Store, Maayan 2000, Zol VeBegadol, Shuk HaIr,
City Market, Super Sapir, Meshnat Yosef and Shefa Barcart Ashem; each
could be added as one more `ChainSource` with its sub-domain (see
`docs/next-chains.md`).
