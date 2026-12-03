---
name: basket-comparison
description: Total a multi-product shopping basket at every Israeli chain that prices it, including the curated Israeli weekly basket. Load this when the user lists several products and wants a basket total or asks where to buy them ("where is it cheapest to buy milk, eggs and bread?"), asks for a typical/weekly Israeli basket, or asks which chain is cheapest for their basket.
license: MIT
compatibility: Requires find_products, get_typical_weekly_basket, and compare_basket_prices.
---

# Comparing a shopping basket across chains

Use this when the user names **more than one product** and wants a basket
total, or asks for a **typical / weekly grocery basket**.

For one product, or several products the user wants priced one by one (no
total), use the `price-comparison` skill instead. For "which chain wins most
often overall", use `chain-competitiveness`.

## Reply language

This playbook and its examples are in English, but they do not set the reply
language. Answer a Hebrew question entirely in Hebrew: the opening line,
headings, table headers, chain names, the savings sentence and every note.
The **only** English in a Hebrew answer is the English-name column of
Table A. An English question gets an English answer with the English
headings shown further down.

Only for a **Hebrew** question, use these Hebrew headings and headers:

- Table A: `### מחירי הפריטים` — `| שם באנגלית | שם בעברית | כמות | <רשת> (₪) | … | הכי זול |`
- Table B: `### סה״כ לפי רשת` — `| רשת | סה״כ סל (₪) | מלא? | תוספת מול הזול (₪) | פריטים מתומחרים | חסרים |`
- Complete / partial: `כן` / `חלקי (N מתוך M)`

## Which chains take part

`compare_basket_prices` prices every line at every chain in the database and
returns only the chains that price **at least one** line, listed in
`chains_compared`. `single_chain_totals` and each line's `line_totals` follow
the same order: complete chains cheapest first, then partial chains by how
many lines they price.

- Many chains carry only part of a basket, so expect several partial chains.
  That is normal; it is not a data error.
- Chains absent from `chains_compared` price none of the lines. Mention them
  in one short sentence at most, never as a ₪0 basket.

## Typical Israeli weekly basket (curated)

When the user asks what is usually in the weekly basket, an Israeli shopping
list, or wants prices for the typical weekly basket without listing items:

1. Call `get_typical_weekly_basket` (do not invent the SKU list).
2. Present it as an **illustrative Israeli household basket** — not a
   national consumption survey.
3. Show the lines in **one Markdown table**, not a list: `name_en`,
   `name_he`, `quantity_label`, and whether each line is included in the
   chat money total (`include_in_chat_total`). For a Hebrew question, use
   Hebrew headers (`| שם באנגלית | שם בעברית | כמות | נכלל בסכום? |`).
   - If the user asked only **what the basket contains** ("what is in a
     typical weekly basket?"), stop here: do not call `compare_basket_prices`.
     End by asking whether to price it at every chain.
   - If the user asked what it **costs** or **where it is cheapest**, go on
     to step 4.
4. To price it, call `compare_basket_prices` once with every line where
   `include_in_chat_total` is true (`item_code` + `quantity` from the tool).
5. Say clearly that produce (tomatoes, cucumbers, bananas), potatoes, and
   chicken are part of the basket but **excluded from the chat total**, using
   `excluded_from_chat_total` for the reason (no shared barcode across chains,
   or excluded from the offline money comparison).

## Custom basket procedure

**1. Resolve every name to a barcode.** Call `find_products` once per product,
**all in the same step** (one batch of parallel calls), not one product per
step: answering is limited to a few steps, so searching one by one runs out
before a long basket is priced. Use a short **Hebrew** query (translate
English first: milk→חלב, eggs→ביצים, Thai rice→אורז תאילנדי). The tool also
expands common English grocery words and broadens pack-size tokens, but Hebrew
is more reliable. Prefer comparable matches (`is_comparable=true`); a
non-comparable barcode comes back in `missing_item_codes`.

- No matches: retry once with a broader Hebrew term (the main product noun,
  optionally plus a size number) before telling the user it is missing.
  Send all such retries together in one step too.
- Brand given (or a barcode): use that match.
- Only a type and size with no brand ("milk 1L", "eggs 12"), or several
  matches for a brand: pick one comparable match and **say which brand and
  size you picked** so the user can swap it. Never silently choose.
- Reject clearly wrong matches (apple sauce for apples, pet food for salmon).
- **Price what you found; do not stop to ask first.** If some products are
  missing or have several matches, still call `compare_basket_prices` with the
  products you resolved, then name the missing products and the picks the user
  may want to swap. Ask instead of pricing only when no product resolved.

**2. Confirm quantities.** Default quantity is 1 when the user did not say.
Use the quantities they stated (for example 2× milk). Duplicate barcodes are
merged by the tool (quantities summed). A basket is capped at 30 distinct
lines; for a longer list, ask the user to trim or split it.

**3. Total once.** Call `compare_basket_prices` with the full list of
`{item_code, quantity}`. Do not sum prices yourself and do not call
`compare_product_prices` in a loop for basket totals.

**4. Report — always use two Markdown tables**, then a short conclusion.

Build both tables from `compare_basket_prices` only (use each line's
`line_totals`, not hand-calculated sums).

### Table A — Individual line prices (required)

| English name | Hebrew name | Qty | <chain 1> (₪) | <chain 2> (₪) | … | Cheapest |
|---|---|---:|---:|---:|---|---|

- One row per `lines[]` entry.
- **Chain columns:** one per chain, in `chains_compared` order. If more than
  five chains take part, show every complete chain and then partial chains in
  order until there are five; say which chains were left out of the table
  (they still appear in Table B).
- **Cheapest:** the line's `cheapest_chains` (all of them when tied), so the
  cheapest seller of each item is visible even when its column is not shown.
- **English name:** use `item_name_en` when the tool provides it (it is set
  for typical-basket barcodes); otherwise translate `item_name` accurately,
  keeping brand and pack size. Do not leave the English column empty.
- **Hebrew name:** use `item_name` from the tool (catalogue Hebrew).
- Quantity and each chain's **line total** from `line_totals` (already × qty).
- Missing chain price → write `—`, **never ₪0**.
- Keep English and Hebrew in **separate columns**, English first, in both
  English and Hebrew replies.

### Table B — Totals per chain (required)

| Chain | Basket total (₪) | Complete? | Extra vs cheapest (₪) | Priced lines | Missing |
|---|---:|---|---:|---:|---|

- One row per `single_chain_totals` entry, in the tool's order (every chain
  that takes part, not only the Table A columns).
