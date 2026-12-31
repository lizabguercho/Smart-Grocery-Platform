// Where to buy one product, or a whole basket, near you. No page code here, so the rules are easy to test
// (test/unit/test_best_place.py).

// A store placed only at its town's centre: its distance is a guess, so it is never "best" or "closest".
const isExact = (offer) => offer.store.precision !== "city";
// A farther shop is worth the trip only if it saves at least this much for each extra km.
const SHEKELS_PER_KM = 1;
const priceWithTrip = (offer) => offer.price + offer.store.distance_km * SHEKELS_PER_KM;
const cheaperThenCloser = (a, b) => a.price - b.price || a.store.distance_km - b.store.distance_km;

// Chains reuse in-store barcodes for other things, so some barcodes count only in the chains listed here.
export const soldIn = (rows) => Object.fromEntries(rows.filter((r) => r.only_in_chains).map((r) => [r.item_code, r.only_in_chains]));

// Search results as products: loose produce that growers sell under different barcodes is one product.
export function groupProducts(rows) {
  const groups = new Map();
  for (const row of rows) {
    const key = row.same_product ? `same:${row.same_product}` : `code:${row.item_code}`;
    if (groups.has(key)) groups.get(key).rows.push(row); else groups.set(key, { rows: [row] });
  }
  return [...groups.values()].map(({ rows }) => ({ ...rows[0], codes: rows.map((r) => r.item_code), sold_in: soldIn(rows), rows }));
}

// Each store that sells any of the barcodes, at its lowest price. `stores` comes from /api/basket/nearby.
export function offersFor(codes, stores, soldInChains = {}) {
  const wanted = new Set(codes);
  const offers = [];
  for (const { store, prices } of stores) {
    const found = prices.filter((p) => wanted.has(p.item_code) && (soldInChains?.[p.item_code]?.includes(store.chain) ?? true)).sort((a, b) => a.price - b.price)[0];
    if (found) offers.push({ store, price: found.price, item_code: found.item_code });
  }
  return offers.sort(cheaperThenCloser);
}

// best: the store with a known address that is cheapest once the trip counts. closest: the nearest such store.
// lowest: an even lower price, too far to be worth it or in a store whose exact location is unknown.
// saving: best against closest.
export function choosePlace(offers) {
  if (!offers.length) return null;
  const exact = offers.filter(isExact).sort((a, b) => priceWithTrip(a) - priceWithTrip(b) || cheaperThenCloser(a, b));
  const best = exact[0] ?? null;
  const closest = [...exact].sort((a, b) => a.store.distance_km - b.store.distance_km || a.price - b.price)[0] ?? null;
  const cheapest = [...offers].sort((a, b) => a.price - b.price || isExact(b) - isExact(a) || cheaperThenCloser(a, b))[0];
  return {
    best, closest,
    lowest: !best || cheapest.price < best.price ? cheapest : null,
    saving: best ? Math.round((closest.price - best.price) * 100) / 100 : 0,
    samePrice: offers.length > 1 && offers.every((o) => o.price === offers[0].price),
  };
}

// The best offer of each chain, cheapest first; an exact location wins a tie.
export function bestPerChain(offers) {
  const chains = new Map();
  const order = (a, b) => a.price - b.price || isExact(b) - isExact(a) || a.store.distance_km - b.store.distance_km;
  for (const offer of [...offers].sort(order)) if (!chains.has(offer.store.chain)) chains.set(offer.store.chain, offer);
  return [...chains.values()];
}

// ---- a whole basket. An item is { item_code, codes }: any of its barcodes will do.
const codesOf = (item) => (item.codes?.length ? item.codes : [item.item_code]);
export const sameItem = (a, b) => codesOf(a).some((code) => codesOf(b).includes(code));

// Every item's own barcode first, then the other growers' barcodes while there is room.
export function basketCodes(items, limit = 100) {
  return [...new Set([...items.map((i) => i.item_code), ...items.flatMap(codesOf)])].slice(0, limit);
}

// The basket in each store: complete baskets first, then the fewest missing items, then the lowest total.
// `prices` and `missing` use each item's own barcode, whichever barcode the store sells.
export function priceBasket(items, stores) {
  const priced = stores.map(({ store, prices }) => {
    const found = [];
    const missing = [];
    for (const item of items) {
      const [offer] = offersFor(codesOf(item), [{ store, prices }], item.sold_in);
      if (offer) found.push({ item_code: item.item_code, price: offer.price }); else missing.push(item.item_code);
    }
    const total = Math.round(found.reduce((sum, p) => sum + p.price, 0) * 100) / 100;
    return { store, prices: found, missing, total, items_found: found.length, complete: !missing.length };
  });
  return priced.sort((a, b) => a.missing.length - b.missing.length || a.total - b.total
    || isExact(b) - isExact(a) || a.store.distance_km - b.store.distance_km);
}

// Where to go with the whole basket: among the stores that have the most of it, as for one product.
export function chooseBasketPlace(priced) {
  const most = priced[0]?.items_found ?? 0;
  if (!most) return null;
  return choosePlace(priced.filter((s) => s.items_found === most).map((s) => ({ store: s.store, price: s.total, basket: s })));
}
