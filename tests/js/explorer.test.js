// Run with: node --test tests/js     (pytest runs it too; see tests/test_explorer_js.py)
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../assets/explorer.js");
const { makePack, ex } = require("./helpers.js");

const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 0.005, `${msg || ""} ${a} vs ${b}`);

/* a small ledger: FY2025 complete (Jul 2024 - Jun 2025), FY2026 Jul-Sep 2025 */
function smallLedger() {
  const specs = [];
  const months = [];
  for (let y = 2024, m = 7; y < 2025 || m <= 9; m++) { if (m === 13) { m = 1; y++; } if (y === 2025 && m > 9) break; months.push([y, m]); }
  for (const [y, m] of months) {
    const d = day => `${y}-${String(m).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    specs.push(ex(d(8), "12100", "410000", "income", "External Sales", -1000, { project: "P1" }));
    specs.push(ex(d(9), "12100", "775000", "income", "Internal Recharge", -2000));
    specs.push(ex(d(10), "12100", "770009", "assessment", "Campus income assessment", 150));
    specs.push(ex(d(28), "12100", "500100", "expense", "Salaries & Wages", 1800, { pers: true, cycle: "monthly", source: "UCD UCPath", journal: "J-pay-" + m }));
    specs.push(ex(d(14), "12100", "500100", "expense", "Salaries & Wages", 200, { pers: true, cycle: "biweekly", source: "UCD UCPath" }));
    specs.push(ex(d(12), "12100", "522400", "expense", "Lab Supplies", 500, { supplier: "Acme Lab Supply", source: "Purchase Invoices" }));
    specs.push(ex(d(13), "13U00", "522400", "expense", "Lab Supplies", 100, { supplier: "Bolt & Co", source: "Purchase Invoices" }));
  }
  specs.push(ex("2025-01-12", "12100", "445100", "contra", "Bad-debt write-offs", 40));
  specs.push(ex("2025-02-12", "12100", "508301", "expense", "Benefits", -325, { pers: true, cycle: "monthly" }));  // a credit
  specs.push(ex("2024-07-01", "12100", "300001", "carryforward", "Carry-forward", -5000));
  return specs;
}
const coverage = { 2025: 12, 2026: 3 };
const decoded = () => E.decode(makePack(smallLedger()));
const base = { nFunds: 2, funds: null, roles: "all", dataMin: "2024-07-01", dataMax: "2025-09-28" };
const ctx = { coverage, cycleLabels: { monthly: "Monthly payroll", biweekly: "Biweekly payroll" } };

test("fiscal year and quarter follow the 1 July year", () => {
  assert.equal(E.fiscalYear("2025-06-30"), 2025);
  assert.equal(E.fiscalYear("2025-07-01"), 2026);
  assert.deepEqual(E.fiscalQuarter("2025-07-01"), { fy: 2026, q: 1 });
  assert.deepEqual(E.fiscalQuarter("2025-12-31"), { fy: 2026, q: 2 });
  assert.deepEqual(E.fiscalQuarter("2026-01-01"), { fy: 2026, q: 3 });
  assert.deepEqual(E.fiscalQuarter("2026-06-30"), { fy: 2026, q: 4 });
  assert.equal(E.fyStart(2026), "2025-07-01");
  assert.equal(E.fyEnd(2026), "2026-06-30");
});

test("date maths: month ends, leap days, a year earlier", () => {
  assert.equal(E.addMonths("2025-01-31", 1), "2025-02-28");
  assert.equal(E.addMonths("2025-01-01", -1), "2024-12-01");
  assert.equal(E.monthEnd("2024-02-10"), "2024-02-29");
  assert.equal(E.shiftYear("2024-02-29", -1), "2023-02-28");
  assert.deepEqual(E.yearEarlier("2025-02-01", "2025-02-28"), { from: "2024-02-01", to: "2024-02-29" });
  assert.deepEqual(E.yearEarlier("2025-07-01", "2026-03-15"), { from: "2024-07-01", to: "2025-03-15" });
  assert.equal(E.parseISO("2025-02-30"), null);
  assert.equal(E.parseISO("garbage"), null);
});

test("one-click periods are measured from the end of the ledger", () => {
  const p = Object.fromEntries(E.presetPeriods("2024-01-05", "2026-09-28", { 2024: 6, 2025: 12, 2026: 12, 2027: 3 }).map(x => [x.id, x]));
  assert.deepEqual([p.latest.from, p.latest.to], ["2026-09-01", "2026-09-30"]);
  assert.deepEqual([p.previous.from, p.previous.to], ["2026-08-01", "2026-08-31"]);
  assert.deepEqual([p.fytd.from, p.fytd.to], ["2026-07-01", "2026-09-28"]);
  assert.deepEqual([p.lastfy.from, p.lastfy.to], ["2025-07-01", "2026-06-30"]);
  assert.deepEqual([p.last12.from, p.last12.to], ["2025-10-01", "2026-09-30"]);
  assert.deepEqual([p.all.from, p.all.to], ["2024-01-05", "2026-09-28"]);
  assert.deepEqual(["fy2024", "fy2025", "fy2026", "fy2027"].map(k => p[k].label), ["FY2024 (partial)", "FY2025", "FY2026", "FY2027 (partial)"]);
  assert.deepEqual([p.fy2026.from, p.fy2026.to], ["2025-07-01", "2026-06-30"]);
});

test("partial fiscal years are labelled and a mixed period gets one warning line", () => {
  const cov = { 2024: 6, 2025: 12, 2026: 12, 2027: 3 };
  assert.equal(E.fyLabel(2024, cov), "FY2024 (partial)");
  assert.equal(E.fyLabel(2026, cov), "FY2026");
  assert.equal(E.fyLabel(2030, cov), "FY2030 (partial)");   // nothing in the ledger at all
  assert.equal(E.partialWarning("2025-07-01", "2026-06-30", cov), null);        // full only
  assert.equal(E.partialWarning("2026-07-01", "2026-09-28", cov), null);        // partial only
  const w = E.partialWarning("2024-01-01", "2025-06-30", cov);
  assert.match(w, /FY2024/); assert.match(w, /FY2025/); assert.ok(!w.includes("\n"));
  assert.ok(E.partialWarning("2025-07-01", "2026-09-28", cov));                 // FY2025/26 full + FY2027 partial
});

test("operating costs net of credits are exactly the expense-role lines", () => {
  const lines = decoded();
  const sum = (m, f = () => true) => lines.filter(f).reduce((a, l) => a + E.lineValue(l, m), 0);
  const expense = lines.filter(l => l.role === "expense").reduce((a, l) => a + l.amount, 0);
  near(sum("opcost"), expense);
  assert.equal(sum("opcost", l => l.role !== "expense"), 0);          // revenue, assessment, write-offs never count
  assert.ok(lines.some(l => l.role === "expense" && l.amount < 0));   // a credit exists, and it is netted
  // money out / in leave out the carry-forward account
  const cf = lines.find(l => l.role === "carryforward");
  assert.equal(E.lineValue(cf, "in"), 0); assert.equal(E.lineValue(cf, "out"), 0); assert.equal(E.lineValue(cf, "net"), 0);
  near(sum("net"), -lines.filter(l => l.role !== "carryforward").reduce((a, l) => a + l.amount, 0));
  assert.equal(sum("count"), lines.length);
});

test("selectLines filters by period and fund", () => {
  const lines = decoded();
  const r = E.selectLines(lines, { ...base, from: "2024-07-01", to: "2024-07-31", funds: ["13U00"], nFunds: 2 });
  assert.ok(r.lines.length === 1 && r.lines[0].fund === "13U00");
  const all = E.selectLines(lines, { ...base, from: "2024-07-01", to: "2025-09-30" });
  assert.equal(all.lines.length, lines.length);
});

test("pivot: category by fiscal year, totals tie to the lines", () => {
  const lines = decoded();
  const res = E.pivot(lines, { dim: "category", split: "fy", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  assert.deepEqual(res.columns.map(c => c.label), ["FY2025", "FY2026 (partial)"]);
  assert.deepEqual(res.rows.map(r => r.label).sort(), ["Benefits", "Lab Supplies", "Salaries & Wages"]);
  const expense = lines.filter(l => l.role === "expense").reduce((a, l) => a + l.amount, 0);
  near(res.totals.total, expense);
  near(res.rows.reduce((a, r) => a + r.total, 0), expense);
  for (const r of res.rows) near(r.cells.reduce((a, b) => a + b, 0), r.total);
  near(res.rows.reduce((a, r) => a + r.share, 0), 1);
  assert.equal(res.rows[0].label, "Salaries & Wages");             // largest first by default
  assert.ok(res.rows.every(r => r.members.length > 0));
});

test("pivot: sorting by a column header", () => {
  const lines = decoded();
  const res = E.pivot(lines, { dim: "category", split: "fy", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  const asc = E.sortPivot(res, { col: "total", dir: 1 });
  assert.deepEqual(asc.rows.map(r => r.label), [...res.rows].reverse().map(r => r.label));
  assert.deepEqual(E.sortPivot(res, { col: "label", dir: 1 }).rows.map(r => r.label), ["Benefits", "Lab Supplies", "Salaries & Wages"]);
  const c0 = E.sortPivot(res, { col: 0, dir: -1 }).rows.map(r => r.cells[0]);
  assert.deepEqual(c0, [...c0].sort((a, b) => b - a));
});

test("percentages only: columns total 100%, no dollar amount, no drill-down", () => {
  const lines = decoded();
  const o = { dim: "category", split: "fy", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base, ctx };
  const money = E.pivot(lines, o), pct = E.pivot(lines, { ...o, percentOnly: true });
  pct.columns.forEach((c, j) => near(pct.rows.reduce((a, r) => a + r.cells[j], 0), 1, "column " + j));
  pct.totals.cells.forEach(v => assert.equal(v, 1));
  assert.equal(pct.totals.total, 1);
  assert.ok(pct.rows.every(r => !("members" in r)));
  // none of the real dollar values appear anywhere in the result, in any form
  const text = JSON.stringify(pct);
  const leaks = v => new RegExp("(^|[^0-9.])" + String(Math.round(v * 100) / 100).replace(".", "\\.") + "($|[^0-9])").test(text);
  for (const r of money.rows) for (const v of [r.total, ...r.cells]) if (Math.abs(v) >= 1) assert.ok(!leaks(v), "leaked " + v);
  assert.ok(!text.includes("$"));
  assert.ok(!E.toCsv(E.pivotRows(pct, "Category")).includes("$"));
  // and the CSV holds percents, not dollars
  const csv = E.pivotRows(pct, "Category");
  assert.match(csv[0][1], /% of column/);
  near(csv[csv.length - 1][1], 100);
});

test("percentages only: a column with nothing in it shows no share", () => {
  const lines = decoded();
  const r = E.pivot(lines, { dim: "category", split: "fy", measure: "out", from: "2024-07-01", to: "2025-09-30", filter: { ...base, funds: ["16200"], nFunds: 3 }, percentOnly: true, ctx });
  assert.equal(r.rows.length, 0);
  assert.deepEqual(r.totals.cells, []);
});

test("this period against the same period a year earlier, with change and change %", () => {
  const lines = decoded();
  const res = E.pivot(lines, { dim: "category", split: "yoy", measure: "opcost", from: "2025-07-01", to: "2025-09-30",
    filter: { ...base, dataMin: "2024-07-01" }, ctx });
  assert.deepEqual(res.columns.map(c => c.key), ["cur", "prev", "change", "changepct"]);
  const sal = res.rows.find(r => r.label === "Salaries & Wages");
  near(sal.cells[0], 3 * 2000); near(sal.cells[1], 3 * 2000);
  near(sal.cells[2], sal.cells[0] - sal.cells[1]);
  assert.equal(res.notes.length, 0);
  const none = E.pivot(lines, { dim: "category", split: "yoy", measure: "opcost", from: "2024-07-01", to: "2024-09-30", filter: base, ctx });
  assert.ok(none.notes.some(n => /nothing from the year-earlier/.test(n)));
  const pct = E.pivot(lines, { dim: "category", split: "yoy", measure: "opcost", from: "2025-07-01", to: "2025-09-30", filter: base, percentOnly: true, ctx });
  assert.deepEqual(pct.columns.map(c => c.key), ["cur", "prev", "change"]);   // no change %, only points
});

test("pay cycle groups payroll lines only", () => {
  const lines = decoded();
  const res = E.pivot(lines, { dim: "cycle", split: "fy", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  assert.deepEqual(res.rows.map(r => r.label).sort(), ["Biweekly payroll", "Monthly payroll"]);
  assert.ok(res.notes.some(n => /payroll/.test(n)));
});

test("vendors use display names; lines without a supplier are said so", () => {
  const lines = decoded();
  const res = E.pivot(lines, { dim: "vendor", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base,
    ctx: { ...ctx, renames: { "Acme Lab Supply": "Acme" } } });
  const names = res.rows.map(r => r.label);
  assert.ok(names.includes("Acme") && !names.includes("Acme Lab Supply"));
  assert.ok(names.includes(E.NO_VENDOR));
  assert.equal(res.columns.length, 1);
});

test("time dimensions run in date order", () => {
  const res = E.pivot(decoded(), { dim: "month", measure: "in", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  const keys = res.rows.map(r => r.key);
  assert.deepEqual(keys, [...keys].sort());
  assert.equal(res.rows[0].label, "Jul 2024");
  const q = E.pivot(decoded(), { dim: "quarter", measure: "count", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  assert.deepEqual(q.rows.map(r => r.label), ["FY2025 Q1", "FY2025 Q2", "FY2025 Q3", "FY2025 Q4", "FY2026 Q1"]);
});

/* ---------- the staff edition's yearly personnel totals ---------- */
function staffLedger() {
  const specs = smallLedger().filter(s => !s.pers);
  specs.push({ fyTotal: 2025, fund: "", acct: "", desc: "Salaries & Wages (all personnel accounts combined)", role: "expense", cat: "Salaries & Wages", amt: 24000, pers: true });
  specs.push({ fyTotal: 2026, fund: "", acct: "", desc: "Salaries & Wages (all personnel accounts combined)", role: "expense", cat: "Salaries & Wages", amt: 6000, pers: true });
  return E.decode(makePack(specs));
}

test("yearly personnel totals count only when the period covers their whole fiscal year and every fund", () => {
  const lines = staffLedger();
  const f = { ...base };
  const cost = (from, to, extra = {}) => E.pivot(lines, { dim: "category", measure: "opcost", from, to, filter: { ...f, ...extra }, ctx });
  const whole = cost("2024-07-01", "2025-06-30");
  assert.ok(whole.rows.some(r => r.label === "Salaries & Wages"));
  assert.equal(whole.notes.length, 0);
  const part = cost("2025-01-01", "2025-06-30");
  assert.ok(!part.rows.some(r => r.label === "Salaries & Wages"));
  assert.ok(part.notes.some(n => /personnel totals are left out/.test(n)));
  const oneFund = cost("2024-07-01", "2025-06-30", { funds: ["12100"] });
  assert.ok(!oneFund.rows.some(r => r.label === "Salaries & Wages"));
  // the ledger's own end counts as the end of FY2026: the 3 months present are "the whole year" there
  assert.ok(cost("2025-07-01", "2026-06-30").rows.some(r => r.label === "Salaries & Wages"));
  // by month, the yearly totals sit in their own column rather than being spread
  const byMonth = E.pivot(lines, { dim: "category", split: "month", measure: "opcost", from: "2024-07-01", to: "2025-06-30", filter: f, ctx });
  assert.ok(byMonth.columns.some(c => /Whole-year/.test(c.label)));
  assert.equal(byMonth.columns[byMonth.columns.length - 1].key, "~");
  // pay cycle has nothing to show
  assert.equal(E.pivot(lines, { dim: "cycle", measure: "opcost", from: "2024-07-01", to: "2025-06-30", filter: f, ctx }).rows.length, 0);
  // the grid never lists them as ledger lines
  assert.ok(E.gridLines(lines, {}).every(l => !l.agg));
});

/* ---------- statement ---------- */
test("statement: money in, out, net and a month table that adds up", () => {
  const lines = decoded();
  const st = E.statement(lines, { from: "2024-07-01", to: "2025-06-30", filter: base, ctx, fyOpening: {} });
  near(st.in, st.months.reduce((a, m) => a + m.in, 0)); near(st.out, st.months.reduce((a, m) => a + m.out, 0));
  near(st.net, st.in - st.out);
  near(st.came.reduce((a, r) => a + r.value, 0), st.in); near(st.went.reduce((a, r) => a + r.value, 0), st.out);
  assert.equal(st.months.length, 12);
  assert.equal(st.opening, null);
  assert.match(st.balanceWhy, /cannot give an opening balance/);
});

test("statement: a balance only when the P&L gives one and nothing is missing", () => {
  const lines = decoded();
  const fyOpening = { 2025: 10000 };
  const o = { filter: base, ctx, fyOpening };
  const full = E.statement(lines, { ...o, from: "2024-07-01", to: "2025-06-30" });
  near(full.opening, 10000); near(full.closing, 10000 + full.net);
  // part-way through the year the opening balance rolls forward with the lines before it
  const mid = E.statement(lines, { ...o, from: "2025-01-01", to: "2025-03-31" });
  const before = E.statement(lines, { ...o, from: "2024-07-01", to: "2024-12-31" });
  near(mid.opening, 10000 + before.net);
  near(mid.closing, mid.opening + mid.net);
  // not for a subset of funds, not for a year the P&L does not cover
  assert.match(E.statement(lines, { ...o, from: "2024-07-01", to: "2025-06-30", filter: { ...base, funds: ["12100"] } }).balanceWhy, /all the core's funds/);
  assert.equal(E.statement(lines, { ...o, from: "2025-07-01", to: "2025-09-30" }).opening, null);
  // a month with no lines at all stops it
  const gap = E.decode(makePack(smallLedger().filter(s => !(s.date && s.date.startsWith("2024-11")))));
  const g = E.statement(gap, { ...o, from: "2024-07-01", to: "2025-06-30" });
  assert.equal(g.opening, null); assert.match(g.balanceWhy, /Nov 2024/);
  // lines on accounts outside revenue and expense stop it too
  const odd = E.decode(makePack([...smallLedger(), ex("2025-02-02", "12100", "600100", "other", "Other (non-operating)", 5)]));
  assert.match(E.statement(odd, { ...o, from: "2024-07-01", to: "2025-06-30" }).balanceWhy, /outside revenue and expense/);
});

test("statement in the staff edition: balances only for whole fiscal years", () => {
  const lines = staffLedger();
  const o = { filter: base, ctx, fyOpening: { 2025: 10000 }, yearTotals: true };
  const whole = E.statement(lines, { ...o, from: "2024-07-01", to: "2025-06-30" });
  near(whole.opening, 10000); assert.ok(whole.closing != null);
  const part = E.statement(lines, { ...o, from: "2025-01-01", to: "2025-03-31" });
  assert.equal(part.opening, null); assert.match(part.balanceWhy, /yearly totals/);
  assert.equal(E.statement(lines, { ...o, from: "2024-07-01", to: "2025-03-31" }).opening, null);
});

/* ---------- search ---------- */
test("search: every word, exact phrases in quotes, -word to exclude", () => {
  const q = E.parseQuery('acme "lab supply" -bolt -"cold chain" ');
  assert.deepEqual(q.include, ["acme", "lab supply"]);
  assert.deepEqual(q.exclude, ["bolt", "cold chain"]);
  const hay = "2025-01-01 acme lab supply 12100".toLowerCase();
  assert.ok(E.matchQuery(q, hay));
  assert.ok(!E.matchQuery(E.parseQuery("acme -supply"), hay));
  assert.ok(!E.matchQuery(E.parseQuery('"supply lab"'), hay));          // a phrase keeps its word order
  assert.ok(E.matchQuery(E.parseQuery("SUPPLY   lab"), hay));           // words in any order, any case
  assert.deepEqual(E.parseQuery('"unfinished phrase').include, ["unfinished phrase"]);
  assert.deepEqual(E.parseQuery("- -").exclude, []);
  assert.deepEqual(E.parseQuery("").include, []);
});

test("grid: search, column filters, sort", () => {
  const lines = E.assignKeys(decoded());
  const r1 = E.gridLines(lines, { query: "acme -bolt", ctx: {} });
  assert.ok(r1.length > 0 && r1.every(l => l.supplier === "Acme Lab Supply"));
  const r2 = E.gridLines(lines, { colFilters: { fund: "13u00" } });
  assert.ok(r2.every(l => l.fund === "13U00"));
  const r3 = E.gridLines(lines, { colFilters: { amount: ">1000" } });
  assert.ok(r3.length && r3.every(l => l.amount > 1000));
  assert.ok(E.gridLines(lines, { colFilters: { amount: "<-1000" } }).every(l => l.amount < -1000));
  const sorted = E.gridLines(lines, { sort: { col: "amount", dir: 1 } });
  for (let i = 1; i < sorted.length; i++) assert.ok(sorted[i - 1].amount <= sorted[i].amount);
  const byDate = E.gridLines(lines, {});
  assert.ok(byDate[0].date >= byDate[byDate.length - 1].date);               // newest first by default
  // a note is searchable; a renamed vendor is searched under its new name
  const k = lines[0].key;
  assert.equal(E.gridLines(lines, { query: "needs review", ctx: { notes: { [k]: "Needs review" } } }).length, 1);
  assert.ok(E.gridLines(lines, { query: "acme", ctx: { renames: { "Acme Lab Supply": "Zed" } } }).length === 0);
});

/* ---------- csv ---------- */
test("csv: quoting, and text a spreadsheet could read as a formula is defused", () => {
  assert.equal(E.csvCell('a "b", c'), '"a ""b"", c"');
  assert.equal(E.csvCell("=1+1"), "'=1+1");
  assert.equal(E.csvCell(-12.5), "-12.5");
  assert.equal(E.csvCell(null), "");
  assert.equal(E.csvCell(NaN), "");
  assert.equal(E.toCsv([["a", 1], ["b,c", 2.5]]), 'a,1\r\n"b,c",2.5\r\n');
});

test("csv of a money pivot has the total row and a share column", () => {
  const res = E.pivot(decoded(), { dim: "category", split: "fy", measure: "opcost", from: "2024-07-01", to: "2025-09-30", filter: base, ctx });
  const rows = E.pivotRows(res, "Category");
  assert.deepEqual(rows[0], ["Category", "FY2025", "FY2026 (partial)", "Total", "Share of total (%)"]);
  assert.equal(rows[rows.length - 1][0], "Total");
  assert.equal(rows[rows.length - 1][4], 100);
});

/* ---------- stable line keys and notes ---------- */
test("line keys come from the line's content, not its position", () => {
  const specs = smallLedger();
  const a = E.assignKeys(E.decode(makePack(specs)));
  const shuffled = E.assignKeys(E.decode(makePack([...specs].reverse())));
  const byContent = ls => new Map(ls.map(l => [E.lineContent(l), l.key]));
  const ma = byContent(a), mb = byContent(shuffled);
  for (const [c, k] of ma) assert.equal(mb.get(c), k);
  assert.equal(new Set(a.map(l => l.key)).size, a.length);                     // every line has its own key
  // two identical lines get different keys
  const twin = E.assignKeys(E.decode(makePack([ex("2025-01-01", "12100", "522400", "expense", "Lab", 10), ex("2025-01-01", "12100", "522400", "expense", "Lab", 10)])));
  assert.notEqual(twin[0].key, twin[1].key);
  // a change of amount is a different line
  const other = E.assignKeys(E.decode(makePack([ex("2025-01-01", "12100", "522400", "expense", "Lab", 11)])));
  assert.notEqual(other[0].key, twin[0].key);
  // adding an unrelated line leaves existing keys alone
  const more = E.assignKeys(E.decode(makePack([...specs, ex("2026-01-01", "12100", "522400", "expense", "Lab", 77)])));
  const mm = byContent(more);
  for (const [c, k] of ma) assert.equal(mm.get(c), k);
});

test("notes file: round trip, merge, and a bad file is refused", () => {
  const store = { notes: { abc: "check this", def: "  " }, vendors: { "Acme Lab Supply": "Acme" } };
  const file = E.makeNotesFile(store, { core: "Example Core", staff: false, date: "2026-12-14" });
  assert.equal(file.format, "ucd-core-financials-notes");
  assert.deepEqual(Object.keys(file.notes), ["abc"]);                           // empty notes are not kept
  const back = E.readNotesFile(JSON.stringify(file));
  assert.ok(back.ok); assert.deepEqual(back.notes, { abc: "check this" }); assert.deepEqual(back.vendors, store.vendors);
  assert.equal(E.readNotesFile("not json").ok, false);
  assert.equal(E.readNotesFile(JSON.stringify({ format: "something else" })).ok, false);
  const evil = E.readNotesFile('{"format":"ucd-core-financials-notes","notes":{"__proto__":"x","ok":"fine"},"vendors":{"constructor":"y"}}');
  assert.deepEqual(Object.keys(evil.notes), ["ok"]); assert.deepEqual(Object.keys(evil.vendors), []);
  assert.equal(({}).x, undefined);
  const merged = E.mergeStores({ notes: { a: "1", b: "2" }, vendors: {} }, { notes: { b: "new", c: "3" }, vendors: { v: "w" } });
  assert.deepEqual(merged, { notes: { a: "1", b: "new", c: "3" }, vendors: { v: "w" } });
});

/* ---------- speed ---------- */
test("20,000 lines: decode and pivot in well under a second", () => {
  const specs = [];
  const cats = ["Salaries & Wages", "Benefits", "Lab Supplies", "Services", "Equipment", "Other Operating"];
  let seed = 7;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  for (let i = 0; i < 20000; i++) {
    const y = 2022 + Math.floor(rnd() * 4.5), m = 1 + Math.floor(rnd() * 12), d = 1 + Math.floor(rnd() * 28);
    const c = cats[Math.floor(rnd() * cats.length)];
    specs.push(ex(`${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`, rnd() < 0.8 ? "12100" : "13U00",
      "5" + (10000 + (i % 40) * 100), "expense", c, Math.round((rnd() * 5000 - 300) * 100) / 100,
      { supplier: "Vendor " + (i % 300), journal: "Journal " + i, ldesc: "line " + i }));
  }
  const pack = makePack(specs);
  const t0 = process.hrtime.bigint();
  const lines = E.decode(pack);
  const t1 = process.hrtime.bigint();
  const f = { nFunds: 2, funds: null, roles: "all", dataMin: "2022-01-01", dataMax: "2026-12-31" };
  const a = E.pivot(lines, { dim: "category", split: "month", measure: "opcost", from: "2022-01-01", to: "2026-12-31", filter: f, ctx });
  const b = E.pivot(lines, { dim: "vendor", split: "yoy", measure: "out", from: "2025-01-01", to: "2025-12-31", filter: f, ctx });
  const c = E.pivot(lines, { dim: "account", split: "fy", measure: "opcost", percentOnly: true, from: "2022-01-01", to: "2026-12-31", filter: f, ctx });
  const g = E.gridLines(E.assignKeys(lines), { query: '"vendor 17" -"vendor 170"', colFilters: { amount: ">100" } });
  const t2 = process.hrtime.bigint();
  const decodeMs = Number(t1 - t0) / 1e6, pivotMs = Number(t2 - t1) / 1e6;
  console.log(`decode ${decodeMs.toFixed(0)} ms; three pivots, key assignment and a grid search ${pivotMs.toFixed(0)} ms`);
  assert.deepEqual([a.rows.length, b.rows.length > 100, c.rows.length, g.length > 0], [6, true, 40, true]);
  assert.ok(decodeMs + pivotMs < 800, `too slow: ${decodeMs + pivotMs} ms`);
});
