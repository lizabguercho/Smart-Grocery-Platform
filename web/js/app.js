// Smart Grocery web app: pages behind hash routes, plain ES modules, no build step (like Ezri).
//   #/         Home: what the app does and why (home.js)
//   #/overview Overview: database size, how often each chain is cheapest, when prices were loaded
//   #/compare  Search a product (or scan its barcode), see the best place to buy it near you, add it to the basket
//   #/product  One product: the best, closest and cheapest store near you, then other chains and the map
//   #/basket   My basket: what you chose, and the best shop near you for all of it
//   #/nearby   The basket priced in every store around you, ranked, on a map
//   #/chat     The assistant (the chat service's /chat/stream)
//   #/admin    Database health and data refreshes, live (admin.js)

import { adminPage, stopAdmin } from "./admin.js";
import { basketCodes, bestPerChain, chooseBasketPlace, choosePlace, groupProducts, offersFor, priceBasket, sameItem, soldIn } from "./best-place.js";
import { produceArt } from "./produce.js";
import { chainColor, chainLogo } from "./chains.js";
import { homePage } from "./home.js";
import { isStoreLabel, openScanner } from "./scanner.js";

const app = document.getElementById("app");
// Chains come from the server (/api/chains), in display order. Each slug has a colour in styles.css.
let chainsPromise = null;
const loadChains = () => (chainsPromise ??= getJson("/api/chains").catch((e) => { chainsPromise = null; throw e; }));
const SUGGESTIONS = [
  "Which chain is cheapest overall?",
  "Compare the price of Tnuva milk 3%",
  "Which categories is Rami Levy cheapest in?",
];

// ---------------------------------------------------------------- helpers
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) el.append(c instanceof Node ? c : String(c));
  return el;
}
function toast(text, error = false) {
  const t = h("div", { class: `toast${error ? " error" : ""}` }, text);
  document.getElementById("toasts").append(t);
  setTimeout(() => t.remove(), 4000);
}
async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.message || body.detail?.[0]?.msg || `The server answered ${res.status}`);
  }
  return res.json();
}
const fmt = new Intl.NumberFormat("en-US");
const price = (v) => (v == null ? "—" : `₪${v.toFixed(2)}`);
const pct = (n, total) => (total ? Math.round((100 * n) / total) : 0);

// Minimal Markdown for the assistant's answers: paragraphs, **bold**, `code`, lists, tables. Escapes first.
function markdown(text) {
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const out = [];
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const rows = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
      i--;
      const cells = (r) => r.trim().slice(1, -1).split("|").map((c) => c.trim());
      const body = rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
      const [head, ...rest] = body;
      out.push(`<div class="table-wrap"><table><thead><tr>${cells(head).map((c) => `<th dir="auto">${inline(c)}</th>`).join("")}</tr></thead><tbody>${
        rest.map((r) => `<tr>${cells(r).map((c) => `<td dir="auto">${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
    } else if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""));
      i--;
      out.push(`<ul>${items.map((it) => `<li dir="auto">${inline(it)}</li>`).join("")}</ul>`);
    } else if (line.trim()) {
      out.push(`<p dir="auto">${inline(line.replace(/^#+\s*/, ""))}</p>`);
    }
  }
  return out.join("");
}

// ---------------------------------------------------------------- overview
async function overviewPage() {
  app.replaceChildren(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Overview"),
    h("div", { class: "sub muted" }, "Israeli supermarket chains, from their official price files"))),
    h("div", { class: "empty" }, "Loading…"));
  let o;
  try { o = await getJson("/api/overview"); } catch (e) {
    app.lastChild.replaceWith(h("div", { class: "card empty" }, `Can't reach the database: ${e.message}`));
    return;
  }
  const loaded = o.refreshed_at
    ? `Prices from ${o.latest_extraction_date}, comparison rebuilt ${new Date(o.refreshed_at).toLocaleString()}`
    : "No prices loaded yet: run the data refresh on the server.";
  const stat = (n, label) => h("div", { class: "stat" }, h("b", {}, fmt.format(n)), h("span", {}, label));
  // Each chain against the comparable products it sells: chains sell different numbers of them.
  const ranked = [...o.cheapest].sort((a, b) => pct(b.best_or_tied, b.products_priced) - pct(a.best_or_tied, a.products_priced));
  const wins = ranked.length
    ? h("div", { class: "wins" },
        ...ranked.map((c) => h("div", { class: "win" }, h("span", { class: "chain-label" }, chainLogo(h, c.slug), c.name),
          h("div", { class: "bar" }, h("i", { style: `width:${pct(c.best_or_tied, c.products_priced)}%;background:${chainColor(c.slug)}` })),
          h("span", { class: "pct" }, `${pct(c.best_or_tied, c.products_priced)}%`))),
        h("div", { class: "small muted" },
          `How often each chain has the lowest price (ties included) among the comparable products it sells, `
          + `out of ${fmt.format(o.cheapest_products)} products sold by 2+ chains (median store price per chain).`))
    : h("div", { class: "muted" }, "No products sold by two or more chains yet.");
  app.lastChild.replaceWith(h("div", { class: "stack" },
    h("div", { class: "small muted" }, loaded),
    h("div", { class: "stats" }, stat(o.products, "products"), stat(o.comparable_products, "sold by 2+ chains"),
      stat(o.products_in_many_chains, `sold by ${o.many_chains_threshold}+ chains`), stat(o.stores, "stores")),
    h("div", { class: "grid cols-2" },
      h("div", { class: "card" }, h("h2", {}, "Who is cheapest?"), wins),
      h("div", { class: "card" }, h("h2", {}, "Ask about prices"),
        h("p", { class: "muted" }, "The assistant answers from the same database, and shows its sources."),
        h("div", { class: "suggestions", style: "justify-content:flex-start" },
          ...SUGGESTIONS.map((s) => h("button", { onclick: () => { pendingQuestion = s; location.hash = "#/chat"; } }, s)))))));
}

// ---------------------------------------------------------------- compare
let lastSearch = "";
let showAllChains = false;  // the full table of chains instead of choosing one product
let chosen = null;  // the product you picked in the results: its first barcode
let filters = {};  // what you picked in Size, Fat and Type
function searchFor(text) { lastSearch = text; chosen = null; filters = {}; location.hash = "#/compare"; }
const emptyCard = (...content) => h("div", { class: "card empty" }, ...content);

function comparePage() {
  const results = h("div", { class: "stack" });
  const input = h("input", { type: "search", placeholder: "Search a product, in Hebrew or English, or a barcode", "aria-label": "Search a product", value: lastSearch, dir: "auto", autofocus: true });
  let timer;
  let latest = 0;  // a slow answer to an older search must not replace a newer one
  const run = async () => {
    const q = input.value.trim();
    if (q !== lastSearch) { chosen = null; filters = {}; }
    lastSearch = q;
    const search = ++latest;
    const show = (...nodes) => { if (search === latest) results.replaceChildren(...nodes); };
    if (q.length < 2) { show(emptyCard("Type at least 2 letters.")); return; }
    show(emptyCard("Searching…"));
    try {
      const place = getPlace();
      const [rows, chains] = await Promise.all([getJson(`/api/products?q=${encodeURIComponent(q)}`), loadChains()]);
      if (!rows.length) { show(emptyCard(`No product matches “${q}”.`)); return; }
      if (showAllChains) {
        show(h("div", { class: "small muted" }, "The middle price of each chain's stores in the whole country. ✓ marks the cheapest."), priceTable(rows, chains),
          h("button", { class: "link-btn", onclick: () => { showAllChains = false; run(); } }, "Choose one product instead"));
        return;
      }
      const products = groupProducts(rows);
      if (products.length === 1) chosen = products[0].codes[0];
      const data = place ? await nearbyPrices(products.flatMap((p) => p.codes), place) : null;
      const stores = data?.stores.filter((s) => isVisible(s.store));
      const paint = () => {
        const product = products.find((p) => p.codes[0] === chosen);
        if (product) {
          show(chosenCard(product, products.length > 1 ? () => { chosen = null; paint(); } : null),
            placeBar(comparePage), ...whereToBuy(product, stores, place, chains));
          return;
        }
        show(...(place ? [placeBar(comparePage)] : []), chooser(products, stores, (picked) => { chosen = picked.codes[0]; paint(); window.scrollTo({ top: 0 }); }),
          h("button", { class: "link-btn", onclick: () => { showAllChains = true; run(); } }, "Compare all chains in one table"));
      };
      paint();
    } catch (e) { show(emptyCard(e.message)); }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 300); });
  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Compare prices"),
      h("div", { class: "sub muted" }, "Search, choose the product you mean, and see where to buy it near you."))),
    h("div", { class: "search-bar" }, h("span", { "aria-hidden": "true" }, "🔎"), input, scanButton()), results);
  if (lastSearch) run(); else results.replaceChildren(emptyCard("Try “חלב”, “Coca Cola” or a barcode."));
  if (!chosen) input.focus();
}

