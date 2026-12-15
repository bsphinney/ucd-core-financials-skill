/* The Explore panel's page code. dashboard.py inlines this file into the dashboard's main script, so it shares that
 * script's helpers (el, esc, usd, pct, cls, section, D, F, M, Chart, clickChart). The logic it calls is in explorer.js. */

/* ---------- small helpers, declared as functions so the finance sections above can use them ---------- */
let xLines = null;   // every ledger line, once the explorer is built
const usd2 = v => (v < 0 ? "-" : "") + "$" + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const slug = s => String(s || "core").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "core";

function downloadFile(name, text, mime, bom) {
  const blob = new Blob([(bom ? "﻿" : "") + text], { type: mime });
  const url = URL.createObjectURL(blob), a = document.createElement("a");
  a.href = url; a.download = name; a.style.display = "none";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function downloadCsv(part, rows) {
  downloadFile(`${slug(M.short_name)}-${part}-${M.generated}${M.staff ? "-staff" : ""}.csv`, Explorer.toCsv(rows), "text/csv;charset=utf-8", true);
}

/** The ledger lines of one account in the shape the account pop-up draws. */
function explorerAccountLines(acct) {
  return (xLines || []).filter(l => !l.agg && l.account === acct).map(l => ({
    date: l.date, fund: l.fund, category: l.jcat, journal: l.journal, supplier: l.supplier, line: l.ldesc, amount: l.amount }));
}

/** A small trend line for a row, one point per month. Inline SVG: no library. */
function sparkSVG(vals, label) {
  const w = 96, h = 24;
  if (!vals.length || vals.every(v => v === 0)) return `<span class="note">&mdash;</span>`;
  const mn = Math.min(0, ...vals), mx = Math.max(0, ...vals), rng = (mx - mn) || 1;
  const x = i => (vals.length === 1 ? w / 2 : 2 + i * (w - 4) / (vals.length - 1)), y = v => h - 2 - (v - mn) / rng * (h - 4);
  const pts = vals.map((v, i) => x(i).toFixed(1) + "," + y(v).toFixed(1)).join(" ");
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}"><line x1="0" x2="${w}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" class="zero"/><polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
}
const shareBar = (share, cls2) => (share == null ? "" : `<span class="sbar ${cls2 || ""}" aria-hidden="true"><i style="width:${Math.min(100, Math.abs(share) * 100).toFixed(1)}%"></i></span>`);

/** Campus income assessment, one row per sales month (computed in Python, finance.py). Returns the rows for CSV. */
function assessmentPanel(host) {
  const a = F && F.assessment, rows = (a && a.by_month) || [];
  if (!rows.length) return null;
  const rate = pct(a.rate, 0);
  const label = { "matches": "matches", "differs": "differs", "not yet charged": "not yet charged" };
  host.insertAdjacentHTML("beforeend", `<p class="tabintro">Check each month's campus charge against ${esc(rate)} of that month's external sales. <b>Expected</b> is ${esc(rate)} of external sales; <b>charged</b> is the assessment campus booked for that month, matched by the month named in its journal (campus posts it the month after, so <b>date posted</b> is later). Matching is to the cent. A month after the latest charge is "not yet charged", not a mismatch.</p>
    <div style="overflow-x:auto"><table><caption class="sr">Campus income assessment by month</caption><thead><tr><th scope="col">Sales month</th><th scope="col" class="num">External sales</th><th scope="col" class="num">Expected at ${esc(rate)}</th><th scope="col" class="num">Charged</th><th scope="col" class="num">Difference</th><th scope="col">Status</th><th scope="col">Date posted</th></tr></thead><tbody>`
    + rows.map(r => `<tr><td>${esc(Explorer.monthLabel(r.month))}</td><td class="num">${usd2(r.sales)}</td><td class="num">${usd2(r.expected)}</td><td class="num">${r.status === "not yet charged" ? "—" : usd2(r.charged)}</td><td class="num ${r.status === "differs" ? "neg" : ""}">${r.status === "not yet charged" ? "—" : usd2(r.difference)}</td><td><span class="st ${r.status === "matches" ? "st-ok" : r.status === "differs" ? "st-bad" : "st-wait"}">${esc(label[r.status])}</span></td><td>${esc(r.posted || "—")}</td></tr>`).join("")
    + `</tbody></table></div>`);
  return [["Sales month", "External sales", "Expected at " + rate, "Charged", "Difference", "Status", "Date posted"],
    ...rows.map(r => [r.month, r.sales, r.expected, r.status === "not yet charged" ? null : r.charged, r.status === "not yet charged" ? null : r.difference, r.status, r.posted])];
}

/* ---------- the bar chart above a list of search results ----------
 * host: an empty element. series: [{name, label, color}]. onPick(bar, step): optional, called when a bar is clicked.
 * Returns {draw(lines, {from, to, values, title, note})}. The sums are in explorer.js (timeBars). */
function resultBars(host, series, onPick) {
  const E = Explorer;
  let step = "month", chart = null, last = null;
  host.innerHTML = `<div class="xrow no-print"><label>One bar per <select class="rb-step">${E.BAR_STEPS.map(s => `<option value="${s.id}">${esc(s.label.toLowerCase())}</option>`).join("")}</select></label></div>
    <h4 class="rb-title"></h4><div class="rb-box"></div><p class="note rb-note"></p>
    <details class="rb-table no-print"><summary>Show these bars as a table</summary><div></div></details>`;
  const $ = c => host.querySelector(c);
  function draw(lines, o) {
    last = [lines, o];
    if (chart) { chart.destroy(); chart = null; }
    const bars = lines.length ? E.timeBars(lines, { ...o, step }) : [];
    host.hidden = !bars.length;
    $(".rb-box").innerHTML = "";
    if (!bars.length) return;
    const used = (o.series || series).filter(s => bars.some(b => Math.abs(b[s.name]) >= 0.005));
    const stepName = E.BAR_STEPS.find(s => s.id === step).label.toLowerCase();
    $(".rb-title").textContent = `${o.title} by ${stepName}`;
    $(".rb-note").textContent = o.note || "";
    $(".rb-table div").innerHTML = `<table><thead><tr><th scope="col">${esc(stepName[0].toUpperCase() + stepName.slice(1))}</th><th scope="col" class="num">Lines</th>${used.map(s => `<th scope="col" class="num">${esc(s.label)}</th>`).join("")}</tr></thead><tbody>`
      + bars.map(b => `<tr><td>${esc(b.label)}</td><td class="num">${b.count.toLocaleString()}</td>${used.map(s => `<td class="num">${usd2(b[s.name])}</td>`).join("")}</tr>`).join("") + `</tbody></table>`;
    if (typeof Chart === "undefined") return;
    const c = canvas($(".rb-box"), "short");
    c.setAttribute("role", "img");
    c.setAttribute("aria-label", `${$(".rb-title").textContent}. The same numbers are in the table below.`);
    chart = new Chart(c, { type: "bar", data: { labels: bars.map(b => b.label), datasets: used.map(s => ({ label: s.label, data: bars.map(b => b[s.name]), backgroundColor: s.color, borderRadius: 3, maxBarThickness: 48 })) },
      options: { animation: false, maintainAspectRatio: false, scales: { y: { ...moneyAxis(), stacked: !!o.stacked }, x: { grid: { display: false }, stacked: !!o.stacked } },
        plugins: { legend: { display: used.length > 1, position: "bottom" }, tooltip: { callbacks: { label: t => `${t.dataset.label}: ${usd2(t.parsed.y)}`, footer: t => { const n = bars[t[0].dataIndex].count; return `${n.toLocaleString()} line${n === 1 ? "" : "s"}`; } } } } } });
    if (onPick) clickChart(chart, i => { if (bars[i]) onPick(bars[i], step); });
  }
  $(".rb-step").addEventListener("change", e => { step = e.target.value; if (last) draw(...last); });
  return { draw, clear: () => { last = null; if (chart) { chart.destroy(); chart = null; } host.hidden = true; } };
}
const BAR_COLORS = [GOLD, "#3D8FD9", "#5FAA4E", "#A96FE8", "#E86A3B", "#17A89A", "#C94F63", NEUTRAL];
const SEARCH_HELP = 'Words must all match. Use OR for either one, NOT (or -word) to leave one out, ( ) to group, and "quotes" for an exact phrase.';

/* ---------- the Purchases view: order lines from the PO spend report ----------
 * host: the tab panel to fill. scope: null (no ledger, so no period or fund control) or {get(): {from, to, funds, openBelow}, text()}.
 * marks: {has(key), set(key, on)}: which "Check these" rows the person has marked as reviewed, kept in the browser.
 * Returns {redraw, setQuery(q), csvRows()}. Pure logic is in explorer.js (purchaseView and friends). */
