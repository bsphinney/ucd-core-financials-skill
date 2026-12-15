/* The logic behind the dashboard's explorer: periods, fiscal years, pivots, search, statements, CSV, notes.
 *
 * Pure functions on plain data. Nothing here touches the page, the network or localStorage, so the same
 * file runs in the dashboard and in Node (tests/js/explorer.test.js). The page code that draws it is
 * assets/explorer_ui.js. Dates are ISO text ("2026-03-09"), compared as text.
 *
 * A "line" is one ledger line as decode() builds it:
 *   {i, date, ym, fy, agg, fund, account, desc, role, category, source, jcat, supplier, project, journal, ldesc,
 *    amount, cycle}
 * `amount` is as posted: debit (cost) positive, credit (income) negative. `role` is the repo's own
 * classification (income, expense, assessment, contra, carryforward, other), carried over from Python.
 * `agg` marks the staff edition's yearly personnel totals (see core_financials/explorer.py): they have no
 * date, belong to one fiscal year and to every fund together.
 */
const Explorer = (function () {
"use strict";

/* ---------- dates and fiscal years (UC fiscal year: 1 July to 30 June, named for the year it ends) ---------- */
const pad = (n, w = 2) => String(n).padStart(w, "0");
const iso = (y, m, d) => `${pad(y, 4)}-${pad(m)}-${pad(d)}`;
const daysIn = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate();
const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function parseISO(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || ""));
  if (!m) return null;
  const y = +m[1], mo = +m[2], d = +m[3];
  return mo >= 1 && mo <= 12 && d >= 1 && d <= daysIn(y, mo) ? { y, m: mo, d } : null;
}
function addMonths(s, n) {
  const p = parseISO(s);
  const t = p.y * 12 + (p.m - 1) + n, y = Math.floor(t / 12), m = (t % 12 + 12) % 12 + 1;
  return iso(y, m, Math.min(p.d, daysIn(y, m)));
}
function monthStart(s) { return s.slice(0, 8) + "01"; }
function monthEnd(s) { const p = parseISO(s); return iso(p.y, p.m, daysIn(p.y, p.m)); }
function isMonthEnd(s) { return s === monthEnd(s); }
function fiscalYear(s) { const p = parseISO(s); return p.m >= 7 ? p.y + 1 : p.y; }
const fyStart = fy => iso(fy - 1, 7, 1);
const fyEnd = fy => iso(fy, 6, 30);
function fiscalQuarter(s) { const p = parseISO(s); return { fy: fiscalYear(s), q: Math.floor(((p.m + 5) % 12) / 3) + 1 }; }
function monthLabel(ym) { return `${MONTH_NAMES[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`; }

/** The same dates one year back. A period ending on a month's last day ends on that month's last day a year back. */
function shiftYear(s, n) {
  const p = parseISO(s);
  const y = p.y + n;
  return isMonthEnd(s) ? iso(y, p.m, daysIn(y, p.m)) : iso(y, p.m, Math.min(p.d, daysIn(y, p.m)));
}
function yearEarlier(from, to) { return { from: shiftYear(from, -1), to: shiftYear(to, -1) }; }

/** coverage: {fiscal year: months with ledger data}. A year with fewer than 12 is partial. */
function isPartialFy(fy, coverage) { return !((coverage || {})[fy] >= 12); }
function fyLabel(fy, coverage) { return "FY" + fy + (isPartialFy(fy, coverage) ? " (partial)" : ""); }

function fiscalYearsIn(from, to) {
  const out = [];
  for (let fy = fiscalYear(from); fy <= fiscalYear(to); fy++) out.push(fy);
  return out;
}

/** One line of warning when the period touches both partial and full fiscal years; else null. */
function partialWarning(from, to, coverage) {
  if (!parseISO(from) || !parseISO(to) || from > to) return null;
  const fys = fiscalYearsIn(from, to);
  const partial = fys.filter(f => isPartialFy(f, coverage)), full = fys.filter(f => !isPartialFy(f, coverage));
  if (!partial.length || !full.length) return null;
  const names = l => l.map(f => "FY" + f).join(", ");
  return `This period mixes partial fiscal years (${names(partial)}) with full ones (${names(full)}): compare full years only.`;
}

/** The one-click periods, measured from the end of the ledger (not today's date). */
function presetPeriods(dataMin, dataMax, coverage) {
  const out = [];
  const lm = monthStart(dataMax);
  out.push({ id: "latest", label: "Latest month", from: lm, to: monthEnd(dataMax) });
  const pm = addMonths(lm, -1);
  out.push({ id: "previous", label: "Month before", from: pm, to: monthEnd(pm) });
  const fy = fiscalYear(dataMax);
  out.push({ id: "fytd", label: "Fiscal year to date", from: fyStart(fy), to: dataMax });
  out.push({ id: "lastfy", label: "Last fiscal year", from: fyStart(fy - 1), to: fyEnd(fy - 1) });
  out.push({ id: "last12", label: "Last 12 months", from: addMonths(lm, -11), to: monthEnd(dataMax) });
  out.push({ id: "all", label: "All time", from: dataMin, to: dataMax });
  for (const f of fiscalYearsIn(dataMin, dataMax)) {
    out.push({ id: "fy" + f, label: fyLabel(f, coverage), from: fyStart(f), to: fyEnd(f) });
  }
  return out;
}

/* ---------- decoding the packed lines ---------- */
function decode(pack) {
  const ix = {};
  pack.cols.forEach((c, i) => { ix[c] = i; });
  const dict = pack.dict || {}, accounts = pack.accounts, funds = pack.funds;
  const at = (name, i) => (dict[name] ? dict[name][i] : "") || "";
  const lines = new Array(pack.rows.length);
  for (let n = 0; n < pack.rows.length; n++) {
    const r = pack.rows[n], a = accounts[r[ix.account]], total = r[ix.fy_total] || 0, date = r[ix.date] || "";
    lines[n] = {
      i: n, date, ym: date.slice(0, 7), fy: total || fiscalYear(date), agg: total > 0,
      fund: total ? "" : funds[r[ix.fund]], account: a[0], desc: a[1], role: a[2], category: a[3],
      source: at("source", r[ix.source]), jcat: at("jcat", r[ix.jcat]), supplier: at("supplier", r[ix.supplier]),
      project: at("project", r[ix.project]), journal: at("journal", r[ix.journal]), ldesc: at("desc", r[ix.desc]),
      amount: r[ix.amount], cycle: at("cycle", r[ix.cycle]),
    };
  }
  return lines;
}

/* ---------- stable keys for notes ---------- */
function hash53(str) {
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < str.length; i++) {
    const ch = str.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return 4294967296 * (2097151 & h2) + (h1 >>> 0);
}
/** Key from a line's own content, never its row number, so a rebuilt dashboard finds the same note. */
function lineContent(l) {
  return [l.date || "FY" + l.fy, l.fund, l.account, l.journal, l.ldesc, l.supplier, l.amount.toFixed(2)].join("|");
}
/** Sets l.key on every line. Identical lines get .1, .2 ... in the order they appear. */
function assignKeys(lines) {
  const seen = new Map();
  for (const l of lines) {
    const c = lineContent(l), n = seen.get(c) || 0;
    seen.set(c, n + 1);
    l.key = hash53(c).toString(36) + (n ? "." + n : "");
  }
  return lines;
}