const nearbyPrices = (codes, place) => postJson("/api/basket/nearby",
  { item_codes: codes, latitude: place.lat, longitude: place.lon, radius_km: place.radius });
const productHref = (product) => `#/product/${product.codes.join(",")}`;
const perKg = (yes) => (yes ? h("span", { class: "small muted" }, " / kg") : null);
const distance = (store) => (store.precision === "city" ? `in ${store.city && !isCode(store.city) ? store.city : "the area"}, exact place unknown` : km(store));

// The product's picture from Open Food Facts, or a plain tile when it has none (or it does not load).
function productPicture(product, size = "") {
  const box = h("span", { class: `product-picture ${size}` });
  const blank = () => {
    const art = produceArt(product);
    if (!art) { box.classList.add("blank"); box.replaceChildren("No picture"); return; }
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = art.svg;
    box.replaceChildren(svg);
  };
  if (product.image_url) box.append(h("img", { src: product.image_url, alt: "", loading: "lazy", onerror: blank }));
  else blank();
  return box;
}
// "1 L · 3% fat · Goat · Tnuva". "לא ידוע" is "unknown" in the chains' files.
const productFacts = (product) => [product.item_name_en, product.per_kilogram ? "Sold by weight" : product.size,
  product.fat_percent == null ? null : `${product.fat_percent}% fat`, ...product.kinds,
  product.codes.length > 1 ? `${product.codes.length} growers` : product.manufacture_name === "לא ידוע" ? null : product.manufacture_name]
  .filter(Boolean).join(" · ");
const productText = (product, tag = "div") => h("div", { class: "product-text" },
  h(tag, { class: "title", dir: "auto" }, product.item_name || product.item_code),
  h("div", { class: "small muted" }, h("bdi", {}, productFacts(product))));
const usualOffers = (product) => product.rows.flatMap((r) => r.prices).sort((a, b) => a.price - b.price);

// What tells the results apart. A filter is shown only when it has something to choose between.
const FILTERS = [
  { key: "size", label: "Size", any: "Any size", values: (p) => (p.size ? [p.size] : []), order: (value, p) => p.size_order, text: String },
  { key: "fat", label: "Fat", any: "Any fat", values: (p) => (p.fat_percent == null ? [] : [p.fat_percent]), order: (value) => value, text: (value) => `${value}%` },
  { key: "kind", label: "Type", any: "Any type", values: (p) => (p.kinds.length ? p.kinds : ["Regular"]), order: (value) => (value === "Regular" ? 0 : 1), text: String },
];
const passes = (product, except) => FILTERS.every((f) => f.key === except || filters[f.key] == null
  || f.values(product).some((value) => String(value) === filters[f.key]));

// Step 1: which one do you mean? A short scrolling list with pictures, narrowed by size, fat and type.
function chooser(products, stores, onChoose) {
  const priced = products.map((product) => ({ product, choice: stores ? choosePlace(offersFor(product.codes, stores, product.sold_in)) : null }));
  const list = h("div", { class: "choose-list", role: "group", "aria-label": "Products" });
  const bar = h("div", { class: "choose-filters" });
  const count = h("span", { class: "small muted", "aria-live": "polite" });
  const row = ({ product, choice }) => {
    const nearby = choice && (choice.best ?? choice.lowest).price;
    const amount = stores ? nearby : usualOffers(product)[0]?.price;
    return h("div", { class: `choose-row${stores && !choice ? " unavailable" : ""}` },
      h("button", { class: "choose-product", onclick: () => onChoose(product) },
        productPicture(product), productText(product),
        amount == null ? h("span", { class: "small muted" }, stores ? "Not near you" : "One chain only")
          : h("span", { class: "place-price" }, price(amount), perKg(product.per_kilogram))),
      basketButton(product, true));
  };
  const paint = () => {
    bar.replaceChildren(...FILTERS.map((f) => {
      const options = new Map();
      for (const p of products.filter((p) => passes(p, f.key))) for (const value of f.values(p)) if (!options.has(String(value))) options.set(String(value), { value, order: f.order(value, p) });
      if (options.size < 2 && filters[f.key] == null) return null;
      const select = h("select", { onchange: () => { filters[f.key] = select.value || null; paint(); } },
        h("option", { value: "" }, f.any), ...[...options].sort(([, a], [, b]) => a.order - b.order)
          .map(([key, { value }]) => h("option", { value: key, selected: filters[f.key] === key }, f.text(value))));
      return h("label", {}, h("span", { class: "small muted" }, f.label), select);
    }).filter(Boolean), count);
    const shown = priced.filter(({ product }) => passes(product));
    if (stores) shown.sort((a, b) => !a.choice - !b.choice);  // sold near you first, otherwise best match first
    count.textContent = plural(shown.length, "product", "products");
    list.replaceChildren(...(shown.length ? shown.map(row) : [h("div", { class: "empty" }, "Nothing matches these choices. Set one back to “Any”.")]));
    list.scrollTop = 0;
  };
  paint();
  return h("div", { class: "card choose" }, h("h2", {}, "Which one do you mean?"), bar, list);
}

function chosenCard(product, onChange) {
  return h("div", { class: "card chosen" }, productPicture(product, "large"), productText(product, "h2"),
    h("div", { class: "row" }, basketButton(product), onChange ? h("button", { onclick: onChange }, "Choose another") : null));
}