function buildPurchasesView(host, scope, marks) {
  const P = D.purchase_x, E = Explorer;
  if (!P) return null;
  const all = E.decodePurchases(P), flags = { up: P.jump_up, down: P.jump_down, label: P.check_label };
  const st = { view: "lines", q: "", sort: null, shown: 200, open: new Set(), res: null };
  host.insertAdjacentHTML("beforeend", `
    <p class="tabintro">Search every order line from the PO spend report: type a supply, catalog number, supplier, PO number, category or account in the search box above, and see each time it was bought. Canceled purchase orders are left out.</p>
    <div class="xrow no-print">
      <label for="px-view">Show <select id="px-view">${E.PURCHASE_VIEWS.map(v => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("")}</select></label>
    </div>
    <details class="pxchecks" id="px-checks" hidden><summary></summary><div></div></details>
    <p class="note" id="px-scope"></p>
    <div id="px-strip" class="grid g4" role="status"></div>
    <div id="px-bars" hidden></div>
    <div id="px-count" class="note"></div>
    <div style="overflow-x:auto"><table class="gr" id="px-table"><caption class="sr">Purchases</caption><thead id="px-head"></thead><tbody id="px-body"></tbody></table></div>
    <p><button type="button" class="act no-print" id="px-more" hidden>Show 200 more</button></p>
    <p class="note" id="px-note"></p>`);
  const $ = id => host.querySelector("#" + id);
  const cell = (c, v) => {
    if (v == null || v === "") return c.kind === "change" ? "—" : "";
    switch (c.kind) {
      case "money": case "price": return usd2(v);
      case "qty": return Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });
      case "int": return Number(v).toLocaleString();
      case "share": return pct(v, 1);
      case "change": return (v > 0 ? "+" : "") + v.toFixed(0) + "%";
      default: return esc(v);
    }
  };
  function drawHead(res) {
    $("px-head").innerHTML = `<tr>${res.columns.map(c => {
      const on = res.sort.col === c.id;
      return `<th scope="col" class="${c.num ? "num" : ""}" aria-sort="${on ? (res.sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" class="sortbtn" data-col="${esc(c.id)}">${esc(c.label)}${on ? (res.sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
    }).join("")}</tr>`;
  }
  function memberTable(r) {
    return `<table><caption class="sr">Every order of this item</caption><thead><tr><th scope="col">Date</th><th scope="col">PO</th><th scope="col" class="num">Qty</th><th scope="col">Unit</th><th scope="col" class="num">Unit price</th><th scope="col" class="num">Sales tax</th><th scope="col" class="num">Line total</th></tr></thead><tbody>`
      + r.members.map(m => `<tr><td>${esc(m.date)}</td><td>${esc(m.po)}</td><td class="num">${m.qty == null ? "" : Number(m.qty).toLocaleString(undefined, { maximumFractionDigits: 2 })}</td><td>${esc(m.uom)}</td><td class="num">${usd2(m.unit)}</td><td class="num">${usd2(m.tax)}</td><td class="num">${usd2(m.total)}</td></tr>`).join("")
      + `</tbody></table>`;
  }
  function categoryTable(r) {
    const m = r.members.slice(0, 100);
    return `<table><caption class="sr">Order lines in this category</caption><thead><tr><th scope="col">Date</th><th scope="col">Supplier</th><th scope="col">Item</th><th scope="col">PO</th><th scope="col" class="num">Line total</th></tr></thead><tbody>`
      + m.map(l => `<tr><td>${esc(l.date)}</td><td>${esc(l.supplier)}</td><td>${esc(l.item)}</td><td>${esc(l.po)}</td><td class="num">${usd2(l.total)}</td></tr>`).join("") + `</tbody></table>`
      + (r.members.length > m.length ? `<p class="note">The ${m.length} largest of ${r.members.length.toLocaleString()} lines.</p>` : "");
  }
  function drawBody(res) {
    const shown = res.rows.slice(0, st.shown), n = res.columns.length, expand = res.view === "items" || res.view === "groups";
    $("px-body").innerHTML = shown.map(r => {
      const open = expand && st.open.has(r.key);
      const tds = res.columns.map(c => `<td class="${c.num ? "num" : ""}${c.id === "flag" && r.v.flag ? " neg" : ""}">${cell(c, r.v[c.id])}</td>`).join("");
      const head = expand ? `<tr class="click drow" tabindex="0" role="button" aria-expanded="${open}" aria-label="${esc(r.v.item || r.v.group)}: show every order" data-k="${esc(r.key)}">${tds}</tr>` : `<tr>${tds}</tr>`;
      return head + (open ? `<tr class="detail"><td colspan="${n}">${(res.view === "groups" ? categoryTable : memberTable)(r)}</td></tr>` : "");
    }).join("") || `<tr><td colspan="${n}" class="note">No order lines match.</td></tr>`;
    $("px-more").hidden = shown.length >= res.rows.length;
  }
  const lastOrder = all.reduce((d, l) => (l.date > d ? l.date : d), "");
  const bars = resultBars($("px-bars"), [{ name: "total", label: "Total with tax and freight", color: GOLD }]);
  function redraw() {
    const sc = scope ? scope.get() : {};
    const lines = E.selectPurchases(all, sc);
    const res = E.purchaseView(lines, { view: st.view, query: st.q, sort: st.sort, flags });
    st.res = res;
    const t = res.totals;
    $("px-scope").textContent = scope
      ? `Period and fund follow the bar above (${scope.text()}), by purchase order creation date. "All time" also includes order lines older than the first ledger date, so these totals can be larger than the ledger's.`
      : "No ledger was loaded, so there is no period or fund choice: every order line is shown.";
    $("px-strip").innerHTML = [["Order lines", t.lines.toLocaleString()], ["Goods", usd(t.goods)], ["Sales tax", usd(t.tax) + (t.taxPct == null ? "" : ` (${pct(t.taxPct, 1)} of goods)`)],
      ["Freight and shipping", usd(t.freight)], ["Total", usd(t.total)]].map(([k, v]) => `<div class="kpi"><div class="l">${esc(k)}</div><div class="v" style="font-size:18px">${esc(v)}</div></div>`).join("");
    const what = { lines: "order lines", items: "items (one row per item and supplier)", suppliers: "suppliers", groups: "categories" }[st.view];
    $("px-count").textContent = `${res.rows.length.toLocaleString()} ${what}${res.rows.length > st.shown ? `; showing the first ${st.shown.toLocaleString()}` : ""}. The totals above cover all ${t.lines.toLocaleString()} matching order lines.`;
    drawHead(res); drawBody(res);
    const cut = !sc.to || sc.to > lastOrder;   // never draw empty bars after the spend report ends: nothing is known there
    const split = st.view === "groups" ? E.topCategories(res.found, BAR_COLORS.length) : null;
    bars.draw(res.found, { from: sc.from && sc.from <= lastOrder ? sc.from : "", to: cut ? lastOrder : sc.to, ...(split ? { stacked: true, series: split.names.map((g, n) => ({ name: "c" + n, label: g, color: BAR_COLORS[n] })),
        values: Object.fromEntries(split.names.map((g, n) => ["c" + n, l => (split.of(l) === g ? l.total : 0)])) } : { values: { total: l => l.total } }),
      title: st.q.trim() ? `Spending on "${st.q.trim()}"` : "Spending on purchase orders",
      note: `Bars add up to the Total above, by purchase order date.${cut ? ` The newest order in the spend report is dated ${lastOrder}; later orders are not in it.` : ""}` });
    $("px-note").innerHTML = (st.view === "items" ? `A row is one item from one supplier (catalog number when the export has one, else the item description). Click a row, or press Enter on it, to list every order. Freight lines and lines with no unit price are left out of this view. A price change over +${esc(flags.up)}% or under ${esc(flags.down)}% is flagged "${esc(flags.label)}" because a different pack size or unit looks like a price change; check the order before relying on it. ` : "")
      + (st.view === "groups" ? (P.own_groups ? `Categories are your own rules from core-config.yaml; a line no rule matches is ${esc(P.unsorted)}. ` : "These are the campus purchase categories. To use your own, add rules to purchase_categories in core-config.yaml and rebuild, or ask Claude to do it. ") + "Click a row to list its order lines. " : "")
      + "Amounts include sales tax; goods + sales tax + freight = total, as in the yearly table in the full report."
      + (P.hidden_lines ? ` ${P.hidden_lines.toLocaleString()} order line${P.hidden_lines === 1 ? "" : "s"} charged to personnel accounts ${P.hidden_lines === 1 ? "is" : "are"} left out of this edition.` : "");
  }
  /* orders worth a second look: worked out when the dashboard was built, for every fund and date */
  const checks = P.checks || [], checkKey = c => `check|${c.check}|${c.po}|${c.item}|${c.total}`;
  function drawChecks() {
    const box = $("px-checks"), done = c => !!marks && marks.has(checkKey(c)), left = checks.filter(c => !done(c));
    box.hidden = !checks.length;
    if (!checks.length) return;
    box.querySelector("summary").textContent = left.length ? `Check these: ${left.length} order${left.length === 1 ? "" : "s"} worth a second look` : `Check these: all ${checks.length} reviewed`;
    const kinds = [...new Set(checks.map(c => c.check))];
    box.querySelector("div").innerHTML = `<p class="note">Reasons to look, not errors. This list covers every fund and date and ignores the search. ${marks ? "Tick a row once you have checked it; ticks are saved in this browser only." : ""}</p>`
      + kinds.map(k => { const list = checks.filter(c => c.check === k).sort((a, b) => done(a) - done(b));
        return `<h4>${esc(k)} (${list.filter(c => !done(c)).length})</h4><div style="overflow-x:auto"><table><thead><tr>${marks ? `<th scope="col">Reviewed</th>` : ""}<th scope="col">Date</th><th scope="col">Supplier</th><th scope="col">Item</th><th scope="col" class="num">Total</th><th scope="col">PO</th><th scope="col">Why</th></tr></thead><tbody>`
          + list.map(c => `<tr class="${done(c) ? "done" : ""}">${marks ? `<td><input type="checkbox" data-n="${checks.indexOf(c)}" aria-label="Reviewed: ${esc(c.item)}"${done(c) ? " checked" : ""}></td>` : ""}<td>${esc(c.date)}</td><td>${esc(c.supplier)}</td><td>${esc(c.item)}</td><td class="num">${usd2(c.total)}</td><td>${esc(c.po)}</td><td>${esc(c.why)}</td></tr>`).join("") + `</tbody></table></div>`; }).join("");
  }
  $("px-checks").addEventListener("change", e => {
    const n = e.target.dataset.n;
    if (n === undefined) return;
    marks.set(checkKey(checks[n]), e.target.checked); drawChecks();
    const again = $("px-checks").querySelector(`input[data-n="${n}"]`);
    if (again) again.focus();
  });
  drawChecks();
  $("px-view").addEventListener("change", e => { st.view = e.target.value; st.sort = null; st.shown = 200; st.open = new Set(); redraw(); });
  $("px-head").addEventListener("click", e => {
    const b = e.target.closest("button.sortbtn");
    if (!b) return;
    const col = b.dataset.col, cur = st.res.sort, c = st.res.columns.find(x => x.id === col);
    st.sort = cur.col === col ? { col, dir: -cur.dir } : { col, dir: c.dir || 1 };
    redraw();
    const again = $("px-head").querySelector(`button.sortbtn[data-col="${col}"]`);
    if (again) again.focus();
  });
  function toggle(tr) {
    const k = tr.dataset.k;
    if (st.open.has(k)) st.open.delete(k); else st.open.add(k);
    drawBody(st.res);
    const again = [...$("px-body").querySelectorAll("tr.drow")].find(x => x.dataset.k === k);
    if (again) again.focus();
  }
  $("px-body").addEventListener("click", e => { const tr = e.target.closest("tr.drow"); if (tr) toggle(tr); });
  $("px-body").addEventListener("keydown", e => { const tr = e.target.closest("tr.drow"); if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(tr); } });
  $("px-more").addEventListener("click", () => { st.shown += 200; drawBody(st.res); $("px-count").textContent = $("px-count").textContent.replace(/; showing the first [\d,]+/, `; showing the first ${Math.min(st.shown, st.res.rows.length).toLocaleString()}`); });
  redraw();
  return { redraw, drawChecks, setQuery: q => { st.q = q; st.shown = 200; redraw(); }, csvRows: () => E.purchaseRows(st.res), view: () => st.view, totals: () => st.res.totals };
}

