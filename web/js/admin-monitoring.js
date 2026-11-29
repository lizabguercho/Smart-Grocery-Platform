// Admin page, monitoring sections: the PC (scheduled tasks, logs, the "Refresh data" button),
// data health checks, and the schema with its keys, links and share of empty values.

import { schemaGraph } from "./schema-graph.js";

const fmt = new Intl.NumberFormat("en-US");
const pct = (part, whole) => whole ? `${((100 * part) / whole).toFixed(1)}%` : "—";
const when = (iso) => iso ? new Date(iso).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
function ago(iso) {
  if (!iso) return "never";
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const hours = Math.round(m / 60);
  return hours < 48 ? `${hours} h ago` : `${Math.round(hours / 24)} days ago`;
}
const stat = (h, value, label, tone) => h("div", { class: `stat${tone ? ` tone-${tone}` : ""}` }, h("b", {}, value), h("span", {}, label));

async function send(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`the server answered ${res.status}`);
  return res.json();
}

// ---------------------------------------------------------------- the PC
const TASK_LABELS = {
  "SmartGrocery-Refresh": "Daily data refresh", "SmartGrocery-Backup": "Daily backup",
  "SmartGrocery-Update": "App updates", "SmartGrocery-Requests": "Refresh button runner",
};
const REQUEST_PILLS = { pending: ["Waiting for the PC", "in-process"], started: ["Running", "in-process"],
  succeeded: ["Done", "offer"], failed: ["Failed", "rejected"], skipped: ["Skipped", ""] };

export function serverView(h, host, onRefresh) {
  const p = host.payload;
  const stale = host.reported_at && Date.now() - new Date(host.reported_at) > 40 * 60000;
  const tasks = p?.tasks || [];
  const order = Object.keys(TASK_LABELS);
  tasks.sort((a, b) => order.indexOf(a.name) - order.indexOf(b.name));
  const result = (t) => !t.last_run ? h("span", { class: "muted" }, "not run yet")
    : t.last_result === 0 ? h("span", { class: "pill offer" }, "OK")
    : t.last_result === 267009 ? h("span", { class: "pill in-process" }, "Running")
    : h("span", { class: "pill rejected", title: "Windows Task Scheduler result code" }, `Code ${t.last_result}`);
  const request = host.requests[0];
  return h("div", { class: "card" },
    h("div", { class: "row", style: "justify-content:space-between;margin-bottom:8px;gap:12px;flex-wrap:wrap" },
      h("div", {}, h("h2", { style: "margin:0" }, "Server"),
        h("div", { class: "small muted" }, p
          ? `${p.computer || "The PC"} reported ${ago(host.reported_at)}${stale ? ": it reports every 15 minutes, so the update task may not be running" : ""}`
          : "The PC hasn't reported yet: it does so every 15 minutes once its update script has the new version (git pull in C:\\SmartGrocery\\app)")),
      h("button", { class: "primary", onclick: onRefresh }, "Refresh data…")),
    request ? h("p", { class: "small", style: "margin:4px 0 10px" }, "Last button refresh: ",
      requestPill(h, request.status), ` #${request.request_id}, asked ${ago(request.requested_at)}`,
      request.finished_at ? `, ended ${when(request.finished_at)}` : "", request.note ? h("span", { class: "muted" }, ` (${request.note})`) : null) : null,
    tasks.length ? h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Scheduled task"), h("th", {}, "Next run"), h("th", {}, "Last run"),
        h("th", {}, "Result"), h("th", { class: "hide-phone" }, "State"))),
      h("tbody", {}, ...tasks.map((t) => h("tr", {},
        h("td", {}, TASK_LABELS[t.name] || t.name, h("div", { class: "small muted" }, t.name)),
        h("td", {}, when(t.next_run)),
        h("td", {}, when(t.last_run)),
        h("td", {}, result(t), t.missed_runs ? h("div", { class: "small muted" }, `${t.missed_runs} missed`) : null),
        h("td", { class: "hide-phone muted" }, t.state)))))) : p ? h("p", { class: "muted" }, "No SmartGrocery-* scheduled task is registered on the PC: run install-tasks.ps1.") : null,
    p ? h("div", { class: "stats", style: "margin-top:12px" },
      p.disk_free_gb != null ? stat(h, `${p.disk_free_gb} GB`, `free on the PC's disk · ${p.disk_used_gb} GB used`, p.disk_free_gb < 20 ? "warn" : null) : null,
      p.scripts_commit ? stat(h, p.scripts_commit.split(" ")[0], `scripts version${p.scripts_pull && p.scripts_pull !== "ok" ? ` · git pull ${p.scripts_pull}` : ""}`, p.scripts_pull === "failed" ? "warn" : null) : null) : null,
    p?.logs ? h("details", { style: "margin-top:12px" }, h("summary", { class: "muted", style: "cursor:pointer" }, "Last line of each log"),
      h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, ...Object.entries(p.logs).map(([name, line]) => h("tr", {},
        h("td", {}, h("code", {}, name)), h("td", { class: "small" }, line || h("span", { class: "muted" }, "empty")))))))) : null);
}
const requestPill = (h, status) => { const [label, cls] = REQUEST_PILLS[status] || [status, ""]; return h("span", { class: `pill ${cls}` }, label); };