// ---------------------------------------------------------------- one product: the best place near you
async function productPage(parts) {
  const codes = [...new Set((parts[1] ?? "").split(",").filter((c) => /^\d{1,14}$/.test(c)))].slice(0, 30);
  const page = location.hash;
  const content = h("div", { class: "stack" });
  app.replaceChildren(h("a", { href: "#/compare" }, "‹ Back to the results"), content);
  if (!codes.length) { content.replaceChildren(emptyCard("This product link is not complete. Search for the product again.")); return; }
  content.replaceChildren(emptyCard("Finding the best place near you…"));
  try {
    const place = getPlace();
    const [found, chains, data] = await Promise.all([
      Promise.all(codes.map((code) => getJson(`/api/products?q=${code}&limit=1`))), loadChains(), place ? nearbyPrices(codes.map(Number), place) : null]);
    if (location.hash !== page) return;
    const rows = found.flat().filter((r) => codes.includes(String(r.item_code)));
    if (!rows.length) { content.replaceChildren(emptyCard("This product is no longer in the chains' price files.")); return; }
    const product = { ...rows[0], codes: rows.map((r) => r.item_code), sold_in: soldIn(rows), rows };
    content.replaceChildren(chosenCard(product), placeBar(() => productPage(parts)),
      ...whereToBuy(product, data?.stores.filter((s) => isVisible(s.store)), place, chains));
  } catch (e) { content.replaceChildren(emptyCard(e.message)); }
}

// Step 2: where to buy it. Without a location, the usual price in each chain.
function whereToBuy(product, stores, place, chains) {
  const kg = product.per_kilogram;
  if (!place) return [usualPrices(product, chains)];
  const offers = offersFor(product.codes, stores, product.sold_in);
  const choice = choosePlace(offers);
  if (!choice) {
    return [emptyCard(`No shop within ${fmtRadius(place.radius)} lists this product. Try a longer distance above.`), usualPrices(product, chains)];
  }
  const { best, closest, lowest, saving, samePrice } = choice;
  const others = bestPerChain(offers);
  const mapArea = h("div", { class: "stack" });
  const mapButton = h("button", { onclick: () => {
    mapButton.remove();
    const loading = h("div", {});
    mapArea.replaceChildren(loading);
    showStores(place, loading, null, offers.map((offer) => ({
      store: offer.store, card: offerCard(offer, kg), big: offer === best,
      popup: `<b>${price(offer.price)}</b><br>${escapeHtml(storeLabel(offer.store))}`,
    })));
  } }, `Show ${plural(offers.length, "shop", "shops")} on a map`);
  return [
    best ? h("div", { class: "card best-place" },
      h("div", {}, h("span", { class: "pill offer" }, "Best for you"), shopName(best.store),
        h("div", { class: "muted" }, distance(best.store), " away")),
      h("div", { class: "best-price" }, h("b", {}, price(best.price)), perKg(kg),
        h("div", { class: "best-text" }, samePrice ? "Same price in every shop nearby, so go to the closest"
          : saving > 0 ? `${price(saving)} less than the closest shop`
          : best !== closest ? "" : lowest ? "The closest shop, and others save too little for the distance" : "Also the closest shop that lists it"))) : null,
    h("div", { class: "place-cards" },
      best && closest !== best ? smallPlace("Closest", closest, kg) : null,
      lowest ? smallPlace("Lowest price", lowest, kg) : null),
    h("div", {}, mapButton),
    others.length > 1 ? h("details", { class: "card chain-offers" }, h("summary", {}, `Best price in each chain nearby (${others.length})`),
      ...others.map((offer) => h("div", { class: "chain-offer" }, chainLogo(h, offer.store.chain, "small"),
        h("div", {}, offer.store.chain_label, h("div", { class: "small muted" }, distance(offer.store))),
        h("b", {}, price(offer.price))))) : null,
    mapArea,
    hiddenChains().size || hiddenStores().size ? h("div", { class: "small muted" }, "Shops you hid on the ", h("a", { href: "#/nearby" }, "Nearby"), " page are left out.") : null,
    h("div", { class: "small muted" }, "“Best for you” counts the distance: a farther shop has to save at least ₪1 for each extra km."),
  ].filter(Boolean);
}

// The middle price of each chain's stores in the whole country, cheapest first.
function usualPrices(product, chains) {
  const name = (slug) => chains.find((c) => c.slug === slug)?.name ?? slug;
  const lowest = new Map();
  for (const p of usualOffers(product)) if (!lowest.has(p.chain)) lowest.set(p.chain, p.price);
  if (!lowest.size) return emptyCard("Only one chain sells this product, so there is nothing to compare.");
  return h("div", { class: "card" }, h("h2", {}, "Usual price in each chain"),
    ...[...lowest].map(([slug, amount], i) => h("div", { class: "chain-offer" }, chainLogo(h, slug, "small"), h("div", {}, name(slug)),
      h("b", { class: i === 0 ? "best-text" : "" }, price(amount), perKg(product.per_kilogram)))));
}
function shopName(store) {
  const where = [store.store_name, store.address === "unknown" ? null : store.address].filter(Boolean).join(", ");
  return h("div", { class: "shop-name" }, chainLogo(h, store.chain), h("div", {}, h("b", {}, store.chain_label),
    h("div", { class: "small muted", dir: "auto" }, where)));
}
const smallPlace = (label, offer, kg) => h("div", { class: "card" }, h("div", { class: "small muted" }, label),
  h("div", { class: "small-place" }, shopName(offer.store), h("div", { class: "place-price" }, price(offer.price), perKg(kg))),
  h("div", { class: "small muted" }, distance(offer.store)));
const offerCard = (offer, kg) => h("div", { class: "card store-card", tabindex: 0 },
  h("div", { class: "store-head" }, shopName(offer.store), h("div", { class: "place-price" }, price(offer.price), perKg(kg))),
  h("div", { class: "small muted" }, distance(offer.store)));

