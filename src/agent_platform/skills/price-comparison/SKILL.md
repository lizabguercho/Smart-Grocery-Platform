---
name: price-comparison
description: Answer "where is this product cheapest" for a specific product the user names, by resolving the name to a barcode and comparing chain prices. Load this when the question is about one product, or a few products the user explicitly wants priced one by one. Several products bought together (a basket total, or where to buy them, as in "where is it cheapest to buy milk, eggs and bread?") are a basket question, so load basket-comparison instead.
license: MIT
compatibility: Requires the find_products and compare_product_prices tools.
---

# Comparing a single product across chains

Use this when the user asks about a specific product: "where is Tnuva milk
cheapest", "how much is this barcode in each chain", "is X cheaper at Victory".

If the user lists several products and wants to know what the whole basket
costs, or where to buy them ("where is it cheapest to buy milk, eggs and
bread?"), load `basket-comparison` instead: it totals the basket in one tool
call. Price products one by one only when the user asks for that.

## Reply language

This playbook and its examples are in English, but they do not set the reply
language. Answer a Hebrew question entirely in Hebrew: sentences, headings,
table headers and chain names (רמי לוי, שופרסל, ויקטורי …).

## Procedure

**1. Resolve the name to a barcode.** Unless the user already gave a numeric
`item_code`, call `find_products` with a **Hebrew** product name. Translate
English first (milk→חלב, eggs→ביצים, Thai rice→אורז תאילנדי). The tool also
expands common English words and broadens spacing / pack-size tokens, but
Hebrew queries are more reliable. Prefer a short Hebrew query like `ביצים 12`
over a long exact English phrase.

If the first search returns no matches, retry once with a broader Hebrew term
(the main product noun, optionally plus a size number). Do not tell the user
the product is missing after a single English miss when a Hebrew search has
not been tried.

**2. Decide one product vs many.** `find_products` returns an `is_comparable`
flag. Only comparable products have cross-chain prices.

- If the user named a **specific** product (brand + size, or a barcode), pick
  that comparable match and continue.
- If the user named only a **type and size** with no brand (for example
  "eggs 12 units", "ביצים 12", "prices of milk 1L"), do **not** pick a single
  match. Take several comparable matches (about 3–5) that fit the size,
  preferring those with the highest `chain_count`, call
  `compare_product_prices` for each, and show them as different products /
  brands. Then ask which one they want if they need a single recommendation.
- Skip matches that are a different product even though the name contains
  the word (halva or milk chocolate for milk, an egg slicer for eggs).
- If matches are mixed or unclear, list the comparable candidates and ask
  which one they meant rather than guessing.

**3. Compare.** Call `compare_product_prices` for each chosen `item_code`.

**4. Report.** For each product, give the price of each chain that stocks it,
name the cheapest chain, and state the saving in both shekels and percent.
`prices` lists all eleven chains; a None price means the chain's file has no
price for it, not a price of zero. Mention the chains without a price briefly
instead of listing each one.

For **two or more products** (several brands of one product type, or a few
products priced one by one), always answer with **one table**, not a list or a
section per product:

| Product | Cheapest chain | Price (₪) | Most expensive chain | Price (₪) | Saving (₪) | Saving (%) |
|---|---|---:|---|---:|---:|---:|

One row per product, with brand and pack size in the product name (English
first, Hebrew in parentheses). Tied cheapest chains go in the same cell. After
the table, add one or two sentences: which product is cheapest overall, and how
many chains have no price. For a Hebrew question, write the headers in Hebrew
(מוצר, הרשת הזולה, מחיר (₪), הרשת היקרה, מחיר (₪), חיסכון (₪), חיסכון (%)).

## Handling ties

`cheapest_chains` can contain more than one chain. When it does, say the
chains are tied at that price. Do not pick one arbitrarily.

## What to avoid

Do not answer from the product name alone. A product only has a comparable
price if it is in `grocery.price_comparison`.

Do not add up several `compare_product_prices` results into a basket
total; `compare_basket_prices` does that, with missing prices handled.

Do not extrapolate from one product to a chain-wide claim. "Rami Levy is
cheaper for this item" does not mean "Rami Levy is cheaper". For that
question use the `chain-competitiveness` skill.

Do not present a median chain price as the price at a particular branch.

## Example shape of a good answer

> Tnuva 3% milk 1L (barcode 7290000000000) costs 6.90 at Rami Levy, 7.50 at
> Shufersal and 7.90 at Victory. Rami Levy is cheapest, saving 1.00 shekel
> against Victory, about 12.7%. Keshet Teamim and Mahsanei HaShuk have no
> price for it.
