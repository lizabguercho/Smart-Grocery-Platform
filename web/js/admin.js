// Admin page: database health, data refresh progress (ETA, live curve), batch log, past runs,
// and (admin-monitoring.js) the PC's scheduled tasks, the "Refresh data" button, data health and the schema.
// Polls every 5 s while a refresh runs, every 10 s otherwise; stops when you leave the page.

import { qualityView, refreshDialog, schemaView, serverView } from "./admin-monitoring.js";

const fmt = new Intl.NumberFormat("en-US");
const SVG = "http://www.w3.org/2000/svg";
let timer = null;
const DATA_EVERY_MS = 60000;   // the breakdown scans the price history: once a minute is plenty

export function stopAdmin() { clearTimeout(timer); timer = null; }

export async function adminPage(app, h, runId = null) {
  stopAdmin();
  const health = h("div", {}, h("div", { class: "card empty" }, "Loading…"));
  const refresh = h("div", {});
  const runs = h("div", {});
  const data = h("div", {});
  const server = h("div", {});
  const quality = h("div", {}, h("div", { class: "card empty" }, "Checking the data…"));
  const schema = h("div", {});
  let dataAt = 0;
  app.replaceChildren(
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Admin"),
      h("div", { class: "sub muted" }, "Database health and data refreshes, live")),
      runId ? h("a", { href: "#/admin" }, "← Latest refresh") : null),
    h("div", { class: "stack" }, refresh, server, data, quality, health, schema, runs));

  let lastQuality = null, schemaCard = null;   // the schema graph's hover uses the checks' join figures
  const loadQuality = (fresh = false) => {
    if (fresh) quality.replaceChildren(h("div", { class: "card empty" }, "Checking the data… (up to a minute)"));
    get(`/api/admin/quality${fresh ? "?fresh=true" : ""}`)
      .then((q) => { lastQuality = q; schemaCard?.setStats(q); quality.replaceChildren(qualityView(h, q, () => loadQuality(true))); })
      .catch((e) => quality.replaceChildren(h("div", { class: "card empty" }, `The data checks failed: ${e.message}`)));
  };
  loadQuality();
  get("/api/admin/schema").then((s) => {
    schemaCard = schemaView(h, s);
    if (lastQuality) schemaCard.setStats(lastQuality);
    schema.replaceChildren(schemaCard);
  }).catch(() => {});
  const showServer = () => get("/api/admin/host")
    .then((host) => server.replaceChildren(serverView(h, host, () => refreshDialog(h, showServer))))
    .catch(() => {});

  const tick = async () => {
    if (!document.body.contains(refresh)) return stopAdmin();   // left the page
    let running = false;
    try {
      const [db, run, past] = await Promise.all([
        get("/api/admin/database"),
        get(runId ? `/api/admin/runs/${runId}` : "/api/admin/runs/latest"),
        get("/api/admin/runs?limit=15"),
      ]);
      health.replaceChildren(healthView(h, db));
      refresh.replaceChildren(run ? runView(h, run) : h("div", { class: "card empty" }, "No data refresh has run yet."));
      runs.replaceChildren(runsView(h, past));
      running = run?.status === "running";
      showServer();
      if (Date.now() - dataAt > DATA_EVERY_MS) {
        dataAt = Date.now();
        get("/api/admin/data").then((d) => data.replaceChildren(dataView(h, d))).catch(() => { dataAt = 0; });
      }
    } catch (e) {
      health.replaceChildren(h("div", { class: "card empty" }, `Can't reach the database: ${e.message}`));
    }
    timer = setTimeout(tick, running ? 5000 : 10000);
  };
  tick();
}

async function get(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`the server answered ${res.status}`);
  return res.json();
}