/* ---------- choosing lines ---------- */
const SIGNS = { in: a => a < 0, out: a => a > 0 };

/** Does a yearly-total line belong to [from, to]? Only if the period covers its whole fiscal year (within the ledger). */
function aggInPeriod(l, f) {
  return f.from <= (fyStart(l.fy) > f.dataMin ? fyStart(l.fy) : f.dataMin)
    && f.to >= (fyEnd(l.fy) < f.dataMax ? fyEnd(l.fy) : f.dataMax);
}

/**
 * f: {from, to, funds: [codes] | null, nFunds, roles: "all"|"expense"|"income", dataMin, dataMax,
 *     month, category, sign: "in"|"out", excludeAgg}
 * Returns {lines, aggExcluded}: yearly-total lines the period or fund choice cannot honestly include.
 */
function selectLines(lines, f) {
  const allFunds = !f.funds || f.funds.length >= f.nFunds;
  const fundSet = allFunds ? null : new Set(f.funds);
  const signOk = f.sign ? SIGNS[f.sign] : null;
  const out = [];
  let aggExcluded = 0;
  for (const l of lines) {
    if (f.roles === "expense" && l.role !== "expense") continue;
    if (f.roles === "income" && l.role !== "income") continue;
    if (f.category && l.category !== f.category) continue;
    if (signOk && !signOk(l.amount)) continue;
    if (l.agg) {
      if (f.excludeAgg || f.month) continue;
      if (!allFunds || !aggInPeriod(l, f)) {
        if (fyStart(l.fy) <= f.to && fyEnd(l.fy) >= f.from) aggExcluded++;   // only a total that overlaps the period is worth a note
        continue;
      }
      out.push(l);
      continue;
    }
    if (l.date < f.from || l.date > f.to) continue;
    if (fundSet && !fundSet.has(l.fund)) continue;
    if (f.month && l.ym !== f.month) continue;
    out.push(l);
  }
  return { lines: out, aggExcluded };
}

/* ---------- measures ---------- */
const MEASURES = [
  { id: "opcost", label: "Operating costs, net of credits", money: true },
  { id: "out", label: "Money out (gross outgoing lines)", money: true },
  { id: "in", label: "Money in (gross incoming lines)", money: true },
  { id: "net", label: "Net (money in minus money out)", money: true },
  { id: "count", label: "Number of lines", money: false },
];
/* Money in and out leave out the carry-forward account: it is last year's balance brought forward, not activity. */
function lineValue(l, measure) {
  switch (measure) {
    case "opcost": return l.role === "expense" ? l.amount : 0;
    case "out": return l.role !== "carryforward" && l.amount > 0 ? l.amount : 0;
    case "in": return l.role !== "carryforward" && l.amount < 0 ? -l.amount : 0;
    case "net": return l.role !== "carryforward" ? -l.amount : 0;
    case "count": return 1;
    default: throw new Error("unknown measure " + measure);
  }
}

/* ---------- grouping ---------- */
const DIMENSIONS = [
  { id: "category", label: "Category" },
  { id: "account", label: "Account" },
  { id: "vendor", label: "Vendor, supplier or payer" },
  { id: "fund", label: "Fund" },
  { id: "source", label: "Journal source" },
  { id: "cycle", label: "Pay cycle (payroll lines only)" },
  { id: "project", label: "Project" },
  { id: "month", label: "Month" },
  { id: "fy", label: "Fiscal year" },
  { id: "quarter", label: "Fiscal quarter" },
];
const TIME_DIMS = new Set(["month", "fy", "quarter"]);
const SPLITS = [
  { id: "none", label: "None" }, { id: "fy", label: "Fiscal year" }, { id: "month", label: "Month" },
  { id: "quarter", label: "Fiscal quarter" }, { id: "yoy", label: "This period vs the same period a year earlier" },
];
const NO_VENDOR = "(no supplier named in the export)";
const WHOLE_YEAR = "Whole-year totals (no month)";

/** {key, label} of a line on one dimension, or null when the line has no place on it. ctx: {coverage, renames, fundLabels, cycleLabels}. */
function dimInfo(l, dim, ctx) {
  ctx = ctx || {};
  switch (dim) {
    case "category": return { key: l.category, label: l.category };
    case "account": return { key: l.account + " " + l.desc, label: l.account ? `${l.account} ${l.desc}` : l.desc };
    case "vendor": {
      const name = l.supplier ? ((ctx.renames || {})[l.supplier] || l.supplier) : NO_VENDOR;
      return { key: name, label: name };
    }
    case "fund": return l.agg ? { key: "~", label: "(all funds)" }
      : { key: l.fund, label: ((ctx.fundLabels || {})[l.fund]) || l.fund };
    case "source": return { key: l.source || "~", label: l.source || "(none)" };
    case "cycle": return l.cycle ? { key: l.cycle, label: ((ctx.cycleLabels || {})[l.cycle]) || l.cycle } : null;
    case "project": return { key: l.project || "~", label: l.project || "(none)" };
    case "month": return l.agg ? { key: "~", label: WHOLE_YEAR } : { key: l.ym, label: monthLabel(l.ym) };
    case "fy": return { key: pad(l.fy, 4), label: fyLabel(l.fy, ctx.coverage) };
    case "quarter": {
      if (l.agg) return { key: "~", label: WHOLE_YEAR };
      const q = fiscalQuarter(l.date);
      return { key: pad(q.fy, 4) + "Q" + q.q, label: `FY${q.fy} Q${q.q}` };
    }
    default: throw new Error("unknown dimension " + dim);
  }
}