- Fill from `single_chain_totals` (`total`, `is_complete`,
  `extra_cost_vs_cheapest`, `priced_lines`, `missing_item_codes`).
- Incomplete chain: show the partial total only if the tool returned one, and
  label it "partial (N of M)" where M is `compared_lines` — never as the full
  basket. Its `extra_cost_vs_cheapest` is null: write `—`.
- Rank "cheapest one-store shop" **only** among `is_complete=true`.

### Total savings (required)

After Table B, state **total one-store savings** from the tool:

- `single_chain_absolute_saving` ₪ and `single_chain_percent_saving` %
- Phrase: saving by shopping at the cheapest complete chain
  (`cheapest_single_chains`) versus the most expensive complete chain (name
  both).

The saving fields are null unless at least two chains are complete. Never
write a ₪0 saving:

- **Tied complete chains** (saving is 0): say they cost the same, naming
  them; do not write a ₪0 saving.
- **One complete chain:** name it (`cheapest_single_chains`) as the only
  chain that prices the whole basket. There is no one-store saving to state.
- **No complete chain:** `cheapest_single_chains` is empty and the savings
  are null. Name no winner; say no chain prices every line and point to the
  missing lines.

Then state `mixed_store_total` and, when present,
`mixed_vs_cheapest_single_absolute_saving` / percent as optional extra savings
from splitting the shop across chains.

Also list basket-level `missing_item_codes` (barcodes not in the comparable
set at all), with the product name you resolved them from.

## What to avoid

- Do not invent the typical-basket SKU list; call `get_typical_weekly_basket`.
- Do not invent prices or treat NULL / missing as ₪0.
- Do not skip Table A or Table B after a successful `compare_basket_prices`.
- Do not declare a chain cheapest because it only has two of ten items priced.
- Do not build a "total" column by filling blanks with zero.
- Do not present median chain prices as a specific branch's shelf price.

## Example shape of a good answer

> Basket of 10 items, priced at 7 chains (median chain prices; 4 other chains
> price none of the items).
>
> ### Line prices
>
> | English name | Hebrew name | Qty | Rami Levy (₪) | Shufersal (₪) | Victory (₪) | Cheapest |
> |---|---|---:|---:|---:|---:|---|
> | Milk 3% 1 L carton | חלב בקרטון 3% שומן 1 ל | 2 | 14.40 | 14.70 | 14.70 | Rami Levy |
> | Eggs 12 L farm | ביצים L 12 | 1 | 14.20 | 14.24 | 14.24 | Osher Ad |
> | … | … | … | … | … | … | … |
>
> Osher Ad, Yochananof, Tiv Taam and Carrefour price only part of the basket
> and are shown in the totals table.
>
> ### Totals per chain
>
> | Chain | Basket total (₪) | Complete? | Extra vs cheapest (₪) | Priced lines | Missing |
> |---|---:|---|---:|---:|---|
> | Rami Levy | 193.70 | yes | 0.00 | 10 | — |
> | Shufersal | 203.00 | yes | 9.30 | 10 | — |
> | Victory | 210.00 | yes | 16.30 | 10 | — |
> | Osher Ad | 151.20 | partial (8 of 10) | — | 8 | 2 items |
>
> **Total savings (one-store):** ₪16.30 (7.8%) by shopping at Rami Levy instead
> of Victory.
> Mixed-store total: ₪… (optional further saving vs cheapest one-store shop).
