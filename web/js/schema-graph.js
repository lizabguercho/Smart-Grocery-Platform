// Schema graph for the Admin page: tables as boxes, links as arrows (solid = foreign key the database
// enforces, dashed = joined by column name only). Hover a table or an arrow for its figures; click a
// table to open its columns below.
//
// Layout, computed from the schema so a new table finds its place on its own: the tables most others
// point at (products, chains, stores) form the middle column; the other linked tables are grouped by
// what links them to each other (promotions, ETL monitoring, ...) and stacked left and right; tables
// with no link at all sit underneath.

const SVG = "http://www.w3.org/2000/svg";
const fmt = new Intl.NumberFormat("en-US");
const BOX_W = 210, HUB_W = 200, BOX_H = 48, GAP = 14, CLUSTER_GAP = 30, COL_GAP = 130, PAD = 50;
const HUB_MIN_SOURCES = 3;

const approx = (n) => n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e4 ? `${Math.round(n / 1e3)}k` : fmt.format(n);
const bytes = (n) => n >= 1e9 ? `${(n / 1e9).toFixed(2)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.round(n / 1e3)} kB`;
function pct(part, whole) {
  if (!whole) return "—";
  const p = (100 * part) / whole;
  return part > 0 && p < 0.1 ? "<0.1%" : `${p.toFixed(part === whole || part === 0 ? 0 : 1)}%`;
}
const rows = (n) => `${fmt.format(n)} row${n === 1 ? "" : "s"}`;

function el(tag, attrs = {}, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}

// ---------------------------------------------------------------- layout
export function layout(tables, links) {
  const names = new Set(tables.map((t) => t.name));
  const edges = links.filter((l) => names.has(l.table) && names.has(l.references_table) && l.table !== l.references_table);
  const sources = new Map();
  for (const e of edges) (sources.get(e.references_table) || sources.set(e.references_table, new Set()).get(e.references_table)).add(e.table);
  const hubs = [...names].filter((n) => (sources.get(n)?.size || 0) >= HUB_MIN_SOURCES)
    .sort((a, b) => sources.get(b).size - sources.get(a).size || a.localeCompare(b));
  const hubSet = new Set(hubs);

  // Groups: tables linked to each other once the hubs are set aside.
  const linked = new Set(edges.flatMap((e) => [e.table, e.references_table]));
  const parent = new Map([...names].map((n) => [n, n]));
  const find = (n) => (parent.get(n) === n ? n : (parent.set(n, find(parent.get(n))), parent.get(n)));
  for (const e of edges) if (!hubSet.has(e.table) && !hubSet.has(e.references_table)) parent.set(find(e.table), find(e.references_table));
  const groups = new Map();
  for (const n of names) if (!hubSet.has(n) && linked.has(n)) (groups.get(find(n)) || groups.set(find(n), []).get(find(n))).push(n);
  const unlinked = [...names].filter((n) => !linked.has(n)).sort();

  // Within a group, a table sits under the one it points at (promotions, then groups, then items).
  const depth = (n, seen = new Set()) => {
    if (seen.has(n)) return 0;
    seen.add(n);
    const up = edges.filter((e) => e.table === n && !hubSet.has(e.references_table));
    return up.length ? 1 + Math.max(...up.map((e) => depth(e.references_table, seen))) : 0;
  };
  const ordered = [...groups.values()]
    .map((g) => g.sort((a, b) => depth(a) - depth(b) || a.localeCompare(b)))
    .sort((a, b) => b.length - a.length || a[0].localeCompare(b[0]));

  // Two side columns of about the same height; bigger groups placed first.
  const cols = { left: [], right: [] };
  const height = (col) => col.reduce((h, g) => h + g.length * (BOX_H + GAP) + CLUSTER_GAP, 0);
  for (const g of ordered) cols[height(cols.left) <= height(cols.right) ? "left" : "right"].push(g);

  const xLeft = PAD, xHub = PAD + BOX_W + COL_GAP, xRight = xHub + HUB_W + COL_GAP;
  const pos = new Map();
  const place = (col, x, side) => {
    let y = PAD;
    for (const g of col) {
      for (const n of g) { pos.set(n, { x, y, w: BOX_W, h: BOX_H, side, group: g }); y += BOX_H + GAP; }
      y += CLUSTER_GAP - GAP;
    }
    return y;
  };
  const sideBottom = Math.max(place(cols.left, xLeft, "left"), place(cols.right, xRight, "right"), PAD + hubs.length * 120);
  const hubH = BOX_H + 16;   // a third line: the key
  const step = hubs.length > 1 ? Math.min(200, (sideBottom - PAD - hubH) / (hubs.length - 1)) : 0;
  const hubTop = PAD + Math.max(0, (sideBottom - PAD - (step * (hubs.length - 1) + hubH)) / 2);
  hubs.forEach((n, i) => pos.set(n, { x: xHub, y: hubTop + i * step, w: HUB_W, h: hubH, side: "hub" }));

  let y = sideBottom + 30, x = PAD;
  const footerTop = unlinked.length ? y : null;
  const width = xRight + BOX_W + PAD;
  for (const n of unlinked) {
    if (x + BOX_W > width - PAD) { x = PAD; y += BOX_H + GAP; }
    pos.set(n, { x, y: y + 22, w: BOX_W, h: BOX_H, side: "footer" });
    x += BOX_W + GAP;
  }
  const bottom = unlinked.length ? y + 22 + BOX_H + PAD : sideBottom + PAD - CLUSTER_GAP;
  return { pos, edges, hubs, width, height: bottom, footerTop };
}

