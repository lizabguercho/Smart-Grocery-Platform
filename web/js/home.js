// Home page (#/): what the app is, why it exists, what you can do with it. All its text is in the constants below.

import { drawing } from "./art.js";

const HERO = {
  title: "Same tomato, better price",
  hebrew: "אותה עגבנייה, מחיר טוב יותר",
  lead: "Compare prices in eleven Israeli supermarket chains.",
};
// The wall of tiles next to the headline: foods (they search for `query`, or else the Hebrew name) and painted tiles.
// Phones show the first six.
const TILES = [
  { art: "tomato", hebrew: "עגבנייה", latin: "agvaniya", english: "tomato", query: "עגבניה" },
  { art: "tileFlower" },
  { art: "sabra", hebrew: "סברס", latin: "sabres", english: "prickly pear" },
  { art: "tileDiamond" },
  { art: "challah", hebrew: "חלה", latin: "challah", english: "Shabbat bread" },
  { art: "watermelon", hebrew: "אבטיח", latin: "avatiach", english: "watermelon" },
  { art: "olives", hebrew: "זיתים", latin: "zeitim", english: "olives" },
  { art: "tileFlower" },
  { art: "falafel", hebrew: "פלאפל", latin: "falafel", english: "in a pita" },
  { art: "eggplant", hebrew: "חציל", latin: "chatzil", english: "eggplant" },
  { art: "tileDiamond" },
  { art: "coffee", hebrew: "קפה", latin: "kafe", english: "coffee" },
];
const WHY = [
  "The same product, with the same barcode, often costs a different amount in each supermarket. Checking every chain by hand takes too long, so most people never know what they could have saved.",
  "Israeli law requires the large chains to publish their prices, but as big technical files that are hard for shoppers to use. This app turns those files into simple answers.",
  "“Which supermarket is cheapest?” has no single answer. It depends on what you buy and where you live, so the app compares your basket in the stores near you.",
];
const FEATURES = [
  { art: "tomato", title: "Compare prices", text: "Search a product in Hebrew or English, or scan its barcode, and see its price in each chain.", href: "#/compare", action: "Search a product" },
  { art: "olives", title: "Find the cheapest store nearby", text: "Build a basket and see what it costs in the stores around you, ranked and on a map.", href: "#/nearby", action: "See stores near you" },
  { art: "coffee", title: "Ask the assistant", text: "Ask in Hebrew or English, such as “Where is 3% milk cheapest?”. Answers come from the same price data.", href: "#/chat", action: "Ask a question" },
  { art: "watermelon", title: "See the big picture", text: "Check how often each chain has the lowest price, and how many products are compared.", href: "#/overview", action: "Open the overview" },
];
// Our own icons (initials in the chain's colour from styles.css), not the chains' logos, which are their trademarks.
const CHAIN_INITIALS = {
  shufersal: "SH", rami_levy: "RL", victory: "VI", yochananof: "YO", osher_ad: "OA", tiv_taam: "TT",
  keshet_teamim: "KT", mahsanei_hashuk: "MH", carrefour: "CA", super_bareket: "SB", hatzi_hinam: "HH",
};
const STEPS = [
  ["Collect", "The app downloads the official price files of all eleven chains."],
  ["Match", "It matches products by exact barcode, so the same item is compared in every chain."],
  ["Compare", "It takes the middle (median) store price in each chain, so one unusual branch doesn't decide the result."],
];
const GOOD_TO_KNOW = [
  "Prices are a snapshot from the latest files, so the price at the till can differ.",
  "Promotions and club discounts are not included yet.",
  "A missing price means the product wasn't in that chain's file. It may still be on the shelf.",
];

/** Draws the page at once; the live numbers follow, and are left out when the database can't be reached. */
export async function homePage(app, h, getJson, loadChains, search) {
  const input = h("input", { type: "search", placeholder: "Search milk, חומוס, challah…", "aria-label": "Search a product or barcode", dir: "auto" });
  const tile = (t) => t.hebrew
    ? h("button", { class: "tile", title: `Compare prices: ${t.english}`, onclick: () => search(t.query ?? t.hebrew) }, drawing(t.art),
        h("b", { lang: "he", dir: "rtl" }, t.hebrew), h("span", {}, `${t.latin} · ${t.english}`))
    : h("div", { class: "tile painted" }, drawing(t.art));
  const supermarkets = h("section", { hidden: true });
  const numbers = h("div", { "aria-live": "polite" });
  app.replaceChildren(h("div", { class: "home" },
    h("section", { class: "home-wall" },
      h("div", { class: "home-hero" },
        h("h1", {}, HERO.title),
        h("p", { class: "home-hebrew", lang: "he", dir: "rtl" }, HERO.hebrew),
        h("p", {}, HERO.lead),
        h("form", { class: "home-search", onsubmit: (e) => { e.preventDefault(); search(input.value.trim()); } }, input, h("button", {}, "Compare"))),
      ...TILES.map(tile)),
    numbers,
    supermarkets,
    h("section", {}, h("h2", {}, "Why this app exists"), h("div", { class: "home-why" }, ...WHY.map((text) => h("p", {}, text)))),
    h("section", {}, h("h2", {}, "What you can do"),
      h("div", { class: "home-features" }, ...FEATURES.map((f) => h("a", { class: "card home-feature", href: f.href },
        drawing(f.art),
        h("h3", {}, f.title), h("p", { class: "muted" }, f.text), h("span", { class: "home-action" }, `${f.action} →`))))),
    h("section", {}, h("h2", {}, "How it works"),
      h("ol", { class: "home-steps" }, ...STEPS.map(([title, text]) => h("li", {}, h("b", {}, title), h("span", { class: "muted" }, text))))),
    h("section", {}, h("h2", {}, "Good to know"), h("ul", { class: "home-notes muted" }, ...GOOD_TO_KNOW.map((text) => h("li", {}, text))))));
  window.scrollTo(0, 0);

  const [overview, chains] = await Promise.all([getJson("/api/overview").catch(() => null), loadChains().catch(() => [])]);
  if (chains.length) {
    supermarkets.append(h("h2", {}, "Supermarkets we compare"), h("ul", { class: "home-chains" }, ...chains.map((c) =>
      h("li", { style: `--chain: var(--${c.slug.replaceAll("_", "-")}, var(--muted))` },
        h("span", { class: "chain-icon", "aria-hidden": "true" }, CHAIN_INITIALS[c.slug] ?? c.name.slice(0, 2).toUpperCase()), c.name))));
    supermarkets.hidden = false;
  }
  if (!overview?.products) return;
  const stat = (n, label) => h("div", { class: "stat" }, h("b", {}, n.toLocaleString("en-US")), h("span", {}, label));
  numbers.append(h("div", { class: "stats" }, stat(overview.stores, "stores"),
    stat(overview.products, "products"), stat(overview.comparable_products, "products to compare (2+ chains)")));
  if (overview.latest_extraction_date) {
    numbers.append(h("div", { class: "small muted home-date" }, `Latest prices: ${overview.latest_extraction_date}`));
  }
}