// The confirmation step: what a refresh would find, then the user decides.
export async function refreshDialog(h, afterQueued) {
  const body = h("div", {}, h("p", { class: "muted" }, "Checking what's loaded…"));
  const start = h("button", { class: "primary", disabled: true }, "Start refresh");
  const cancel = h("button", { onclick: () => dialog.close() }, "Cancel");
  const dialog = h("dialog", { class: "confirm" },
    h("h2", { style: "margin-top:0" }, "Refresh the data now?"), body,
    h("div", { class: "row", style: "justify-content:flex-end;gap:8px;margin-top:16px" }, cancel, start));
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  let check;
  try { check = await send("/api/admin/refresh"); }
  catch (e) { body.replaceChildren(h("p", { style: "color:var(--red)" }, `Couldn't check: ${e.message}`)); return; }
  const day = (iso) => iso ? new Date(`${iso}T00:00:00`).toLocaleDateString([], { month: "short", day: "numeric" }) : "nothing loaded";
  body.replaceChildren(
    h("p", { style: "font-weight:600" }, check.verdict),
    h("p", { class: "small muted" }, "Same as running refresh-data.ps1 on the PC: downloads today's files from every chain, loads them and rebuilds the price comparison. About an hour; the PC starts it within a minute and you can follow it on this page."),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Chain"), h("th", {}, "Newest file loaded"))),
      h("tbody", {}, ...check.chains.map((c) => h("tr", {}, h("td", {}, c.chain),
        h("td", {}, c.up_to_date ? h("span", { class: "pill offer" }, `today (${day(c.latest_file)})`) : day(c.latest_file))))))));
  if (!check.can_start) { start.textContent = "Can't start now"; return; }
  start.disabled = false;
  start.onclick = async () => {
    start.disabled = true; start.textContent = "Queuing…";
    try {
      const outcome = await send("/api/admin/refresh", { method: "POST" });
      body.replaceChildren(h("p", { style: "font-weight:600" }, outcome.message));
      start.remove(); cancel.textContent = "Close";
      afterQueued?.();
    } catch (e) {
      body.append(h("p", { style: "color:var(--red)" }, `Couldn't queue it: ${e.message}`));
      start.disabled = false; start.textContent = "Start refresh";
    }
  };
}