// ---------------------------------------------------------------- formatting
const bytes = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.round(n / 1e3)} kB`;
function duration(seconds) {
  if (seconds == null) return "—";
  const s = Math.round(seconds);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}
const since = (iso, until) => ((until ? new Date(until) : new Date()) - new Date(iso)) / 1000;
const time = (iso) => iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—";
const when = (iso) => iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
const STATUS = { running: ["Running", "in-process"], loading: ["Loading", "in-process"], extracting: ["Downloading", "in-process"],
  succeeded: ["Done", "offer"], failed: ["Failed", "rejected"] };
const pill = (h, status) => { const [label, cls] = STATUS[status] || [status, ""]; return h("span", { class: `pill ${cls}` }, label); };

// ---------------------------------------------------------------- database health
function healthView(h, db) {
  const stat = (value, label) => h("div", { class: "stat" }, h("b", {}, value), h("span", {}, label));
  const conn = `${db.connections} / ${db.max_connections}`;
  return h("div", { class: "card" },
    h("div", { class: "row", style: "justify-content:space-between;margin-bottom:12px" },
      h("h2", { style: "margin:0" }, "Database"),
      h("span", { class: "pill offer" }, "● Healthy"),
    ),
    h("div", { class: "stats" },
      stat(bytes(db.size_bytes), "on disk"),
      stat(fmt.format(db.tables.reduce((n, t) => n + t.rows, 0)), "rows in all tables"),
      stat(duration(since(db.started_at)), `up · PostgreSQL ${db.version}`),
      stat(conn, `connections · ${db.active_queries} active`),
      stat(db.cache_hit_percent == null ? "—" : `${db.cache_hit_percent}%`, "reads served from memory"),
      stat(duration(db.longest_query_seconds), "longest running query")),
    h("details", { style: "margin-top:14px" }, h("summary", { class: "muted", style: "cursor:pointer" }, `Tables (${db.tables.length})`),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Table"), h("th", { class: "num" }, "Rows"), h("th", { class: "num" }, "Size"),
          h("th", { class: "num" }, "Inserted"), h("th", { class: "num" }, "Updated"), h("th", { class: "hide-phone" }, "Statistics updated"))),
        h("tbody", {}, ...db.tables.map((t) => h("tr", {},
          h("td", {}, h("code", {}, t.name)), h("td", { class: "num" }, fmt.format(t.rows)), h("td", { class: "num" }, bytes(t.size_bytes)),
          h("td", { class: "num" }, fmt.format(t.inserted)), h("td", { class: "num" }, fmt.format(t.updated)),
          h("td", { class: "hide-phone muted" }, when(t.last_analyzed)))))))));
}

// ---------------------------------------------------------------- what the rows are
function dataView(h, d) {
  const stat = (value, label) => h("div", { class: "stat" }, h("b", {}, value), h("span", {}, label));
  const sum = (key) => d.chains.reduce((n, c) => n + c[key], 0);
  const current = sum("current_prices"), stores = sum("stores_with_prices");
  const perStore = stores ? Math.round(current / stores) : 0;
  const day = (iso) => iso ? new Date(`${iso}T00:00:00`).toLocaleDateString([], { month: "short", day: "numeric" }) : "—";
  return h("div", { class: "card" },
    h("h2", { style: "margin-top:0" }, "What's in the database"),
    h("p", { class: "muted small", style: "margin-top:-4px" },
      `A price row is one product's price in one store. ${fmt.format(current)} current prices = `
      + `${fmt.format(stores)} stores × about ${fmt.format(perStore)} products each. `
      + "A new row is added only when a price changes."),
    h("div", { class: "stats" },
      stat(fmt.format(d.products), "products (barcodes)"),
      stat(fmt.format(d.comparable_products), "comparable: in 2+ chains"),
      stat(fmt.format(d.in_three_or_more_chains), "in 3+ chains"),
      stat(fmt.format(d.stores_without_location), "stores without a location (not in Nearby)"),
      stat(fmt.format(current), "current prices"),
      stat(fmt.format(sum("price_changes")), `price changes recorded · ${fmt.format(sum("price_changes_7_days"))} in 7 days`)),
    h("div", { class: "table-wrap", style: "margin-top:14px" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Chain"), h("th", { class: "num" }, "Stores"), h("th", { class: "num" }, "Products"),
        h("th", { class: "num" }, "Current prices"), h("th", { class: "num hide-phone" }, "Per store"),
        h("th", { class: "num" }, "Price changes"), h("th", { class: "num hide-phone" }, "Last 7 days"),
        h("th", { class: "hide-phone" }, "Since"), h("th", { class: "hide-phone" }, "Latest file"))),
      h("tbody", {}, ...d.chains.map((c) => h("tr", {},
        h("td", {}, c.chain),
        h("td", { class: "num" }, c.stores_with_prices === c.stores ? fmt.format(c.stores) : `${fmt.format(c.stores_with_prices)} of ${fmt.format(c.stores)}`),
        h("td", { class: "num" }, fmt.format(c.products)),
        h("td", { class: "num" }, fmt.format(c.current_prices)),
        h("td", { class: "num hide-phone" }, c.stores_with_prices ? fmt.format(Math.round(c.current_prices / c.stores_with_prices)) : "—"),
        h("td", { class: "num" }, fmt.format(c.price_changes)),
        h("td", { class: "num hide-phone" }, fmt.format(c.price_changes_7_days)),
        h("td", { class: "hide-phone muted" }, day(c.history_since)),
        h("td", { class: "hide-phone muted" }, day(c.latest_file))))))));
}