// One column per chain that prices at least one of the results, in display order.
function priceTable(rows, chains) {
  const priced = new Set(rows.flatMap((r) => r.prices.map((p) => p.chain)));
  const columns = chains.filter((c) => priced.has(c.slug));
  const body = h("tbody", {});
  for (const r of rows) {
    const byChain = Object.fromEntries(r.prices.map((p) => [p.chain, p.price]));
    const nearby = h("a", { href: productHref({ ...r, codes: [r.item_code] }) }, "Near you");
    body.append(h("tr", {},
      h("td", {}, productPicture(r), h("div", { class: "title", dir: "auto" }, r.item_name || r.item_code),
        h("div", { class: "small muted", dir: "auto" }, [r.item_name_en, r.manufacture_name].filter(Boolean).join(" · ")),
        r.best_price == null ? h("span", { class: "pill" }, "one chain only") : null,
        h("div", { class: "small muted hide-phone" }, r.item_code),
        h("div", { class: "row", style: "margin-top:6px" }, basketButton(r), nearby)),
      ...columns.map((c) => {
        const v = byChain[c.slug];
        const cls = v == null ? "num none" : v === r.best_price ? "num best" : "num";
        return h("td", { class: cls }, price(v));
      })));
  }
  return h("div", { class: "card table-wrap", style: "padding:0" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Product"), ...columns.map((c) => h("th", { class: "num" }, chainLogo(h, c.slug), h("div", {}, c.name))))), body));
}

// ---------------------------------------------------------------- basket + place (kept on this device)
const BASKET_KEY = "grocery.basket";
const PLACE_KEY = "grocery.place";
// Walking range first (200 m to 1 km), then driving range. Must match ALLOWED_RADII_KM in web_routes.py.
const RADII = [0.2, 0.5, 1, 5, 10, 15, 30];
const DEFAULT_RADIUS = 1;
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const fmtRadius = (r) => (r < 1 ? `${Math.round(r * 1000)} m` : `${r} km`);
// What you chose not to see, kept on this device: chain slugs, and stores as "chainId:storeId".
const HIDDEN_CHAINS_KEY = "grocery.hiddenChains";
const HIDDEN_STORES_KEY = "grocery.hiddenStores";
// Pick-a-city fallback when the browser's location is refused or unavailable.
const CITIES = [
  ["Tel Aviv", 32.0853, 34.7818], ["Jerusalem", 31.7683, 35.2137], ["Haifa", 32.7940, 34.9896],
  ["Beer Sheva", 31.2518, 34.7913], ["Rishon LeZion", 31.9730, 34.7925], ["Petah Tikva", 32.0840, 34.8878],
  ["Netanya", 32.3215, 34.8532], ["Ashdod", 31.8044, 34.6553], ["Holon", 32.0158, 34.7874],
  ["Bnei Brak", 32.0807, 34.8338], ["Ramat Gan", 32.0684, 34.8248], ["Rehovot", 31.8928, 34.8113],
  ["Beit Shemesh", 31.7470, 34.9881], ["Modiin", 31.8980, 35.0104], ["Herzliya", 32.1663, 34.8436],
  ["Kfar Saba", 32.1782, 34.9076], ["Ashkelon", 31.6688, 34.5743], ["Hadera", 32.4340, 34.9196],
  ["Nazareth", 32.6996, 35.3035], ["Eilat", 29.5577, 34.9519],
];

function readJson(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
const getBasket = () => readJson(BASKET_KEY, []);
function setBasket(items) {
  localStorage.setItem(BASKET_KEY, JSON.stringify(items));
  updateBasketBadge();
}
const inBasket = (product) => getBasket().some((item) => sameItem(item, product));
const basketItem = (product) => ({ item_code: product.item_code, codes: product.codes ?? [product.item_code],
  item_name: product.item_name, item_name_en: product.item_name_en, image_url: product.image_url ?? null,
  size: product.size ?? null, per_kilogram: Boolean(product.per_kilogram), sold_in: product.sold_in ?? soldIn([product]) });
function basketButton(product, short = false) {
  const button = h("button", { class: "basket-btn" });
  const name = product.item_name || product.item_code;
  const paint = () => {
    const chosenAlready = inBasket(product);
    button.textContent = short ? (chosenAlready ? "✓ Added" : "+ Add") : chosenAlready ? "✓ In my basket" : "+ Add to basket";
    button.classList.toggle("primary", !chosenAlready && !short);
    button.setAttribute("aria-label", chosenAlready ? `Remove ${name} from my basket` : `Add ${name} to my basket`);
    button.setAttribute("aria-pressed", String(chosenAlready));
  };
  button.addEventListener("click", () => {
    const items = getBasket();
    if (inBasket(product)) setBasket(items.filter((item) => !sameItem(item, product)));
    else setBasket([...items, basketItem(product)]);
    paint();
  });
  paint();
  return button;
}
function updateBasketBadge() {
  const n = getBasket().length;
  document.querySelectorAll("[data-basket-count]").forEach((el) => { el.textContent = n || ""; el.hidden = !n; });
}
const getPlace = () => readJson(PLACE_KEY, null);
const setPlace = (place) => localStorage.setItem(PLACE_KEY, JSON.stringify(place));

const cssColor = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
// Leaflet needs real colours, not var(...): read the chain's colour from styles.css.
const chainHex = (slug) => cssColor(`--${slug.replaceAll("_", "-")}`);
const chainDot = (s) => h("i", { class: "chain-dot", style: `background:${chainColor(s.chain)}`, title: s.chain_label });
const isCode = (city) => /^\d+$/.test(city ?? "");
function storeLabel(s) {
  const where = [s.address, isCode(s.city) ? null : s.city].filter(Boolean).join(", ");
  return `${s.chain_label} · ${s.store_name || s.store_id}${where ? ` — ${where}` : ""}`;
}
const km = (s) => `${s.distance_km < 0.995 ? `${Math.round(s.distance_km * 1000 / 10) * 10} m` : `${Math.round(s.distance_km * 10) / 10} km`}${s.precision === "city" ? " ≈" : ""}`;

const hiddenChains = () => new Set(readJson(HIDDEN_CHAINS_KEY, []));
const hiddenStores = () => new Set(readJson(HIDDEN_STORES_KEY, []));
const storeKey = (s) => `${s.chain_id}:${s.store_id}`;
function isVisible(store) {
  return !hiddenChains().has(store.chain) && !hiddenStores().has(storeKey(store));
}
function toggleChain(slug) {
  const chains = hiddenChains();
  if (chains.has(slug)) chains.delete(slug); else chains.add(slug);
  localStorage.setItem(HIDDEN_CHAINS_KEY, JSON.stringify([...chains]));
}
function hideStore(store) {
  localStorage.setItem(HIDDEN_STORES_KEY, JSON.stringify([...hiddenStores(), storeKey(store)]));
}
const showAllStores = () => localStorage.removeItem(HIDDEN_STORES_KEY);
// "· 3 stores hidden (show them)" after a summary, when you hid some.
function hiddenNote(count) {
  if (!count) return null;
  return h("span", {}, ` · ${count} hidden store${count > 1 ? "s" : ""} (`,
    h("a", { href: "#/nearby", onclick: (e) => { e.preventDefault(); showAllStores(); nearbyPage(); } }, "show"), ")");
}

// Leaflet, vendored in web/vendor/leaflet (no CDN), loaded the first time a map is drawn.
let leaflet;
function loadLeaflet() {
  leaflet ??= new Promise((resolve, reject) => {
    document.head.append(h("link", { rel: "stylesheet", href: "/vendor/leaflet/leaflet.css" }));
    const script = h("script", { src: "/vendor/leaflet/leaflet.js" });
    script.onload = () => resolve(window.L);
    script.onerror = () => { leaflet = null; reject(new Error("The map could not be loaded.")); };
    document.head.append(script);
  });
  return leaflet;
}

// ---------------------------------------------------------------- nearby
let pendingRadius = DEFAULT_RADIUS;  // radius chosen before any location

// Why the location did not work, and what to do about it. Code 1: you or the browser said no.
function locationHelp(err) {
  if (err.code !== 1) return h("span", {}, "Your location could not be found just now. Try again, or pick a city.");
  return h("div", { class: "location-help" }, h("b", {}, "Your browser is blocking the location."), " Pick a city, or allow it:",
    h("ul", {},
      h("li", {}, "In Chrome, click the icon to the left of the address, turn on Location, and reload. In the installed app, it is under ⋮, then “App info”."),
      h("li", {}, "On a Mac, also check System Settings, Privacy & Security, Location Services: Chrome has to be on."),
      h("li", {}, "On an iPhone, check Settings, Privacy & Security, Location Services, Safari Websites."),
      h("li", {}, "A browser inside another app may never allow it. Open the page in Chrome or Safari.")));
}

// "Use my location" or a city; calls onChosen once the place is saved.
function placePicker(status, onChosen) {
  const choose = ({ label, lat, lon }) => {
    setPlace({ label, lat, lon, radius: getPlace()?.radius ?? pendingRadius });
    onChosen();
  };
  const city = h("select", { "aria-label": "Or pick a city", onchange: () => {
    const [label, lat, lon] = CITIES[Number(city.value)];
    choose({ label, lat, lon });
  } }, h("option", { value: "" }, "…or pick a city"), ...CITIES.map(([label], i) => h("option", { value: i }, label)));
  const locate = h("button", { class: "primary", onclick: () => {
    if (!navigator.geolocation) { toast("This browser cannot share its location: pick a city.", true); return; }
    locate.disabled = true;
    status.textContent = "Finding you…";
    navigator.geolocation.getCurrentPosition(
      (pos) => choose({ label: "your location", lat: pos.coords.latitude, lon: pos.coords.longitude }),
      (err) => { locate.disabled = false; status.replaceChildren(locationHelp(err)); },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  } }, "📍 Use my location");
  return [locate, city];
}

// One line on Compare and on a product: how far you would go, from where, and a way to change it.
function placeBar(redraw) {
  const place = getPlace();
  const bar = h("div", { class: "place-bar" });
  const pick = () => {
    const status = h("div", { class: "small muted", role: "status" });
    bar.className = "card place-ask";
    bar.replaceChildren(h("b", {}, place ? "Shop from another place" : "Where are you shopping?"),
      h("div", { class: "row" }, ...placePicker(status, redraw)), status,
      place ? null : h("div", { class: "small muted" }, "Your location is saved only on this device, and used to find the shops around you."));
    if (!place) return;
    bar.append(h("div", {}, h("button", { class: "link-btn", onclick: redraw }, "Cancel")));
  };
  if (!place) { pick(); return bar; }
  const radius = h("select", { "aria-label": "How far you would go", onchange: () => { setPlace({ ...getPlace(), radius: Number(radius.value) }); redraw(); } },
    ...RADII.map((r) => h("option", { value: r, selected: r === place.radius }, fmtRadius(r))));
  bar.append(h("label", {}, "Within ", radius), h("span", {}, `of ${place.label}`), h("button", { class: "link-btn", onclick: pick }, "Change place"));
  return bar;
}

function nearbyPage() {
  const place = getPlace();
  const radius = place?.radius ?? pendingRadius;
  const status = h("div", { class: "small muted", role: "status" }, place ? `Around ${place.label}` : "Where are you shopping?");
  const picker = placePicker(status, nearbyPage);
  const chips = h("div", { class: "chips", role: "group", "aria-label": "Radius" }, ...RADII.map((r) =>
    h("button", { class: r === radius ? "chip active" : "chip", "aria-pressed": String(r === radius), onclick: () => {
      const current = getPlace();
      if (current) { setPlace({ ...current, radius: r }); nearbyPage(); }
      else { pendingRadius = r; nearbyPage(); }
    } }, fmtRadius(r))));
  const chainFilter = h("div", { class: "chips chain-filter", role: "group", "aria-label": "Chains shown" });
  loadChains().then((chains) => {
    const hidden = hiddenChains();
    chainFilter.replaceChildren(h("span", { class: "small muted" }, "Chains:"), ...chains.map((c) =>
      h("button", { class: hidden.has(c.slug) ? "chip off" : "chip on", "aria-pressed": String(!hidden.has(c.slug)),
        title: hidden.has(c.slug) ? `Show ${c.name}` : `Hide ${c.name}`,
        onclick: () => { toggleChain(c.slug); nearbyPage(); } },
        h("i", { class: "chain-dot", style: `background:${chainColor(c.slug)}` }), chainLogo(h, c.slug, "small"), c.name)));
  }).catch(() => chainFilter.remove());
  const results = h("div", { class: "stack" });

  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Nearby"),
      h("div", { class: "sub muted" }, "Your basket priced in every store within range. Cheapest complete basket first."))),
    h("div", { class: "card stack" }, h("div", { class: "row" }, ...picker, status), chips, chainFilter),
    results);

  const basket = getBasket();
  results.append(basket.length
    ? h("div", { class: "row" }, h("a", { href: "#/basket" }, `My basket (${basket.length})`), h("span", { class: "small muted" }, "priced in the shops below"))
    : h("div", { class: "small muted" }, "Your basket is empty. ", h("a", { href: "#/compare" }, "Add products"), " to see their price in each shop."));
  if (!place) return;
  if (!basket.length) { renderStoresAround(place, results); return; }
  renderNearby(place, basket, results);
}

// ---------------------------------------------------------------- my basket
async function basketPage() {
  const basket = getBasket();
  const place = getPlace();
  const list = h("div", {});
  const answer = h("div", { class: "stack" });
  app.replaceChildren(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "My basket"),
      h("div", { class: "sub muted" }, "What you chose, and where to buy all of it near you.")),
    h("div", { class: "row" }, scanButton(), h("a", { class: "button", href: "#/compare" }, "Add products"),
      basket.length ? h("button", { onclick: () => {
        setBasket([]); basketPage();
      } }, "Empty the basket") : null)));
  if (!basket.length) {
    app.append(emptyCard("Your basket is empty. ", h("a", { href: "#/compare" }, "Search for a product"), " and tap “+ Add to basket”."));
    return;
  }
  app.append(h("div", { class: "stack" }, placeBar(basketPage), answer, list));
  const paint = (shop) => list.replaceChildren(basketList(getBasket(), shop));
  paint(null);
  addMissingDetails().then((changed) => { if (changed && list.isConnected) paint(shown); });

  let shown = null;  // the shop whose prices are next to the products
  if (!place) {
    answer.replaceChildren(emptyCard("Adding up your basket…"));
    try {
      const priced = await usualBasket(basket);
      shown = priced[0]?.items_found ? priced[0] : null;
      paint(shown);
      answer.replaceChildren(usualTotals(priced, basket.length));
    } catch (e) { answer.replaceChildren(emptyCard(e.message)); }
    return;
  }
  answer.replaceChildren(emptyCard("Finding the best shop for your basket…"));
  let data;
  try { data = await nearbyPrices(basketCodes(basket), place); } catch (e) { answer.replaceChildren(emptyCard(e.message)); return; }
  const priced = priceBasket(basket, data.stores.filter((s) => isVisible(s.store)));
  const choice = chooseBasketPlace(priced);
  if (!choice) {
    answer.replaceChildren(emptyCard(`No shop within ${fmtRadius(place.radius)} lists these products. Try a longer distance above.`));
    return;
  }
  const { best, closest, lowest, saving } = choice;
  const go = best ?? lowest;
  shown = go.basket;
  paint(shown);
  const missing = go.basket.missing.length;
  answer.replaceChildren(...[
    h("div", { class: "card best-place" },
      h("div", {}, h("span", { class: "pill offer" }, "Go here"), shopName(go.store), h("div", { class: "muted" }, distance(go.store), best ? " away" : "")),
      h("div", { class: "best-price" }, h("b", {}, price(go.price)),
        h("div", { class: missing ? "missing-text" : "best-text" }, missing
          ? `Has ${go.basket.items_found} of your ${basket.length} products. No shop nearby has more`
          : saving > 0 ? `Your whole basket, ${price(saving)} less than the closest shop that has it all`
          : basket.length === 1 ? "" : "Your whole basket in one shop"))),
    h("div", { class: "place-cards" },
      best && closest !== best ? smallPlace(missing ? "Closest with as many products" : "Closest with everything", closest) : null,
      best && lowest ? smallPlace("Lowest total", lowest) : null),
    h("div", {}, h("a", { href: "#/nearby" }, "Compare all shops on the map")),
  ].filter(Boolean));
}

