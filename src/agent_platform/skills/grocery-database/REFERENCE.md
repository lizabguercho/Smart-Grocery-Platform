# Table reference

The tools read the `grocery` schema of the shared analytical database. This is
the lightweight analytical copy, not the full local ETL database, so raw
per-store price history and promotions are not reachable from chat.

## grocery.price_comparison

One row per comparable product: a barcode stocked by at least two of the
eleven chains.

| Column | Meaning |
|---|---|
| `item_code` | Barcode, the product key |
| `chain_count` | How many chains price it (2 to 11) |
| `cheapest_price` | Lowest median price among those chains |
| `cheapest_chain_ids` | Every chain at the lowest price; more than one is a tie |
| `cheapest_chain` | Display label joining their names, e.g. `Rami Levy & Osher Ad` |

The per-chain prices are in `grocery.chain_prices`, one row per product and
chain. The tools read prices from there and report ties explicitly, which is
why `cheapest_chain_summary` separates outright wins from ties. The legacy
`shufersal_price`, `rami_levy_price` and `victory_price` columns are kept for
older scripts; the tools do not use them.

## grocery.products

Product metadata for every barcode seen by the ETL pipeline, including
products that are not comparable.

| Column | Meaning |
|---|---|
| `item_code` | Barcode |
| `item_name` | Product name, in Hebrew |
| `manufacture_name` | Manufacturer |
| `quantity`, `unit_of_measure`, `is_weighted` | Packaging details |

There are far more products here than comparable products, because most
barcodes appear in only one chain.

## grocery.product_classification

Category labels, one row per product. May be empty while categorization is in
progress.

| Column | Meaning |
|---|---|
| `item_code` | Barcode |
| `category` | Main category, for example Dairy & Eggs |
| `subcategory` | Finer category |
| `include_in_analysis` | Whether the label is trusted for analysis |

Only rows with `include_in_analysis` set are used.

## grocery.chain_prices

Median price per `item_code` and `chain_id`, the granular table behind
`price_comparison`. A chain with no row does not price the product.
`grocery.chains` maps each `chain_id` to its display name. Prefer
`compare_product_prices` or `compare_basket_prices` over reading this
table yourself.

## grocery.stores

Branch reference data: `chain_id`, `store_id`, Hebrew `chain_name`,
`store_name`, `city`. Used only for the store count in `database_overview`.

## Known limitations

Prices are a snapshot, not a time series, so the analytical layer cannot
answer questions about price changes over time.

A product missing from a chain means that barcode was absent from that chain's
published price file, which is not proof the store does not sell it.
