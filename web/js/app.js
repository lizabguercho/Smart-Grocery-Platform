// Smart Grocery web app: three pages behind hash routes, plain ES modules, no build step (like Ezri).
//   #/         Overview: database size, which chain is cheapest, when prices were loaded
//   #/compare  Search a product, see its price in each chain
//   #/chat     The assistant (the chat service's /chat/stream)
//   #/admin    Database health and data refreshes, live (admin.js)

import { adminPage, stopAdmin } from "./admin.js";

const app = document.getElementById("app");
const CHAINS = [
  { key: "shufersal_price", name: "Shufersal", color: "var(--shufersal)" },
  { key: "rami_levy_price", name: "Rami Levy", color: "var(--rami-levy)" },
  { key: "victory_price", name: "Victory", color: "var(--victory)" },
];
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
    h("div", { class: "sub muted" }, "Shufersal, Rami Levy and Victory, from their official price files"))),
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
  const wins = o.cheapest
    ? h("div", { class: "wins" },
        ...[["Shufersal", o.cheapest.shufersal, "var(--shufersal)"], ["Rami Levy", o.cheapest.rami_levy, "var(--rami-levy)"],
          ["Victory", o.cheapest.victory, "var(--victory)"], ["Tied", o.cheapest.tied, "var(--muted)"]].map(([name, n, color]) =>
          h("div", { class: "win" }, h("span", {}, name),
            h("div", { class: "bar" }, h("i", { style: `width:${pct(n, o.cheapest.products)}%;background:${color}` })),
            h("span", { class: "pct" }, `${pct(n, o.cheapest.products)}%`))),
        h("div", { class: "small muted" }, `Among the ${fmt.format(o.cheapest.products)} products all three chains sell (median store price per chain).`))
    : h("div", { class: "muted" }, "Not enough products sold by all three chains yet.");
  app.lastChild.replaceWith(h("div", { class: "stack" },
    h("div", { class: "small muted" }, loaded),
    h("div", { class: "stats" }, stat(o.products, "products"), stat(o.comparable_products, "sold by 2+ chains"),
      stat(o.products_in_all_three_chains, "sold by all three"), stat(o.stores, "stores")),
    h("div", { class: "grid cols-2" },
      h("div", { class: "card" }, h("h2", {}, "Who is cheapest?"), wins),
      h("div", { class: "card" }, h("h2", {}, "Ask about prices"),
        h("p", { class: "muted" }, "The assistant answers from the same database, and shows its sources."),
        h("div", { class: "suggestions", style: "justify-content:flex-start" },
          ...SUGGESTIONS.map((s) => h("button", { onclick: () => { pendingQuestion = s; location.hash = "#/chat"; } }, s)))))));
}

// ---------------------------------------------------------------- compare
let lastSearch = "";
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
      const rows = await getJson(`/api/products?q=${encodeURIComponent(q)}`);
      results.replaceChildren(rows.length ? priceTable(rows) : h("div", { class: "card empty" }, `No product matches “${q}”.`));
    } catch (e) { results.replaceChildren(h("div", { class: "card empty" }, e.message)); }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 300); });
  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Compare prices"),
      h("div", { class: "sub muted" }, "Median store price in each chain. ✓ marks the cheapest."))),
    h("div", { class: "search-bar" }, h("span", { "aria-hidden": "true" }, "🔎"), input), results);
  if (lastSearch) run(); else results.replaceChildren(h("div", { class: "card empty" }, "Try “חלב”, “Coca Cola” or a barcode."));
  input.focus();
}
function priceTable(rows) {
  return h("div", { class: "card table-wrap", style: "padding:0" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Product"), ...CHAINS.map((c) => h("th", { class: "num" }, c.name)))),
    h("tbody", {}, ...rows.map((r) => h("tr", {},
      h("td", {}, h("div", { class: "title", dir: "auto" }, r.item_name || r.item_code),
        h("div", { class: "small muted", dir: "auto" }, [r.item_name_en, r.manufacture_name].filter(Boolean).join(" · ")),
        r.best_price == null ? h("span", { class: "pill" }, "one chain only") : null,
        h("div", { class: "small muted hide-phone" }, r.item_code)),
      ...CHAINS.map((c) => {
        const v = r[c.key];
        const cls = v == null ? "num none" : v === r.best_price ? "num best" : "num";
        return h("td", { class: cls }, price(v));
      }))))));
}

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
    thread.append(h("div", { class: "msg notice" }, "Ask anything about prices in Shufersal, Rami Levy and Victory.",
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
  "": ["overview", overviewPage], compare: ["compare", comparePage], chat: ["chat", chatPage],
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
route();