// ---------------------------------------------------------------- data health
export function qualityView(h, q, onRerun) {
  const coverageTotal = q.chain_coverage.reduce((n, c) => n + c.count, 0);
  const orphansFound = q.orphans.filter((o) => o.rows);
  const tone = (n) => n ? "warn" : "ok";
  return h("div", { class: "card" },
    h("div", { class: "row", style: "justify-content:space-between;margin-bottom:8px;gap:12px;flex-wrap:wrap" },
      h("div", {}, h("h2", { style: "margin:0" }, "Data health"),
        h("div", { class: "small muted" }, `Checked ${ago(q.checked_at)} in ${q.took_seconds}s · kept 15 minutes`)),
      h("button", { onclick: onRerun }, "Check again")),
    h("h3", {}, "Product names"),
    h("div", { class: "stats" },
      stat(h, pct(q.cut_names, q.products), `names probably cut · ${fmt.format(q.cut_names)} of ${fmt.format(q.products)} products`, q.cut_names ? "warn" : "ok"),
      stat(h, pct(q.comparable_cut_names, q.comparable), `of comparable products cut · ${fmt.format(q.comparable_cut_names)} of ${fmt.format(q.comparable)}`),
      stat(h, fmt.format(q.without_name), "products without a name", q.without_name ? "warn" : "ok"),
      stat(h, pct(q.comparable - q.comparable_without_category, q.comparable), `of comparable products have a category · ${fmt.format(q.comparable_without_category)} without`),
      stat(h, pct(q.with_english_name, q.products), "products with an English name")),
    h("p", { class: "small muted" }, "A name counts as cut when it is exactly as long as the cut length of the chain it was taken from (table below). For each product the name kept is the longest uncut one any chain publishes."),
    h("div", { class: "grid cols-2", style: "margin-top:8px" },
      h("div", {}, h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Name taken from"), h("th", { class: "num" }, "Products"), h("th", { class: "num" }, "Cut"), h("th", { class: "num" }, "Cut length"))),
        h("tbody", {}, ...q.name_sources.map((s) => h("tr", {}, h("td", {}, s.chain),
          h("td", { class: "num" }, fmt.format(s.products)),
          h("td", { class: "num" }, s.cap ? `${fmt.format(s.cut)} (${pct(s.cut, s.products)})` : "—"),
          h("td", { class: "num muted" }, s.cap ?? "none"))))))),
      h("div", {}, h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "How the name was chosen"), h("th", { class: "num" }, "Products"))),
        h("tbody", {}, ...q.name_matches.map((m) => h("tr", {}, h("td", {}, MATCH_LABELS[m.label] || m.label),
          h("td", { class: "num" }, `${fmt.format(m.count)} (${pct(m.count, q.products)})`)))))))),
    h("h3", {}, "Prices"),
    h("div", { class: "stats" },
      stat(h, fmt.format(q.zero_or_negative_prices), "current prices at 0 or below", tone(q.zero_or_negative_prices)),
      stat(h, fmt.format(q.current_prices_without_price), "current prices without a price", tone(q.current_prices_without_price)),
      stat(h, fmt.format(q.prices_above_5000), "current prices above ₪5,000"),
      stat(h, fmt.format(q.stores_without_prices), "stores with no current price")),
    h("p", { class: "small muted", style: "margin-bottom:4px" }, "In how many chains each product has a current price:"),
    h("div", { class: "coverage" }, ...q.chain_coverage.map((c) => h("div", { class: "coverage-row" },
      h("span", {}, `${c.label} chain${c.label === "1" ? "" : "s"}`),
      h("div", { class: "progress" }, h("i", { style: `width:${(100 * c.count / Math.max(coverageTotal, 1)).toFixed(1)}%` })),
      h("span", { class: "num" }, `${fmt.format(c.count)} · ${pct(c.count, coverageTotal)}`)))),
    h("h3", {}, "Keys that point nowhere"),
    h("p", { class: "small muted" }, "Links the database doesn't enforce (no foreign key): rows whose key has no match in the table it refers to. Declared foreign keys can't break, so they aren't checked."),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Rows of"), h("th", {}, "Key"), h("th", {}, "Missing from"), h("th", { class: "num" }, "Rows"))),
      h("tbody", {}, ...q.orphans.map((o) => h("tr", {}, h("td", {}, h("code", {}, o.table)), h("td", { class: "small" }, o.columns.join(", ")),
        h("td", {}, h("code", {}, o.references_table)),
        h("td", { class: "num" }, o.rows == null ? h("span", { class: "muted", title: o.error || "" }, "timed out")
          : o.rows ? h("span", { class: "pill in-process" }, fmt.format(o.rows)) : h("span", { class: "pill offer" }, "0"))))))),
    orphansFound.length ? null : h("p", { class: "small muted" }, "Every key matched."),
    q.sparse_columns.length ? h("details", { style: "margin-top:12px" },
      h("summary", { class: "muted", style: "cursor:pointer" }, `Mostly empty columns (${q.sparse_columns.length} at ${50}% empty or more)`),
      h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, ...q.sparse_columns.map((c) => h("tr", {},
        h("td", {}, h("code", {}, `${c.table}.${c.column}`)), h("td", { class: "num" }, `${c.null_percent}% empty`))))))) : null);
}
const MATCH_LABELS = {
  single: "Only one chain sells it", identical: "Every chain writes the same name",
  prefix: "One chain's name continues another's (cut name replaced)", conflict: "Chains write different names (longest uncut kept)",
};

