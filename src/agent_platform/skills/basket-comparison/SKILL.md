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

Only for a **Hebrew** question, use these Hebrew headers:

- Product table: `| מוצר | כמות | הכי זול ב- | מחיר (₪) | הכי יקר ב- | מחיר (₪) |`
- Missing items: `קשת טעמים וסופר ברקת לא מוכרות את כל הפריטים (חסר: קוטג').`
- Chain names: שופרסל, רמי לוי, ויקטורי, יוחננוף, אושר עד, טיב טעם, קשת טעמים,
  מחסני השוק, קרפור, סופר ברקת, חצי חינם
- Verdict line: `**רמי לוי הכי זולה: ₪48.10 לכל 4 הפריטים.** 9 מתוך 11 רשתות מוכרות את כולם.`
- Saving: `קנייה ברמי לוי במקום בשופרסל חוסכת ₪1.48 (3.0%).`
- Picks: `בחרתי חלב תנובה 3% 2 ליטר. אם התכוונת למוצר אחר, אפשר להחליף.`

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
lines; for a longer list, ask the user to trim or split it.

**3. Total once.** Call `compare_basket_prices` with the full list of
`{item_code, quantity}`. Do not sum prices yourself and do not call
`compare_product_prices` in a loop for basket totals.

**4. Report: a verdict line, one product table, the saving.** The chat page
draws every chain's total as a chart from the tool result, so do **not** add a
table of totals per chain. Build everything from `compare_basket_prices` (each
line's totals, never hand-calculated sums). The table has **fixed columns**,
however many chains take part: never one column per chain.

**Verdict line (first line of the answer).** Name the cheapest complete chain
(`cheapest_single_chains`) and its total, and how many chains price every
item (`complete_chain_count` of `chains_compared`; copy the count, never
count yourself), for example: "**Rami Levy is cheapest: ₪42.20 for all 3 items.** 9 of 11
chains carry all of them." Follow the rules under *Total savings* when no chain
or only one chain is complete.

### The product table: one row per product

| Product | Qty | Cheapest at | Price (₪) | Most expensive at | Price (₪) |
|---|---:|---|---:|---|---:|

- One row per `lines[]` entry.
- **Product:** in an English answer, the English name (`item_name_en` when
  set, otherwise an accurate translation of `item_name` keeping brand and
  pack size); in a Hebrew answer, `item_name`. One name column only.
- **Cheapest at / Price:** `cheapest_chains` and `cheapest_line_total`.
  **Most expensive at / Price:** `most_expensive_chains` and
  `most_expensive_line_total`. Prices are line totals (already × quantity).
- More than two tied chains: name two and add "+N more" ("ועוד N" in Hebrew).
- A line no chain prices: write `—` in the chain and price cells, never ₪0.

### Chains missing items

After the table, name the chains that price only part of the basket and which
items they miss, in one sentence. Never rank them or call one cheapest, and
never show a partial total as a basket price. Rank "cheapest one-store shop"
**only** among `is_complete=true`.

### Total savings (required)

Then state the one-store saving from the tool:
`single_chain_absolute_saving` ₪ and `single_chain_percent_saving` %, shopping
at the cheapest complete chain instead of the most expensive complete chain
(name both).

The saving fields are null unless at least two chains are complete. Never
write a ₪0 saving:

- **Tied complete chains** (saving is 0): say they cost the same, naming
  them.
- **One complete chain:** name it as the only chain that prices the whole
  basket. There is no one-store saving to state.
- **No complete chain:** name no winner; say no chain prices every item and
  which items are missing where.

Mention `mixed_store_total` only when splitting the shop saves more than ₪1
over the cheapest one-store shop.

### Picks and missing products (last lines)

- Say which product you picked for each item the user named without a brand
  or size, and offer to swap: "I used Tnuva milk 3% 2 L. Tell me if you meant
  another milk."
- List products you could not find, and basket-level `missing_item_codes`
  with the product name you resolved them from.

## What to avoid

- Do not invent the typical-basket SKU list; call `get_typical_weekly_basket`.
- Do not invent prices or treat NULL / missing as ₪0.
- Do not skip the product table after a successful `compare_basket_prices`.
- Do not add a column per chain or a table of totals: the chart shows every
  chain.
- Do not declare a chain cheapest because it only has two of ten items priced.
- Do not build a "total" column by filling blanks with zero.
- Do not present median chain prices as a specific branch's shelf price.

## Example shape of a good answer

> **Rami Levy is cheapest: ₪42.20 for all 3 items.** 9 of 11 chains carry
> all of them.
>
> | Product | Qty | Cheapest at | Price (₪) | Most expensive at | Price (₪) |
> |---|---:|---|---:|---|---:|
> | Tnuva milk 3% 2 L | 1 | Rami Levy, Osher Ad | 14.40 | Yochananof +8 more | 14.70 |
> | Eggs 18 M | 1 | Rami Levy | 19.60 | Yochananof +3 more | 20.10 |
> | Sliced dark bread 750 g | 1 | Rami Levy +3 more | 8.20 | Mahsanei HaShuk +6 more | 8.38 |
>
> Keshet Teamim and Super Bareket don't sell the eggs, so they are not ranked.
> Shopping at Rami Levy instead of Shufersal saves ₪0.98 (2.3%).
>
> I used Tnuva milk 3% 2 L, eggs 18 M and sliced dark bread 750 g. Tell me if
> you meant other products.