function compareValues(a, b) {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

/**
 * Pivot table. `lines` are already narrowed to the funds and line types wanted but NOT to the period.
 * opts: {dim, split, measure, percentOnly, from, to, filter: selectLines' options minus from/to, ctx}
 * With percentOnly the result holds shares only: no dollar value and no list of lines to drill into.
 * Result: {columns, rows: [{key, label, cells, total, share, members?}], totals: {cells, total},
 *          percentOnly, measure, money, notes}
 */
function pivot(lines, opts) {
  const { dim, split = "none", measure, percentOnly = false, ctx = {} } = opts;
  const notes = [];
  const periods = [{ id: "cur", from: opts.from, to: opts.to }];
  if (split === "yoy") {
    const prev = yearEarlier(opts.from, opts.to);
    periods.push({ id: "prev", from: prev.from, to: prev.to });
    const dm = opts.filter.dataMin;
    if (prev.to < dm) notes.push("The ledger has nothing from the year-earlier period, so there is nothing to compare with.");
    else if (prev.from < dm) notes.push("The year-earlier period starts before the ledger does, so its figures are partial.");
  }
  const sel = periods.map(p => selectLines(lines, { ...opts.filter, from: p.from, to: p.to }));
  const aggExcluded = sel[0].aggExcluded;
  if (aggExcluded) notes.push("Yearly personnel totals are left out: this period or fund choice does not cover whole fiscal years for all funds.");

  // columns
  let columns;
  const colIndex = new Map();
  if (split === "none") columns = [{ key: "all", label: "Selected period" }];
  else if (split === "yoy") columns = [{ key: "cur", label: `${opts.from} to ${opts.to}` },
    { key: "prev", label: `${periods[1].from} to ${periods[1].to}` }];
  else {
    const seen = new Map();
    for (const l of sel[0].lines) { const d = dimInfo(l, split, ctx); if (d && !seen.has(d.key)) seen.set(d.key, d.label); }
    columns = [...seen.keys()].sort().map(k => ({ key: k, label: seen.get(k) }));
  }
  columns.forEach((c, i) => colIndex.set(c.key, i));
  const nCols = columns.length;

  // rows
  const rowMap = new Map();
  let skipped = 0;
  sel.forEach((s, pi) => {
    for (const l of s.lines) {
      const d = dimInfo(l, dim, ctx);
      if (!d) { if (pi === 0) skipped++; continue; }
      let col = 0;
      if (split === "yoy") col = pi;
      else if (split !== "none") { const c = dimInfo(l, split, ctx); col = colIndex.get(c.key); }
      let row = rowMap.get(d.key);
      if (!row) { row = { key: d.key, label: d.label, vals: new Array(nCols).fill(0), members: [] }; rowMap.set(d.key, row); }
      row.vals[col] += lineValue(l, measure);
      if (pi === 0 && !percentOnly) row.members.push(l.i);
    }
  });
  if (skipped && dim === "cycle") notes.push("Only payroll lines have a pay cycle; other lines are left out of this table.");

  const money = (MEASURES.find(m => m.id === measure) || {}).money;
  const rawRows = [...rowMap.values()].filter(r => r.vals.some(v => Math.abs(v) > 0.004));
  const colTotals = new Array(nCols).fill(0);
  for (const r of rawRows) r.vals.forEach((v, j) => { colTotals[j] += v; });
  const rowTotal = r => (split === "yoy" ? r.vals[0] : r.vals.reduce((a, b) => a + b, 0));
  const grand = split === "yoy" ? colTotals[0] : colTotals.reduce((a, b) => a + b, 0);

  // columns for yoy get change and change %, which are computed, not summed
  if (split === "yoy") {
    columns.push({ key: "change", label: percentOnly ? "Change (percentage points)" : "Change", computed: true });
    if (!percentOnly) columns.push({ key: "changepct", label: "Change %", computed: true, pct: true });
  }
  const shareOf = (v, tot) => (Math.abs(tot) > 0.004 ? v / tot : null);
  const rows = rawRows.map(r => {
    let cells = percentOnly ? r.vals.map((v, j) => shareOf(v, colTotals[j])) : r.vals.slice();
    if (split === "yoy") {
      const cur = cells[0], prev = cells[1];
      const change = cur == null || prev == null ? null : cur - prev;
      cells = percentOnly ? [cur, prev, change] : [cur, prev, change, Math.abs(prev) > 0.004 ? change / Math.abs(prev) : null];
    }
    const out = { key: r.key, label: r.label, cells, total: percentOnly ? shareOf(rowTotal(r), grand) : rowTotal(r),
      share: shareOf(rowTotal(r), grand) };
    if (!percentOnly) out.members = r.members;
    return out;
  });
  let tcells = percentOnly ? colTotals.map(t => (Math.abs(t) > 0.004 ? 1 : null)) : colTotals.slice();
  if (split === "yoy") {
    tcells = percentOnly ? [tcells[0], tcells[1], tcells[0] == null || tcells[1] == null ? null : tcells[0] - tcells[1]]
      : [tcells[0], tcells[1], tcells[0] - tcells[1], Math.abs(tcells[1]) > 0.004 ? (tcells[0] - tcells[1]) / Math.abs(tcells[1]) : null];
  }
  const result = { columns, rows, totals: { cells: tcells, total: percentOnly ? (Math.abs(grand) > 0.004 ? 1 : null) : grand },
    percentOnly, measure, money, split, dim, notes, showTotal: split !== "yoy" && split !== "none",
    showShare: !percentOnly && split !== "yoy" };
  return sortPivot(result, null, TIME_DIMS.has(dim));
}

/** sort: {col: "label" | "total" | "share" | column index, dir: 1 | -1}. null = chronological for time, else largest first. */
function sortPivot(result, sort, timeOrder) {
  const rows = result.rows.slice();
  if (!sort) {
    if (timeOrder === undefined) timeOrder = TIME_DIMS.has(result.dim);
    rows.sort(timeOrder ? (a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0) : (a, b) => compareValues(Math.abs(b.total == null ? 0 : b.total), Math.abs(a.total == null ? 0 : a.total)) || compareValues(a.label, b.label));
  } else {
    const get = r => (sort.col === "label" ? r.label : sort.col === "total" ? r.total : sort.col === "share" ? r.share : r.cells[sort.col]);
    rows.sort((a, b) => sort.col === "label" ? sort.dir * compareValues(get(a), get(b)) : (compareValues(get(a), get(b)) * sort.dir || compareValues(a.label, b.label)));
    // empty cells always sink to the bottom, whichever way the column is sorted
    if (sort.col !== "label") rows.sort((a, b) => (get(a) == null) - (get(b) == null));
  }
  return { ...result, rows };
}

/* ---------- statement ---------- */
function monthsPresent(lines) {
  const s = new Set();
  for (const l of lines) if (!l.agg && l.role !== "carryforward") s.add(l.ym);
  return s;
}

/**
 * Opening and closing balance for a period, only when the data can honestly give them. Returns
 * {opening, closing} or {why}. fyOpening: {fiscal year: opening balance} from the Department P&L (core_financials/finance.py),
 * which is a balance for all the core's funds together.
 */
function balances(allLines, period, ctx) {
  const { from, to, allFunds, fyOpening, dataMax, yearTotals } = ctx;
  if (!allFunds) return { why: "Balances are known for all the core's funds together, so choose all funds to see them." };
  const fy = fiscalYear(from);
  const open = (fyOpening || {})[fy];
  if (open == null) return { why: "The ledger alone cannot give an opening balance. Add the Department P&L (Balances tab) and make sure the ledger has every month of the fiscal year, and this view will show opening and closing balances." };
  const asOf = to < dataMax ? to : dataMax;   // a period running past the end of the ledger closes where the ledger ends
  const present = monthsPresent(allLines);
  for (let m = fyStart(fy).slice(0, 7); m <= asOf.slice(0, 7); m = addMonths(m + "-01", 1).slice(0, 7)) {
    if (!present.has(m)) return { why: `The ledger has no lines for ${monthLabel(m)}, so a balance cannot be worked out across it.` };
  }
  if (allLines.some(l => l.role === "other" && !l.agg && l.date >= fyStart(fy) && l.date <= asOf)) {
    return { why: "Some lines in this stretch are on accounts outside revenue and expense, and their effect on the balance is not known." };
  }
  if (yearTotals) {
    const wholeYears = from <= fyStart(fy) && to >= (fyEnd(fiscalYear(to)) < dataMax ? fyEnd(fiscalYear(to)) : dataMax);
    if (!wholeYears) return { why: "In this edition personnel is shown as yearly totals, so a balance part-way through a year cannot be worked out. Choose a whole fiscal year to see it." };
  }
  let before = 0;
  for (const l of allLines) {
    if (l.agg || l.role === "carryforward") continue;
    if (l.date >= fyStart(fy) && l.date < from) before -= l.amount;
  }
  let net = 0;
  for (const l of period) if (l.role !== "carryforward") net -= l.amount;
  return { opening: open + before, closing: open + before + net, asOf };
}

/**
 * Statement of the period: money in, money out, net, a table by month, and where it came from and went by category.
 * ctx: {filter (selectLines options), allLines, allFunds, fyOpening, dataMin, dataMax, yearTotals, ctx (labels)}
 */
function statement(lines, opts) {
  const sel = selectLines(lines, { ...opts.filter, from: opts.from, to: opts.to });
  const mk = (dim, sign) => {
    const map = new Map();
    for (const l of sel.lines) {
      if (l.role === "carryforward") continue;
      const v = sign === "in" ? lineValue(l, "in") : lineValue(l, "out");
      if (!v) continue;
      const d = dimInfo(l, dim, opts.ctx);
      const r = map.get(d.key) || { key: d.key, label: d.label, value: 0 };
      r.value += v;
      map.set(d.key, r);
    }
    return [...map.values()].sort((a, b) => b.value - a.value);
  };
  const months = new Map();
  let tin = 0, tout = 0;
  for (const l of sel.lines) {
    if (l.role === "carryforward") continue;
    const i = lineValue(l, "in"), o = lineValue(l, "out");
    tin += i; tout += o;
    const d = dimInfo(l, "month", opts.ctx);
    const m = months.get(d.key) || { key: d.key, label: d.label, in: 0, out: 0 };
    m.in += i; m.out += o;
    months.set(d.key, m);
  }
  const monthRows = [...months.values()].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0)).map(m => ({ ...m, net: m.in - m.out }));
  const bal = balances(lines, sel.lines, { from: opts.from, to: opts.to, allFunds: !opts.filter.funds || opts.filter.funds.length >= opts.filter.nFunds,
    fyOpening: opts.fyOpening, dataMin: opts.filter.dataMin, dataMax: opts.filter.dataMax, yearTotals: opts.yearTotals });
  return { in: tin, out: tout, net: tin - tout, months: monthRows, came: mk("category", "in"), went: mk("category", "out"),
    opening: bal.opening == null ? null : bal.opening, closing: bal.closing == null ? null : bal.closing,
    asOf: bal.asOf || "", balanceWhy: bal.why || "", aggExcluded: sel.aggExcluded };
}