// ---------------------------------------------------------------- one refresh
function runView(h, run) {
  const running = run.status === "running";
  const current = run.steps.find((s) => !s.finished_at);
  const stepsDone = run.steps.filter((s) => s.finished_at).length;
  const fraction = current?.batches_total ? current.batches_done / current.batches_total : 0;
  const overall = run.steps_total ? Math.min(1, (stepsDone + fraction) / run.steps_total) : 0;
  const rows = run.steps.reduce((n, s) => n + s.rows_loaded, 0);
  const elapsed = since(run.started_at, run.finished_at);

  const headline = running
    ? (current ? `Step ${current.position} of ${run.steps_total}: ${label(current)} — ${
        current.status === "extracting" ? "downloading files…" : `batch ${current.batches_done} of ${current.batches_total}`}` : "Finishing…")
    : `${run.status === "succeeded" ? "Finished" : "Finished with errors"} ${when(run.finished_at)}`;

  return h("div", { class: "card" },
    h("div", { class: "row", style: "justify-content:space-between" },
      h("h2", { style: "margin:0" }, `Data refresh #${run.run_id} `, h("span", { class: "muted small" }, `(${run.mode}, started ${when(run.started_at)})`)),
      pill(h, run.status)),
    h("p", { style: "margin:10px 0 6px" }, headline),
    h("div", { class: "progress", role: "progressbar", "aria-valuenow": Math.round(overall * 100), "aria-valuemin": 0, "aria-valuemax": 100 },
      h("i", { style: `width:${(overall * 100).toFixed(1)}%` })),
    h("div", { class: "stats", style: "margin-top:12px" },
      h("div", { class: "stat" }, h("b", {}, `${Math.round(overall * 100)}%`), h("span", {}, "done")),
      h("div", { class: "stat" }, h("b", {}, duration(elapsed)), h("span", {}, running ? "elapsed" : "took")),
      h("div", { class: "stat" }, h("b", {}, running ? (run.eta_seconds == null ? "—" : `~${duration(run.eta_seconds)}`) : "—"),
        h("span", { title: run.eta_basis }, running ? (run.eta_seconds == null ? run.eta_basis : "left (estimate)") : "left")),
      h("div", { class: "stat" }, h("b", {}, fmt.format(rows)), h("span", {}, "rows parsed and loaded"))),
    run.error ? h("p", { class: "small", style: "color:var(--red)" }, `Failed steps: ${run.error}`) : null,
    h("div", { class: "grid cols-2", style: "margin-top:18px" },
      h("div", {}, h("h2", {}, "Rows processed this run"), curve(h, processedPoints(run.batches), "rows processed", "processed")),
      h("div", {}, h("h2", {}, "Price history records"), curve(h, tablePoints(run.batches), "price records", "table"))),
    h("h2", { style: "margin-top:18px" }, "Steps"),
    stepsTable(h, run.steps),
    batchLog(h, run.batches));
}
const label = (s) => s.extract_type === "analytics" ? "rebuild price comparison" : `${s.chain.replace("_", " ")} / ${s.extract_type.replace("_", " ")}`;