// Without a location: the basket at each chain's usual (middle) price, as if each chain were one shop.
async function usualBasket(basket) {
  const [chains, ...found] = await Promise.all([loadChains(), ...basketCodes(basket, 60).map((code) => getJson(`/api/products?q=${code}&limit=1`))]);
  const rows = found.flat();
  return priceBasket(basket, chains.map((c) => ({
    store: { chain: c.slug, chain_label: c.name, distance_km: 0, precision: "address" },
    prices: rows.flatMap((r) => r.prices.filter((p) => p.chain === c.slug).map((p) => ({ item_code: r.item_code, price: p.price }))),
  })));
}
function usualTotals(priced, count) {
  const sold = priced.filter((s) => s.items_found);
  if (!sold.length) return emptyCard("Only one chain sells each of these products, so there is nothing to compare.");
  return h("details", { class: "card chain-offers" }, h("summary", {}, `Usual total in each chain (${sold.length})`),
    ...sold.map((s) => h("div", { class: "chain-offer" }, chainLogo(h, s.store.chain, "small"),
      h("div", {}, s.store.chain_label, s.complete ? null : h("div", { class: "small missing-text" }, `Has ${s.items_found} of ${count} products`)),
      h("b", {}, price(s.total)))));
}

// Each product with its picture and, once a shop is chosen, its price there.
function basketList(basket, shop) {
  const prices = Object.fromEntries((shop?.prices ?? []).map((p) => [p.item_code, p.price]));
  return h("div", { class: "card" },
    h("h2", {}, `${plural(basket.length, "product", "products")}${shop ? ` at ${shop.store.chain_label}` : ""}`),
    h("ul", { class: "basket-items" }, ...basket.map((item) => h("li", {},
      productPicture(item),
      h("a", { class: "product-text", href: productHref({ codes: item.codes ?? [item.item_code] }) },
        h("div", { class: "title", dir: "auto" }, item.item_name || item.item_code),
        h("div", { class: "small muted" }, [item.item_name_en, item.per_kilogram ? "Sold by weight" : item.size].filter(Boolean).join(" · "))),
      !shop ? h("span", {}) : prices[item.item_code] == null ? h("span", { class: "small missing-text" }, "Not listed here")
        : h("span", { class: "place-price" }, price(prices[item.item_code]), perKg(item.per_kilogram)),
      h("button", { class: "small-btn", "aria-label": `Remove ${item.item_name || item.item_code}`, onclick: () => {
        setBasket(getBasket().filter((other) => other.item_code !== item.item_code)); basketPage();
      } }, "✕")))),
    shop ? h("div", { class: "basket-total" },
      h("div", {}, h("b", {}, "Total"), h("div", { class: shop.missing.length ? "small missing-text" : "small muted" },
        `${shop.missing.length ? `${shop.items_found} of ${basket.length} products` : plural(basket.length, "product", "products")} at ${shop.store.chain_label}${getPlace() ? "" : ", usual price"}`)),
      h("b", { class: "total-price" }, price(shop.total))) : null,
    shop && basket.some((item) => item.per_kilogram) ? h("div", { class: "small muted" }, "The total counts 1 kg of each product sold by weight.") : null);
}