/* ---------- search and column filters for the transactions grid ---------- */
/**
 * The search box. Words side by side must all match, "an exact phrase" stays together, and AND, OR, NOT (any case) and
 * ( ) combine them; -word is the same as NOT word. AND binds tighter than OR. To look for the word "or" itself, quote it.
 * Half-typed searches never fail: a dangling operator or an unclosed bracket or quote is ignored.
 */
function queryTokens(text) {
  const s = String(text || ""), out = [];
  let i = 0, depth = 0;
  while (i < s.length) {
    if (/\s/.test(s[i])) { i++; continue; }
    if (s[i] === "-" && (s[i + 1] === '"' || s[i + 1] === "(")) { out.push({ op: "not" }); i++; continue; }
    if (s[i] === '"') {
      let end = s.indexOf('"', i + 1);
      if (end < 0) end = s.length;
      const term = s.slice(i + 1, end).trim().toLowerCase();
      if (term) out.push({ term });
      i = end + 1; continue;
    }
    if (s[i] === "(") { out.push({ op: "(" }); depth++; i++; continue; }
    if (s[i] === ")" && depth) { out.push({ op: ")" }); depth--; i++; continue; }
    let word = /^\S+/.exec(s.slice(i))[0], closes = 0;
    i += word.length;
    /* a bracket at the end of a word closes an open group, unless the word has its own: rpt(10) */
    while (depth && word.endsWith(")") && word.split(")").length > word.split("(").length) { word = word.slice(0, -1); closes++; depth--; }
    word = word.toLowerCase();
    if (word === "and" || word === "or" || word === "not") out.push({ op: word });
    else if (word[0] === "-" && word.length > 1) out.push({ op: "not" }, { term: word.slice(1) });
    else if (word && word !== "-") out.push({ term: word });
    while (closes--) out.push({ op: ")" });
  }
  return out;
}
/** {include, exclude: the words searched for and left out, tree: null when there is nothing to search for}. */
function parseQuery(text) {
  const toks = queryTokens(text), include = [], exclude = [];
  let k = 0;
  const isOp = op => k < toks.length && toks[k].op === op;
  const join = (kind, list) => { const l = list.filter(Boolean); return l.length > 1 ? { [kind]: l } : l[0] || null; };
  function any(neg) {
    const parts = [all(neg)];
    while (isOp("or")) { k++; parts.push(all(neg)); }
    return join("or", parts);
  }
  function all(neg) {
    const parts = [];
    while (k < toks.length && !isOp("or") && !isOp(")")) { if (isOp("and")) k++; else parts.push(one(neg)); }
    return join("and", parts);
  }
  function one(neg) {
    if (isOp("not")) {
      k++;
      while (isOp("and")) k++;
      if (k >= toks.length || isOp("or") || isOp(")")) return null;
      const n = one(!neg);
      return n && { not: n };
    }
    if (isOp("(")) { k++; const n = any(neg); if (isOp(")")) k++; return n; }
    const term = toks[k++].term;
    (neg ? exclude : include).push(term);
    return { term };
  }
  return { tree: any(false), include, exclude };
}
function matchQuery(q, haystack) {
  const test = n => (n.term !== undefined ? haystack.indexOf(n.term) >= 0 : n.not ? !test(n.not) : n.and ? n.and.every(test) : n.or.some(test));
  return !q.tree || test(q.tree);
}

/* ---------- the bar chart of a search ---------- */
const BAR_STEPS = [{ id: "month", label: "Month" }, { id: "quarter", label: "Fiscal quarter" }, { id: "fy", label: "Fiscal year" }];
function stepOf(date, step) {
  if (step === "fy") return { key: String(fiscalYear(date)), label: "FY" + fiscalYear(date) };
  if (step === "quarter") { const q = fiscalQuarter(date); return { key: `${q.fy}-Q${q.q}`, label: `Q${q.q} FY${q.fy}` }; }
  return { key: date.slice(0, 7), label: monthLabel(date.slice(0, 7)) };
}
/**
 * Sum lines into equal steps of time, with every empty step in between kept as 0 so gaps in spending show.
 * lines: anything with a date. o: {step, from, to: the dates to cover, values: {name: line => number}}.
 * The range is widened to hold every line. Returns [{key, label, count, <name>: sum}], in date order.
 */