// One path per link. Arrows into a hub are spread over its side so they don't all meet at one point.
function routes(pos, edges) {
  const anchors = new Map();
  const slot = (target, side, sourceY) => {
    const key = `${target}|${side}`;
    (anchors.get(key) || anchors.set(key, []).get(key)).push(sourceY);
  };
  const plans = edges.map((e) => {
    const s = pos.get(e.table), t = pos.get(e.references_table);
    let kind;
    if (s.side === "hub" && t.side === "hub") kind = "hub-hub";
    else if (t.side === "hub") kind = s.x < t.x ? "into-left" : "into-right";
    else if (s.x === t.x) kind = s.side === "right" ? "loop-right" : "loop-left";
    else kind = "straight";
    if (kind === "into-left" || kind === "into-right") slot(e.references_table, kind, s.y + s.h / 2);
    return { e, s, t, kind };
  });
  for (const list of anchors.values()) list.sort((a, b) => a - b);
  const taken = new Map();
  const anchorY = (target, side, sourceY, t) => {
    const key = `${target}|${side}`;
    const list = anchors.get(key);
    const used = taken.get(key) || new Set();
    let i = list.findIndex((v, k) => v === sourceY && !used.has(k));
    used.add(i); taken.set(key, used);
    return list.length === 1 ? t.y + t.h / 2 : t.y + 10 + (i * (t.h - 20)) / (list.length - 1);
  };
  return plans.map(({ e, s, t, kind }) => {
    const sy = s.y + s.h / 2, ty = t.y + t.h / 2;
    let d;
    if (kind === "into-left") {
      const ay = anchorY(e.references_table, kind, sy, t), x1 = s.x + s.w, x2 = t.x;
      d = `M${x1},${sy} C${x1 + 60},${sy} ${x2 - 60},${ay} ${x2},${ay}`;
    } else if (kind === "into-right") {
      const ay = anchorY(e.references_table, kind, sy, t), x1 = s.x, x2 = t.x + t.w;
      d = `M${x1},${sy} C${x1 - 60},${sy} ${x2 + 60},${ay} ${x2},${ay}`;
    } else if (kind === "hub-hub") {
      const x = s.x + s.w, bend = 50 + Math.abs(ty - sy) * 0.15;
      d = `M${x},${sy - 8} C${x + bend},${sy - 8} ${x + bend},${ty + 8} ${x},${ty + 8}`;
    } else if (kind === "loop-left" || kind === "loop-right") {
      const x = kind === "loop-left" ? s.x : s.x + s.w, out = kind === "loop-left" ? -36 : 36;
      d = `M${x},${sy} C${x + out},${sy} ${x + out},${ty} ${x},${ty}`;
    } else {
      d = `M${s.x + s.w / 2},${s.y} L${t.x + t.w / 2},${t.y + t.h}`;
    }
    return { link: e, d };
  });
}