function stepsTable(h, steps) {
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Step"), h("th", {}, "Status"), h("th", { class: "num" }, "Files"),
      h("th", { class: "num" }, "Batches"), h("th", { class: "num" }, "Rows"), h("th", { class: "num" }, "Time"), h("th", { class: "num hide-phone" }, "Left"))),
    h("tbody", {}, ...steps.map((s) => h("tr", {},
      h("td", {}, label(s), s.error ? h("div", { class: "small", style: "color:var(--red)" }, s.error) : null),
      h("td", {}, pill(h, s.status)),
      h("td", { class: "num" }, s.files == null ? "—" : fmt.format(s.files)),
      h("td", { class: "num" }, s.batches_total == null ? "—" : `${s.batches_done}/${s.batches_total}${s.batches_failed ? ` (${s.batches_failed} failed)` : ""}`),
      h("td", { class: "num" }, fmt.format(s.rows_loaded)),
      h("td", { class: "num" }, duration(since(s.started_at, s.finished_at))),
      h("td", { class: "num hide-phone" }, s.eta_seconds == null ? "—" : `~${duration(s.eta_seconds)}`))))));
}

function batchLog(h, batches) {
  const recent = [...batches].reverse().slice(0, 50);
  return h("details", { style: "margin-top:14px" }, h("summary", { class: "muted", style: "cursor:pointer" }, `Batch log (${batches.length} batches, newest first)`),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Time"), h("th", {}, "Step"), h("th", { class: "num" }, "Batch"), h("th", {}, "Status"),
        h("th", { class: "num" }, "Rows"), h("th", { class: "num" }, "Price records"), h("th", { class: "hide-phone" }, "Files"))),
      h("tbody", {}, ...recent.map((b) => h("tr", {},
        h("td", {}, time(b.finished_at || b.started_at)),
        h("td", {}, label(b)),
        h("td", { class: "num" }, b.batch_index),
        h("td", {}, pill(h, b.status), b.error ? h("div", { class: "small", style: "color:var(--red)" }, b.error) : null),
        h("td", { class: "num" }, b.rows_parsed == null ? "—" : fmt.format(b.rows_parsed)),
        h("td", { class: "num" }, b.prices_total == null ? "—" : fmt.format(b.prices_total)),
        h("td", { class: "hide-phone small muted" }, `${b.files} · ${b.first_file || ""}${b.last_file && b.last_file !== b.first_file ? ` .. ${b.last_file}` : ""}`)))))));
}

// ---------------------------------------------------------------- live curve
// One series (price history records after each batch): line + light area, recessive grid,
// crosshair + tooltip on hover. The batch log above is its table view.
// Cumulative rows parsed and loaded by this run, after each batch: always rises while work happens.
function processedPoints(batches) {
  let total = 0;
  return batches.filter((b) => b.finished_at && b.status === "succeeded")
    .map((b) => ({ t: new Date(b.finished_at).getTime(), v: (total += b.rows_parsed || 0), b }));
}
// Size of the price history after each batch: rises only when a price changes or a product
// appears in a store; a day with no price change stays flat.
function tablePoints(batches) {
  return batches.filter((b) => b.finished_at && b.prices_total != null)
    .map((b) => ({ t: new Date(b.finished_at).getTime(), v: b.prices_total, b }));
}