function timeBars(lines, o) {
  let from = parseISO(o.from) ? o.from : "", to = parseISO(o.to) ? o.to : "";
  const dated = lines.filter(l => parseISO(l.date));
  for (const l of dated) { if (!from || l.date < from) from = l.date; if (!to || l.date > to) to = l.date; }
  if (!from || !to || from > to) return [];
  const names = Object.keys(o.values), map = new Map();
  for (const m of monthsBetween(from, to)) {
    const s = stepOf(m + "-01", o.step);
    if (!map.has(s.key)) map.set(s.key, { ...s, count: 0, ...Object.fromEntries(names.map(n => [n, 0])) });
  }
  for (const l of dated) {
    const b = map.get(stepOf(l.date, o.step).key);
    b.count++;
    for (const n of names) b[n] += o.values[n](l);
  }
  return [...map.values()];
}

const GRID_COLUMNS = [
  { id: "date", label: "Date" }, { id: "fund", label: "Fund" }, { id: "account", label: "Account" },
  { id: "desc", label: "Account description" }, { id: "category", label: "Category" },
  { id: "source", label: "Journal source" }, { id: "jcat", label: "Journal category" }, { id: "supplier", label: "Supplier" }, { id: "journal", label: "Journal" },
  { id: "ldesc", label: "Line description" }, { id: "project", label: "Project" },
  { id: "amount", label: "Amount", num: true }, { id: "note", label: "Note" },
];
/** What a grid cell shows: ctx {renames, notes: {line key: text}}. */
function cellText(l, col, ctx) {
  ctx = ctx || {};
  switch (col) {
    case "supplier": return l.supplier ? ((ctx.renames || {})[l.supplier] || l.supplier) : "";
    case "note": return (ctx.notes || {})[l.key] || "";
    case "amount": return l.amount.toFixed(2);
    case "date": return l.date;
    default: return l[col] == null ? "" : String(l[col]);
  }
}
function haystack(l, cols, ctx) {
  let s = "";
  for (const c of cols) s += cellText(l, c, ctx) + "\u0001";
  return s.toLowerCase();
}
/** A column filter box: text means "contains"; on Amount, >100  <=-5  =12.50 compare numbers. */
function columnMatcher(colId, text) {
  const t = String(text || "").trim().toLowerCase();
  if (!t) return null;
  if (colId === "amount") {
    const m = /^(>=|<=|>|<|=)?\s*(-?[\d,]*\.?\d+)$/.exec(t);
    if (m) {
      const n = parseFloat(m[2].replace(/,/g, "")), op = m[1] || "=";
      return v => { const a = parseFloat(v); return op === ">" ? a > n : op === "<" ? a < n : op === ">=" ? a >= n : op === "<=" ? a <= n : Math.abs(a - n) < 0.005; };
    }
  }
  return v => String(v).toLowerCase().indexOf(t) >= 0;
}
/**
 * Filter and sort lines for the grid. o: {query, colFilters: {col: text}, cols: visible column ids, sort: {col, dir}, ctx}
 * Returns the matching lines in order. Yearly-total lines are never listed here: they are not ledger lines.
 */
function gridLines(lines, o) {
  const q = parseQuery(o.query), ctx = o.ctx || {}, cols = o.cols || GRID_COLUMNS.map(c => c.id);
  const filters = Object.entries(o.colFilters || {}).map(([c, t]) => [c, columnMatcher(c, t)]).filter(f => f[1]);
  const out = lines.filter(l => {
    if (l.agg) return false;
    for (const [c, fn] of filters) if (!fn(cellText(l, c, ctx))) return false;
    return !q.tree || matchQuery(q, haystack(l, cols, ctx));
  });
  const s = o.sort || { col: "date", dir: -1 };
  const val = l => (s.col === "amount" ? l.amount : cellText(l, s.col, ctx));
  out.sort((a, b) => compareValues(val(a), val(b)) * s.dir || a.i - b.i);
  return out;
}

