// node --test tests/js/panel.test.js   (pytest runs it too)
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../assets/explorer.js");
const Nav = require("../../assets/nav.js");
const { makePack, ex } = require("./helpers.js");

const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 0.005, `${msg || ""} ${a} vs ${b}`);
const F = (o = {}) => ({ funds: ["12100", "13U00"], nFunds: 2, roles: "all", dataMin: "2025-01-01", dataMax: "2025-12-31", ...o });

function ledger(extra = []) {
  const specs = [];
  for (let m = 1; m <= 6; m++) {
    const d = day => `2025-${String(m).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    specs.push(ex(d(5), "12100", "410000", "income", "External Sales", -1000));
    specs.push(ex(d(9), "12100", "522400", "expense", "Lab Supplies", 300, { supplier: "Acme Scientific", ldesc: "lab order" }));
    specs.push(ex(d(12), "13U00", "532302", "expense", "Services", 150, { supplier: "Fixit Service", ldesc: "monthly contract" }));
    if (m % 2) specs.push(ex(d(20), "12100", "522401", "expense", "Lab Supplies", 80, { supplier: "Beta Gases", ldesc: "gas delivery" }));
  }
  specs.push(ex("2025-04-18", "12100", "525900", "expense", "Equipment", 9000, { supplier: "Instrument Co", ldesc: "upgrade" }));
  specs.push(ex("2025-04-19", "12100", "300001", "carryforward", "Carry-forward", 5000));
  return E.decode(makePack([...specs, ...extra], { data_min: "2025-01-01", data_max: "2025-12-31" }));
}

test("fund cards: net for all funds and for each fund; carry-forward is not counted", () => {
  const l = ledger();
  const r = E.fundNets(l, { funds: ["12100", "13U00"], from: "2025-01-01", to: "2025-06-30", dataMin: "2025-01-01", dataMax: "2025-12-31" });
  near(r.byFund["12100"].net, 6000 - 1800 - 240 - 9000, "12100");
  near(r.byFund["13U00"].net, -900, "13U00");
  near(r.all.net, r.byFund["12100"].net + r.byFund["13U00"].net, "all = sum of funds");
  const q1 = E.fundNets(l, { funds: ["12100", "13U00"], from: "2025-01-01", to: "2025-01-31", dataMin: "2025-01-01", dataMax: "2025-12-31" });
  near(q1.all.net, 1000 - 300 - 150 - 80 , "january");
});

test("fund cards in the staff edition: yearly totals sit in the combined figure only", () => {
  const specs = [ex("2025-02-01", "12100", "410000", "income", "External Sales", -500), ex("2025-02-02", "13U00", "410000", "income", "External Sales", -50),
    { date: "", fyTotal: 2025, fund: "", acct: "", desc: "(all personnel accounts combined)", role: "expense", cat: "Salaries & Wages", amt: 200 }];
  const l = E.decode(makePack(specs, { data_min: "2025-01-01", data_max: "2025-06-30" }));
  const r = E.fundNets(l, { funds: ["12100", "13U00"], from: "2024-07-01", to: "2025-06-30", dataMin: "2025-01-01", dataMax: "2025-06-30" });
  near(r.byFund["12100"].net, 500); near(r.byFund["13U00"].net, 50); near(r.all.net, 350);
});

test("row sparklines: the measure for every month of the period, per row", () => {
  const l = ledger();
  const res = E.pivot(l, { dim: "category", split: "none", measure: "opcost", from: "2025-01-01", to: "2025-06-30", filter: F(), ctx: {} });
  const { months, series } = E.rowSeries(res.rows, l, "opcost", "2025-01-01", "2025-06-30");
  assert.deepEqual(months, ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06"]);
  const supplies = res.rows.find(r => r.label === "Lab Supplies");
  assert.deepEqual(series.get(supplies.key), [380, 300, 380, 300, 380, 300]);
  near(series.get(supplies.key).reduce((a, b) => a + b, 0), supplies.total, "series adds up to the row total");
});

test("recurring charges: a vendor charged in 3+ months; typical = median; sorted by total", () => {
  const l = ledger();
  const r = E.recurringCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F() });
  assert.deepEqual(r.map(x => x.label), ["Acme Scientific", "Fixit Service", "Beta Gases"]);   // Instrument Co is a single charge
  assert.equal(r[0].months, 6); near(r[0].typical, 300); near(r[0].total, 1800); assert.equal(r[0].last, "2025-06-09");
  assert.equal(r[2].months, 3);                       // January, March, May
  assert.equal(r[0].members.length, 6); assert.equal(r[0].by, "vendor");
  const two = E.recurringCharges(l, { from: "2025-01-01", to: "2025-02-28", filter: F() });
  assert.ok(!two.some(x => x.label === "Beta Gases"));  // only two months in range
  assert.equal(E.recurringCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F({ funds: ["13U00"] }) }).length, 1);
  assert.equal(E.recurringCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F(), limit: 2 }).length, 2);
});

test("recurring charges: vendor renames are shown; with no vendor names a description on one account is used", () => {
  const l = ledger();
  assert.equal(E.recurringCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F(), renames: { "Acme Scientific": "Acme (renamed)" } })[0].label, "Acme (renamed)");
  const noVendor = [];
  for (let m = 1; m <= 4; m++) noVendor.push(ex(`2025-0${m}-10`, "12100", "522400", "expense", "Lab Supplies", 100, { ldesc: "monthly service plan" }));
  noVendor.push(ex("2025-02-11", "12100", "522400", "expense", "Lab Supplies", 40, { ldesc: "one off" }));
  noVendor.push(ex("2025-02-12", "12100", "410000", "income", "External Sales", -5, { ldesc: "monthly service plan" }));
  const l2 = E.decode(makePack(noVendor, { data_min: "2025-01-01", data_max: "2025-12-31" }));
  const r = E.recurringCharges(l2, { from: "2025-01-01", to: "2025-12-31", filter: F() });
  assert.equal(r.length, 1); assert.equal(r[0].by, "description"); assert.match(r[0].label, /monthly service plan \(522400/);
  assert.equal(r[0].months, 4);
});

test("recurring charges in the staff edition: no vendor and no line text means nothing to list", () => {
  const l = E.decode(makePack([1, 2, 3, 4].map(m => ex(`2025-0${m}-10`, "12100", "522400", "expense", "Lab Supplies", 100)), { data_min: "2025-01-01", data_max: "2025-12-31" }));
  assert.deepEqual(E.recurringCharges(l, { from: "2025-01-01", to: "2025-12-31", filter: F() }), []);
});

test("largest single charges: top outgoing lines, biggest first, carry-forward and income left out", () => {
  const l = ledger();
  const r = E.largestCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F() });
  assert.equal(r.length, 15);
  assert.equal(r[0].amount, 9000); assert.equal(r[1].amount, 300);
  assert.ok(r.every(x => x.amount > 0 && x.role !== "carryforward"));
  assert.equal(E.largestCharges(l, { from: "2025-01-01", to: "2025-06-30", filter: F(), limit: 3 }).length, 3);
  assert.equal(E.largestCharges(l, { from: "2025-05-01", to: "2025-05-31", filter: F({ funds: ["13U00"] }) })[0].amount, 150);
});

test("selection: rows ticked add up to lines and a total; lines list is the union, newest first", () => {
  const l = ledger();
  const res = E.pivot(l, { dim: "category", split: "none", measure: "opcost", from: "2025-01-01", to: "2025-06-30", filter: F(), ctx: {} });
  const pick = res.rows.filter(r => ["Lab Supplies", "Services"].includes(r.label));
  const t = E.selectionTotals(pick);
  assert.equal(t.rows, 2); near(t.total, 1800 + 240 + 900);
  assert.equal(t.lines, pick.reduce((a, r) => a + r.members.length, 0));
  const ls = E.selectionLines(pick, l);
  assert.equal(ls.length, t.lines);
  assert.ok(ls.every((x, i) => i === 0 || ls[i - 1].date >= x.date));
  assert.deepEqual(E.selectionTotals([]), { rows: 0, lines: 0, total: 0 });
  const pct = E.pivot(l, { dim: "category", split: "none", measure: "opcost", percentOnly: true, from: "2025-01-01", to: "2025-06-30", filter: F(), ctx: {} });
  assert.equal(E.selectionTotals(pct.rows).lines, 0);               // percentages-only rows carry no lines
});

test("year-earlier columns: a row with nothing a year earlier has no change %, and sorts by change", () => {
  const specs = [ex("2024-03-05", "12100", "522400", "expense", "Lab Supplies", 100), ex("2025-03-05", "12100", "522400", "expense", "Lab Supplies", 150),
    ex("2025-03-06", "12100", "525900", "expense", "Equipment", 700)];
  const l = E.decode(makePack(specs, { data_min: "2024-01-01", data_max: "2025-12-31" }));
  const res = E.pivot(l, { dim: "category", split: "yoy", measure: "opcost", from: "2025-01-01", to: "2025-12-31", filter: F({ dataMin: "2024-01-01" }), ctx: {} });
  const eq = res.rows.find(r => r.label === "Equipment"), sup = res.rows.find(r => r.label === "Lab Supplies");
  near(eq.cells[1], 0); assert.equal(eq.cells[3], null); near(sup.cells[3], 0.5);
  const sorted = E.sortPivot(res, { col: 2, dir: -1 });
  assert.equal(sorted.rows[0].label, "Equipment");
});

test("bookmark hash round-trips and only known values come back", () => {
  const tabs = ["statement", "transactions", "analyze", "purchases", "assessment"];
  const h = E.encodeHash("analyze", { dim: "account", split: "yoy", measure: "net", pct: "1", roles: "expense", fund: "12100", from: "2025-01-01", to: "2025-06-30" });
  const d = E.decodeHash(h, tabs);
  assert.equal(d.tab, "analyze"); assert.deepEqual(d.params, { dim: "account", split: "yoy", measure: "net", pct: "1", roles: "expense", fund: "12100", from: "2025-01-01", to: "2025-06-30" });
  const bad = E.decodeHash("#explore/analyze?dim=<script>&split=nope&from=2025-13-40&evil=1&measure=count", tabs);
  assert.deepEqual(bad.params, { measure: "count" });
  assert.equal(E.decodeHash("#explore/hacked", tabs).tab, null);
  assert.equal(E.decodeHash("#overview", tabs), null);
  assert.equal(E.decodeHash("#explore", tabs).tab, null);
  assert.equal(E.decodeHash("#explore/analyze?dim=%E0%A4%A", tabs).tab, "analyze");   // malformed escapes are ignored, not thrown
});

/* ---------- the grouped navigation ---------- */
const sec = ids => ids.map(id => ({ id, title: "Full title of " + id }));
const FULL = ["overview", "assessment", "sankey", "expenses", "revenue", "trend", "net", "accounts", "recovery", "balance", "carryforward", "balances", "glide",
  "suppliers", "purchases", "payroll", "usership", "turnaround", "seasonality", "groups", "unbilled", "notes"];

test("navigation: every section is in exactly one group, in group order; Explore comes first", () => {
  const m = Nav.model(sec(FULL), ["statement", "transactions", "analyze", "purchases", "assessment"], true);
  assert.deepEqual(m.map(g => g.name), ["Explore", "Money in and out", "Balances and outlook", "Spending detail", "Customers", "Help"]);
  assert.equal(m[0].prominent, true); assert.equal(m[0].links[0].label, "Explore your data");
  assert.deepEqual(m[0].links.slice(1).map(l => l.label), ["Statement", "Transactions", "Analyze", "Purchases", "Assessment by month"]);
  const ids = m.slice(1).flatMap(g => g.links.map(l => l.id));
  assert.equal(new Set(ids).size, ids.length);
  assert.deepEqual(ids.filter(i => i !== "checks-banner").sort(), FULL.slice().sort());
  assert.deepEqual(m[1].links.map(l => l.id), ["overview", "sankey", "revenue", "expenses", "trend", "accounts"]);
  assert.deepEqual(m[5].links.map(l => l.id), ["checks-banner", "notes"]);
  assert.ok(m[1].links.every(l => l.label.length <= l.title.length + 20));
});

test("navigation: only the groups and links for sections that exist", () => {
  const glOnly = ["overview", "assessment", "sankey", "expenses", "revenue", "trend", "net", "accounts", "recovery", "balance", "carryforward", "notes"];
  const m = Nav.model(sec(glOnly), ["statement", "transactions", "analyze", "assessment"], true);
  assert.deepEqual(m.map(g => g.name), ["Explore", "Money in and out", "Balances and outlook", "Spending detail", "Help"]);
  assert.deepEqual(m[3].links.map(l => l.id), ["assessment"]);
  assert.ok(!m[0].links.some(l => l.tab === "purchases"));
  const none = Nav.model(sec(["overview", "notes"]), [], false);
  assert.deepEqual(none.map(g => g.name), ["Money in and out", "Help"]);
});

test("navigation: an unknown section is still reachable (group More); ordering puts sections in group order", () => {
  const m = Nav.model(sec(["overview", "mystery"]), [], false);
  assert.deepEqual(m.map(g => g.name), ["Money in and out", "More"]);
  const order = ["usership", "overview", "balance", "notes", "mystery", "purchases"].sort((a, b) => Nav.rank(a) - Nav.rank(b));
  assert.deepEqual(order, ["overview", "balance", "purchases", "usership", "notes", "mystery"]);
});
