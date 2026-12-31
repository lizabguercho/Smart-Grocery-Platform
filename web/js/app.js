// Smart Grocery web app: pages behind hash routes, plain ES modules, no build step (like Ezri).
//   #/         Home: what the app does and why (home.js)
//   #/overview Overview: database size, how often each chain is cheapest, when prices were loaded
//   #/compare  Search a product (or scan its barcode), see its price in each chain, add it to the basket
//   #/nearby   The basket priced in every store around you, ranked, on a map
//   #/chat     The assistant (the chat service's /chat/stream)
//   #/admin    Database health and data refreshes, live (admin.js)

import { adminPage, stopAdmin } from "./admin.js";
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
function searchFor(text) { lastSearch = text; location.hash = "#/compare"; }
function comparePage() {
  const results = h("div", {});
  const input = h("input", { type: "search", placeholder: "Search a product, in Hebrew or English, or a barcode", value: lastSearch, dir: "auto", autofocus: true });
  let timer;
  const run = async () => {
    const q = input.value.trim();
    lastSearch = q;
    if (q.length < 2) { results.replaceChildren(h("div", { class: "card empty" }, "Type at least 2 letters.")); return; }
    results.replaceChildren(h("div", { class: "card empty" }, "Searching…"));
    try {
      const [rows, chains] = await Promise.all([getJson(`/api/products?q=${encodeURIComponent(q)}`), loadChains()]);
      results.replaceChildren(rows.length ? priceTable(rows, chains) : h("div", { class: "card empty" }, `No product matches “${q}”.`));
    } catch (e) { results.replaceChildren(h("div", { class: "card empty" }, e.message)); }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 300); });
  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Compare prices"),
      h("div", { class: "sub muted" }, "Median store price in each chain. ✓ marks the cheapest. Add products to your basket, then see ",
        h("a", { href: "#/nearby" }, "where it is cheapest near you"), "."))),
    h("div", { class: "search-bar" }, h("span", { "aria-hidden": "true" }, "🔎"), input, scanButton()), results);
  if (lastSearch) run(); else results.replaceChildren(h("div", { class: "card empty" }, "Try “חלב”, “Coca Cola” or a barcode."));
  input.focus();
}
// One column per chain that prices at least one of the results, in display order.
function priceTable(rows, chains) {
  const priced = new Set(rows.flatMap((r) => r.prices.map((p) => p.chain)));
  const columns = chains.filter((c) => priced.has(c.slug));
  const body = h("tbody", {});
  for (const r of rows) {
    const byChain = Object.fromEntries(r.prices.map((p) => [p.chain, p.price]));
    const nearbyRow = h("tr", { class: "nearby-row", hidden: true }, h("td", { colspan: columns.length + 1 }));
    const nearbyButton = h("button", { class: "small-btn", onclick: () => toggleProductNearby(r, nearbyRow) }, "📍 Nearby");
    body.append(h("tr", {},
      h("td", {}, h("div", { class: "title", dir: "auto" }, r.item_name || r.item_code),
        h("div", { class: "small muted", dir: "auto" }, [r.item_name_en, r.manufacture_name].filter(Boolean).join(" · ")),
        r.best_price == null ? h("span", { class: "pill" }, "one chain only") : null,
        h("div", { class: "small muted hide-phone" }, r.item_code),
        h("div", { class: "row", style: "margin-top:6px" }, basketButton(r), nearbyButton)),
      ...columns.map((c) => {
        const v = byChain[c.slug];
        const cls = v == null ? "num none" : v === r.best_price ? "num best" : "num";
        return h("td", { class: cls }, price(v));
      })), nearbyRow);
  }
  return h("div", { class: "card table-wrap", style: "padding:0" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Product"), ...columns.map((c) => h("th", { class: "num" }, chainLogo(h, c.slug), h("div", {}, c.name))))), body));
}

// One product's price in each store around you (needs a location, set on the Nearby page).
async function toggleProductNearby(product, row) {
  if (!row.hidden) { row.hidden = true; return; }
  row.hidden = false;
  const cell = row.firstChild;
  const place = getPlace();
  if (!place) {
    cell.replaceChildren(h("div", { class: "small muted" }, "Set your location on the ",
      h("a", { href: "#/nearby" }, "Nearby"), " page first."));
    return;
  }
  cell.replaceChildren(h("div", { class: "small muted" }, "Loading…"));
  try {
    const q = new URLSearchParams({ lat: place.lat, lon: place.lon, radius_km: place.radius });
    const data = await getJson(`/api/products/${product.item_code}/stores?${q}`);
    data.stores = data.stores.filter((s) => isVisible(s.store));
    cell.replaceChildren(data.stores.length
      ? h("div", { class: "store-prices" }, h("div", { class: "small muted" },
          `${plural(data.stores.length, "store", "stores")} within ${fmtRadius(place.radius)} of ${place.label}, cheapest first`),
        ...data.stores.slice(0, 12).map((s, i) => h("div", { class: "store-price" },
          chainDot(s.store), chainLogo(h, s.store.chain, "small"), h("span", { dir: "auto" }, storeLabel(s.store)),
          h("span", { class: "muted small" }, km(s.store)),
          h("b", { class: i === 0 ? "best-text" : "" }, price(s.price)))))
      : h("div", { class: "small muted" }, `No store within ${fmtRadius(place.radius)} of ${place.label} lists this product.`));
  } catch (e) { cell.replaceChildren(h("div", { class: "small muted" }, e.message)); }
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
const inBasket = (code) => getBasket().some((i) => i.item_code === code);
function basketButton(product) {
  const button = h("button", { class: "small-btn" });
  const paint = () => { button.textContent = inBasket(product.item_code) ? "✓ In basket" : "+ Basket"; };
  button.addEventListener("click", () => {
    const items = getBasket();
    if (inBasket(product.item_code)) setBasket(items.filter((i) => i.item_code !== product.item_code));
    else setBasket([...items, { item_code: product.item_code, item_name: product.item_name, item_name_en: product.item_name_en }]);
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
const km = (s) => `${s.distance_km < 1 ? `${Math.round(s.distance_km * 1000 / 10) * 10} m` : `${Math.round(s.distance_km * 10) / 10} km`}${s.precision === "city" ? " ≈" : ""}`;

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
function nearbyPage() {
  const place = getPlace();
  const radius = place?.radius ?? pendingRadius;
  const status = h("span", { class: "small muted" }, place ? `Around ${place.label}` : "Where are you shopping?");
  const locate = h("button", { class: "primary", onclick: useMyLocation }, "📍 Use my location");
  const city = h("select", { "aria-label": "Or pick a city", onchange: () => {
    const [label, lat, lon] = CITIES[Number(city.value)];
    choose({ label, lat, lon });
  } }, h("option", { value: "" }, "…or pick a city"), ...CITIES.map(([label], i) => h("option", { value: i }, label)));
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

  function choose({ label, lat, lon }) {
    setPlace({ label, lat, lon, radius: getPlace()?.radius ?? radius });
    nearbyPage();
  }
  function useMyLocation() {
    if (!navigator.geolocation) { toast("This browser cannot share its location: pick a city.", true); return; }
    locate.disabled = true;
    status.textContent = "Finding you…";
    navigator.geolocation.getCurrentPosition(
      (pos) => choose({ label: "your location", lat: pos.coords.latitude, lon: pos.coords.longitude }),
      (err) => { locate.disabled = false; status.textContent = "Location not available: pick a city."; toast(err.message, true); },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  }

  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Nearby"),
      h("div", { class: "sub muted" }, "Your basket priced in every store within range. Cheapest complete basket first."))),
    h("div", { class: "card stack" }, h("div", { class: "row" }, locate, city, status), chips, chainFilter),
    results);

  const basket = getBasket();
  results.append(basketCard(basket));
  if (!place) return;
  if (!basket.length) { renderStoresAround(place, results); return; }
  renderNearby(place, basket, results);
}

function basketCard(basket) {
  return h("div", { class: "card" },
    h("div", { class: "row", style: "justify-content:space-between" }, h("h2", { style: "margin:0" }, `Basket (${basket.length})`),
      h("div", { class: "row" }, scanButton(),
        basket.length ? h("button", { onclick: () => { setBasket([]); nearbyPage(); } }, "Empty") : null)),
    basket.length
      ? h("ul", { class: "basket-list" }, ...basket.map((item) => h("li", {},
          h("span", { dir: "auto" }, item.item_name || item.item_code,
            item.item_name_en ? h("span", { class: "muted small" }, ` · ${item.item_name_en}`) : null),
          h("button", { class: "small-btn", "aria-label": "Remove", onclick: () => {
            setBasket(getBasket().filter((i) => i.item_code !== item.item_code)); nearbyPage();
          } }, "✕"))))
      : h("p", { class: "muted" }, "Scan a barcode, or search products on ", h("a", { href: "#/compare" }, "Compare prices"),
          " and tap “+ Basket”."));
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
    h("div", { class: "title", dir: "auto" }, product.item_name || product.item_code),
    h("div", { class: "small muted", dir: "auto" }, [product.item_name_en, product.manufacture_name].filter(Boolean).join(" · ")),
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
    data = await postJson("/api/basket/nearby",
      { item_codes: basket.map((i) => i.item_code), latitude: place.lat, longitude: place.lon, radius_km: place.radius });
  } catch (e) { loading.replaceWith(h("div", { class: "card empty" }, e.message)); return; }

  // The server ranks every store in range; hidden ones are dropped here, keeping that order.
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
  loading.replaceWith(summary, h("div", { class: "nearby-grid" },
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
  compare: ["compare", comparePage], nearby: ["nearby", nearbyPage], chat: ["chat", chatPage],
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