/* ---------- CSV ---------- */
function csvCell(v) {
  if (v == null) return "";
  if (typeof v === "number") return Number.isFinite(v) ? String(Math.round(v * 1e6) / 1e6) : "";
  let s = String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;   // a spreadsheet must never read a cell as a formula
  return /[",\r\n]|^\s|\s$/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}
function toCsv(rows) { return rows.map(r => r.map(csvCell).join(",")).join("\r\n") + "\r\n"; }

/** Rows for the pivot's CSV. In percentages-only mode every number is a percent of its column and no dollar amount is written. */
function pivotRows(res, dimLabel) {
  const pctNote = " (% of column)";
  const head = [dimLabel, ...res.columns.map(c => (res.percentOnly ? (c.computed ? c.label : c.label + pctNote) : c.label))];
  if (res.showTotal) head.push(res.percentOnly ? "Total (% of all)" : "Total");
  if (res.showShare) head.push("Share of total (%)");
  const num = (v, col) => {
    if (v == null) return "";
    if (res.percentOnly || (col && col.pct)) return Math.round(v * 1000) / 10;
    return res.money ? Math.round(v * 100) / 100 : v;
  };
  const line = (label, cells, total, share) => {
    const r = [label, ...cells.map((v, j) => num(v, res.columns[j]))];
    if (res.showTotal) r.push(num(total));
    if (res.showShare) r.push(share == null ? "" : Math.round(share * 1000) / 10);
    return r;
  };
  return [head, ...res.rows.map(r => line(r.label, r.cells, r.total, r.share)),
    line("Total", res.totals.cells, res.totals.total, res.totals.total == null ? null : 1)];
}

/* ---------- notes and vendor names: what is kept, and the file that moves them between browsers ---------- */
const NOTES_FORMAT = "ucd-core-financials-notes";
const UNSAFE_KEYS = new Set(["__proto__", "constructor", "prototype"]);
function cleanMap(obj, maxLen) {
  const out = {};
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return out;
  for (const k of Object.keys(obj)) {
    if (UNSAFE_KEYS.has(k) || typeof obj[k] !== "string" || !obj[k].trim()) continue;
    out[k] = obj[k].slice(0, maxLen);
  }
  return out;
}
function makeNotesFile(store, meta) {
  return { format: NOTES_FORMAT, version: 1, core: meta.core, edition: meta.staff ? "staff" : "full", exported: meta.date,
    notes: cleanMap(store.notes, 1000), vendors: cleanMap(store.vendors, 200) };
}
/** Parse an imported file. {ok: true, notes, vendors} or {ok: false, error}. */
function readNotesFile(text) {
  let o;
  try { o = JSON.parse(text); } catch (e) { return { ok: false, error: "That file is not a notes file (it is not valid JSON)." }; }
  if (!o || o.format !== NOTES_FORMAT) return { ok: false, error: "That file is not a notes file from this dashboard." };
  return { ok: true, notes: cleanMap(o.notes, 1000), vendors: cleanMap(o.vendors, 200) };
}
function mergeStores(base, incoming) {
  return { notes: { ...base.notes, ...incoming.notes }, vendors: { ...base.vendors, ...incoming.vendors } };
}

/* ---------- purchases: order lines from the PO spend report ---------- */
/* Same definitions as aggie.purchases_summary: canceled orders are already out; line total = distribution amount
 * else line amount, tax included; tax counts once per order line (repeat distributions carry repeat = 1);
 * goods = non-freight total minus tax; freight = freight lines' total minus tax. */
function decodePurchases(pack) {
  const ix = {};
  pack.cols.forEach((c, i) => { ix[c] = i; });
  const d = pack.dict || {}, at = (name, i) => (d[name] ? d[name][i] : "") || "";
  return pack.rows.map((r, n) => {
    const total = r[ix.total] || 0, rep = r[ix.repeat] === 1, tax = r[ix.tax] == null ? 0 : r[ix.tax];
    const taxc = rep ? 0 : tax;
    return { i: n, date: r[ix.date], po: at("po", r[ix.po]), supplier: at("supplier", r[ix.supplier]), item: at("item", r[ix.item]),
      catalog: at("catalog", r[ix.catalog]), category: at("category", r[ix.category]), account: at("account", r[ix.account]),
      fund: (pack.funds || [])[r[ix.fund]] || "", uom: at("uom", r[ix.uom]), status: at("status", r[ix.status]),
      qty: r[ix.qty], unit: r[ix.unit_price], tax, taxc, total, net: total - taxc, freight: r[ix.freight] === 1, repeat: rep, group: at("group", r[ix.group]) };
  });
}
/** Lines by PO creation date. A period that starts on or before openBelow (the first ledger date) has no lower limit, so
 *  "All time" includes order lines older than the ledger. funds: array of fund codes, or null for every fund. */
function selectPurchases(lines, o) {
  const from = o.from || "", to = o.to || "9999-12-31", open = o.openBelow && from <= o.openBelow;
  const fs = o.funds ? new Set(o.funds) : null;
  return lines.filter(l => (open || !from || l.date >= from) && l.date <= to && (!fs || fs.has(l.fund)));
}
function purchaseTotals(lines) {
  let goods = 0, tax = 0, freight = 0, total = 0;
  for (const l of lines) { total += l.total; tax += l.taxc; if (l.freight) freight += l.net; else goods += l.net; }
  return { lines: lines.length, goods, tax, taxPct: goods ? tax / goods : null, freight, total };
}
const PURCHASE_SEARCH_FIELDS = ["item", "catalog", "supplier", "po", "category", "account", "group"];
function searchPurchases(lines, text) {
  const q = parseQuery(text);
  if (!q.tree) return lines;
  return lines.filter(l => matchQuery(q, PURCHASE_SEARCH_FIELDS.map(f => l[f]).join("\u0001").toLowerCase()));
}
const PURCHASE_VIEWS = [
  { id: "lines", label: "Every order line" }, { id: "items", label: "By item" }, { id: "groups", label: "By category" }, { id: "suppliers", label: "By supplier" },
];
const PURCHASE_COLUMNS = {
  lines: [
    { id: "date", label: "Date", dir: -1 }, { id: "supplier", label: "Supplier" }, { id: "item", label: "Item" },
    { id: "catalog", label: "Catalog no.", optional: "catalog" }, { id: "qty", label: "Qty", num: true, kind: "qty", dir: -1 },
    { id: "uom", label: "Unit" }, { id: "unit", label: "Unit price", num: true, kind: "price", dir: -1 },
    { id: "tax", label: "Sales tax", num: true, kind: "money", dir: -1 }, { id: "total", label: "Line total", num: true, kind: "money", dir: -1 },
    { id: "group", label: "Category", optional: "group" }, { id: "po", label: "PO number" }, { id: "status", label: "Status" }],
  items: [
    { id: "item", label: "Item" }, { id: "catalog", label: "Catalog no.", optional: "catalog" }, { id: "supplier", label: "Supplier" },
    { id: "uom", label: "Unit" }, { id: "times", label: "Times ordered", num: true, kind: "int", dir: -1 },
    { id: "qty", label: "Total qty", num: true, kind: "qty", dir: -1 }, { id: "first", label: "First price", num: true, kind: "price", dir: -1 },
    { id: "latest", label: "Latest price", num: true, kind: "price", dir: -1 }, { id: "change", label: "Change", num: true, kind: "change", dir: -1 },
    { id: "lowest", label: "Lowest", num: true, kind: "price", dir: -1 }, { id: "highest", label: "Highest", num: true, kind: "price", dir: -1 },
    { id: "last", label: "Last ordered", dir: -1 }, { id: "flag", label: "Check" }],
  groups: [
    { id: "group", label: "Category" }, { id: "lines", label: "Order lines", num: true, kind: "int", dir: -1 },
    { id: "goods", label: "Goods", num: true, kind: "money", dir: -1 }, { id: "tax", label: "Sales tax", num: true, kind: "money", dir: -1 },
    { id: "freight", label: "Freight and shipping", num: true, kind: "money", dir: -1 },
    { id: "total", label: "Total", num: true, kind: "money", dir: -1 }, { id: "share", label: "Share of total", num: true, kind: "share", dir: -1 },
    { id: "last", label: "Last order", dir: -1 }],
  suppliers: [
    { id: "supplier", label: "Supplier" }, { id: "lines", label: "Order lines", num: true, kind: "int", dir: -1 },
    { id: "pos", label: "Purchase orders", num: true, kind: "int", dir: -1 }, { id: "goods", label: "Goods", num: true, kind: "money", dir: -1 },
    { id: "tax", label: "Sales tax", num: true, kind: "money", dir: -1 }, { id: "freight", label: "Freight and shipping", num: true, kind: "money", dir: -1 },
    { id: "total", label: "Total", num: true, kind: "money", dir: -1 }, { id: "last", label: "Last order", dir: -1 }],
};
const normItem = s => String(s || "").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
/** One row per item and supplier, the way aggie.price_history groups them. Lines must be in order (the pack is). */
function groupItems(lines, flags) {
  const f = flags || { up: 100, down: -50, label: "check unit or pack size" };
  const map = new Map();
  for (const l of lines) {
    if (l.freight || l.repeat || !(l.unit > 0)) continue;
    const key = (l.catalog || normItem(l.item));
    if (!key) continue;
    const k = key + "\u0001" + l.supplier.toLowerCase();
    let g = map.get(k);
    if (!g) { g = { members: [] }; map.set(k, g); }
    g.members.push(l);
  }
  const rows = [];
  for (const g of map.values()) {
    const m = g.members.slice().sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : a.po < b.po ? -1 : a.po > b.po ? 1 : a.i - b.i));
    const last = m[m.length - 1], first = m[0].unit, latest = last.unit;
    const change = (latest / first - 1) * 100;
    const prices = m.map(x => x.unit);
    rows.push({ key: (last.catalog || normItem(last.item)) + "|" + last.supplier.toLowerCase(), members: m, v: {
      item: last.item, catalog: last.catalog, supplier: last.supplier, uom: last.uom, times: m.length,
      qty: m.reduce((a, x) => a + (x.qty || 0), 0), first, latest, change: m.length > 1 ? change : null,
      lowest: Math.min(...prices), highest: Math.max(...prices), last: last.date,
      flag: change > f.up || change < f.down ? f.label : "" } });
  }
  return rows;
}
function groupSuppliers(lines) {
  const map = new Map();
  for (const l of lines) {
    const k = l.supplier.toLowerCase();
    let g = map.get(k);
    if (!g) { g = { name: l.supplier, pos: new Set(), lines: 0, goods: 0, tax: 0, freight: 0, total: 0, last: "" }; map.set(k, g); }
    g.name = l.supplier || g.name; g.lines++; g.tax += l.taxc; g.total += l.total;
    if (l.freight) g.freight += l.net; else g.goods += l.net;
    if (l.po) g.pos.add(l.po);
    if (l.date > g.last) g.last = l.date;
  }
  return [...map.values()].map(g => ({ key: g.name.toLowerCase(), v: { supplier: g.name || "(no supplier named)", lines: g.lines, pos: g.pos.size,
    goods: g.goods, tax: g.tax, freight: g.freight, total: g.total, last: g.last } }));
}
/** One row per category (the core's own rules, else the campus purchase category), with its order lines, largest first. */
function groupCategories(lines) {
  const map = new Map(), all = purchaseTotals(lines).total;
  for (const l of lines) { const g = map.get(l.group) || []; g.push(l); map.set(l.group, g); }
  return [...map].map(([name, m]) => {
    const t = purchaseTotals(m);
    return { key: name, members: m.slice().sort((a, b) => b.total - a.total || a.i - b.i), v: { group: name, lines: t.lines, goods: t.goods, tax: t.tax,
      freight: t.freight, total: t.total, share: all ? t.total / all : null, last: m.reduce((d, l) => (l.date > d ? l.date : d), "") } };
  });
}
/** The categories to draw as stacked bars: the largest ones by name, and the rest together. Returns {names, of: line => name}. */
function topCategories(lines, n) {
  const rows = groupCategories(lines).sort((a, b) => b.v.total - a.v.total), names = rows.map(r => r.key);
  if (names.length <= n) return { names, of: l => l.group };
  const top = names.slice(0, n - 1), keep = new Set(top), rest = "All other categories";
  return { names: [...top, rest], of: l => (keep.has(l.group) ? l.group : rest) };
}
function sortPurchaseRows(rows, sort, view) {
  const cols = PURCHASE_COLUMNS[view], c = cols.find(x => x.id === sort.col) || cols[0];
  return rows.slice().sort((a, b) => compareValues(a.v[c.id], b.v[c.id]) * sort.dir || (a.n || 0) - (b.n || 0));
}
const defaultPurchaseSort = view => ({ lines: { col: "date", dir: -1 }, items: { col: "times", dir: -1 }, groups: { col: "total", dir: -1 }, suppliers: { col: "total", dir: -1 } }[view]);
/**
 * What the Purchases explorer shows. lines: the lines already limited by period and fund. opts: {view, query, sort, flags}.
 * Returns {columns, rows (each {v, members?, n}), totals, matched, found (the matching order lines)}. The totals cover every matching order line, whatever the view.
 */