// Products added before the basket kept pictures and sizes: look them up once.
async function addMissingDetails() {
  const old = getBasket().filter((item) => item.sold_in === undefined);
  if (!old.length) return false;
  const found = await Promise.all(old.map((item) => getJson(`/api/products?q=${item.item_code}&limit=1`)
    .then((rows) => rows.find((r) => r.item_code === item.item_code)).catch(() => null)));
  const details = new Map(found.filter(Boolean).map((product) => [product.item_code, basketItem(product)]));
  if (!details.size) return false;
  setBasket(getBasket().map((item) => (details.has(item.item_code) ? { ...details.get(item.item_code), codes: item.codes ?? [item.item_code] } : item)));
  return true;
}

// ---------------------------------------------------------------- scan
function scanButton() {
  return h("button", { class: "scan-btn", title: "Scan a barcode with the camera", onclick: startScan }, "📷 Scan");
}

function startScan() {
  const scanner = openScanner({ onCode: showScanResult });
  // Back on the page: show the basket as it is now (scans may have added to it).
  scanner.onClose = () => route();
}

// What the scanner found, shown under the camera: the product, its prices, and what to do next.
async function showScanResult(code, scanner) {
  const next = h("button", { class: "primary", onclick: () => scanner.resume() }, "Scan next");
  const done = h("button", { onclick: () => scanner.close() }, "Done");
  const actions = (...buttons) => h("div", { class: "row scan-buttons" }, ...buttons);
  if (isStoreLabel(code)) {
    scanner.showSheet(h("div", {}, h("div", { class: "title" }, "A store's own label"),
      h("p", { class: "muted small" }, `${code} is printed by the store for something weighed or packed there, `
        + "so it isn't in the chains' price files. Scan the product's own barcode, or search it by name."),
      actions(next, done)));
    return;
  }
  scanner.showSheet(h("div", { class: "muted" }, `Looking up ${code}…`));
  let product;
  try {
    const res = await fetch(`/api/products/barcode/${code}`);
    if (res.status === 404) {
      scanner.showSheet(h("div", {}, h("div", { class: "title" }, "Not found"),
        h("p", { class: "muted small" }, `Barcode ${code} is not in the price files of the chains we follow.`),
        actions(next, done)));
      return;
    }
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).message || `The server answered ${res.status}`);
    product = await res.json();
  } catch (e) {
    scanner.showSheet(h("div", {}, h("p", { class: "muted" }, e.message), actions(next, done)));
    return;
  }

  const chains = await loadChains().catch(() => []);
  const chainName = (slug) => chains.find((c) => c.slug === slug)?.name ?? slug;
  const prices = [...product.prices].sort((a, b) => a.price - b.price);
  const nearby = h("div", { class: "scan-nearby small muted" });
  scanner.showSheet(h("div", {},
    h("div", { class: "scan-product" }, productPicture(product), productText({ ...product, codes: [product.item_code] })),
    prices.length
      ? h("div", { class: "scan-prices" }, ...prices.map((p) => h("span", { class: p.price === product.best_price ? "pill offer" : "pill" },
          chainLogo(h, p.chain, "small"), ` ${chainName(p.chain)} ${price(p.price)}`)))
      : h("div", { class: "small muted" }, "Sold by one chain only: no comparison."),
    nearby,
    actions(basketButton(product), next, done)));

  const place = getPlace();
  if (!place) { nearby.textContent = "Set your location on Nearby to see the stores around you."; return; }
  try {
    const q = new URLSearchParams({ lat: place.lat, lon: place.lon, radius_km: place.radius });
    const data = await getJson(`/api/products/${product.item_code}/stores?${q}`);
    const stores = data.stores.filter((s) => isVisible(s.store)).slice(0, 3);
    nearby.replaceChildren(stores.length
      ? h("div", {}, `Cheapest within ${fmtRadius(place.radius)}:`, ...stores.map((s) => h("div", { class: "store-price" },
          chainDot(s.store), chainLogo(h, s.store.chain, "small"), h("span", { dir: "auto" }, storeLabel(s.store)), h("span", {}, km(s.store)), h("b", {}, price(s.price)))))
      : `No store within ${fmtRadius(place.radius)} lists it.`);
  } catch { nearby.textContent = ""; }
}

