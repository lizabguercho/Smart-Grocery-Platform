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
language. Answer a Hebrew question entirely in Hebrew: the verdict line,
table headers, chain names, product names, the savings sentence and every
note. An English question gets an English answer with the English headers
shown further down.

Only for a **Hebrew** question, use these Hebrew forms:

- Verdict: `**הכי משתלם: רמי לוי — ₪48.10 לכל הסל.** עד ₪1.48 (3.0%) פחות משאר הרשתות.`
- Product table: `| מוצר | ברמי לוי | טווח מחירים |` (with `| כמות |` after `מוצר` only when a quantity is not 1)
- Product names: short, never the catalogue name as is. `חלב תנובה 3% שומן 2 ליטר עד"ח` → `חלב תנובה 3%, 2 ליטר`; `ביצים 18 יח M פיקוח מ.לסר` → `18 ביצים, גודל M`; `לחם אחיד כהה פרוס 750 גרם.` → `לחם אחיד כהה פרוס, 750 גרם`; `קוטג' 3% תנובה 250 גרם.` → `קוטג' תנובה 3%, 250 גרם`
- Missing items: `קשת טעמים וסופר ברקת לא מוכרות ביצים.` / `חלק מהרשתות לא מוכרות את כל הפריטים; הגרף מראה מה חסר בכל אחת.`
- Products with no price: `אין מחיר להשוואה עבור: 12 ביצים.`
- Swap offer: `רוצה מוצר אחר במקום אחד מאלה? כתוב לי.`
- Chain names: take them from `chain_names_he` in the `compare_basket_prices`
  result; never leave a chain name, or part of one, in English.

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
   `include_in_chat_total` is true (`item_code` + `quantity` from the tool,
   and a short `label`: `name_en` for an English answer).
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
  Send all such retries together in one step too. Matches that are all
  non-comparable need no retry: the tool has already searched more broadly.
  Price them anyway, so the answer can name them as having no price.
- Brand given (or a barcode): use that match.
- Only a type and size with no brand ("milk 1L", "eggs 12"), or several
  matches for a brand: pick the plain product with the highest `chain_count`
  (sold in the most chains, so more chains can price the whole basket) and
  **say which brand and size you picked** so the user can swap it. Never
  silently choose.
- Reject matches that are a different product, even when the name contains
  the word: halva (חלבה) or milk chocolate for milk, an egg slicer (פורס
  ביצים) or egg noodles for eggs, breadcrumbs for bread, apple sauce for
  apples, pet food for salmon.
- **Price what you found; do not stop to ask first.** If some products are
  missing or have several matches, still call `compare_basket_prices` with the
  products you resolved, then name the missing products and the picks the user
  may want to swap. Ask instead of pricing only when no product resolved.

**2. Confirm quantities.** Default quantity is 1 when the user did not say.
Use the quantities they stated (for example 2× milk). Duplicate barcodes are
merged by the tool (quantities summed). A basket is capped at 30 distinct
products. If the tool says the basket is too large, do not split it yourself
in the same answer: say the limit is 30 and ask which products to remove or
whether to compare the list in two parts.

**3. Total once.** Call `compare_basket_prices` with the full list of
`{item_code, quantity, label}`, one entry for every product the user
named, including any you could only match to a non-comparable barcode. `label` is the short product name you will
show in the answer table, in the reply's language ("Tnuva milk 3%, 2 L" /
"חלב תנובה 3%, 2 ליטר"); the chat page shows it in the chart, so an English
answer gets English names there too. For a Hebrew question, write the label
in Hebrew even when the product has an English name (`name_en`,
`item_name_en`). Do not sum prices yourself and do not
call `compare_product_prices` in a loop for basket totals.

**4. Report: a verdict, one small table, two short lines.** The user wants
to know where to shop. The chat page draws every chain's total as a chart
from the tool result, so the text stays short: no table of totals, no column
per chain, no list of chains inside the table. Take every number from
`compare_basket_prices`; never add up or look up prices yourself.

**Verdict (first line).** The cheapest complete chain
(`cheapest_single_chains`, the first one when tied) and `cheapest_single_total`,
then how much less it costs than the most expensive complete chain:
`single_chain_absolute_saving` ₪ and `single_chain_percent_saving` %. Example:
"**Cheapest: Rami Levy, ₪48.10 for the whole basket.** Up to ₪1.48 (3.0%) less
than the other chains." Special cases, never a ₪0 saving:

- **Tied complete chains** (saving is 0): name them and say they cost the same.
- **One complete chain:** name it as the only chain with every item; no saving.
- **No complete chain:** name no winner; say no chain sells every item, and
  skip the "at the chain" column below.

### The table: one row per product

| Product | At Rami Levy | Price range |
|---|---:|---:|

- **Product:** a short shopper's name: brand, product type, key variant
  (fat %, size letter) and pack size, in the answer's language. Write a count
  as a number with a whole word next to it ("18 ביצים", "6 יחידות", "18
  eggs"), never an abbreviation such as יח', and put a size letter last
  ("גודל M"), so the number stays with its unit in a right-to-left line. Drop codes,
  kashrut marks, supplier names and stray punctuation from the catalogue name:
  "ביצים 18 יח M פיקוח מ.לסר" becomes "18 ביצים, גודל M" / "18 eggs, size M";
  "חלב תנובה 3% שומן 2 ליטר עד"ח" becomes "חלב תנובה 3%, 2 ליטר" / "Tnuva
  milk 3%, 2 L". Use the same name you passed as the line's `label`.
- **At <chain>:** the column header names the recommended chain; the cell is
  the line's `price_at_cheapest_chain`.
- **Price range:** `cheapest_line_total`–`most_expensive_line_total`
  ("₪14.40–14.70"); one price when they are equal.
- **Qty:** add a quantity column after Product only when some quantity is not
  1. Prices are already × quantity.
- A line no chain prices: `—`, never ₪0.

### After the table: at most two short lines

- **Products with no price**, if `missing_items` is not empty: always say
  so, by name: "No price to compare for: 12 eggs." Never leave a requested
  product out of the answer without a word.
- **Chains missing items**, if any line has `chains_without`. Copy chain
  names from `chains_without`, never from memory:
  - Only one product has gaps and at most three chains lack it: name them.
    "Keshet Teamim and Super Bareket don't sell the eggs."
  - Otherwise do not list chains: "Some chains don't sell every item; the
    chart shows what each one is missing."
  Never rank these chains or show their partial totals.
- **Swap offer**, when you picked a product for an item named without a brand
  or size: "Want a different product for any of these? Tell me." Name products
  you could not find, and basket-level `missing_item_codes`.

### Chart requests

You cannot draw. The chat page draws the chart of every chain's total under
the answer each time `compare_basket_prices` runs. When the user then asks
for a chart or for all chains, answer with the verdict line and one
sentence pointing to the chart above, with no table:

> **Cheapest: Rami Levy, ₪48.10 for the whole basket.** Up to ₪1.48 (3.0%)
> less than the other chains. The chart above shows every chain's total.

In Hebrew: `הגרף למעלה מראה את סה״כ הסל בכל רשת.` Never write a table of
chains or of chain totals, even when the user says "chart", and never call a
table a chart.

Mention `mixed_store_total` only when splitting the shop saves more than ₪1
over the cheapest one-store shop.

## What to avoid

- Do not invent the typical-basket SKU list; call `get_typical_weekly_basket`.
- Do not invent prices or treat NULL / missing as ₪0.
- Do not skip the product table after a successful `compare_basket_prices`.
- Do not add a column per chain, a list of chains in a cell, or a table of
  totals: the chart shows every chain.
- Do not copy catalogue names with codes and marks into the answer.
- Do not declare a chain cheapest because it only has two of ten items priced.
- Do not build a "total" column by filling blanks with zero.
- Do not present median chain prices as a specific branch's shelf price.

## Example shape of a good answer

> **Cheapest: Rami Levy, ₪48.10 for the whole basket.** Up to ₪1.48 (3.0%)
> less than the other chains.
>
> | Product | At Rami Levy | Price range |
> |---|---:|---:|
> | Tnuva milk 3%, 2 L | ₪14.40 | ₪14.40–14.70 |
> | 18 eggs, size M | ₪19.60 | ₪19.60–20.10 |
> | Sliced dark bread, 750 g | ₪8.20 | ₪8.20–8.38 |
> | Tnuva cottage cheese 3%, 250 g | ₪5.90 | ₪5.90–6.70 |
>
> Keshet Teamim and Super Bareket don't sell the eggs.
> Want a different product for any of these? Tell me.