function purchaseView(lines, opts) {
  const view = opts.view || "lines", found = searchPurchases(lines, opts.query);
  const columns = PURCHASE_COLUMNS[view].filter(c => !c.optional || lines.some(l => l[c.optional]));
  let rows;
  if (view === "items") rows = groupItems(found, opts.flags);
  else if (view === "groups") rows = groupCategories(found);
  else if (view === "suppliers") rows = groupSuppliers(found);
  else rows = found.map(l => ({ key: String(l.i), line: l, v: { date: l.date, supplier: l.supplier, item: l.item, catalog: l.catalog, qty: l.qty, uom: l.uom,
    unit: l.unit, tax: l.tax, total: l.total, group: l.group, po: l.po, status: l.status } }));
  rows.forEach((r, n) => { r.n = n; });
  const sort = opts.sort && columns.some(c => c.id === opts.sort.col) ? opts.sort : defaultPurchaseSort(view);
  rows = sortPurchaseRows(rows, sort, view);
  return { view, columns, rows, sort, totals: purchaseTotals(found), matched: found.length, found };
}
/** CSV rows for the view as shown (every row, not only the ones paged in). */
function purchaseRows(res) {
  const head = res.columns.map(c => (c.kind === "share" ? c.label + " (%)" : c.label));
  const out = [head];
  for (const r of res.rows) out.push(res.columns.map(c => {
    const v = r.v[c.id];
    return c.kind === "share" && v != null ? Math.round(v * 1000) / 10 : c.kind === "change" && v != null ? Math.round(v * 10) / 10 : v;
  }));
  return out;
}

/* ---------- Export to an agent: a prompt that says where the data is and what the person is looking at ---------- */
/** o: {core, built, staff, folder ("" when unknown), page, files: [{path, what}], view: [text], question}. Returns Markdown.
 *  The staff edition points only at its own page: the tables beside the full dashboard hold what that edition leaves out. */