// ---------------------------------------------------------------- drawing
export function schemaGraph(h, schema, onSelect) {
  const tables = schema.tables.filter((t) => t.kind === "table");
  const byName = new Map(tables.map((t) => [t.name, t]));
  const { pos, edges, width, height, footerTop } = layout(tables, schema.links);
  let stats = null;   // join figures, once the data checks have run

  const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, class: "schema-graph", role: "img",
    "aria-label": `Diagram of the ${tables.length} tables and how they link` });
  const defs = el("defs");
  for (const id of ["fk", "name", "hot"]) {
    const marker = el("marker", { id: `arrow-${id}`, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" });
    marker.append(el("path", { d: "M0,0 L10,5 L0,10 z", class: `arrowhead ${id}` }));
    defs.append(marker);
  }
  svg.append(defs);
  if (footerTop != null) svg.append(el("text", { x: PAD, y: footerTop + 10, class: "group-label" }, "Not linked to other tables"));

  const tip = h("div", { class: "chart-tip schema-tip", hidden: true });
  const wrap = h("div", { class: "schema-graph-wrap" }, svg, tip);
  const edgeEls = [], nodeEls = new Map();

  const highlight = (tablesOn, edgesOn) => {
    svg.classList.toggle("focus", !!tablesOn);
    for (const [name, g] of nodeEls) g.classList.toggle("on", !!tablesOn?.has(name));
    for (const item of edgeEls) {
      const on = !!edgesOn?.has(item.link);
      item.path.classList.toggle("on", on);
      item.path.setAttribute("marker-end", `url(#arrow-${on ? "hot" : item.link.declared ? "fk" : "name"})`);
    }
  };
  const show = (evt, content) => {
    tip.hidden = false;
    tip.replaceChildren(...content.filter(Boolean));
    const box = wrap.getBoundingClientRect();
    const x = evt.clientX - box.left + wrap.scrollLeft, y = evt.clientY - box.top + wrap.scrollTop;
    const left = Math.min(Math.max(x, tip.offsetWidth / 2 + 4), wrap.scrollWidth - tip.offsetWidth / 2 - 4);
    tip.style.left = `${left}px`;
    const below = y + 18 + tip.offsetHeight <= wrap.scrollHeight;   // near the bottom: open above the pointer
    tip.style.top = `${below ? y + 18 : Math.max(4, y - tip.offsetHeight - 12)}px`;
  };
  const hide = () => { tip.hidden = true; highlight(null, null); };

  for (const { link, d } of routes(pos, edges)) {
    const path = el("path", { d, class: `edge ${link.declared ? "fk" : "name"}`, "marker-end": `url(#arrow-${link.declared ? "fk" : "name"})` });
    const hit = el("path", { d, class: "edge-hit" });
    hit.addEventListener("pointermove", (evt) => {
      highlight(new Set([link.table, link.references_table]), new Set([link]));
      show(evt, linkTip(h, link, byName, stats));
    });
    hit.addEventListener("pointerleave", hide);
    svg.append(path);
    edgeEls.push({ link, path, hit });
  }
  for (const item of edgeEls) svg.append(item.hit);   // hit areas above every line

  for (const [name, p] of pos) {
    const t = byName.get(name);
    const g = el("g", { class: `node ${p.side}`, tabindex: 0, role: "button", "aria-label": `${name}: open its columns` });
    g.append(el("rect", { x: p.x, y: p.y, width: p.w, height: p.h, rx: 9 }),
      el("text", { x: p.x + 12, y: p.y + 20, class: "node-name" }, name),
      el("text", { x: p.x + 12, y: p.y + 37, class: "node-meta" }, `~${approx(t.estimated_rows)} rows · ${bytes(t.size_bytes)}`),
      p.side === "hub" ? el("text", { x: p.x + 12, y: p.y + 53, class: "node-meta" }, `key ${t.primary_key.join(", ")}`) : "");
    const connected = edges.filter((e) => e.table === name || e.references_table === name);
    g.addEventListener("pointermove", (evt) => {
      highlight(new Set([name, ...connected.flatMap((e) => [e.table, e.references_table])]), new Set(connected));
      show(evt, tableTip(h, t, edges));
    });
    g.addEventListener("pointerleave", hide);
    g.addEventListener("click", () => onSelect?.(name));
    g.addEventListener("keydown", (evt) => { if (evt.key === "Enter" || evt.key === " ") { evt.preventDefault(); onSelect?.(name); } });
    svg.append(g);
    nodeEls.set(name, g);
  }

  return { element: wrap, setStats(quality) { stats = quality?.links || null; } };
}

// ---------------------------------------------------------------- hover content
function tableTip(h, t, edges) {
  const out = edges.filter((e) => e.table === t.name), inbound = edges.filter((e) => e.references_table === t.name);
  const empty = t.columns.filter((c) => c.null_percent != null && c.null_percent >= 50);
  return [
    h("b", {}, t.name),
    h("div", {}, `~${fmt.format(t.estimated_rows)} rows · ${bytes(t.size_bytes)} · ${t.columns.length} columns`),
    t.primary_key.length ? h("div", {}, `Key: ${t.primary_key.join(", ")}`) : h("div", { class: "muted" }, "No primary key"),
    out.length ? h("div", {}, `Refers to: ${out.map((e) => e.references_table).join(", ")}`) : null,
    inbound.length ? h("div", {}, `Referred to by ${inbound.length} table${inbound.length > 1 ? "s" : ""}`) : null,
    empty.length ? h("div", { class: "muted" }, `Mostly empty: ${empty.slice(0, 5).map((c) => `${c.name} (${c.null_percent}%)`).join(", ")}${empty.length > 5 ? ", …" : ""}`) : null,
    h("div", { class: "muted" }, "Click to see its columns"),
  ];
}

function linkTip(h, link, byName, stats) {
  const source = byName.get(link.table), target = byName.get(link.references_table);
  const s = stats?.find((x) => x.table === link.table && x.references_table === link.references_table
    && x.columns.join() === link.columns.join());
  const lines = [
    h("b", {}, `${link.table} → ${link.references_table}`),
    h("div", {}, `By ${link.columns.join(" + ")} · ${link.declared ? "foreign key, enforced by the database" : "same column name, not enforced"}`),
  ];
  if (!source.estimated_rows) return [...lines, h("div", { class: "muted" }, `${link.table} is empty: nothing joins yet.`)];
  if (!stats) return [...lines, h("div", { class: "muted" }, "Join figures appear once the data checks have run.")];
  if (!s) return [...lines, h("div", { class: "muted" }, "No join figures for this link.")];
  if (s.unmatched == null || s.referenced == null) lines.push(h("div", { class: "muted" }, "The join count timed out."));
  if (s.unmatched != null) {
    lines.push(s.unmatched === 0
      ? h("div", {}, `All ~${approx(source.estimated_rows)} rows of ${link.table} find their ${link.references_table} row.`)
      : h("div", { class: "warn" }, `${rows(s.unmatched)} of ${link.table} (${pct(s.unmatched, source.estimated_rows)}) ${s.unmatched === 1 ? "points" : "point"} to no ${link.references_table} row.`));
  }
  if (s.referenced != null) {
    const total = Math.max(target.estimated_rows, s.referenced);
    lines.push(h("div", {}, `${fmt.format(s.referenced)} of ~${rows(total)} of ${link.references_table} (${pct(s.referenced, total)}) appear in ${link.table}.`));
    if (s.referenced) lines.push(h("div", { class: "muted" }, `About ${approx(Math.round(source.estimated_rows / s.referenced))} ${link.table} rows for each of them.`));
  }
  return lines;
}
