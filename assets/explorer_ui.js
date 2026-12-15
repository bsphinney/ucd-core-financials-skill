/* The explorer's page code. dashboard.py inlines this file into the dashboard's main script, so it shares that
 * script's helpers (el, esc, usd, pct, section, D, F, M). The logic it calls is in explorer.js. */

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

/** Campus income assessment, one row per sales month (computed in Python, finance.py). */
function assessmentMonths(sec) {
  const a = F.assessment, rows = (a && a.by_month) || [];
  if (!rows.length) return;
  const rate = pct(a.rate, 0);
  const label = { "matches": "matches", "differs": "differs", "not yet charged": "not yet charged" };
  const box = el("div", { className: "xsec-inner" });
  box.innerHTML = `<h4>Month by month</h4><p class="note">One row per month of external sales. <b>Expected</b> is ${esc(rate)} of that month's external sales; <b>charged</b> is the assessment campus booked for that month, matched by the month named in its journal (campus posts it the month after, so <b>date posted</b> is later). Matching is to the cent. A month after the latest charge is "not yet charged", not a mismatch.</p>
    <p class="no-print"><button type="button" class="act" id="am-csv">Download CSV</button></p>
    <div style="overflow-x:auto"><table><caption class="sr">Campus income assessment by month</caption><thead><tr><th scope="col">Sales month</th><th scope="col" class="num">External sales</th><th scope="col" class="num">Expected at ${esc(rate)}</th><th scope="col" class="num">Charged</th><th scope="col" class="num">Difference</th><th scope="col">Status</th><th scope="col">Date posted</th></tr></thead><tbody>`
    + rows.map(r => `<tr><td>${esc(Explorer.monthLabel(r.month))}</td><td class="num">${usd2(r.sales)}</td><td class="num">${usd2(r.expected)}</td><td class="num">${r.status === "not yet charged" ? "—" : usd2(r.charged)}</td><td class="num ${r.status === "differs" ? "neg" : ""}">${r.status === "not yet charged" ? "—" : usd2(r.difference)}</td><td><span class="st ${r.status === "matches" ? "st-ok" : r.status === "differs" ? "st-bad" : "st-wait"}">${esc(label[r.status])}</span></td><td>${esc(r.posted || "—")}</td></tr>`).join("")
    + `</tbody></table></div>`;
  sec.appendChild(box);
  box.querySelector("#am-csv").addEventListener("click", () => downloadCsv("assessment-by-month",
    [["Sales month", "External sales", "Expected at " + rate, "Charged", "Difference", "Status", "Date posted"],
      ...rows.map(r => [r.month, r.sales, r.expected, r.status === "not yet charged" ? null : r.charged, r.status === "not yet charged" ? null : r.difference, r.status, r.posted])]));
}

/* ---------- the Purchases explorer: order lines from the PO spend report ----------
 * scope: null (no ledger, so no period or fund control) or {get(): {from, to, funds, openBelow}, text(): string}.
 * Returns {redraw}. Pure logic is in explorer.js (purchaseView and friends). */