async function postJson(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).message || `The server answered ${res.status}`);
  return res.json();
}

// Stores with a precise location first, nearest first; then those placed only at their town's centre.
const byLocationThenDistance = (a, b) =>
  (a.precision === "city") - (b.precision === "city") || a.distance_km - b.distance_km;

// No basket yet: the stores around you, on the map.
async function renderStoresAround(place, results) {
  const loading = h("div", { class: "card empty" }, "Finding stores near you…");
  results.append(loading);
  let stores;
  try {
    const q = new URLSearchParams({ lat: place.lat, lon: place.lon, radius_km: place.radius });
    stores = await getJson(`/api/stores/nearby?${q}`);
  } catch (e) { loading.replaceWith(h("div", { class: "card empty" }, e.message)); return; }
  const hiddenCount = stores.filter((s) => hiddenStores().has(storeKey(s))).length;
  stores = stores.filter(isVisible);
  if (!stores.length) {
    loading.replaceWith(h("div", { class: "card empty" }, `No store we know of within ${fmtRadius(place.radius)} of ${place.label}`
      + (hiddenCount || hiddenChains().size ? " that you haven't hidden" : "") + ". Try a wider radius.", hiddenNote(hiddenCount)));
    return;
  }
  stores.sort(byLocationThenDistance);
  const approximate = stores.filter((s) => s.precision === "city").length;
  const summary = h("div", { class: "small muted" },
    `${plural(stores.length, "store", "stores")} within ${fmtRadius(place.radius)}`
    + (approximate ? ` · ${approximate} with an approximate location (≈), listed last` : "")
    + " · Add products to your basket to see where it is cheapest.", hiddenNote(hiddenCount));
  const entries = stores.map((store) => ({
    store, card: plainStoreCard(store, place),
    popup: escapeHtml(storeLabel(store)),
  }));
  showStores(place, loading, summary, entries);
}

async function renderNearby(place, basket, results) {
  const loading = h("div", { class: "card empty" }, "Pricing your basket in nearby stores…");
  results.append(loading);
  let data;
  try {
    data = await nearbyPrices(basketCodes(basket), place);
    data = { items: basket, stores: priceBasket(basket, data.stores) };
  } catch (e) { loading.replaceWith(h("div", { class: "card empty" }, e.message)); return; }

  // Every store in range, ranked; hidden ones are dropped here, keeping that order.
  const hiddenCount = data.stores.filter((s) => hiddenStores().has(storeKey(s.store))).length;
  const stores = data.stores.filter((s) => isVisible(s.store));
  if (!stores.length) {
    loading.replaceWith(h("div", { class: "card empty" }, `No store we know of within ${fmtRadius(place.radius)} of ${place.label}`
      + (data.stores.length ? " that you haven't hidden" : "") + ". Try a wider radius.", hiddenNote(hiddenCount)));
    return;
  }
  const names = Object.fromEntries(data.items.map((i) => [i.item_code, i.item_name || i.item_name_en || i.item_code]));
  const best = stores[0];
  const complete = stores.filter((s) => s.complete).length;
  // Each item at its cheapest visible store; none if some item is sold by no visible store.
  const cheapest = {};
  for (const s of stores) for (const p of s.prices) cheapest[p.item_code] = Math.min(cheapest[p.item_code] ?? Infinity, p.price);
  const unavailable = data.items.filter((i) => !(i.item_code in cheapest)).length;
  const splitTotal = unavailable ? null : Object.values(cheapest).reduce((a, b) => a + b, 0);
  const summary = h("div", { class: "small muted" },
    `${plural(stores.length, "store", "stores")} within ${fmtRadius(place.radius)} · ${complete} ${complete === 1 ? "sells" : "sell"} the whole basket`
    + (splitTotal != null ? ` · ${price(splitTotal)} if you bought each item where it is cheapest` : "")
    + (unavailable ? ` · ${unavailable} item(s) sold nowhere nearby` : ""), hiddenNote(hiddenCount));
  const entries = stores.map((s, i) => ({
    store: s.store,
    card: storeCard(s, i === 0 && s.complete, names, place),
    big: s === best && best.complete,
    faded: !s.complete,
    popup: `<b>${price(s.total)}</b> ${s.complete ? "" : `(missing ${s.missing.length})`}<br>${escapeHtml(storeLabel(s.store))}`,
  }));
  showStores(place, loading, summary, entries);
}

const MAX_CARDS = 40;