// ---------------------------------------------------------------- schema
// Returns the card; card.setStats(quality) adds the join figures to the graph's hover once the data checks are in.
export function schemaView(h, schema) {
  const links = schema.links;
  const graph = schemaGraph(h, schema, (name) => {
    const details = document.getElementById(`schema-${name}`);
    if (details) { details.open = true; details.scrollIntoView({ behavior: "smooth", block: "start" }); }
  });
  const nulls = (c) => {
    if (c.null_percent == null) return h("span", { class: "muted small" }, c.not_null ? "never empty" : "no statistics");
    const level = c.null_percent >= 50 ? "high" : c.null_percent > 0 ? "some" : "none";
    return h("div", { class: "nullbar", title: `${c.null_percent}% of rows empty (PostgreSQL statistics)` },
      h("div", { class: `progress ${level}` }, h("i", { style: `width:${c.null_percent}%` })), h("span", { class: "small" }, `${c.null_percent}%`));
  };
  const badge = (k) => h("span", { class: `key key-${k.toLowerCase()}`, title: KEY_TITLES[k.toUpperCase()] }, k);
  const tables = schema.tables.filter((t) => t.kind === "table");
  const views = schema.tables.filter((t) => t.kind !== "table");
  const tableCard = (t) => {
    const out = links.filter((l) => l.table === t.name), inbound = links.filter((l) => l.references_table === t.name);
    return h("details", { class: "schema-table", id: `schema-${t.name}` },
      h("summary", {}, h("code", {}, t.name), h("span", { class: "muted small" },
        ` ${t.kind === "table" ? "" : `${t.kind} · `}~${fmt.format(t.estimated_rows)} rows · ${t.columns.length} columns`
        + (t.primary_key.length ? ` · key (${t.primary_key.join(", ")})` : ""))),
      out.length || inbound.length ? h("p", { class: "small", style: "margin:6px 0" },
        out.map((l) => h("span", { class: "link-chip" }, `→ ${l.references_table} (${l.columns.join(", ")})${l.declared ? "" : " by name"}`)),
        inbound.map((l) => h("span", { class: "link-chip muted" }, `← ${l.table}`))) : null,
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Column"), h("th", {}, "Type"), h("th", {}, "Keys"), h("th", {}, "Empty"), h("th", { class: "num hide-phone" }, "Distinct"))),
        h("tbody", {}, ...t.columns.map((c) => h("tr", {},
          h("td", {}, h("code", {}, c.name)), h("td", { class: "small muted" }, c.type),
          h("td", {}, ...c.keys.map(badge)), h("td", {}, nulls(c)),
          h("td", { class: "num hide-phone small" }, c.distinct == null ? "—" : `~${fmt.format(c.distinct)}`)))))));
  };
  const card = h("div", { class: "card" },
    h("h2", { style: "margin-top:0" }, "Schema"),
    h("p", { class: "small muted", style: "margin-top:-4px" },
      `${tables.length} tables and ${views.length} views in the "${schema.schema_name}" schema. `
      + "Empty shares and distinct counts are PostgreSQL's statistics from its last ANALYZE (estimates; instant even on millions of rows). "
      + "PK = primary key, FK = foreign key the database enforces, link = column joined to another table by name only."),
    h("h3", {}, "How the tables connect"),
    h("p", { class: "small muted", style: "margin-top:-4px" },
      "Solid arrow: foreign key the database enforces. Dashed: joined by column name only. "
      + "Hover a table or an arrow for its figures (how many rows join, how many point nowhere); click a table for its columns."),
    graph.element,
    h("details", { style: "margin-top:8px" }, h("summary", { class: "muted", style: "cursor:pointer" }, "The same links as a list"),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Table"), h("th", {}, "Refers to (key)"))),
      h("tbody", {}, ...[...new Set(links.map((l) => l.table))].sort().map((name) => h("tr", {}, h("td", {}, h("code", {}, name)),
        h("td", {}, ...links.filter((l) => l.table === name).map((l) => h("span", {
          class: `link-chip${l.declared ? " declared" : ""}`, title: l.declared ? "Foreign key: the database enforces it" : "Joined by column name only: not enforced",
        }, `${l.references_table} (${l.columns.join(", ")})`)))))))),
    h("p", { class: "small muted" }, h("span", { class: "link-chip declared" }, "enforced foreign key"), h("span", { class: "link-chip" }, "by column name only"))),
    h("h3", {}, "Tables"), ...tables.map(tableCard),
    views.length ? h("h3", {}, "Views") : null, ...views.map(tableCard));
  card.setStats = graph.setStats;
  return card;
}
const KEY_TITLES = { PK: "Primary key", FK: "Foreign key (enforced)", UQ: "Unique", LINK: "Joined to another table by name, not enforced" };