function buildPurchasesView(scope) {
  const P = D.purchase_x, E = Explorer;
  if (!P) return null;
  const all = E.decodePurchases(P), flags = { up: P.jump_up, down: P.jump_down, label: P.check_label };
  const st = { view: "lines", q: "", sort: null, shown: 200, open: new Set(), res: null };
  const sec = section("purchasex", "Search purchases",
    "Search every order line from the PO spend report: type a supply, catalog number, supplier, PO number, purchase category or account, and see each time it was bought. Canceled purchase orders are left out.");
  sec.classList.add("xsec");
  sec.appendChild(el("div", null, `
    <div class="xrow no-print">
      <label for="px-view">Show <select id="px-view">${E.PURCHASE_VIEWS.map(v => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("")}</select></label>
      <label for="px-q">Search <input type="search" id="px-q" class="wide" placeholder='microtubes "sequencing grade" -acme'></label>
      <button type="button" class="act" id="px-csv">Download CSV</button>
    </div>
    <p class="note" id="px-scope"></p>
    <div id="px-strip" class="grid g4" role="status"></div>
    <div id="px-count" class="note"></div>
    <div style="overflow-x:auto"><table class="gr" id="px-table"><caption class="sr">Purchases</caption><thead id="px-head"></thead><tbody id="px-body"></tbody></table></div>
    <p><button type="button" class="act no-print" id="px-more" hidden>Show 200 more</button></p>
    <p class="note" id="px-note"></p>`));
  const $ = id => sec.querySelector("#" + id);
  const cell = (c, v) => {
    if (v == null || v === "") return c.kind === "change" ? "—" : "";
    switch (c.kind) {
      case "money": case "price": return usd2(v);
      case "qty": return Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });
      case "int": return Number(v).toLocaleString();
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
  function drawBody(res) {
    const shown = res.rows.slice(0, st.shown), n = res.columns.length, expand = res.view === "items";
    $("px-body").innerHTML = shown.map(r => {
      const open = expand && st.open.has(r.key);
      const tds = res.columns.map(c => `<td class="${c.num ? "num" : ""}${c.id === "flag" && r.v.flag ? " neg" : ""}">${cell(c, r.v[c.id])}</td>`).join("");
      const head = expand ? `<tr class="click drow" tabindex="0" role="button" aria-expanded="${open}" aria-label="${esc(r.v.item)}: show every order" data-k="${esc(r.key)}">${tds}</tr>` : `<tr>${tds}</tr>`;
      return head + (open ? `<tr class="detail"><td colspan="${n}">${memberTable(r)}</td></tr>` : "");
    }).join("") || `<tr><td colspan="${n}" class="note">No order lines match.</td></tr>`;
    $("px-more").hidden = shown.length >= res.rows.length;
  }
  function redraw() {
    const sc = scope ? scope.get() : {};
    const lines = E.selectPurchases(all, sc);
    const res = E.purchaseView(lines, { view: st.view, query: st.q, sort: st.sort, flags });
    st.res = res;
    const t = res.totals;
    $("px-scope").textContent = scope
      ? `Period and funds follow the Explore the ledger bar (${scope.text()}), by purchase order creation date. "All time" also includes order lines older than the first ledger date, so these totals can be larger than the ledger's.`
      : "No ledger was loaded, so there is no period or fund choice: every order line is shown.";
    $("px-strip").innerHTML = [["Order lines", t.lines.toLocaleString()], ["Goods", usd(t.goods)], ["Sales tax", usd(t.tax) + (t.taxPct == null ? "" : ` (${pct(t.taxPct, 1)} of goods)`)],
      ["Freight and shipping", usd(t.freight)], ["Total", usd(t.total)]].map(([k, v]) => `<div class="kpi"><div class="l">${esc(k)}</div><div class="v" style="font-size:18px">${esc(v)}</div></div>`).join("");
    const what = { lines: "order lines", items: "items (one row per item and supplier)", suppliers: "suppliers" }[st.view];
    $("px-count").textContent = `${res.rows.length.toLocaleString()} ${what}${res.rows.length > st.shown ? `; showing the first ${st.shown.toLocaleString()}` : ""}. The totals above cover all ${t.lines.toLocaleString()} matching order lines.`;
    drawHead(res); drawBody(res);
    $("px-note").innerHTML = (st.view === "items" ? `A row is one item from one supplier (catalog number when the export has one, else the item description). Click a row, or press Enter on it, to list every order. Freight lines and lines with no unit price are left out of this view. A price change over +${esc(flags.up)}% or under ${esc(flags.down)}% is flagged "${esc(flags.label)}" because a different pack size or unit looks like a price change; check the order before relying on it. ` : "")
      + "Amounts include sales tax; goods + sales tax + freight = total, as in the yearly table above."
      + (P.hidden_lines ? ` ${P.hidden_lines.toLocaleString()} order line${P.hidden_lines === 1 ? "" : "s"} charged to personnel accounts ${P.hidden_lines === 1 ? "is" : "are"} left out of this edition.` : "");
  }
  let timer = null;
  $("px-view").addEventListener("change", e => { st.view = e.target.value; st.sort = null; st.shown = 200; st.open = new Set(); redraw(); });
  $("px-q").addEventListener("input", e => { st.q = e.target.value; st.shown = 200; clearTimeout(timer); timer = setTimeout(redraw, 150); });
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
  $("px-csv").addEventListener("click", () => downloadCsv("purchases-" + st.view, E.purchaseRows(st.res)));
  redraw();
  return { redraw };
}