// The map and the list of store cards, linked both ways. Stores placed at the same point
// (their town's centre) share one marker that says how many they are.
async function showStores(place, loading, summary, entries) {
  const mapBox = h("div", { class: "map card" });
  const shown = entries.slice(0, MAX_CARDS);
  const more = entries.length - shown.length;
  loading.replaceWith(summary ?? "", h("div", { class: "nearby-grid" },
    h("div", { class: "map-wrap" }, mapBox),
    h("div", { class: "stack store-list" }, ...shown.map((e) => e.card),
      more > 0 ? h("div", { class: "small muted" }, `…and ${more} more on the map.`) : null)));
  const highlight = (card) => shown.forEach((e) => e.card.classList.toggle("selected", e.card === card));

  try {
    const L = await loadLeaflet();
    // A first view is needed before the radius circle can be measured (fitBounds below).
    const map = L.map(mapBox, { scrollWheelZoom: false, zoomSnap: 0.5 }).setView([place.lat, place.lon], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    const circle = L.circle([place.lat, place.lon], { radius: place.radius * 1000, color: cssColor("--accent"), weight: 1, fillOpacity: 0.04 }).addTo(map);
    L.circleMarker([place.lat, place.lon], { radius: 6, color: "#fff", weight: 2, fillColor: cssColor("--accent"), fillOpacity: 1 })
      .addTo(map).bindTooltip(place.label);

    const groups = new Map();  // "lat,lon" -> entries at exactly that point
    for (const e of entries) {
      const key = `${e.store.latitude},${e.store.longitude}`;
      groups.set(key, [...(groups.get(key) ?? []), e]);
    }
    for (const group of groups.values()) {
      const [first] = group;
      const many = group.length > 1;
      const marker = (many
        ? L.marker([first.store.latitude, first.store.longitude], {
            icon: L.divIcon({ className: "store-count", html: `<span>${group.length}</span>`, iconSize: [26, 26] }) })
        : L.circleMarker([first.store.latitude, first.store.longitude], {
            radius: first.big ? 10 : 7, color: "#fff", weight: 2,
            fillColor: chainHex(first.store.chain), fillOpacity: first.faded ? 0.45 : 1 }))
        .addTo(map)
        .bindPopup(many
          ? `<b>${group.length} stores${first.store.precision === "city" ? " — approximate location (town centre)" : ""}</b><br>`
            + group.slice(0, 12).map((e) => e.popup).join("<br>") + (group.length > 12 ? "<br>…" : "")
          : first.popup);
      for (const e of group) {
        if (!shown.includes(e)) continue;
        e.card.addEventListener("click", () => { map.setView(marker.getLatLng(), Math.max(map.getZoom(), 14)); marker.openPopup(); highlight(e.card); });
      }
      marker.on("click", () => {
        const card = group.find((e) => shown.includes(e))?.card;
        if (card) { card.scrollIntoView({ behavior: "smooth", block: "nearest" }); highlight(card); }
      });
    }
    // The box got its final size after the map was created: measure again, then frame the radius.
    setTimeout(() => { map.invalidateSize(); map.fitBounds(circle.getBounds(), { animate: false }); }, 0);
  } catch (e) { mapBox.replaceChildren(h("div", { class: "empty" }, e.message)); }
}

function plainStoreCard(store, place) {
  return h("div", { class: "card store-card", tabindex: 0 },
    h("div", { class: "store-head" },
      h("div", { class: "title store-name" }, chainDot(store), chainLogo(h, store.chain, "small"), h("span", { dir: "auto" }, storeLabel(store))),
      hideButton(store)),
    h("div", { class: "small muted" }, km(store), store.precision === "city" ? " (approximate location)" : ""));
}

function hideButton(store) {
  return h("button", { class: "small-btn hide-store", title: "Don't show this store again (undo from the summary line)",
    onclick: (e) => { e.stopPropagation(); hideStore(store); nearbyPage(); } }, "Hide");
}

function storeCard(s, isBest, names, place) {
  const items = h("ul", { class: "small basket-prices" },
    ...s.prices.map((p) => h("li", {}, h("span", { dir: "auto" }, names[p.item_code]), h("span", {}, price(p.price)))),
    ...s.missing.map((code) => h("li", { class: "muted" }, h("span", { dir: "auto" }, names[code]), h("span", {}, "not sold"))));
  return h("div", { class: `card store-card${isBest ? " best" : ""}`, tabindex: 0 },
    h("div", { class: "store-head" },
      h("div", {}, h("div", { class: "title store-name" }, chainDot(s.store), chainLogo(h, s.store.chain, "small"), h("span", { dir: "auto" }, storeLabel(s.store))),
        h("div", { class: "small muted" }, km(s.store), s.store.precision === "city" ? " (approximate location)" : "")),
      h("div", { class: "store-total" }, h("b", { class: "total" }, price(s.total)),
        h("div", {}, isBest ? h("span", { class: "pill offer" }, "cheapest") : s.complete ? null
          : h("span", { class: "pill in-process" }, `missing ${s.missing.length}`)),
        hideButton(s.store))),
    h("details", {}, h("summary", { class: "small muted" }, `${s.items_found} of ${s.items_found + s.missing.length} items`), items));
}
const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// ---------------------------------------------------------------- assistant
let conversationId = null;
let pendingQuestion = null;
const thread = h("div", { class: "chat-thread" });  // kept between page switches

function chatPage() {
  const box = h("textarea", { rows: 1, placeholder: "Ask about prices…", dir: "auto" });
  const send = h("button", { class: "primary" }, "Send");
  const ask = () => {
    const text = box.value.trim();
    if (!text || send.disabled) return;
    box.value = "";
    stream(text, send);
  };
  send.addEventListener("click", ask);
  box.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } });
  if (!thread.childElementCount) {
    thread.append(h("div", { class: "msg notice" }, "Ask anything about supermarket prices: Shufersal, Rami Levy, Victory, Yochananof, Osher Ad, Tiv Taam, Keshet Teamim, Mahsanei HaShuk, Carrefour, Super Bareket, Hatzi Hinam.",
      h("div", { class: "suggestions" }, ...SUGGESTIONS.map((s) => h("button", { onclick: () => stream(s, send) }, s)))));
  }
  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Assistant")),
      h("button", { onclick: () => { conversationId = null; thread.replaceChildren(); chatPage(); } }, "New conversation")),
    h("div", { class: "card chat-main" }, thread, h("div", { class: "chat-input" }, box, send)));
  if (pendingQuestion) { const q = pendingQuestion; pendingQuestion = null; stream(q, send); }
  box.focus();
}

async function stream(message, sendButton) {
  thread.querySelector(".msg.notice")?.remove();
  thread.append(h("div", { class: "msg user", dir: "auto" }, message));
  const answer = h("div", { class: "msg assistant thinking" }, "Thinking…");
  thread.append(answer);
  thread.scrollTop = thread.scrollHeight;
  sendButton.disabled = true;
  let text = "";
  try {
    const res = await fetch("/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id: conversationId }),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.message || `The server answered ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        const data = block.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("\n");
        if (!data) continue;
        const event = JSON.parse(data);
        if (event.conversation_id) conversationId = event.conversation_id;
        if (event.type === "text_delta") {
          text += event.delta;
          answer.classList.remove("thinking");
          answer.innerHTML = markdown(text);
        } else if (event.type === "tool_call") {
          answer.before(h("div", { class: "tool-note" }, `🔎 ${event.tool_name.replaceAll("_", " ")}`));
        } else if (event.type === "completed") {
          text = event.text || text;
          answer.classList.remove("thinking");
          answer.innerHTML = markdown(text);
        } else if (event.type === "error") {
          throw new Error(event.error?.message || "The assistant could not answer.");
        }
        thread.scrollTop = thread.scrollHeight;
      }
    }
    if (!text) answer.replaceWith(h("div", { class: "msg notice" }, "No answer came back."));
  } catch (e) {
    answer.replaceWith(h("div", { class: "msg notice" }, e.message));
    toast(e.message, true);
  } finally {
    sendButton.disabled = false;
  }
}

// ---------------------------------------------------------------- router
const ROUTES = {
  "": ["home", () => homePage(app, h, getJson, loadChains, searchFor)], overview: ["overview", overviewPage],
  compare: ["compare", comparePage], product: ["compare", productPage], basket: ["basket", basketPage], nearby: ["nearby", nearbyPage], chat: ["chat", chatPage],
  admin: ["admin", (parts) => adminPage(app, h, parts[1] === "run" ? Number(parts[2]) : null)],
};
function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  const [nav, render] = ROUTES[parts[0]] || ROUTES[""];
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
  if (nav !== "admin") stopAdmin();
  render(parts);
}
window.addEventListener("hashchange", route);
updateBasketBadge();
route();
