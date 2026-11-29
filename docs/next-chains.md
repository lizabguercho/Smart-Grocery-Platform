# Next steps: more chains

Related: [ADR 0002](adr/0002-three-chains-and-extraction.md) ·
[ETL pipeline](etl_pipeline.md) · [Documentation map](README.md)

Status on 2026-11-29: eleven chains load and are compared. Shufersal, Rami
Levy and Victory from the start; Yochananof, Osher Ad, Tiv Taam, Keshet
Teamim and Mahsanei HaShuk (PRs #29, #31); Carrefour, Super Bareket and
Hatzi Hinam, with the fix for Mahsanei HaShuk's non-numeric barcodes (#32). This
page is the plan for what comes next. The project's rule still applies: only
the files chains must publish by law, from the portals they publish them on;
no storefront scraping, no contacting companies.

---

## 0. First: check the next 05:00 runs

Admin page, latest run:

- Every chain has a Stores and a PriceFull step, with files and rows.
- **Carrefour** publishes PriceFull around 05:10 and its site lists only
  today's folder. Its steps run last, so they usually start after that; if
  not, the step fails with "lists no PriceFull files yet". If that happens
  often, run Carrefour later (a second scheduled step) rather than earlier.
- **Osher Ad**: its portal listed only same-day PriceFull files, the first
  published around 08:00. At 05:00 it may find none (0 files, no error).
  Options: run it later, or accept the previous day's files.
- **Victory and Mahsanei HaShuk** (laibcatalog): the listing was empty at
  00:08 on 2026-11-29. Check both found files at 05:00.
- **Mahsanei HaShuk** should log "Skipped N row(s) whose item code is not a
  number" and load the rest.
- **"Latest date only"** selection: a chain with far fewer stores than usual
  probably had one store publish the new date early (seen for Keshet Teamim
  at 00:08).

## 1. Server: scheduled tasks

On 2026-11-29 the PC had no `SmartGrocery-*` tasks: every update and
refresh so far had been started by hand, and no backup had run. They were
registered with `install-tasks.ps1`. Check after the first night:

```powershell
Get-ScheduledTask SmartGrocery-* | Get-ScheduledTaskInfo | Format-Table TaskName, LastRunTime, LastTaskResult, NextRunTime
```

`LastTaskResult` 0 for all three. The tasks run only while the user is
signed in and do not wake the PC; registering them with `-WakeToRun` (and
allowing wake timers) would remove the second limit.

## 2. More Bina Projects chains

The Bina client (`src/data_extraction/bina/`) takes the chain's sub-domain
and chain id from its `ChainSource`. The open-source map
([scrappers](https://github.com/OpenIsraeliSupermarkets/israeli-supermarket-scarpers/tree/main/il_supermarket_scarper/scrappers))
lists on the same platform: King Store, Maayan 2000, Zol VeBegadol, Shuk
HaIr, City Market, Super Sapir, Meshnat Yosef, Shefa Barcart Ashem (and Good
Pharm, a pharmacy chain, probably out of scope). For each: take the chain id
and sub-domain from the map, check one listing and one file of each type,
then add the `Chain`, `ChainSource`, extractor class, profile, chain seed
row, colour and name cap, as was done for Super Bareket.

## 3. Other follow-ups

- **Legacy three-column consumers.** `comparable_labels.py`,
  `scripts/export_labeled_comparable_products.py` and `sql/analysis/*` still
  read `shufersal_price` / `rami_levy_price` / `victory_price` from
  `price_comparison`. Move them to `chain_prices`, then drop those columns.
- **Market-share figure.** The first eight chains were roughly 40 % of all
  food retail sales (about ₪40 bn of ₪90–95 bn in 2025, from Globes, Dun's
  100 and USDA; the five smaller chains' revenue is an estimate); Carrefour
  (₪3.2 bn per Globes), Super Bareket and Hatzi Hinam add a few points. Before quoting it,
  take each chain's 2025 revenue from its annual report or the Competition
  Authority.
- **README and weekly-basket results** were computed on three chains and
  still say so. Refresh them once the eleven-chain data has a few days of
  history.

Sources: [Globes](https://en.globes.co.il/en/article-victory-seeks-to-take-over-carrefour-israel-1001562700) ·
[Dun's 100, Food Retail 2025](https://www.duns100.co.il/en/rating/Food_Industry/Food_Retail_) ·
[USDA Retail Foods, Israel 2026](https://chilealimentos.com/wp-content/uploads/2026/10/Retail-Foods-Annual_Tel-Aviv_Israel_IS2026-0011.pdf) ·
[Times of Israel](https://www.timesofisrael.com/israelis-hit-by-soaring-food-prices-as-producers-grocers-feast-on-wartime-windfall/) ·
[OpenIsraeliSupermarkets/israeli-supermarket-scarpers](https://github.com/OpenIsraeliSupermarkets/israeli-supermarket-scarpers)