/* ---------- the explorer: period bar, pivot table, statement, transactions grid, notes ---------- */
function buildExplorer() {
  const X = D.explorer;
  if (!X) return;
  const staff = !!M.staff, E = Explorer;
  const lines = E.assignKeys(E.decode(X));
  xLines = lines;
  const nFunds = X.funds.length;
  const fundLabels = {};
  X.funds.forEach(f => { fundLabels[f] = M.funds[f] || f; });
  const FREE_TEXT = new Set(["supplier", "journal", "ldesc"]);   // free text is never carried in the staff edition
  const gridCols = E.GRID_COLUMNS.filter(c => !(staff && FREE_TEXT.has(c.id)));
  const dims = E.DIMENSIONS.filter(d => !(staff && (d.id === "vendor" || d.id === "cycle")));
  const hasVendors = !staff && lines.some(l => l.supplier);

  /* notes and renamed vendors live in this browser only */
  const storeKey = "ucdcf:" + X.store_id + ":" + (staff ? "staff" : "full");
  let store = { notes: {}, vendors: {} }, storeOK = true;
  try { const t = localStorage.getItem(storeKey); if (t) { const r = E.readNotesFile(t); if (r.ok) store = { notes: r.notes, vendors: r.vendors }; } } catch (e) { storeOK = false; }
  function saveStore() {
    try { localStorage.setItem(storeKey, JSON.stringify(E.makeNotesFile(store, { core: M.core_name, staff, date: M.generated }))); storeOK = true; }
    catch (e) { storeOK = false; }
    storeNote();
  }

  const complete = X.complete_fys || [];
  const startPreset = complete.length ? "fy" + complete[complete.length - 1] : "all";
  const presets = E.presetPeriods(X.data_min, X.data_max, X.coverage);
  const S = {
    from: "", to: "", funds: new Set(X.funds),
    pv: { dim: "category", split: "fy", measure: "opcost", roles: "all", pct: false, sort: null, open: new Set(), more: {}, res: null },
    gr: { q: "", colf: {}, cols: ["date", "fund", "account", "desc", "category", "supplier", "ldesc", "amount", "note"].filter(c => gridCols.some(g => g.id === c)),
      sort: { col: "date", dir: -1 }, shown: 200, focus: null, rows: [] },
  };
  const ctx = () => ({ coverage: X.coverage, fundLabels, cycleLabels: X.cycle_labels || {}, renames: store.vendors });
  const filt = extra => ({ funds: [...S.funds], nFunds, roles: "all", dataMin: X.data_min, dataMax: X.data_max, ...extra });
  const money = (v, m) => (m === false ? Math.round(v).toLocaleString() : usd(v));
  const optionList = (list, cur) => list.map(o => `<option value="${esc(o.id)}"${o.id === cur ? " selected" : ""}>${esc(o.label)}</option>`).join("");

  /* ===== the period and fund bar ===== */
  const sx = section("explore", "Explore the ledger",
    "Pick a period and funds once; the pivot table, statement and transactions below all follow. Everything is worked out in this page from the ledger lines it carries. Nothing is sent anywhere.");
  sx.classList.add("xsec");
  sx.appendChild(el("div", { className: "xbar" }, `
    <div class="xrow">
      <label for="x-from">From <input type="date" id="x-from"></label>
      <label for="x-to">To <input type="date" id="x-to"></label>
    </div>
    <div class="toggle" id="x-presets" role="group" aria-label="One-click periods"></div>
    <fieldset class="xfunds"><legend>Funds</legend>${X.funds.map((f, i) => `<label><input type="checkbox" class="x-fund" value="${esc(f)}" checked> ${esc(fundLabels[f])}</label>`).join(" ")}</fieldset>
    <div id="x-warn" class="banner info" role="status" hidden></div>
    <div class="xrow no-print">
      <button type="button" class="act" id="x-print">Print or save as PDF</button>
      <button type="button" class="act" id="x-export">Export notes</button>
      <input type="file" id="x-import" accept=".json,application/json" class="sr-focus"><label class="act filebtn" for="x-import">Import notes</label>
    </div>
    <p class="note" id="x-store-note"></p>
    <p class="note printonly" id="x-printhead"></p>`));
  const $ = id => document.getElementById(id);
  const periodText = () => `${S.from} to ${S.to}`;
  const fundText = () => (S.funds.size === nFunds ? "all funds" : S.funds.size ? [...S.funds].map(f => fundLabels[f]).join(", ") : "no fund chosen");

  function storeNote(msg) {
    const n = Object.keys(store.notes).length, v = Object.keys(store.vendors).length;
    $("x-store-note").innerHTML = `<b>Notes and renamed vendors are saved in this browser only</b>, not in this file${staff ? " (the staff edition keeps its own, separate from the full dashboard's)" : ""}. `
      + (storeOK ? `Now saved: ${n} note${n === 1 ? "" : "s"}${staff ? "" : ` and ${v} renamed vendor${v === 1 ? "" : "s"}`}. ` : `<span class="neg">This browser is not letting the page save anything (a private window can do that), so notes will be lost when you close it. Use Export notes to keep them.</span> `)
      + `Export notes saves a small file you can keep or open in another browser with Import notes. ${msg ? `<span role="status"><b>${esc(msg)}</b></span>` : ""}`;
  }
  function drawBar() {
    $("x-from").value = S.from; $("x-to").value = S.to;
    $("x-presets").innerHTML = presets.map(p => `<button type="button" data-id="${esc(p.id)}" aria-pressed="${p.from === S.from && p.to === S.to}" class="${p.from === S.from && p.to === S.to ? "on" : ""}">${esc(p.label)}</button>`).join("");
    const msgs = [];
    if (!E.parseISO(S.from) || !E.parseISO(S.to)) msgs.push("Enter a valid From and To date.");
    else if (S.from > S.to) msgs.push("From is after To, so no lines are chosen.");
    else { const w = E.partialWarning(S.from, S.to, X.coverage); if (w) msgs.push(w); }
    if (!S.funds.size) msgs.push("Choose at least one fund.");
    const w = $("x-warn");
    w.hidden = !msgs.length; w.textContent = msgs.join(" ");
    $("x-printhead").textContent = `Period ${periodText()} · ${fundText()} · ${M.core_name} · generated ${M.generated}`;
  }
  function setPeriod(from, to) { S.from = from; S.to = to; S.pv.open = new Set(); S.gr.shown = 200; redrawAll(); }
  function usePreset(id) { const p = presets.find(x => x.id === id); if (p) setPeriod(p.from, p.to); }
  $("x-presets").addEventListener("click", e => { const b = e.target.closest("button[data-id]"); if (b) usePreset(b.dataset.id); });
  ["x-from", "x-to"].forEach(id => $(id).addEventListener("change", () => setPeriod($("x-from").value, $("x-to").value)));
  sx.querySelectorAll(".x-fund").forEach(c => c.addEventListener("change", () => {
    if (c.checked) S.funds.add(c.value); else S.funds.delete(c.value);
    S.pv.open = new Set(); S.gr.shown = 200; redrawAll();
  }));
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
    drawPivot(); drawGrid(); drawVendors();
  });

  /* ===== analyze: pivot table ===== */
  const PRESETS = [
    { label: "Operating costs by category by fiscal year", dim: "category", split: "fy", measure: "opcost", roles: "all", period: "all" },
    { label: "Payroll by pay cycle by fiscal year", dim: "cycle", split: "fy", measure: "opcost", roles: "all", period: "all", full: true },
    { label: "Top vendors", dim: "vendor", split: "none", measure: "opcost", roles: "all", period: "last12", full: true },
    { label: "Category vs a year earlier", dim: "category", split: "yoy", measure: "opcost", roles: "all", period: "last12" },
    { label: "Revenue by category by month", dim: "category", split: "month", measure: "in", roles: "income", period: "last12" },
  ].filter(p => !(staff && p.full) && !(p.dim === "vendor" && !hasVendors));
  const sp = section("analyze", "Analyze: pivot table",
    "Group the ledger lines any way you like, optionally split into columns, and click a row to see the lines behind it. Click a column heading to sort.");
  sp.classList.add("xsec");
  sp.appendChild(el("div", null, `
    <div class="toggle no-print" id="pv-presets" role="group" aria-label="Ready-made tables">${PRESETS.map((p, i) => `<button type="button" data-i="${i}">${esc(p.label)}</button>`).join("")}</div>
    <div class="xrow no-print">
      <label for="pv-dim">Group by <select id="pv-dim">${optionList(dims, S.pv.dim)}</select></label>
      <label for="pv-split">Split columns by <select id="pv-split">${optionList(E.SPLITS, S.pv.split)}</select></label>
      <label for="pv-measure">Measure <select id="pv-measure">${optionList(E.MEASURES, S.pv.measure)}</select></label>
      <label for="pv-roles">Lines <select id="pv-roles"><option value="all">All lines</option><option value="expense">Expense accounts only</option><option value="income">Revenue accounts only</option></select></label>
      <label class="chk"><input type="checkbox" id="pv-pct"> Percentages only</label>
      <button type="button" class="act" id="pv-csv">Download CSV</button>
    </div>
    <p class="note" id="pv-def"></p>
    <div id="pv-notes" class="note"></div>
    <div id="pv-out" style="overflow-x:auto"></div>`));
  const DEFINITIONS = {
    opcost: "Operating costs, net of credits: expense accounts (class 5), with credits such as vacation usage netted against costs. Revenue, the campus income assessment, bad-debt write-offs, appropriations and other transfers are not included. This is the same total as \"Total expense\" in the overview.",
    out: "Money out: every line that is a debit, as posted, before any credits are netted. The carry-forward account is left out.",
    in: "Money in: every line that is a credit, as posted. The carry-forward account is left out.",
    net: "Net: money in minus money out. The carry-forward account is left out.",
    count: "Number of ledger lines.",
  };
  function pivotOpts() {
    const o = S.pv;
    return { dim: o.dim, split: o.split, measure: o.measure, percentOnly: o.pct, from: S.from, to: S.to, filter: filt({ roles: o.roles }), ctx: ctx() };
  }
  function fmtCell(v, res, col) {
    if (v == null) return "—";
    if (res.percentOnly) return col && col.computed ? (v * 100).toFixed(1) + " pts" : pct(v, 1);
    if (col && col.pct) return (v * 100).toFixed(0) + "%";
    return money(v, res.money);
  }
  function drawPivot() {
    const o = S.pv;
    $("pv-def").textContent = (DEFINITIONS[o.measure] || "") + (o.pct ? " Percentages only: every figure is a share of its column's total, no dollar amount is shown, and rows cannot be opened." : "");
    if (!E.parseISO(S.from) || !E.parseISO(S.to) || S.from > S.to) { $("pv-out").innerHTML = ""; $("pv-notes").textContent = ""; return; }
    let res = E.pivot(lines, pivotOpts());
    if (o.sort) res = E.sortPivot(res, o.sort);
    o.res = res;
    const extra = o.dim === "vendor" && !hasVendors ? ["This ledger carries no supplier names. The standard GL Transaction Listing has none; the GL and Subledger Detail export does."] : [];
    $("pv-notes").innerHTML = [...res.notes, ...extra].map(n => esc(n)).join("<br>");
    if (!res.rows.length) { $("pv-out").innerHTML = `<p class="note">No lines match this period, these funds and this choice of lines.</p>`; return; }
    const canOpen = !res.percentOnly;
    const sortBtn = (col, text, extra) => {
      const on = o.sort && o.sort.col === col;
      return `<th scope="col" class="${extra || ""}" aria-sort="${on ? (o.sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" class="sortbtn" data-col="${esc(col)}">${esc(text)}${on ? (o.sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
    };
    const dimLabel = (dims.find(d => d.id === o.dim) || {}).label || "Group";
    const nCols = res.columns.length + 1 + (res.showTotal ? 1 : 0) + (res.showShare ? 1 : 0);
    let h = `<table class="pv"><caption class="sr">Pivot table, ${esc(dimLabel)}</caption><thead><tr>${sortBtn("label", dimLabel)}${res.columns.map((c, j) => sortBtn(j, c.label, "num")).join("")}${res.showTotal ? sortBtn("total", res.percentOnly ? "Total" : "Total", "num") : ""}${res.showShare ? sortBtn("share", "Share", "num") : ""}</tr></thead><tbody>`;
    const shown = res.rows.slice(0, 400);
    shown.forEach((r, i) => {
      const open = canOpen && o.open.has(r.key);
      h += `<tr class="${canOpen ? "click" : ""}" data-i="${i}" ${canOpen ? `tabindex="0" role="button" aria-expanded="${open}" aria-label="${esc(r.label)}: show the lines"` : ""}><td>${esc(r.label)}</td>${r.cells.map((v, j) => `<td class="num ${v != null && v < 0 && !res.percentOnly ? "neg" : ""}">${fmtCell(v, res, res.columns[j])}</td>`).join("")}${res.showTotal ? `<td class="num"><b>${fmtCell(r.total, res)}</b></td>` : ""}${res.showShare ? `<td class="num">${r.share == null ? "—" : pct(r.share, 1)}</td>` : ""}</tr>`;
      if (open) h += `<tr class="detail"><td colspan="${nCols}">${drillHTML(r)}</td></tr>`;
    });
    h += `<tr class="total"><td><b>Total</b></td>${res.totals.cells.map((v, j) => `<td class="num"><b>${fmtCell(v, res, res.columns[j])}</b></td>`).join("")}${res.showTotal ? `<td class="num"><b>${fmtCell(res.totals.total, res)}</b></td>` : ""}${res.showShare ? `<td class="num"><b>${res.totals.total == null ? "—" : "100.0%"}</b></td>` : ""}</tr></tbody></table>`;
    if (res.rows.length > shown.length) h += `<p class="note">Showing the ${shown.length} largest of ${res.rows.length} rows; Download CSV has them all. Totals include every row.</p>`;
    $("pv-out").innerHTML = h;
  }
  function drillHTML(r) {
    const all = (r.members || []).map(i => lines[i]).sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.i - b.i));
    const n = S.pv.more[r.key] || 100, rows = all.slice(0, n);
    return `<div class="note">${all.length} line${all.length === 1 ? "" : "s"} in the selected period${all.length > n ? `, newest ${n} shown` : ""}.</div><table><thead><tr><th scope="col">Date</th><th scope="col">Account</th>${staff ? "" : `<th scope="col">Supplier</th><th scope="col">Line description</th>`}<th scope="col" class="num">Amount</th><th scope="col">Note</th></tr></thead><tbody>`
      + rows.map(l => `<tr><td>${esc(l.agg ? "FY" + l.fy + " total" : l.date)}</td><td>${esc(l.account ? l.account + " " + l.desc : l.desc)}</td>${staff ? "" : `<td>${esc(E.cellText(l, "supplier", { renames: store.vendors }))}</td><td>${esc(l.ldesc)}</td>`}<td class="num">${usd2(l.amount)}</td><td>${esc(store.notes[l.key] || "")}</td></tr>`).join("")
      + `</tbody></table>` + (all.length > n ? `<button type="button" class="act more" data-key="${esc(r.key)}">Show 100 more</button>` : "");
  }
  function toggleRow(tr) {
    const r = S.pv.res.rows[+tr.dataset.i];
    if (!r || S.pv.pct) return;
    if (S.pv.open.has(r.key)) S.pv.open.delete(r.key); else S.pv.open.add(r.key);
    drawPivot();
    const again = $("pv-out").querySelector(`tr.click[data-i="${tr.dataset.i}"]`);
    if (again) again.focus();
  }
  $("pv-out").addEventListener("click", e => {
    const sb = e.target.closest("button.sortbtn"), more = e.target.closest("button.more"), tr = e.target.closest("tr.click");
    if (sb) {
      const col = sb.dataset.col === "label" || sb.dataset.col === "total" || sb.dataset.col === "share" ? sb.dataset.col : +sb.dataset.col;
      const cur = S.pv.sort;
      S.pv.sort = cur && cur.col === col ? { col, dir: -cur.dir } : { col, dir: col === "label" ? 1 : -1 };
      drawPivot();
    } else if (more) { S.pv.more[more.dataset.key] = (S.pv.more[more.dataset.key] || 100) + 100; drawPivot(); }
    else if (tr && !e.target.closest(".detail")) toggleRow(tr);
  });
  $("pv-out").addEventListener("keydown", e => {
    const tr = e.target.closest && e.target.closest("tr.click");
    if (tr && e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggleRow(tr); }
  });
  [["pv-dim", "dim"], ["pv-split", "split"], ["pv-measure", "measure"], ["pv-roles", "roles"]].forEach(([id, k]) => $(id).addEventListener("change", e => {
    S.pv[k] = e.target.value; S.pv.sort = null; S.pv.open = new Set(); drawPivot();
  }));
  $("pv-pct").addEventListener("change", e => { S.pv.pct = e.target.checked; S.pv.open = new Set(); drawPivot(); });
  $("pv-presets").addEventListener("click", e => {
    const b = e.target.closest("button[data-i]");
    if (!b) return;
    const p = PRESETS[+b.dataset.i];
    Object.assign(S.pv, { dim: p.dim, split: p.split, measure: p.measure, roles: p.roles, sort: null, open: new Set() });
    $("pv-dim").value = p.dim; $("pv-split").value = p.split; $("pv-measure").value = p.measure; $("pv-roles").value = p.roles;
    usePreset(p.period);
  });
  $("pv-csv").addEventListener("click", () => {
    if (!S.pv.res) return;
    downloadCsv("pivot" + (S.pv.pct ? "-percent" : ""), E.pivotRows(S.pv.res, (dims.find(d => d.id === S.pv.dim) || {}).label || "Group"));
  });

  /* ===== statement ===== */
  const ss = section("statement", "Statement for the chosen period",
    "Money in, money out and net for the period and funds above, month by month and by category. Click a month or a category to list its lines in the transactions grid.");
  ss.classList.add("xsec");
  ss.appendChild(el("div", null, `<p class="no-print"><button type="button" class="act" id="st-csv">Download CSV</button></p><div id="st-out"></div>`));
  let lastStatement = null;
  function drawStatement() {
    if (!E.parseISO(S.from) || !E.parseISO(S.to) || S.from > S.to) { $("st-out").innerHTML = ""; return; }
    const st = E.statement(lines, { from: S.from, to: S.to, filter: filt({ roles: "all" }), ctx: ctx(), fyOpening: X.fy_opening, yearTotals: !!X.year_total_rows });
    lastStatement = st;
    const kpi = (l, v, n, c) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v ${c || ""}">${v}</div><div class="n">${esc(n || "")}</div></div>`;
    let h = `<div class="grid g4">${st.opening != null ? kpi("Opening balance", usd(st.opening), "at " + S.from) : ""}${kpi("Money in", usd(st.in), "credits")}${kpi("Money out", usd(st.out), "debits")}${kpi("Net", usd(st.net), "in minus out", cls(st.net))}${st.closing != null ? kpi("Closing balance", usd(st.closing), "at " + st.asOf) : ""}</div>`;
    h += st.opening != null
      ? `<p class="note">Balances come from the Department P&amp;L's balance for the start of the fiscal year, rolled forward with the ledger's lines, for all of the core's funds together. Surplus is positive.</p>`
      : `<p class="note"><b>No opening or closing balance.</b> ${esc(st.balanceWhy)}</p>`;
    if (st.aggExcluded) h += `<p class="note">Yearly personnel totals are left out: this period or fund choice does not cover whole fiscal years for all funds.</p>`;
    const rowAttrs = (kind, key) => `class="click" tabindex="0" role="button" data-kind="${kind}" data-key="${esc(key)}"`;
    h += `<div class="grid g2"><div><h4>By month</h4><table><thead><tr><th scope="col">Month</th><th scope="col" class="num">In</th><th scope="col" class="num">Out</th><th scope="col" class="num">Net</th></tr></thead><tbody>`
      + st.months.map(m => `<tr ${m.key === "~" ? "" : rowAttrs("month", m.key)}><td>${esc(m.label)}</td><td class="num">${usd(m.in)}</td><td class="num">${usd(m.out)}</td><td class="num ${cls(m.net)}">${usd(m.net)}</td></tr>`).join("")
      + `<tr class="total"><td><b>Total</b></td><td class="num"><b>${usd(st.in)}</b></td><td class="num"><b>${usd(st.out)}</b></td><td class="num ${cls(st.net)}"><b>${usd(st.net)}</b></td></tr></tbody></table></div>`
      + `<div><h4>Where it came from</h4><table><tbody>${st.came.map(r => `<tr ${rowAttrs("in", r.key)}><td>${esc(r.label)}</td><td class="num">${usd(r.value)}</td></tr>`).join("") || `<tr><td class="note">Nothing came in.</td></tr>`}</tbody></table>`
      + `<h4>Where it went</h4><table><tbody>${st.went.map(r => `<tr ${rowAttrs("out", r.key)}><td>${esc(r.label)}</td><td class="num">${usd(r.value)}</td></tr>`).join("") || `<tr><td class="note">Nothing went out.</td></tr>`}</tbody></table></div></div>`;
    $("st-out").innerHTML = h;
  }
  function focusGrid(focus) {
    S.gr.focus = focus; S.gr.shown = 200; drawGrid();
    const g = $("grid");
    if (g.scrollIntoView) g.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function statementPick(tr) {
    const { kind, key } = tr.dataset;
    focusGrid(kind === "month" ? { month: key, text: "Month: " + E.monthLabel(key) }
      : { category: key, sign: kind, text: "Category: " + key + (kind === "in" ? " (money in)" : " (money out)") });
  }
  $("st-out").addEventListener("click", e => { const tr = e.target.closest("tr.click"); if (tr) statementPick(tr); });
  $("st-out").addEventListener("keydown", e => {
    const tr = e.target.closest && e.target.closest("tr.click");
    if (tr && e.target === tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); statementPick(tr); }
  });
  $("st-csv").addEventListener("click", () => {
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
  });

  /* ===== transactions grid ===== */
  const sg = section("grid", "Transactions",
    "Every ledger line in the period and funds above. Search several words (all must match), put \"an exact phrase\" in quotes, and put a minus in front of a word to leave it out. Filter any column, sort by clicking its heading, and add a note to a line.");
  sg.classList.add("xsec");
  sg.appendChild(el("div", null, `
    <div class="xrow no-print">
      <label for="gr-q">Search <input type="search" id="gr-q" class="wide" placeholder='lab supplies "service contract" -freight'></label>
      <details class="colpick"><summary>Columns</summary><div>${gridCols.map(c => `<label><input type="checkbox" class="gr-col" value="${esc(c.id)}"${S.gr.cols.includes(c.id) ? " checked" : ""}> ${esc(c.label)}</label>`).join("")}</div></details>
      <button type="button" class="act" id="gr-clear">Clear search and filters</button>
      <button type="button" class="act" id="gr-csv">Download CSV</button>
    </div>
    <div id="gr-chips"></div>
    <div id="gr-count" class="note" role="status"></div>
    <div style="overflow-x:auto"><table class="gr" id="gr-table"><thead id="gr-head"></thead><tbody id="gr-body"></tbody></table></div>
    <p><button type="button" class="act no-print" id="gr-more" hidden>Show 200 more</button></p>
    <details class="vnames no-print" id="vn" ${hasVendors ? "" : "hidden"}><summary>Vendor names</summary><div id="vn-body"></div></details>
    <p class="note">Amounts are as posted: costs are positive and income is negative. Journal names and line descriptions are the ledger's own words.${staff ? " In the staff edition the lines carry no supplier, journal name or description, and personnel is not listed line by line." : ""}</p>`));
  function gridSource() {
    const f = filt({ roles: "all", from: S.from, to: S.to, excludeAgg: true });
    const fo = S.gr.focus;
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
    const chips = $("gr-chips");
    chips.innerHTML = S.gr.focus ? `<span class="chip">${esc(S.gr.focus.text)} <button type="button" class="chipx" aria-label="Remove this filter">×</button></span>` : "";
    drawGridBody(cols);
  }
  function drawGridBody(cols) {
    cols = cols || gridCols.filter(c => S.gr.cols.includes(c.id));
    if (!E.parseISO(S.from) || !E.parseISO(S.to) || S.from > S.to) { $("gr-body").innerHTML = ""; $("gr-count").textContent = ""; $("gr-more").hidden = true; return; }
    const base = gridSource();
    const rows = E.gridLines(base, { query: S.gr.q, colFilters: S.gr.colf, cols: gridCols.map(c => c.id), sort: S.gr.sort, ctx: { renames: store.vendors, notes: store.notes } });
    S.gr.rows = rows;
    const shown = rows.slice(0, S.gr.shown);
    $("gr-body").innerHTML = shown.map(l => gridRowHTML(l, cols)).join("") || `<tr><td colspan="${cols.length}" class="note">No lines match.${staff && S.gr.focus && S.gr.focus.category ? " Personnel is shown as yearly totals only in this edition." : ""}</td></tr>`;
    const sum = rows.reduce((a, l) => a + l.amount, 0);
    $("gr-count").textContent = `${rows.length.toLocaleString()} matching line${rows.length === 1 ? "" : "s"} of ${base.length.toLocaleString()} in the period${shown.length < rows.length ? `; showing the first ${shown.length.toLocaleString()}` : ""}. Total of matching lines: ${usd2(sum)}.`;
    $("gr-more").hidden = shown.length >= rows.length;
  }
  let timer = null;
  const later = fn => { clearTimeout(timer); timer = setTimeout(fn, 150); };
  $("gr-q").addEventListener("input", e => { S.gr.q = e.target.value; S.gr.shown = 200; later(() => drawGridBody()); });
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
  sg.querySelectorAll(".gr-col").forEach(c => c.addEventListener("change", () => {
    S.gr.cols = gridCols.filter(g => sg.querySelector(`.gr-col[value="${g.id}"]`).checked).map(g => g.id);
    if (!S.gr.cols.length) { c.checked = true; S.gr.cols = [c.value]; }
    drawGrid();
  }));
  $("gr-more").addEventListener("click", () => { S.gr.shown += 200; drawGridBody(); });
  $("gr-clear").addEventListener("click", () => { S.gr.q = ""; S.gr.colf = {}; S.gr.focus = null; $("gr-q").value = ""; S.gr.shown = 200; drawGrid(); });
  $("gr-chips").addEventListener("click", e => { if (e.target.closest(".chipx")) { S.gr.focus = null; drawGrid(); } });
  $("gr-csv").addEventListener("click", () => {
    const cols = gridCols.filter(c => S.gr.cols.includes(c.id)), cx = { renames: store.vendors, notes: store.notes };
    downloadCsv("transactions", [cols.map(c => c.label), ...S.gr.rows.map(l => cols.map(c => (c.id === "amount" ? l.amount : E.cellText(l, c.id, cx))))]);
  });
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
      + list.slice(0, 100).map((n, i) => `<tr><td>${esc(n)}</td><td><input type="text" class="vnin" data-name="${esc(n)}" maxlength="120" aria-label="Show ${esc(n)} as" placeholder="${esc(n)}" value="${esc(store.vendors[n] || "")}"></td></tr>`).join("")
      + `</tbody></table>${list.length > 100 ? `<p class="note">The 100 largest of ${list.length} matching vendors; search to find another.</p>` : ""}`;
  }
  $("vn-body").addEventListener("change", e => {
    const i = e.target.closest("input.vnin");
    if (!i) return;
    const v = i.value.trim();
    if (v && v !== i.dataset.name) store.vendors[i.dataset.name] = v; else delete store.vendors[i.dataset.name];
    saveStore(); drawPivot(); drawGridBody();
  });
  $("vn-body").addEventListener("input", e => { if (e.target.id === "vn-q") { const pos = e.target.selectionStart; later(() => { drawVendors(); const q = $("vn-q"); q.focus(); q.setSelectionRange(pos, pos); }); } });

  const pvx = buildPurchasesView({
    get: () => ({ from: S.from, to: S.to, funds: S.funds.size === nFunds ? null : [...S.funds], openBelow: X.data_min }),
    text: () => `${periodText()}, ${fundText()}`,
  });
  function redrawAll() { drawBar(); drawPivot(); drawStatement(); drawGrid(); if (pvx) pvx.redraw(); }
  storeNote();
  drawVendors();
  const first = presets.find(p => p.id === startPreset) || presets.find(p => p.id === "all");
  S.from = first.from; S.to = first.to;
  redrawAll();
}