/* ---------- the Explore panel: fund cards, period, tabs ---------- */
let exploreApi = null;   // {open(tab)}: set once the panel is built; the navigation and in-page links use it
function buildExplorer() {
  const X = D.explorer, P = D.purchase_x, E = Explorer;
  if (!X && !P) return [];
  const staff = !!M.staff;
  const lines = X ? E.assignKeys(E.decode(X)) : [];
  xLines = lines;
  const funds = X ? X.funds : [], nFunds = funds.length;
  const fundLabels = {};
  funds.forEach(f => { fundLabels[f] = M.funds[f] || f; });
  const FREE_TEXT = new Set(["supplier", "journal", "ldesc"]);   // free text is never carried in the staff edition
  const gridCols = E.GRID_COLUMNS.filter(c => !(staff && FREE_TEXT.has(c.id)));
  const dims = E.DIMENSIONS.filter(d => !(staff && (d.id === "vendor" || d.id === "cycle")));
  const hasVendors = !staff && lines.some(l => l.supplier);
  const hasAssessment = !!(X && F && F.assessment && (F.assessment.by_month || []).length);
  const TABS = [
    ...(X ? ["statement", "transactions", "analyze"] : []), ...(P ? ["purchases"] : []), ...(hasAssessment ? ["assessment"] : []),
  ];
  const TAB_LABEL = Object.fromEntries(Nav.EXPLORE_TABS.map(t => [t.tab, t.label]));

  /* notes and renamed vendors live in this browser only */
  const edition = staff ? "staff" : "full";
  const storeKey = "ucdcf:" + (X ? X.store_id : M.core_name) + ":" + edition;
  let store = { notes: {}, vendors: {} }, storeOK = true;
  try { const t = localStorage.getItem(storeKey); if (t) { const r = E.readNotesFile(t); if (r.ok) store = { notes: r.notes, vendors: r.vendors }; } } catch (e) { storeOK = false; }
  function saveStore() {
    try { localStorage.setItem(storeKey, JSON.stringify(E.makeNotesFile(store, { core: M.core_name, staff, date: M.generated }))); storeOK = true; }
    catch (e) { storeOK = false; }
    storeNote();
  }
  /* the view you left (tab and pivot choices) is remembered too, apart from the notes */
  const uiKey = "ucdcf-ui:" + (X ? X.store_id : M.core_name) + ":" + edition;

  const presets = X ? E.presetPeriods(X.data_min, X.data_max, X.coverage) : [];
  const complete = X ? (X.complete_fys || []) : [];
  const startPreset = complete.length ? "fy" + complete[complete.length - 1] : "all";
  const S = {
    tab: TABS[0], fund: "all", from: "", to: "", q: { tx: "", pu: "" },
    pv: { dim: "category", split: "fy", measure: "opcost", roles: "all", pct: false, sort: null, open: new Set(), sel: new Set(), more: {}, res: null, lists: new Set() },
    gr: { colf: {}, cols: ["date", "fund", "account", "desc", "category", "supplier", "ldesc", "amount", "note"].filter(c => gridCols.some(g => g.id === c)),
      sort: { col: "date", dir: -1 }, shown: 200, focus: null, rows: [] },
  };
  const curFunds = () => (S.fund === "all" ? funds : [S.fund]);
  const ctx = () => ({ coverage: X && X.coverage, fundLabels, cycleLabels: (X && X.cycle_labels) || {}, renames: store.vendors });
  const filt = extra => ({ funds: curFunds(), nFunds, roles: "all", dataMin: X.data_min, dataMax: X.data_max, ...extra });
  const money = (v, m) => (m === false ? Math.round(v).toLocaleString() : usd(v));
  const optionList = (list, cur) => list.map(o => `<option value="${esc(o.id)}"${o.id === cur ? " selected" : ""}>${esc(o.label)}</option>`).join("");
  const periodOK = () => !!X && !!E.parseISO(S.from) && !!E.parseISO(S.to) && S.from <= S.to;

  /* ===== the panel ===== */
  const panel = el("section", { id: "explore", className: "xsec" });
  panel.setAttribute("aria-labelledby", "x-h");
  panel.innerHTML = `<h2 id="x-h">Explore your data</h2>
    <p class="lede">One place to dig into the numbers, with nothing to load and nothing sent anywhere. ${X ? "Pick a fund and a period; every tab below follows them. " : ""}Use the search box to find lines, and the tabs to change how you look at them.</p>
    <div class="xbar" id="x-bar">
      ${X ? `<div class="fcards" id="x-cards" role="group" aria-label="Choose a fund"></div>
      <p class="note" id="x-cardnote"></p>
      <div class="xrow">
        <label for="x-from">From <input type="date" id="x-from"></label>
        <label for="x-to">To <input type="date" id="x-to"></label>
        <div class="toggle" id="x-presets" role="group" aria-label="One-click periods"></div>
      </div>` : ""}
      <div class="xrow"><label for="x-q">Search <input type="search" id="x-q" class="wide"></label><span class="note" id="x-qhelp"></span></div>
      <div id="x-warn" class="banner info" role="status" hidden></div>
    </div>
    <div class="tabrow no-print">
      <div role="tablist" id="x-tabs" aria-label="Explore views">${TABS.map(t => `<button type="button" role="tab" id="tab-${t}" data-tab="${t}" aria-controls="tp-${t}" aria-selected="false" tabindex="-1">${esc(TAB_LABEL[t])}</button>`).join("")}</div>
      <div class="tabtools">
        <button type="button" class="act" id="x-csv">Download CSV</button>
        <details class="notesmenu" id="x-agent"><summary>Export → Agent</summary><div>
          <p class="note">Saves a prompt that tells an AI agent where your data files are and what you are looking at now. The numbers stay in the files.</p>
          <label for="x-agent-q">Your question (optional)</label>
          <textarea id="x-agent-q" rows="3" maxlength="2000" placeholder="What drove the rise in lab supplies this year?"></textarea>
          <button type="button" class="act" id="x-agent-save">Save prompt file</button>
          <button type="button" class="act" id="x-agent-copy">Copy prompt</button>
          <p class="note" id="x-agent-msg" role="status"></p>
          <p class="note">The agent must be able to open files on this computer (Claude Code, for example). Use only an AI service your campus allows for internal financial data.</p>
        </div></details>
        <button type="button" class="act" id="x-print">Print or save as PDF</button>
        <details class="notesmenu"><summary>Notes</summary><div>
          <p class="note" id="x-store-note"></p>
          <button type="button" class="act" id="x-export">Export notes</button>
          <input type="file" id="x-import" accept=".json,application/json" class="sr-focus"><label class="act filebtn" for="x-import">Import notes</label>
        </div></details>
      </div>
    </div>
    <p class="note printonly" id="x-printhead"></p>
    ${TABS.map(t => `<div role="tabpanel" id="tp-${t}" aria-labelledby="tab-${t}" hidden></div>`).join("")}`;
  const mount = document.getElementById("explore-mount");
  mount.replaceWith(panel);
  const $ = id => panel.querySelector("#" + id);
  const tp = t => panel.querySelector("#tp-" + t);
  const periodText = () => `${S.from} to ${S.to}`;
  const fundText = () => (S.fund === "all" ? "all funds" : fundLabels[S.fund]);

  function storeNote(msg) {
    const n = Object.keys(store.notes).filter(k => !k.startsWith("check|")).length, v = Object.keys(store.vendors).length;
    $("x-store-note").innerHTML = `<b>Notes and renamed vendors are saved in this browser only</b>, not in this file${staff ? " (the staff edition keeps its own, separate from the full dashboard's)" : ""}. `
      + (storeOK ? `Now saved: ${n} note${n === 1 ? "" : "s"}${staff ? "" : ` and ${v} renamed vendor${v === 1 ? "" : "s"}`}. ` : `<span class="neg">This browser is not letting the page save anything (a private window can do that), so notes will be lost when you close it. Use Export notes to keep them.</span> `)
      + `Export notes saves a small file you can keep or open in another browser with Import notes. ${msg ? `<span role="status"><b>${esc(msg)}</b></span>` : ""}`;
  }

  /* ===== tabs: one view at a time, remembered in the address and in this browser ===== */
  const dirty = new Set(TABS);
  const draw = {};
  function saveUi() {
    try { localStorage.setItem(uiKey, JSON.stringify({ tab: S.tab, dim: S.pv.dim, split: S.pv.split, measure: S.pv.measure, roles: S.pv.roles, pct: S.pv.pct ? "1" : "0" })); } catch (e) { /* not saved: fine */ }
  }
  function writeHash() {
    const p = { dim: S.pv.dim, split: S.pv.split, measure: S.pv.measure, roles: S.pv.roles, pct: S.pv.pct ? "1" : "0" };
    if (X) { if (S.fund !== "all") p.fund = S.fund; p.from = S.from; p.to = S.to; }
    if (S.tab !== "analyze") for (const k of ["dim", "split", "measure", "roles", "pct"]) delete p[k];
    try { history.replaceState(null, "", E.encodeHash(S.tab, p)); } catch (e) { /* a file opened some odd way: the address just isn't updated */ }
  }
  const OPENS_TX = "Typing here opens the Transactions tab with your search.";
  const TAB_HELP = { statement: OPENS_TX, transactions: SEARCH_HELP, analyze: OPENS_TX,
    purchases: SEARCH_HELP, assessment: OPENS_TX };
  function setSearchBox() {
    const box = $("x-q"), buying = S.tab === "purchases";
    box.value = buying ? S.q.pu : S.q.tx;
    box.placeholder = buying ? '(microtubes OR tips) NOT acme' : '(supplies OR "service contract") NOT freight';
    box.setAttribute("aria-label", buying ? "Search purchases" : "Search ledger lines");
    $("x-qhelp").textContent = (buying ? "Searching purchases. " : "Searching ledger lines. ") + (TAB_HELP[S.tab] || "");
  }
  function selectTab(t, opts) {
    if (!TABS.includes(t)) return;
    S.tab = t;
    for (const b of panel.querySelectorAll('#x-tabs [role="tab"]')) { const on = b.dataset.tab === t; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; }
    for (const k of TABS) tp(k).hidden = k !== t;
    setSearchBox();
    drawActive();
    saveUi(); writeHash();
    if (opts && opts.focus) panel.querySelector(`#tab-${t}`).focus();
  }
  function drawActive() { if (dirty.has(S.tab)) { dirty.delete(S.tab); draw[S.tab](); } }
  $("x-tabs").addEventListener("click", e => { const b = e.target.closest("[role=tab]"); if (b) selectTab(b.dataset.tab); });
  $("x-tabs").addEventListener("keydown", e => {
    const i = TABS.indexOf(S.tab);
    const to = { ArrowRight: (i + 1) % TABS.length, ArrowLeft: (i + TABS.length - 1) % TABS.length, Home: 0, End: TABS.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); selectTab(TABS[to], { focus: true });
  });
  function showLines(focus) {
    S.gr.focus = focus; S.gr.shown = 200;
    dirty.add("transactions");
    selectTab("transactions");
    if (panel.scrollIntoView) panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ===== fund cards, period ===== */
  function drawCards() {
    if (!X) return;
    if (!periodOK()) { $("x-cards").innerHTML = ""; return; }
    const nets = E.fundNets(lines, { funds, from: S.from, to: S.to, dataMin: X.data_min, dataMax: X.data_max });
    const stAll = E.statement(lines, { from: S.from, to: S.to, filter: { funds, nFunds, roles: "all", dataMin: X.data_min, dataMax: X.data_max }, ctx: ctx(), fyOpening: X.fy_opening, yearTotals: !!X.year_total_rows });
    const fundNote = staff && nFunds > 1 ? "net before personnel costs" : "net for the period";
    const card = (id, name, code, net, closing, note) => `<button type="button" class="fcard${S.fund === id ? " on" : ""}" data-fund="${esc(id)}" aria-pressed="${S.fund === id}">
      <span class="fn">${esc(name)}</span>${code ? `<span class="fc">${esc(code)}</span>` : ""}
      <span class="fv ${cls(net)}">${usd(net)}</span><span class="fs">${note || "net for the period"}${closing != null ? ` · closing ${usd(closing)}` : ""}</span></button>`;
    $("x-cards").innerHTML = card("all", "All funds", nFunds > 1 ? "combined" : "", nets.all.net, stAll.closing)
      + (nFunds > 1 ? funds.map(f => card(f, fundLabels[f], fundLabels[f] === f ? "" : f, nets.byFund[f].net, null, fundNote)).join("") : "");
    $("x-cardnote").textContent = "Net is money in minus money out for the period (a surplus is positive). A closing balance appears only where the Department P&L supports it, and only for all funds together."
      + (staff && nFunds > 1 ? " In this edition personnel is carried as yearly totals for all funds together, so the funds above do not add up to the combined figure." : "");
  }
  function drawBar() {
    if (X) {
      $("x-from").value = S.from; $("x-to").value = S.to;
      $("x-presets").innerHTML = presets.map(p => `<button type="button" data-id="${esc(p.id)}" aria-pressed="${p.from === S.from && p.to === S.to}" class="${p.from === S.from && p.to === S.to ? "on" : ""}">${esc(p.label)}</button>`).join("");
      const msgs = [];
      if (!E.parseISO(S.from) || !E.parseISO(S.to)) msgs.push("Enter a valid From and To date.");
      else if (S.from > S.to) msgs.push("From is after To, so no lines are chosen.");
      else { const w = E.partialWarning(S.from, S.to, X.coverage); if (w) msgs.push(w); }
      const w = $("x-warn");
      w.hidden = !msgs.length; w.textContent = msgs.join(" ");
    }
    $("x-printhead").textContent = `${TAB_LABEL[S.tab]} · ${X ? `Period ${periodText()} · ${fundText()} · ` : ""}${M.core_name} · generated ${M.generated}`;
    drawCards();
  }
  function redrawAll() { drawBar(); TABS.forEach(t => dirty.add(t)); drawActive(); writeHash(); }
  function setPeriod(from, to) { S.from = from; S.to = to; S.pv.open = new Set(); S.pv.sel = new Set(); S.pv.lists = new Set(); S.gr.shown = 200; redrawAll(); }
  function usePreset(id) { const p = presets.find(x => x.id === id); if (p) setPeriod(p.from, p.to); }
  if (X) {
    $("x-presets").addEventListener("click", e => { const b = e.target.closest("button[data-id]"); if (b) usePreset(b.dataset.id); });
    ["x-from", "x-to"].forEach(id => $(id).addEventListener("change", () => setPeriod($("x-from").value, $("x-to").value)));
    $("x-cards").addEventListener("click", e => {
      const b = e.target.closest("button[data-fund]");
      if (!b) return;
      S.fund = b.dataset.fund; S.pv.open = new Set(); S.pv.sel = new Set(); S.pv.lists = new Set(); S.gr.shown = 200;
      redrawAll();
      const again = panel.querySelector(`#x-cards button[data-fund="${CSS.escape(S.fund)}"]`);
      if (again) again.focus();
    });
  }

  /* ===== statement tab ===== */
  let lastStatement = null, stChart = null;
  if (X) {
    tp("statement").innerHTML = `<p class="tabintro">See money in, money out and the balance for the period and fund above, month by month. Click a month, a bar in the chart or a category to see the lines behind it.</p><div id="st-out"></div>`;
    draw.statement = drawStatement;
  }
  function drawStatement() {
    if (stChart) { stChart.destroy(); stChart = null; }
    if (!periodOK()) { $("st-out").innerHTML = ""; return; }
    const st = E.statement(lines, { from: S.from, to: S.to, filter: filt({ roles: "all" }), ctx: ctx(), fyOpening: X.fy_opening, yearTotals: !!X.year_total_rows });
    lastStatement = st;
    const kpi = (l, v, n, c) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v ${c || ""}">${v}</div><div class="n">${esc(n || "")}</div></div>`;
    let h = `<div class="grid g4">${st.opening != null ? kpi("Opening balance", usd(st.opening), "at " + S.from) : ""}${kpi("Money in", usd(st.in), "credits")}${kpi("Money out", usd(st.out), "debits")}${kpi("Net", usd(st.net), "in minus out", cls(st.net))}${st.closing != null ? kpi("Closing balance", usd(st.closing), "at " + st.asOf) : ""}</div>`;
    h += st.opening != null
      ? `<p class="note">Balances come from the Department P&amp;L's balance for the start of the fiscal year, rolled forward with the ledger's lines, for all of the core's funds together. Surplus is positive.</p>`
      : `<p class="note"><b>No opening or closing balance.</b> ${esc(st.balanceWhy)}</p>`;
    if (st.aggExcluded) h += `<p class="note">Yearly personnel totals are left out: this period or fund choice does not cover whole fiscal years for all funds.</p>`;
    h += `<div id="st-chartbox"></div>`;
    const rowAttrs = (kind, key) => `class="click" tabindex="0" role="button" data-kind="${kind}" data-key="${esc(key)}"`;
    const bars = (list, kind) => {
      const mx = Math.max(0, ...list.map(r => r.value)) || 1;
      return `<table><tbody>${list.map(r => `<tr ${rowAttrs(kind, r.key)}><td>${esc(r.label)}</td><td class="barcell"><span class="hbar ${kind === "in" ? "in" : "out"}" aria-hidden="true"><i style="width:${(r.value / mx * 100).toFixed(1)}%"></i></span></td><td class="num">${usd(r.value)}</td></tr>`).join("") || `<tr><td class="note">Nothing ${kind === "in" ? "came in" : "went out"}.</td></tr>`}</tbody></table>`;
    };
    h += `<div class="grid g2"><div><h4>Month by month</h4><table><thead><tr><th scope="col">Month</th><th scope="col" class="num">In</th><th scope="col" class="num">Out</th><th scope="col" class="num">Net</th></tr></thead><tbody>`
      + st.months.map(m => `<tr ${m.key === "~" ? "" : rowAttrs("month", m.key)}><td>${esc(m.label)}</td><td class="num">${usd(m.in)}</td><td class="num">${usd(m.out)}</td><td class="num ${cls(m.net)}">${usd(m.net)}</td></tr>`).join("")
      + `<tr class="total"><td><b>Total</b></td><td class="num"><b>${usd(st.in)}</b></td><td class="num"><b>${usd(st.out)}</b></td><td class="num ${cls(st.net)}"><b>${usd(st.net)}</b></td></tr></tbody></table></div>`
      + `<div><h4>Where it came from</h4>${bars(st.came, "in")}<h4>Where it went</h4>${bars(st.went, "out")}</div></div>`;
    $("st-out").innerHTML = h;
    const ms = st.months.filter(m => m.key !== "~");
    if (ms.length && typeof Chart !== "undefined") {
      const bal = [];
      if (st.opening != null && st.months.length === ms.length) { let run = st.opening; for (const m of ms) { run += m.net; bal.push(run); } }
      const ds = [{ type: "bar", label: "Money in", data: ms.map(m => m.in), backgroundColor: GOOD, borderRadius: 3 },
        { type: "bar", label: "Money out", data: ms.map(m => m.out), backgroundColor: BAD, borderRadius: 3 }];
      const scales = { y: moneyAxis(), x: { grid: { display: false } } };
      if (bal.length) {
        ds.push({ type: "line", label: "Running balance (right axis)", data: bal, borderColor: GOLD, backgroundColor: GOLD, yAxisID: "y2", tension: 0.25, pointRadius: 2 });
        scales.y2 = { position: "right", ticks: { callback: v => usdk(v) }, grid: { drawOnChartArea: false } };
      }
      stChart = new Chart(canvas($("st-chartbox"), "short"), { type: "bar", data: { labels: ms.map(m => m.label), datasets: ds },
        options: { maintainAspectRatio: false, scales, plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: c => `${c.dataset.label}: ${usd(c.parsed.y)}` } } } } });
      clickChart(stChart, i => { if (ms[i]) showLines({ month: ms[i].key, text: "Month: " + E.monthLabel(ms[i].key) }); });
    }
  }
  function statementPick(tr) {
    const { kind, key } = tr.dataset;
    showLines(kind === "month" ? { month: key, text: "Month: " + E.monthLabel(key) }
      : { category: key, sign: kind, text: "Category: " + key + (kind === "in" ? " (money in)" : " (money out)") });
  }
  if (X) {
    $("st-out").addEventListener("click", e => { const tr = e.target.closest("tr.click"); if (tr) statementPick(tr); });
    $("st-out").addEventListener("keydown", e => {
      const tr = e.target.closest && e.target.closest("tr.click");
      if (tr && e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); statementPick(tr); }
    });
  }
  function statementCsv() {
    const st = lastStatement;
    if (!st) return;
    const rows = [["Statement", S.from + " to " + S.to, fundText()], []];
    if (st.opening != null) rows.push(["Opening balance", st.opening]);
    rows.push(["Money in", st.in], ["Money out", st.out], ["Net", st.net]);
    if (st.closing != null) rows.push(["Closing balance", st.closing]);
    else rows.push(["No opening or closing balance", st.balanceWhy]);
    rows.push([], ["Month", "In", "Out", "Net"], ...st.months.map(m => [m.label, m.in, m.out, m.net]),
      [], ["Where it came from", "Amount"], ...st.came.map(r => [r.label, r.value]),
      [], ["Where it went", "Amount"], ...st.went.map(r => [r.label, r.value]));
    downloadCsv("statement", rows);
  }

  /* ===== transactions tab ===== */
  let timer = null;
  const later = fn => { clearTimeout(timer); timer = setTimeout(fn, 150); };
  if (X) {
    tp("transactions").innerHTML = `<p class="tabintro">Look through every ledger line in the period and fund above. Type in the search box at the top (words must all match, or combine them with AND, OR, NOT and brackets), filter any column, click a heading to sort, and add a note to a line.</p>
      <div class="xrow no-print">
        <details class="colpick"><summary>Columns</summary><div>${gridCols.map(c => `<label><input type="checkbox" class="gr-col" value="${esc(c.id)}"${S.gr.cols.includes(c.id) ? " checked" : ""}> ${esc(c.label)}</label>`).join("")}</div></details>
        <button type="button" class="act" id="gr-clear">Clear search and filters</button>
      </div>
      <div id="gr-chips"></div>
      <div id="gr-count" class="note" role="status"></div>
      <div id="gr-bars" hidden></div>
      <div style="overflow-x:auto"><table class="gr" id="gr-table"><thead id="gr-head"></thead><tbody id="gr-body"></tbody></table></div>
      <p><button type="button" class="act no-print" id="gr-more" hidden>Show 200 more</button></p>
      <details class="vnames no-print" id="vn" ${hasVendors ? "" : "hidden"}><summary>Vendor names</summary><div id="vn-body"></div></details>
      <p class="note">Amounts are as posted: costs are positive and income is negative. Journal names and line descriptions are the ledger's own words.${staff ? " In the staff edition the lines carry no supplier, journal name or description, and personnel is not listed line by line." : ""}</p>`;
    draw.transactions = drawGrid;
  }
  const grBars = X ? resultBars($("gr-bars"), [{ name: "out", label: "Money out", color: BAD }, { name: "in", label: "Money in", color: GOOD }],
    (b, step) => { if (step === "month") { S.gr.focus = { month: b.key, text: "Month: " + E.monthLabel(b.key) }; S.gr.shown = 200; drawGrid(); } }) : null;
  function gridSource() {
    const fo = S.gr.focus;
    if (fo && fo.ids) return [...fo.ids].map(i => lines[i]).filter(l => l && !l.agg);
    const f = filt({ roles: "all", from: S.from, to: S.to, excludeAgg: true });
    if (fo) { if (fo.month) f.month = fo.month; if (fo.category) { f.category = fo.category; f.sign = fo.sign; } }
    return E.selectLines(lines, f).lines;
  }
  function drawGridHead() {
    const cols = gridCols.filter(c => S.gr.cols.includes(c.id));
    $("gr-head").innerHTML = `<tr>${cols.map(c => {
      const on = S.gr.sort.col === c.id;
      return `<th scope="col" class="${c.num ? "num" : ""}" aria-sort="${on ? (S.gr.sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" class="sortbtn" data-col="${esc(c.id)}">${esc(c.label)}${on ? (S.gr.sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
    }).join("")}</tr><tr class="filterrow no-print">${cols.map(c => `<th><input type="text" data-col="${esc(c.id)}" aria-label="Filter ${esc(c.label)}" placeholder="${c.id === "amount" ? ">100" : "filter"}" value="${esc(S.gr.colf[c.id] || "")}"></th>`).join("")}</tr>`;
  }
  function noteCell(l) {
    const t = store.notes[l.key];
    return `<button type="button" class="notebtn" data-k="${esc(l.key)}" aria-label="${t ? "Edit note" : "Add note"} for this line">${t ? esc(t) : "Add note"}</button>`;
  }
  function gridRowHTML(l, cols) {
    return `<tr>${cols.map(c => {
      if (c.id === "note") return `<td class="notecell">${noteCell(l)}</td>`;
      if (c.id === "amount") return `<td class="num">${usd2(l.amount)}</td>`;
      return `<td>${esc(E.cellText(l, c.id, { renames: store.vendors }))}</td>`;
    }).join("")}</tr>`;
  }
  function drawGrid() {
    const cols = gridCols.filter(c => S.gr.cols.includes(c.id));
    drawGridHead();
    $("gr-chips").innerHTML = S.gr.focus ? `<span class="chip" role="status">Showing: ${esc(S.gr.focus.text)} <button type="button" class="chipx" aria-label="Remove this filter: ${esc(S.gr.focus.text)}">✕</button></span>` : "";
    drawGridBody(cols);
  }
  function drawGridBody(cols) {
    cols = cols || gridCols.filter(c => S.gr.cols.includes(c.id));
    if (!S.gr.focus || !S.gr.focus.ids) { if (!periodOK()) { $("gr-body").innerHTML = ""; $("gr-count").textContent = ""; $("gr-more").hidden = true; grBars.clear(); return; } }
    const base = gridSource();
    const rows = E.gridLines(base, { query: S.q.tx, colFilters: S.gr.colf, cols: gridCols.map(c => c.id), sort: S.gr.sort, ctx: { renames: store.vendors, notes: store.notes } });
    S.gr.rows = rows;
    const shown = rows.slice(0, S.gr.shown);
    $("gr-body").innerHTML = shown.map(l => gridRowHTML(l, cols)).join("") || `<tr><td colspan="${cols.length}" class="note">No lines match.${staff && S.gr.focus && S.gr.focus.category ? " Personnel is shown as yearly totals only in this edition." : ""}</td></tr>`;
    const sum = rows.reduce((a, l) => a + l.amount, 0);
    $("gr-count").textContent = `${rows.length.toLocaleString()} matching line${rows.length === 1 ? "" : "s"} of ${base.length.toLocaleString()} ${S.gr.focus && S.gr.focus.ids ? "chosen" : "in the period"}${shown.length < rows.length ? `; showing the first ${shown.length.toLocaleString()}` : ""}. Total of matching lines: ${usd2(sum)}.`;
    $("gr-more").hidden = shown.length >= rows.length;
    const fo = S.gr.focus, whole = !(fo && (fo.ids || fo.month));   // chosen lines or one month: cover just those
    grBars.draw(rows, { from: whole ? (S.from > X.data_min ? S.from : X.data_min) : "", to: whole ? (S.to < X.data_max ? S.to : X.data_max) : "",
      values: { out: l => E.lineValue(l, "out"), in: l => E.lineValue(l, "in") }, title: "Matching lines",
      note: "Money out is charges and money in is income and credits, by ledger date. Click a monthly bar to list only that month. Carry-forward balances are not drawn." });
  }
  function gridCsv() {
    const cols = gridCols.filter(c => S.gr.cols.includes(c.id)), cx = { renames: store.vendors, notes: store.notes };
    downloadCsv("transactions", [cols.map(c => c.label), ...S.gr.rows.map(l => cols.map(c => (c.id === "amount" ? l.amount : E.cellText(l, c.id, cx))))]);
  }
  if (X) {
    $("gr-head").addEventListener("input", e => {
      const i = e.target.closest("input[data-col]");
      if (i) { S.gr.colf[i.dataset.col] = i.value; S.gr.shown = 200; later(() => drawGridBody()); }
    });
    $("gr-head").addEventListener("click", e => {
      const b = e.target.closest("button.sortbtn");
      if (!b) return;
      const col = b.dataset.col, cur = S.gr.sort;
      S.gr.sort = cur.col === col ? { col, dir: -cur.dir } : { col, dir: col === "amount" || col === "date" ? -1 : 1 };
      drawGridHead(); drawGridBody();
      const again = $("gr-head").querySelector(`button.sortbtn[data-col="${col}"]`);
      if (again) again.focus();
    });
    tp("transactions").querySelectorAll(".gr-col").forEach(c => c.addEventListener("change", () => {
      S.gr.cols = gridCols.filter(g => tp("transactions").querySelector(`.gr-col[value="${g.id}"]`).checked).map(g => g.id);
      if (!S.gr.cols.length) { c.checked = true; S.gr.cols = [c.value]; }
      drawGrid();
    }));
    $("gr-more").addEventListener("click", () => { S.gr.shown += 200; drawGridBody(); });
    $("gr-clear").addEventListener("click", () => { S.q.tx = ""; S.gr.colf = {}; S.gr.focus = null; if (S.tab === "transactions") $("x-q").value = ""; S.gr.shown = 200; drawGrid(); });
    $("gr-chips").addEventListener("click", e => { if (e.target.closest(".chipx")) { S.gr.focus = null; S.gr.shown = 200; drawGrid(); } });
    /* a note is edited in place: a text box where the button was */
    $("gr-body").addEventListener("click", e => {
      const b = e.target.closest("button.notebtn"), save = e.target.closest("button.notesave"), cancel = e.target.closest("button.notecancel");
      const cell = e.target.closest("td.notecell");
      if (!cell) return;
      if (b) {
        const key = b.dataset.k;
        cell.innerHTML = `<input type="text" class="noteinp" maxlength="500" aria-label="Note for this line" value="${esc(store.notes[key] || "")}" data-k="${esc(key)}"> <button type="button" class="act notesave">Save</button> <button type="button" class="act notecancel" data-k="${esc(key)}">Cancel</button>`;
        cell.querySelector("input").focus();
      } else if (save || cancel) {
        const inp = cell.querySelector("input"), key = (inp || cancel).dataset.k, l = lines.find(x => x.key === key);
        if (save) { const t = inp.value.trim(); if (t) store.notes[key] = t; else delete store.notes[key]; saveStore(); }
        cell.innerHTML = noteCell(l);
        cell.querySelector("button").focus();
      }
    });
    $("gr-body").addEventListener("keydown", e => {
      const inp = e.target.closest && e.target.closest("input.noteinp");
      if (!inp) return;
      if (e.key === "Enter") { e.preventDefault(); inp.parentElement.querySelector(".notesave").click(); }
      else if (e.key === "Escape") { e.preventDefault(); inp.parentElement.querySelector(".notecancel").click(); }
    });
  }

  /* ===== vendor names ===== */
  function drawVendors() {
    if (!hasVendors) return;
    const totals = new Map();
    for (const l of lines) if (l.supplier) totals.set(l.supplier, (totals.get(l.supplier) || 0) + Math.abs(l.amount));
    const names = [...totals.keys()].sort((a, b) => totals.get(b) - totals.get(a));
    const q = (($("vn-q") || {}).value || "").toLowerCase();
    const list = names.filter(n => !q || (n + " " + (store.vendors[n] || "")).toLowerCase().includes(q));
    $("vn-body").innerHTML = `<p class="note">Rename a vendor for display here: in the pivot table, the grid and its search. The ledger is not changed, and the original name is kept. ${names.length.toLocaleString()} vendors in the ledger.</p>
      <label for="vn-q">Find a vendor <input type="search" id="vn-q" value="${esc(q)}"></label>
      <table><thead><tr><th scope="col">Name in the ledger</th><th scope="col">Show as</th></tr></thead><tbody>`
      + list.slice(0, 100).map(n => `<tr><td>${esc(n)}</td><td><input type="text" class="vnin" data-name="${esc(n)}" maxlength="120" aria-label="Show ${esc(n)} as" placeholder="${esc(n)}" value="${esc(store.vendors[n] || "")}"></td></tr>`).join("")
      + `</tbody></table>${list.length > 100 ? `<p class="note">The 100 largest of ${list.length} matching vendors; search to find another.</p>` : ""}`;
  }
  if (X) {
    $("vn-body").addEventListener("change", e => {
      const i = e.target.closest("input.vnin");
      if (!i) return;
      const v = i.value.trim();
      if (v && v !== i.dataset.name) store.vendors[i.dataset.name] = v; else delete store.vendors[i.dataset.name];
      saveStore(); dirty.add("analyze"); if (S.tab === "analyze") drawActive(); drawGridBody();
    });
    $("vn-body").addEventListener("input", e => { if (e.target.id === "vn-q") { const pos = e.target.selectionStart; later(() => { drawVendors(); const q = $("vn-q"); q.focus(); q.setSelectionRange(pos, pos); }); } });
  }

  /* ===== analyze tab: pivot table ===== */
  const PRESETS = [
    { label: "Operating costs by category by fiscal year", dim: "category", split: "fy", measure: "opcost", roles: "all", period: "all" },
    { label: "Payroll by pay cycle by fiscal year", dim: "cycle", split: "fy", measure: "opcost", roles: "all", period: "all", full: true },
    { label: "Top vendors", dim: "vendor", split: "none", measure: "opcost", roles: "all", period: "last12", full: true },
    { label: "Category vs a year earlier", dim: "category", split: "yoy", measure: "opcost", roles: "all", period: "last12" },
    { label: "Revenue by category by month", dim: "category", split: "month", measure: "in", roles: "income", period: "last12" },
  ].filter(p => !(staff && p.full) && !(p.dim === "vendor" && !hasVendors));
  const DEFINITIONS = {
    opcost: "Operating costs, net of credits: expense accounts (class 5), with credits such as vacation usage netted against costs. Revenue, the campus income assessment, bad-debt write-offs, appropriations and other transfers are not included. This is the same total as \"Total expense\" in the overview.",
    out: "Money out: every line that is a debit, as posted, before any credits are netted. The carry-forward account is left out.",
    in: "Money in: every line that is a credit, as posted. The carry-forward account is left out.",
    net: "Net: money in minus money out. The carry-forward account is left out.",
    count: "Number of ledger lines.",
  };
  if (X) {
    tp("analyze").innerHTML = `<p class="tabintro">Choose what to group by and split by, and the table redraws at once. Click a row to see its lines; tick rows to add them up. Every choice is remembered in the address, so you can bookmark a view.</p>
      <div class="toggle no-print" id="pv-presets" role="group" aria-label="Ready-made tables">${PRESETS.map((p, i) => `<button type="button" data-i="${i}">${esc(p.label)}</button>`).join("")}</div>
      <div class="xrow no-print">
        <label for="pv-dim">Group by <select id="pv-dim">${optionList(dims, S.pv.dim)}</select></label>
        <label for="pv-split">Split columns by <select id="pv-split">${optionList(E.SPLITS, S.pv.split)}</select></label>
        <label for="pv-measure">Measure <select id="pv-measure">${optionList(E.MEASURES, S.pv.measure)}</select></label>
        <label for="pv-roles">Lines <select id="pv-roles"><option value="all">All lines</option><option value="expense">Expense accounts only</option><option value="income">Revenue accounts only</option></select></label>
        <label class="chk"><input type="checkbox" id="pv-pct"> Percentages only</label>
      </div>
      <p class="note" id="pv-def"></p>
      <div id="pv-notes" class="note"></div>
      <div id="pv-selbar" class="selbar no-print" role="status" hidden></div>
      <div id="pv-out" style="overflow-x:auto"></div>
      <div id="pv-lists"></div>`;
    draw.analyze = drawPivot;
  }
  function pivotOpts() {
    const o = S.pv;
    return { dim: o.dim, split: o.split, measure: o.measure, percentOnly: o.pct, from: S.from, to: S.to, filter: filt({ roles: o.roles }), ctx: ctx() };
  }
  function fmtCell(v, res, col) {
    if (v == null) return "—";
    if (res.percentOnly) return col && col.computed ? (v * 100).toFixed(1) + " pts" : pct(v, 1);
    if (col && col.pct) return (v > 0 ? "+" : "") + (v * 100).toFixed(0) + "%";
    return money(v, res.money);
  }
  /* for costs a rise is bad, for income a rise is good; counts carry no colour */
  const changeClass = (v, measure) => (v == null || Math.abs(v) < 0.005 || measure === "count" ? "" : ((measure === "opcost" || measure === "out") === (v > 0) ? "neg" : "pos"));
  const linesTable = (ls, n) => {
    const rows = ls.slice(0, n);
    return `<table><thead><tr><th scope="col">Date</th><th scope="col">Account</th>${staff ? "" : `<th scope="col">Supplier</th><th scope="col">Line description</th>`}<th scope="col" class="num">Amount</th><th scope="col">Fund</th></tr></thead><tbody>`
      + rows.map(l => `<tr><td>${esc(l.agg ? "FY" + l.fy + " total" : l.date)}</td><td>${esc(l.account ? l.account + " " + l.desc : l.desc)}</td>${staff ? "" : `<td>${esc(E.cellText(l, "supplier", { renames: store.vendors }))}</td><td>${esc(l.ldesc)}</td>`}<td class="num">${usd2(l.amount)}</td><td>${esc(l.agg ? "all funds" : fundLabels[l.fund] || l.fund)}</td></tr>`).join("")
      + `</tbody></table>`;
  };
  const byDate = ls => ls.slice().sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.i - b.i));
  function drillHTML(r) {
    const all = byDate((r.members || []).map(i => lines[i]));
    const n = S.pv.more[r.key] || 100;
    return `<div class="note">${all.length} line${all.length === 1 ? "" : "s"} in the selected period${all.length > n ? `, newest ${n} shown` : ""}. <button type="button" class="act showtx" data-src="pv" data-key="${esc(r.key)}">Show in Transactions</button></div>`
      + linesTable(all, n) + (all.length > n ? `<button type="button" class="act more" data-key="${esc(r.key)}">Show 100 more</button>` : "");
  }
  function drawPivot() {
    const o = S.pv;
    $("pv-def").textContent = (DEFINITIONS[o.measure] || "") + (o.pct ? " Percentages only: every figure is a share of its column's total, no dollar amount is shown, and rows cannot be opened." : "");
    if (!periodOK()) { $("pv-out").innerHTML = ""; $("pv-notes").textContent = ""; $("pv-lists").innerHTML = ""; $("pv-selbar").hidden = true; return; }
    let res = E.pivot(lines, pivotOpts());
    if (o.sort) res = E.sortPivot(res, o.sort);
    o.res = res;
    const extra = o.dim === "vendor" && !hasVendors ? ["This ledger carries no supplier names. The standard GL Transaction Listing has none; the GL and Subledger Detail export does."] : [];
    $("pv-notes").innerHTML = [...res.notes, ...extra].map(n => esc(n)).join("<br>");
    if (!res.rows.length) { $("pv-out").innerHTML = `<p class="note">No lines match this period, these funds and this choice of lines.</p>`; $("pv-selbar").hidden = true; drawLists(); return; }
    const canOpen = !res.percentOnly, yoy = res.split === "yoy";
    const shown = res.rows.slice(0, 400);
    for (const k of [...o.sel]) if (!shown.some(r => r.key === k)) o.sel.delete(k);
    const spark = canOpen ? E.rowSeries(shown, lines, o.measure, S.from, S.to) : null;
    const sortBtn = (col, text, extra2) => {
      const on = o.sort && o.sort.col === col;
      return `<th scope="col" class="${extra2 || ""}" aria-sort="${on ? (o.sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" class="sortbtn" data-col="${esc(col)}">${esc(text)}${on ? (o.sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
    };
    const dimLabel = (dims.find(d => d.id === o.dim) || {}).label || "Group";
    const trendOn = canOpen && !yoy;
    const nCols = res.columns.length + 1 + (canOpen ? 1 : 0) + (res.showTotal ? 1 : 0) + (res.showShare ? 1 : 0) + (trendOn ? 1 : 0);
    const allOn = shown.length && shown.every(r => o.sel.has(r.key));
    let h = `<table class="pv"><caption class="sr">Pivot table, ${esc(dimLabel)}</caption><thead><tr>${canOpen ? `<th scope="col" class="selcol"><input type="checkbox" id="pv-all" aria-label="Select all rows"${allOn ? " checked" : ""}></th>` : ""}${sortBtn("label", dimLabel)}${res.columns.map((c, j) => sortBtn(j, c.label, "num")).join("")}${res.showTotal ? sortBtn("total", "Total", "num") : ""}${res.showShare ? sortBtn("share", "Share", "num") : ""}${trendOn ? `<th scope="col">Trend by month</th>` : ""}</tr></thead><tbody>`;
    shown.forEach((r, i) => {
      const open = canOpen && o.open.has(r.key), on = o.sel.has(r.key);
      const cells = r.cells.map((v, j) => {
        const col = res.columns[j];
        if (yoy && col.key === "change") return `<td class="num ${changeClass(v, o.measure)}">${v == null ? "—" : (v > 0 && !res.percentOnly ? "+" : "") + fmtCell(v, res, col)}</td>`;
        if (yoy && col.key === "changepct") {
          const isNew = Math.abs(r.cells[1] || 0) < 0.005 && Math.abs(r.cells[0] || 0) >= 0.005;
          return `<td class="num ${isNew ? "" : changeClass(v, o.measure)}">${isNew ? `<span class="newtag">new</span>` : fmtCell(v, res, col)}</td>`;
        }
        return `<td class="num ${v != null && v < 0 && !res.percentOnly ? "neg" : ""}">${fmtCell(v, res, col)}</td>`;
      }).join("");
      h += `<tr class="${canOpen ? "click" : ""}${on ? " picked" : ""}" data-i="${i}" ${canOpen ? `tabindex="0" role="button" aria-expanded="${open}" aria-label="${esc(r.label)}: show the lines"` : ""}>`
        + (canOpen ? `<td class="selcol"><input type="checkbox" class="pv-sel" data-key="${esc(r.key)}" aria-label="Select ${esc(r.label)}"${on ? " checked" : ""}></td>` : "")
        + `<td>${esc(r.label)}${canOpen ? ` <span class="lc" title="ledger lines">${(r.members || []).length.toLocaleString()}</span>` : ""}</td>${cells}`
        + (res.showTotal ? `<td class="num"><b>${fmtCell(r.total, res)}</b></td>` : "")
        + (res.showShare ? `<td class="num sharecell">${r.share == null ? "—" : pct(r.share, 1)} ${shareBar(r.share)}</td>` : "")
        + (trendOn ? `<td class="trend">${sparkSVG(spark.series.get(r.key) || [], `${r.label}: trend by month`)}</td>` : "") + `</tr>`;
      if (open) h += `<tr class="detail"><td colspan="${nCols}">${drillHTML(r)}</td></tr>`;
    });
    const tc = res.totals.cells.map((v, j) => `<td class="num"><b>${fmtCell(v, res, res.columns[j])}</b></td>`).join("");
    h += `<tr class="total">${canOpen ? "<td></td>" : ""}<td><b>Total</b></td>${tc}${res.showTotal ? `<td class="num"><b>${fmtCell(res.totals.total, res)}</b></td>` : ""}${res.showShare ? `<td class="num"><b>${res.totals.total == null ? "—" : pct(1, 1)}</b></td>` : ""}${trendOn ? "<td></td>" : ""}</tr></tbody></table>`;
    if (res.rows.length > shown.length) h += `<p class="note">Showing the ${shown.length} largest of ${res.rows.length} rows; Download CSV has them all. Totals include every row.</p>`;
    $("pv-out").innerHTML = h;
    drawSelBar();
    drawLists();
  }
  function selectedRows() { return (S.pv.res ? S.pv.res.rows : []).filter(r => S.pv.sel.has(r.key)); }
  function drawSelBar() {
    const bar = $("pv-selbar"), res = S.pv.res;
    const rows = selectedRows();
    if (!rows.length || !res || res.percentOnly) { bar.hidden = true; bar.innerHTML = ""; return; }
    const t = E.selectionTotals(rows);
    bar.hidden = false;
    bar.innerHTML = `<b>${t.rows} row${t.rows === 1 ? "" : "s"} selected</b> · ${t.lines.toLocaleString()} line${t.lines === 1 ? "" : "s"} · ${money(t.total, res.money)} <button type="button" class="act" id="pv-sel-list">List these lines</button> <button type="button" class="act" id="pv-sel-csv">Download these lines as CSV</button> <button type="button" class="act" id="pv-sel-clear">Clear</button>`;
  }
  /* recurring charges and the largest single charges, for the period and fund chosen */
  function drawLists() {
    const host = $("pv-lists");
    if (S.pv.pct || !periodOK()) { host.innerHTML = ""; return; }
    const base = { from: S.from, to: S.to, filter: filt({}) };
    const rec = staff ? [] : E.recurringCharges(lines, { ...base, renames: store.vendors });
    const big = E.largestCharges(lines, base);
    S.pv.recRows = rec; S.pv.bigRows = big;
    const open = k => S.pv.lists.has(k);
    let h = "";
    h += `<h4>Recurring charges</h4>`;
    if (staff) h += `<p class="note">Not shown in the staff edition: it carries no vendor names or line descriptions to recognise a repeating charge by, and personnel is shown only as yearly totals.</p>`;
    else if (!rec.length) h += `<p class="note">Nothing in this period and fund was charged in three or more different months.</p>`;
    else {
      h += `<p class="note">${rec[0].by === "vendor" ? "Vendors" : "Line descriptions on one account (this ledger has no vendor names)"} charged in three or more different months of the period, costs only. Click a row to see its lines.</p>`
        + `<table><thead><tr><th scope="col">${rec[0].by === "vendor" ? "Vendor" : "Charge"}</th><th scope="col" class="num">Months</th><th scope="col" class="num">Typical charge</th><th scope="col">Last charged</th><th scope="col" class="num">Total</th></tr></thead><tbody>`
        + rec.map((r, i) => `<tr class="click" data-list="rc" data-i="${i}" tabindex="0" role="button" aria-expanded="${open("rc:" + r.key)}"><td>${esc(r.label)}</td><td class="num">${r.months}</td><td class="num">${usd(r.typical)}</td><td>${esc(r.last)}</td><td class="num">${usd(r.total)}</td></tr>`
          + (open("rc:" + r.key) ? `<tr class="detail"><td colspan="5"><div class="note">${r.members.length} lines. <button type="button" class="act showtx" data-src="rc" data-key="${esc(r.key)}">Show in Transactions</button></div>${linesTable(byDate(r.members.map(i2 => lines[i2])), 100)}</td></tr>` : "")).join("")
        + `</tbody></table>`;
    }
    h += `<h4>Largest single charges</h4>`;
    if (!big.length) h += `<p class="note">No outgoing lines in this period and fund.</p>`;
    else {
      h += `<p class="note">The ${big.length} biggest single outgoing lines (debits) in the period.${staff ? " Personnel is not listed line by line in the staff edition, and lines carry no text." : ""} Click a row to see it.</p>`
        + `<table><thead><tr><th scope="col">Date</th><th scope="col">Account</th><th scope="col">Category</th>${staff ? "" : `<th scope="col">Supplier</th><th scope="col">Line description</th>`}<th scope="col" class="num">Amount</th></tr></thead><tbody>`
        + big.map((l, i) => `<tr class="click" data-list="lg" data-i="${i}" tabindex="0" role="button" aria-expanded="${open("lg:" + l.i)}"><td>${esc(l.date)}</td><td>${esc(l.account + " " + l.desc)}</td><td>${esc(l.category)}</td>${staff ? "" : `<td>${esc(E.cellText(l, "supplier", { renames: store.vendors }))}</td><td>${esc(l.ldesc)}</td>`}<td class="num">${usd2(l.amount)}</td></tr>`
          + (open("lg:" + l.i) ? `<tr class="detail"><td colspan="${staff ? 4 : 6}">${linesTable([l], 1)}<div class="note"><button type="button" class="act showtx" data-src="lg" data-key="${l.i}">Show in Transactions</button></div></td></tr>` : "")).join("")
        + `</tbody></table>`;
    }
    host.innerHTML = h;
  }
  function pivotCsv() {
    if (!S.pv.res) return;
    downloadCsv("pivot" + (S.pv.pct ? "-percent" : ""), E.pivotRows(S.pv.res, (dims.find(d => d.id === S.pv.dim) || {}).label || "Group"));
  }
  function linesCsv(part, ls) {
    const cols = gridCols.filter(c => c.id !== "note"), cx = { renames: store.vendors, notes: store.notes };
    downloadCsv(part, [cols.map(c => c.label), ...ls.map(l => cols.map(c => (c.id === "amount" ? l.amount : E.cellText(l, c.id, cx))))]);
  }
  function pivotChanged() { S.pv.sort = null; S.pv.open = new Set(); S.pv.sel = new Set(); S.pv.lists = new Set(); drawPivot(); saveUi(); writeHash(); }
  function toggleRow(tr) {
    const r = S.pv.res.rows[+tr.dataset.i];
    if (!r || S.pv.pct) return;
    if (S.pv.open.has(r.key)) S.pv.open.delete(r.key); else S.pv.open.add(r.key);
    drawPivot();
    const again = $("pv-out").querySelector(`tr.click[data-i="${tr.dataset.i}"]`);
    if (again) again.focus();
  }
  function toggleList(tr) {
    const kind = tr.dataset.list, i = +tr.dataset.i;
    const k = kind === "rc" ? "rc:" + S.pv.recRows[i].key : "lg:" + S.pv.bigRows[i].i;
    if (S.pv.lists.has(k)) S.pv.lists.delete(k); else S.pv.lists.add(k);
    drawLists();
    const again = $("pv-lists").querySelector(`tr.click[data-list="${kind}"][data-i="${i}"]`);
    if (again) again.focus();
  }
  function showTx(btn) {
    const src = btn.dataset.src, key = btn.dataset.key;
    if (src === "pv") { const r = S.pv.res.rows.find(x => x.key === key); showLines({ ids: new Set(r.members), text: `${r.label} (${r.members.length} lines)` }); }
    else if (src === "rc") { const r = S.pv.recRows.find(x => x.key === key); showLines({ ids: new Set(r.members), text: `${r.label}, recurring charges (${r.members.length} lines)` }); }
    else { const l = lines[+key]; showLines({ ids: new Set([l.i]), text: `the ${usd2(l.amount)} charge on ${l.date}` }); }
  }
  if (X) {
    $("tp-analyze").addEventListener("click", e => {
      const t = e.target;
      const sb = t.closest("button.sortbtn"), more = t.closest("button.more"), stx = t.closest("button.showtx");
      if (stx) { showTx(stx); return; }
      if (t.closest("#pv-all")) { const on = t.checked; for (const r of S.pv.res.rows.slice(0, 400)) { if (on) S.pv.sel.add(r.key); else S.pv.sel.delete(r.key); } drawPivot(); return; }
      const cb = t.closest("input.pv-sel");
      if (cb) { if (cb.checked) S.pv.sel.add(cb.dataset.key); else S.pv.sel.delete(cb.dataset.key); drawPivot(); const again = $("pv-out").querySelector(`input.pv-sel[data-key="${CSS.escape(cb.dataset.key)}"]`); if (again) again.focus(); return; }
      if (t.closest("#pv-sel-list")) { const rows = selectedRows(); showLines({ ids: new Set(E.selectionLines(rows, lines).map(l => l.i)), text: `${rows.length} selected row${rows.length === 1 ? "" : "s"}` }); return; }
      if (t.closest("#pv-sel-csv")) { linesCsv("pivot-selected-lines", E.selectionLines(selectedRows(), lines)); return; }
      if (t.closest("#pv-sel-clear")) { S.pv.sel = new Set(); drawPivot(); return; }
      if (sb) {
        const col = sb.dataset.col === "label" || sb.dataset.col === "total" || sb.dataset.col === "share" ? sb.dataset.col : +sb.dataset.col;
        const cur = S.pv.sort;
        S.pv.sort = cur && cur.col === col ? { col, dir: -cur.dir } : { col, dir: col === "label" ? 1 : -1 };
        drawPivot();
        const again = $("pv-out").querySelector(`button.sortbtn[data-col="${sb.dataset.col}"]`);
        if (again) again.focus();
        return;
      }
      if (more) { S.pv.more[more.dataset.key] = (S.pv.more[more.dataset.key] || 100) + 100; drawPivot(); return; }
      const lt = t.closest("#pv-lists tr.click");
      if (lt) { toggleList(lt); return; }
      const tr = t.closest("#pv-out tr.click");
      if (tr && !t.closest(".detail") && !t.closest("input")) toggleRow(tr);
    });
    $("tp-analyze").addEventListener("keydown", e => {
      const tr = e.target.closest && e.target.closest("tr.click");
      if (!tr || e.target !== tr || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault();
      if (tr.dataset.list) toggleList(tr); else toggleRow(tr);
    });
    [["pv-dim", "dim"], ["pv-split", "split"], ["pv-measure", "measure"], ["pv-roles", "roles"]].forEach(([id, k]) => $(id).addEventListener("change", e => { S.pv[k] = e.target.value; pivotChanged(); }));
    $("pv-pct").addEventListener("change", e => { S.pv.pct = e.target.checked; pivotChanged(); });
    $("pv-presets").addEventListener("click", e => {
      const b = e.target.closest("button[data-i]");
      if (!b) return;
      const p = PRESETS[+b.dataset.i];
      Object.assign(S.pv, { dim: p.dim, split: p.split, measure: p.measure, roles: p.roles, sort: null, open: new Set(), sel: new Set(), lists: new Set() });
      $("pv-dim").value = p.dim; $("pv-split").value = p.split; $("pv-measure").value = p.measure; $("pv-roles").value = p.roles;
      usePreset(p.period); saveUi();
    });
  }

  /* ===== purchases and assessment tabs ===== */
  let pvx = null, assessRows = null;
  if (P) {
    draw.purchases = () => {
      if (!pvx) {
        pvx = buildPurchasesView(tp("purchases"), X ? { get: () => ({ from: S.from, to: S.to, funds: S.fund === "all" ? null : [S.fund], openBelow: X.data_min }), text: () => `${periodText()}, ${fundText()}` } : null,
          { has: k => k in store.notes, set: (k, on) => { if (on) store.notes[k] = "reviewed"; else delete store.notes[k]; saveStore(); } });
        if (S.q.pu) pvx.setQuery(S.q.pu);
      } else pvx.redraw();
    };
  }
  if (hasAssessment) draw.assessment = () => { if (!assessRows) assessRows = assessmentPanel(tp("assessment")); };

  /* ===== search box, CSV, print, notes ===== */
  $("x-q").addEventListener("input", e => {
    const v = e.target.value;
    if (S.tab === "purchases") { S.q.pu = v; later(() => pvx && pvx.setQuery(v)); return; }
    S.q.tx = v; S.gr.shown = 200;
    if (S.tab !== "transactions" && v.trim()) { dirty.add("transactions"); selectTab("transactions"); } else later(() => drawGridBody());
  });
  $("x-csv").addEventListener("click", () => {
    if (S.tab === "statement") statementCsv();
    else if (S.tab === "transactions") gridCsv();
    else if (S.tab === "analyze") pivotCsv();
    else if (S.tab === "purchases") { if (pvx) downloadCsv("purchases-" + pvx.view(), pvx.csvRows()); }
    else if (S.tab === "assessment" && assessRows) downloadCsv("assessment-by-month", assessRows);
  });
  /* where the page's own folder is: from the address when the file was opened directly, else as recorded by the build */
  function dataFolder() {
    if (location.protocol === "file:") {
      let d = location.pathname;
      try { d = decodeURIComponent(d); } catch (e) { /* keep it as it is */ }
      d = d.replace(/\/[^/]*$/, "");
      return /^\/[A-Za-z]:/.test(d) ? d.slice(1).replace(/\//g, "\\") : d;
    }
    return (M.agent || {}).folder || "";
  }
  function agentText() {
    const view = [`Tab: ${TAB_LABEL[S.tab]}`], buying = S.tab === "purchases", q = (buying ? S.q.pu : S.q.tx).trim();
    if (X) view.push(`Fund: ${S.fund === "all" ? "all funds" : `${fundLabels[S.fund]} (${S.fund})`}`, `Period: ${periodText()}`);
    if (S.tab === "transactions" || buying) view.push(q ? `Search: ${q} (words must all match unless joined by OR; NOT or - leaves a word out)` : "Search: none");
    if (S.tab === "transactions") {
      const cf = Object.entries(S.gr.colf).filter(c => c[1]).map(([c, t]) => `${c} "${t}"`);
      if (cf.length) view.push("Column filters: " + cf.join(", "));
      if (S.gr.focus) view.push("Showing: " + S.gr.focus.text);
      view.push(`Result: ${S.gr.rows.length.toLocaleString()} ledger lines adding up to ${usd2(S.gr.rows.reduce((a, l) => a + l.amount, 0))} as posted (costs positive, income negative)`);
    } else if (buying && pvx) {
      const t = pvx.totals();
      view.push(`Result: ${t.lines.toLocaleString()} purchase-order lines, ${usd2(t.total)} in total (goods ${usd2(t.goods)}, sales tax ${usd2(t.tax)}, freight ${usd2(t.freight)}), dated by purchase order`);
      const newest = P.rows.reduce((d, r) => (r[P.cols.indexOf("date")] > d ? r[P.cols.indexOf("date")] : d), "");
      if (!S.to || S.to > newest) view.push(`The newest purchase order in the data is dated ${newest}, so the period really ends there`);
      if (X && S.from <= X.data_min) view.push("Order lines older than the first ledger date are included, so don't apply the start date to purchases.csv");
    } else if (S.tab === "statement" && lastStatement) view.push(`Result: money in ${usd2(lastStatement.in)}, money out ${usd2(lastStatement.out)}, net ${usd2(lastStatement.net)}`);
    else if (S.tab === "analyze") view.push(`Table: ${S.pv.dim} by ${S.pv.split}, measure ${S.pv.measure}`);
    return E.agentPrompt({ core: M.core_name, built: M.generated, staff, folder: dataFolder(), page: staff ? "dashboard_STAFF.html" : "dashboard.html",
      files: (M.agent || {}).files, view, question: $("x-agent-q").value });
  }
  $("x-agent-save").addEventListener("click", () => {
    const name = `${slug(M.short_name)}-agent-prompt-${M.generated}${staff ? "-staff" : ""}.md`;
    downloadFile(name, agentText(), "text/markdown;charset=utf-8", false);
    $("x-agent-msg").textContent = `Saved ${name} to your downloads. Tell your agent: "Read ${name} in my Downloads folder and answer my question."`;
  });
  $("x-agent-copy").addEventListener("click", async () => {
    let ok = true;
    try { await navigator.clipboard.writeText(agentText()); } catch (e) { ok = false; }
    $("x-agent-msg").textContent = ok ? "Copied. Paste it into your agent." : "This browser did not allow copying. Use Save prompt file instead.";
  });
  $("x-print").addEventListener("click", () => { document.body.classList.add("print-x"); window.print(); });
  window.addEventListener("afterprint", () => document.body.classList.remove("print-x"));
  $("x-export").addEventListener("click", () => downloadFile(`${slug(M.short_name)}-notes-${M.generated}${staff ? "-staff" : ""}.json`,
    JSON.stringify(E.makeNotesFile(store, { core: M.core_name, staff, date: M.generated }), null, 1), "application/json", false));
  $("x-import").addEventListener("change", async e => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const text = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = () => no(r.error); r.readAsText(f); }).catch(() => null);
    const r = text == null ? { ok: false, error: "That file could not be read." } : E.readNotesFile(text);
    e.target.value = "";
    if (!r.ok) { storeNote(r.error); return; }
    store = E.mergeStores(store, { notes: r.notes, vendors: staff ? {} : r.vendors });
    saveStore();
    storeNote(`Imported ${Object.keys(r.notes).length} notes${staff ? "" : ` and ${Object.keys(r.vendors).length} vendor names`}.`);
    if (X) { dirty.add("analyze"); dirty.add("transactions"); drawActive(); drawVendors(); }
    if (pvx) pvx.drawChecks();
  });

  /* ===== start: remembered view, then the address ===== */
  function applyParams(d) {
    if (!d) return;
    const p = d.params;
    for (const k of ["dim", "split", "measure", "roles"]) if (p[k]) S.pv[k] = p[k];
    if (p.pct) S.pv.pct = p.pct === "1";
    if (X) {
      if (p.fund && funds.includes(p.fund)) S.fund = p.fund;
      if (p.from && p.to && p.from <= p.to) { S.from = p.from; S.to = p.to; }
    }
    if (d.tab && TABS.includes(d.tab)) S.tab = d.tab;
  }
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(uiKey) || "null"); } catch (e) { saved = null; }
  if (saved && typeof saved === "object") {
    const sp = {}; for (const k of ["dim", "split", "measure", "roles", "pct"]) if (typeof saved[k] === "string") sp[k] = saved[k];
    const ok = E.decodeHash("#explore/" + (TABS.includes(saved.tab) ? saved.tab : "statement") + "?" + new URLSearchParams(sp).toString(), TABS);
    applyParams(ok);
  }
  if (X) { const first = presets.find(p => p.id === startPreset) || presets.find(p => p.id === "all"); S.from = first.from; S.to = first.to; }
  applyParams(E.decodeHash(location.hash, TABS));
  if (X) {
    if (!dims.some(d => d.id === S.pv.dim)) S.pv.dim = "category";
    $("pv-dim").value = S.pv.dim; $("pv-split").value = S.pv.split; $("pv-measure").value = S.pv.measure; $("pv-roles").value = S.pv.roles; $("pv-pct").checked = S.pv.pct;
  }
  storeNote();
  drawVendors();
  drawBar();
  selectTab(S.tab);
  window.addEventListener("hashchange", () => {
    const d = E.decodeHash(location.hash, TABS);
    if (!d) return;
    applyParams(d);
    if (X) { $("pv-dim").value = S.pv.dim; $("pv-split").value = S.pv.split; $("pv-measure").value = S.pv.measure; $("pv-roles").value = S.pv.roles; $("pv-pct").checked = S.pv.pct; }
    drawBar(); TABS.forEach(t => dirty.add(t)); selectTab(S.tab);
  });
  exploreApi = { open(tab) { selectTab(TABS.includes(tab) ? tab : S.tab); if (panel.scrollIntoView) panel.scrollIntoView({ behavior: "smooth", block: "start" }); } };
  return TABS;
}
