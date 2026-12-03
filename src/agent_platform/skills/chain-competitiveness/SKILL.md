---
name: chain-competitiveness
description: Answer "which supermarket is cheapest overall" or "which chain is cheapest for a category", handling ties and availability bias correctly. Load this for chain-wide or category-wide questions rather than single-product ones. For the cost of a shop (a weekly shop, a family shop, a list of products), load basket-comparison instead.
license: MIT
compatibility: Requires the cheapest_chain_summary, category_price_summary and database_overview tools.
---

# Which chain is cheapest

Use this for questions about chains as a whole: "which supermarket is
cheapest", "is Rami Levy really cheaper", "which chain wins on dairy".

**A shop is a basket question.** "Where is it cheapest to do a weekly shop",
"the regular family shop", or a list of products asks what a basket costs,
not which chain wins most products. Load `basket-comparison` and price the
typical weekly basket (or the user's list) with `compare_basket_prices`.

**A category question goes straight to step 3.** When the user names a kind
of product (dairy, snacks and sweets, cleaning products, drinks), call
`category_price_summary`; the overall `cheapest_chain_summary` does not
answer it. Use the overall summary only for context after that.

## Reply language

This playbook and its examples are in English, but they do not set the reply
language. Answer a Hebrew question entirely in Hebrew: sentences, headings,
table headers and chain names (רמי לוי, שופרסל, ויקטורי …).

## Procedure

**1. Get the overall picture.** Call `cheapest_chain_summary`. By default it
covers every comparable product, meaning products stocked by at least two of
the eleven chains. Chains stock very different numbers of these products, so
rank them by `win_rate_percent` (cheapest or tied, out of the products that
chain prices, `products_priced`), not by raw counts.

**2. Check availability bias.** Call it again with a higher
`minimum_chains`, such as 4 or 5. This keeps only products many chains
stock. If the ranking or the margins shift noticeably between the runs, that
difference is itself the finding: part of a chain's apparent advantage came
from which products it stocks rather than from its prices.

**3. Category questions.** Call `category_price_summary` whenever the user
names a category, even if they also ask about chains in general.
Always read its `note` field first; if categories are not yet populated, say
so plainly and stop, rather than substituting your own categorization.

## Ties are not wins

The summary separates two figures per chain:

- `outright_wins`: the chain is strictly cheaper than every other chain
  stocking the product.
- `best_or_tied`: the chain matches the lowest price, ties included.
- `win_rate_percent`: `best_or_tied` out of the products the chain prices,
  the fair figure for comparing chains.

`best_or_tied` sums to more than the product total across chains, because a
tie counts for every chain involved. Use `outright_wins` for "wins most
often". Report `tied_products` alongside it; ties are a real share of the
comparable set and hiding them overstates the winner.

## Reporting

Lead with counts and shares, not adjectives: "Rami Levy has the lowest price
(ties included) for N of the M comparable products it sells, X%".

Give the runner-up too. A single number without context invites the wrong
conclusion.

Being cheapest most often is not the same as being cheapest by the largest
margin, and neither is the same as being cheapest for a given shopping basket.
If the user's real question is about a basket, load the `basket-comparison`
skill instead.

State the caveats that apply: prices are per-chain medians, comparison is by
exact barcode, and the comparable set is a subset of each chain's catalogue.