function curve(h, points, unit, name) {
  if (points.length < 2) return h("div", { class: "empty small" }, "The curve appears after the first batches load.");
  const W = 560, H = 220, L = 64, R = 12, T = 12, B = 28;
  const t0 = points[0].t, t1 = points.at(-1).t || t0 + 1;
  const vMax = niceMax(Math.max(...points.map((p) => p.v)));
  const x = (t) => L + ((t - t0) / Math.max(t1 - t0, 1)) * (W - L - R);
  const y = (v) => T + (1 - v / vMax) * (H - T - B);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": `${unit} over the refresh (${name})` });
  for (let i = 0; i <= 4; i++) {
    const v = (vMax / 4) * i;
    svg.append(el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }),
      el("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end", class: "axis" }, compact(v)));
  }
  const clock = { hour: "2-digit", minute: "2-digit", ...(t1 - t0 < 10 * 60000 ? { second: "2-digit" } : {}) };
  [t0, (t0 + t1) / 2, t1].forEach((t, i) => svg.append(el("text", { x: x(t), y: H - 8, "text-anchor": ["start", "middle", "end"][i], class: "axis" },
    new Date(t).toLocaleTimeString([], clock))));
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
  svg.append(el("path", { d: `${line}L${x(t1)},${y(0)}L${x(t0)},${y(0)}Z`, class: "area" }), el("path", { d: line, class: "line" }));
  const cross = el("line", { y1: T, y2: H - B, class: "crosshair", visibility: "hidden" });
  const dot = el("circle", { r: 5, class: "dot", visibility: "hidden" });
  svg.append(cross, dot);
  const tip = h("div", { class: "chart-tip", hidden: true });
  const hit = el("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" });
  svg.append(hit);
  const show = (evt) => {
    const box = svg.getBoundingClientRect();
    const px = ((evt.clientX - box.left) / box.width) * W;
    const p = points.reduce((a, b) => Math.abs(x(b.t) - px) < Math.abs(x(a.t) - px) ? b : a);
    cross.setAttribute("x1", x(p.t)); cross.setAttribute("x2", x(p.t)); cross.setAttribute("visibility", "visible");
    dot.setAttribute("cx", x(p.t)); dot.setAttribute("cy", y(p.v)); dot.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.replaceChildren(h("b", {}, fmt.format(p.v)), ` ${unit}`,
      h("div", { class: "muted" }, `${time(p.b.finished_at)} · ${label(p.b)} batch ${p.b.batch_index}, +${fmt.format(p.b.rows_parsed || 0)} parsed`));
    const left = (x(p.t) / W) * box.width, half = tip.offsetWidth / 2;   // keep the whole tooltip inside the chart
    tip.style.left = `${Math.min(Math.max(left, half), box.width - half)}px`;
  };
  hit.addEventListener("pointermove", show);
  hit.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
  const rate = rowsPerMinute(points);
  return h("div", {}, h("div", { class: "chart-wrap" }, svg, tip),
    rate ? h("div", { class: "small muted" }, `Recently about ${fmt.format(rate)} ${unit} per minute.`) : null);
}
function el(tag, attrs, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}
function niceMax(v) { const p = 10 ** Math.floor(Math.log10(v || 1)); return Math.ceil((v || 1) / p) * p; }
const compact = (v) => v >= 1e6 ? `${(v / 1e6).toFixed(v % 1e6 ? 1 : 0)}M` : v >= 1e3 ? `${Math.round(v / 1e3)}k` : String(Math.round(v));
function rowsPerMinute(points) {
  const recent = points.slice(-6);
  if (recent.length < 2) return null;
  const minutes = (recent.at(-1).t - recent[0].t) / 60000;
  return minutes > 0 ? Math.round((recent.at(-1).v - recent[0].v) / minutes) : null;
}

// ---------------------------------------------------------------- past refreshes
function runsView(h, runs) {
  if (!runs.length) return h("div", {});
  return h("div", { class: "card" }, h("h2", {}, "Past refreshes"),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "#"), h("th", {}, "Started"), h("th", {}, "Mode"), h("th", {}, "Status"),
        h("th", { class: "num" }, "Steps"), h("th", { class: "num" }, "Rows"), h("th", { class: "num" }, "Took"))),
      h("tbody", {}, ...runs.map((r) => h("tr", { class: "link-row", onclick: () => { location.hash = `#/admin/run/${r.run_id}`; } },
        h("td", {}, r.run_id), h("td", {}, when(r.started_at)), h("td", {}, r.mode),
        h("td", {}, pill(h, r.status), r.error ? h("div", { class: "small muted" }, r.error) : null),
        h("td", { class: "num" }, `${r.steps_done}/${r.steps_total}`),
        h("td", { class: "num" }, fmt.format(r.rows_loaded)),
        h("td", { class: "num" }, duration(since(r.started_at, r.finished_at)))))))));
}