function agentPrompt(o) {
  const win = /^[A-Za-z]:\\|^\\\\/.test(o.folder || ""), sep = win ? "\\" : "/", base = (o.folder || "").replace(/[\\/]+$/, "");
  const at = f => "`" + (base ? base + sep : "") + (win ? f.replace(/\//g, "\\") : f) + "`";
  const out = [`# ${o.core}: help me answer a question from our financial data`, "",
    `You are helping the staff of ${o.core} understand its finances. The data was built ${o.built} from the core's campus reports.`, "",
    "## My question", "", (o.question || "").trim() || "(No question yet. Read the guide below, then ask me what I want to know.)", "", "## Where the data is", ""];
  if (!base) out.push(`The files are in the folder that holds \`${o.page}\`. Ask me for that folder if you don't know it.`, "");
  if (o.staff) {
    out.push(`Use one file: ${at(o.page)}. Its data is the JSON after \`const DATA = \` in the page: \`explorer\` is the ledger (\`rows\` follow \`cols\`; text columns are positions in \`dict\`), \`purchase_x\` is the purchase-order lines in the same form, and \`fin\` and \`use\` are the yearly figures.`, "",
      "This is the staff edition: salary detail is left out on purpose. Don't open the `internal` folder or the full dashboard, and don't try to work out anyone's pay.");
  } else {
    out.push(`1. Read ${at("AGENTS.md")} first. It explains every table, the signs and the fiscal years, and its rules apply to your answer.`,
      "2. Then use these files:", "", "| What it answers | File |", "|---|---|", ...(o.files || []).map(f => `| ${f.what} | ${at(f.path)} |`));
  }
  out.push("", "If you can't open files on this computer, tell me which ones to attach. Don't guess at the numbers.", "", "## What I was looking at", "",
    ...(o.view || []).map(v => "- " + v), "", "Use this as context. My question may need a wider period or other funds; say which you used.", "", "## Rules", "",
    "- Compute from the files, and tell me the file, filter and dates behind each number.",
    "- A fiscal year runs July to June and is named for the year it ends. Don't compare a partial year with a full one.",
    "- If the data can't answer, say so.",
    "- Only read these files; don't change them.",
    "- This is internal data with dollar amounts and lab names. Don't send it to other services or put it in anything shared.", "");
  return out.join("\n");
}

/* ---------- the Explore panel: fund cards, sparklines, recurring and largest charges, selection, bookmarks ---------- */
function monthsBetween(from, to) {
  const out = [];
  if (!parseISO(from) || !parseISO(to) || from > to) return out;
  for (let m = monthStart(from).slice(0, 7); m <= to.slice(0, 7); m = addMonths(m + "-01", 1).slice(0, 7)) out.push(m);
  return out;
}
/** Net (money in minus money out) for the period, for every fund together and for each fund on its own.
 *  Yearly personnel totals (staff edition) belong to no fund, so they are in the combined figure only. */
function fundNets(lines, o) {
  const base = { roles: "all", nFunds: o.funds.length, dataMin: o.dataMin, dataMax: o.dataMax, from: o.from, to: o.to };
  const net = ls => ls.reduce((a, l) => a + lineValue(l, "net"), 0);
  const all = selectLines(lines, { ...base, funds: null });
  const out = { all: { net: net(all.lines), lines: all.lines.length }, byFund: {} };
  for (const f of o.funds) {
    const r = selectLines(lines, { ...base, funds: [f] });
    out.byFund[f] = { net: net(r.lines), lines: r.lines.length };
  }
  return out;
}
/** Each row's value for the measure in every month of the period: the data behind a sparkline. rows need `members`. */
function rowSeries(rows, lines, measure, from, to) {
  const months = monthsBetween(from, to), ix = new Map(months.map((m, i) => [m, i]));
  const series = new Map();
  for (const r of rows) {
    const v = new Array(months.length).fill(0);
    for (const i of r.members || []) {
      const l = lines[i];
      if (l.agg) continue;
      const k = ix.get(l.ym);
      if (k !== undefined) v[k] += lineValue(l, measure);
    }
    series.set(r.key, v);
  }
  return { months, series };
}
const median = a => { const s = a.slice().sort((x, y) => x - y), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 0; };
/**
 * Charges that come back: a vendor (or, when the ledger carries no vendor names, a line description on one account)
 * charged in at least minMonths different months. Only costs (expense accounts, positive amounts) are looked at.
 * o: {from, to, filter (selectLines options), renames, minMonths = 3, limit = 15}. Rows: {key, label, months, typical,
 * last, total, members, by}.
 */
function recurringCharges(lines, o) {
  const sel = selectLines(lines, { ...o.filter, roles: "expense", from: o.from, to: o.to, excludeAgg: true }).lines.filter(l => l.amount > 0);
  const byVendor = sel.some(l => l.supplier), ren = o.renames || {};
  const map = new Map();
  for (const l of sel) {
    const key = byVendor ? l.supplier : (l.ldesc ? l.ldesc + "\u0001" + l.account : "");
    if (!key) continue;
    let g = map.get(key);
    if (!g) {
      g = { key, label: byVendor ? (ren[l.supplier] || l.supplier) : `${l.ldesc} (${l.account} ${l.desc})`, ms: new Set(), amounts: [], last: "", total: 0, members: [] };
      map.set(key, g);
    }
    g.ms.add(l.ym); g.amounts.push(l.amount); g.total += l.amount; g.members.push(l.i);
    if (l.date > g.last) g.last = l.date;
  }
  const min = o.minMonths || 3;
  return [...map.values()].filter(g => g.ms.size >= min)
    .map(g => ({ key: g.key, label: g.label, months: g.ms.size, typical: median(g.amounts), last: g.last, total: g.total, members: g.members, by: byVendor ? "vendor" : "description" }))
    .sort((a, b) => b.total - a.total || (a.label < b.label ? -1 : 1)).slice(0, o.limit || 15);
}
/** The biggest single outgoing lines (debits, not carry-forward) in the period and funds. */
function largestCharges(lines, o) {
  const sel = selectLines(lines, { ...o.filter, roles: "all", from: o.from, to: o.to, excludeAgg: true }).lines.filter(l => lineValue(l, "out") > 0);
  sel.sort((a, b) => b.amount - a.amount || (a.date < b.date ? 1 : a.date > b.date ? -1 : a.i - b.i));
  return sel.slice(0, o.limit || 15);
}
/** What a set of ticked pivot rows adds up to. Rows that carry no `members` (percentages-only) count 0 lines. */
function selectionTotals(rows) {
  const seen = new Set();
  let total = 0;
  for (const r of rows) { for (const i of r.members || []) seen.add(i); if (r.total != null) total += r.total; }
  return { rows: rows.length, lines: seen.size, total };
}
function selectionLines(rows, lines) {
  const seen = new Set();
  for (const r of rows) for (const i of r.members || []) seen.add(i);
  return [...seen].map(i => lines[i]).sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.i - b.i));
}
/** Bookmarkable view: #explore/<tab>?dim=..&split=..  Only known keys and values are read back. */
const HASH_ENUMS = () => ({ dim: DIMENSIONS.map(d => d.id), split: SPLITS.map(d => d.id), measure: MEASURES.map(m => m.id), roles: ["all", "expense", "income"], pct: ["0", "1"] });
function encodeHash(tab, params) {
  const q = Object.entries(params || {}).filter(([, v]) => v !== "" && v != null).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(v)).join("&");
  return "#explore/" + tab + (q ? "?" + q : "");
}
function decodeHash(hash, tabs) {
  const m = /^#explore(?:\/([a-z]+))?(?:\?(.*))?$/.exec(String(hash || ""));
  if (!m) return null;
  const out = { tab: tabs.includes(m[1]) ? m[1] : null, params: {} }, enums = HASH_ENUMS();
  for (const part of (m[2] || "").split("&")) {
    if (!part) continue;
    let k, v;
    try { [k, v] = part.split("=").map(decodeURIComponent); } catch (e) { continue; }
    if (enums[k]) { if (enums[k].includes(v)) out.params[k] = v; }
    else if ((k === "from" || k === "to") && parseISO(v)) out.params[k] = v;
    else if (k === "fund" && v.length <= 40) out.params[k] = v;
  }
  return out;
}

return {
  pad, parseISO, addMonths, monthStart, monthEnd, isMonthEnd, fiscalYear, fyStart, fyEnd, fiscalQuarter, monthLabel,
  shiftYear, yearEarlier, isPartialFy, fyLabel, fiscalYearsIn, partialWarning, presetPeriods,
  decode, hash53, assignKeys, lineContent, selectLines, MEASURES, lineValue, DIMENSIONS, SPLITS, TIME_DIMS, NO_VENDOR,
  dimInfo, compareValues, pivot, sortPivot, balances, statement, parseQuery, matchQuery, BAR_STEPS, timeBars, GRID_COLUMNS, cellText,
  haystack, columnMatcher, gridLines, csvCell, toCsv, pivotRows, makeNotesFile, readNotesFile, mergeStores,
  decodePurchases, selectPurchases, purchaseTotals, searchPurchases, purchaseView, purchaseRows, groupItems, groupSuppliers, groupCategories, topCategories,
  PURCHASE_VIEWS, PURCHASE_COLUMNS, agentPrompt,
  monthsBetween, fundNets, rowSeries, recurringCharges, largestCharges, selectionTotals, selectionLines, encodeHash, decodeHash,
};
})();
if (typeof module !== "undefined" && module.exports) module.exports = Explorer;
