// node --test tests/js/purchases.test.js   (pytest runs it too)
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../assets/explorer.js");
const { makePurchases } = require("./helpers.js");

const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 0.005, `${msg || ""} ${a} vs ${b}`);
const L = (o) => ({ fund: "12100", account: "522400", category: "Lab Supplies", ...o });

/* ordered by date, like the pack: tubes get dearer, one flagged jump, a freight line, a 2-distribution line, an old line */
function pack() {
  return makePurchases([
    L({ date: "2023-10-02", po: "PO1", supplier: "Acme Scientific", item: "Microtubes 1.5 mL", catalog: "MT-15", qty: 10, unit: 20, tax: 1.5, total: 201.5 }),
    L({ date: "2024-02-10", po: "PO2", supplier: "Acme Scientific", item: "Microtubes 1.5 mL", catalog: "MT-15", qty: 10, unit: 22, tax: 1.65, total: 221.65 }),
    L({ date: "2024-02-10", po: "PO2", supplier: "Acme Scientific", item: "Shipping and handling", category: "Freight", account: "539000", qty: 1, unit: 12, tax: 0, total: 12, freight: 1 }),
    L({ date: "2024-05-03", po: "PO3", supplier: "Beta Reagents", item: "Trypsin, sequencing grade", catalog: "", qty: 2, unit: 100, tax: 16, total: 216, fund: "13U00" }),
    L({ date: "2024-05-03", po: "PO3", supplier: "Beta Reagents", item: "Trypsin, sequencing grade", qty: 2, unit: 100, tax: 16, total: 100, repeat: 1, fund: "13U00" }),
    L({ date: "2024-09-09", po: "PO4", supplier: "Beta Reagents", item: "trypsin,  sequencing GRADE", qty: 1, unit: 450, tax: 36, total: 486, fund: "13U00" }),
    L({ date: "2025-01-15", po: "PO5", supplier: "Acme Scientific", item: "Microtubes 1.5 mL", catalog: "MT-15", qty: 5, unit: 23, tax: 0, total: 115 }),
  ]);
}
const lines = () => E.decodePurchases(pack());

test("decode carries the line fields and counts tax once per order line", () => {
  const l = lines();
  assert.equal(l.length, 7);
  assert.equal(l[0].supplier, "Acme Scientific"); assert.equal(l[0].catalog, "MT-15");
  assert.equal(l[4].repeat, true); assert.equal(l[4].taxc, 0); assert.equal(l[3].taxc, 16);
  assert.equal(l[2].freight, true);
});

test("totals follow aggie.purchases_summary: lines, goods, tax once, freight, total", () => {
  const t = E.purchaseTotals(lines());
  assert.equal(t.lines, 7);
  near(t.tax, 1.5 + 1.65 + 16 + 36, "tax");
  near(t.freight, 12, "freight");
  near(t.total, 201.5 + 221.65 + 12 + 216 + 100 + 486 + 115, "total");
  near(t.goods, t.total - t.tax - t.freight, "goods + tax + freight = total");
  near(t.taxPct, t.tax / t.goods, "tax pct");
  assert.equal(E.purchaseTotals([]).taxPct, null);
});

test("the period uses PO creation date, and All time reaches before the first ledger date", () => {
  const l = lines();
  assert.equal(E.selectPurchases(l, { from: "2024-01-05", to: "2025-06-30", openBelow: "2024-01-05" }).length, 7 - 0);   // all-time: includes 2023-10-02
  assert.equal(E.selectPurchases(l, { from: "2024-01-06", to: "2025-06-30", openBelow: "2024-01-05" }).length, 6);       // a real start date cuts
  assert.equal(E.selectPurchases(l, { from: "2024-02-10", to: "2024-02-10" }).length, 2);
  assert.equal(E.selectPurchases(l, { from: "2024-07-01", to: "2024-06-30" }).length, 0);
  assert.equal(E.selectPurchases(l, {}).length, 7);                                                                          // no period control
});

test("the fund selector uses the charge fund", () => {
  const l = lines();
  assert.equal(E.selectPurchases(l, { funds: ["13U00"] }).length, 3);
  assert.equal(E.selectPurchases(l, { funds: ["12100"] }).length, 4);
  assert.equal(E.selectPurchases(l, { funds: [] }).length, 0);
  assert.equal(E.selectPurchases(l, { funds: null }).length, 7);
});

test("search: several words all match, exact phrase, minus word; over item, catalog, supplier, PO, category, account", () => {
  const l = lines();
  const n = q => E.searchPurchases(l, q).length;
  assert.equal(n(""), 7);
  assert.equal(n("microtubes"), 3);
  assert.equal(n("microtubes acme"), 3);
  assert.equal(n("microtubes beta"), 0);
  assert.equal(n('"sequencing grade"'), 3);          // case ignored
  assert.equal(n('"trypsin, sequencing"'), 2);       // the third has two spaces after the comma: not the same phrase
  assert.equal(n("trypsin -po4"), 2);
  assert.equal(n("mt-15"), 3);                       // catalog number
  assert.equal(n("po2"), 2);                         // PO number
  assert.equal(n("freight"), 1);                     // purchase category
  assert.equal(n("539000"), 1);                      // account
  assert.equal(n("BETA"), 3);
  assert.equal(n("-acme"), 3);
});

test("Every order line: columns, catalog column only when some line has one, default newest first, click sorts", () => {
  const r = E.purchaseView(lines(), { view: "lines" });
  assert.deepEqual(r.columns.map(c => c.id), ["date", "supplier", "item", "catalog", "qty", "uom", "unit", "tax", "total", "po", "status"]);
  assert.equal(r.rows[0].v.date, "2025-01-15"); assert.equal(r.rows.length, 7);
  const noCat = E.decodePurchases(makePurchases([L({ date: "2024-01-01", po: "P", supplier: "S", item: "x", qty: 1, unit: 1, total: 1 })]));
  assert.ok(!E.purchaseView(noCat, { view: "lines" }).columns.some(c => c.id === "catalog"));
  const byTotal = E.purchaseView(lines(), { view: "lines", sort: { col: "total", dir: -1 } });
  assert.equal(byTotal.rows[0].v.total, 486);
  const bySup = E.purchaseView(lines(), { view: "lines", sort: { col: "supplier", dir: 1 } });
  assert.equal(bySup.rows[0].v.supplier, "Acme Scientific");
  const asc = E.purchaseView(lines(), { view: "lines", sort: { col: "unit", dir: 1 } });
  assert.equal(asc.rows[0].v.unit, 12);
});

test("By item: grouped by catalog else description (case and spacing ignored) with the supplier; freight and repeat lines skipped", () => {
  const r = E.purchaseView(lines(), { view: "items" });
  assert.equal(r.rows.length, 2);                                   // microtubes (Acme) and trypsin (Beta); freight skipped
  const mt = r.rows.find(x => x.v.catalog === "MT-15");
  assert.equal(mt.v.times, 3); assert.equal(mt.v.first, 20); assert.equal(mt.v.latest, 23);
  near(mt.v.change, 15, "pct change"); assert.equal(mt.v.lowest, 20); assert.equal(mt.v.highest, 23);
  assert.equal(mt.v.qty, 25); assert.equal(mt.v.last, "2025-01-15"); assert.equal(mt.v.flag, "");
  const tr = r.rows.find(x => /trypsin/i.test(x.v.item));
  assert.equal(tr.v.times, 2);                                      // the repeat distribution is not a second order
  near(tr.v.change, 350, "pct change"); assert.equal(tr.v.flag, "check unit or pack size");
  assert.equal(r.rows[0].v.times, 3);                               // default: most ordered first
});

test("By item: a single order has no change; a drop of more than half is flagged", () => {
  const l = E.decodePurchases(makePurchases([
    L({ date: "2024-01-01", po: "A", supplier: "S", item: "Solo", qty: 1, unit: 5, tax: 0, total: 5 }),
    L({ date: "2024-01-01", po: "B", supplier: "S", item: "Fall", qty: 1, unit: 100, tax: 0, total: 100 }),
    L({ date: "2024-02-01", po: "C", supplier: "S", item: "Fall", qty: 1, unit: 40, tax: 0, total: 40 })]));
  const r = E.purchaseView(l, { view: "items" });
  assert.equal(r.rows.find(x => x.v.item === "Solo").v.change, null);
  assert.equal(r.rows.find(x => x.v.item === "Fall").v.flag, "check unit or pack size");
});

test("By item: expansion data lists every order of the item, oldest first", () => {
  const r = E.purchaseView(lines(), { view: "items" });
  const mt = r.rows.find(x => x.v.catalog === "MT-15");
  assert.deepEqual(mt.members.map(m => m.po), ["PO1", "PO2", "PO5"]);
  assert.deepEqual(mt.members.map(m => m.unit), [20, 22, 23]);
  assert.ok("tax" in mt.members[0] && "total" in mt.members[0] && "qty" in mt.members[0] && "uom" in mt.members[0]);
});

test("By item follows the period: first and latest price are within the period", () => {
  const sel = E.selectPurchases(lines(), { from: "2024-01-01", to: "2024-12-31" });
  const mt = E.purchaseView(sel, { view: "items" }).rows.find(x => x.v.catalog === "MT-15");
  assert.equal(mt.v.times, 1); assert.equal(mt.v.first, 22);
});

test("By supplier: lines, distinct POs, goods, tax, freight, total, last order; sorted by total by default", () => {
  const r = E.purchaseView(lines(), { view: "suppliers" });
  assert.deepEqual(r.rows.map(x => x.v.supplier), ["Beta Reagents", "Acme Scientific"]);
  const a = r.rows.find(x => x.v.supplier === "Acme Scientific").v, b = r.rows[0].v;
  assert.equal(a.lines, 4); assert.equal(a.pos, 3); near(a.freight, 12); near(a.tax, 3.15); near(a.total, 201.5 + 221.65 + 12 + 115);
  near(a.goods, a.total - a.tax - a.freight); assert.equal(a.last, "2025-01-15");
  assert.equal(b.lines, 3); assert.equal(b.pos, 2); near(b.tax, 52);
  const s2 = E.purchaseView(lines(), { view: "suppliers", sort: { col: "supplier", dir: 1 } });
  assert.equal(s2.rows[0].v.supplier, "Acme Scientific");
  // supplier rows add up to the strip
  near(r.rows.reduce((t, x) => t + x.v.total, 0), r.totals.total);
});

test("search narrows every view and the totals strip", () => {
  for (const view of ["lines", "items", "suppliers"]) {
    const r = E.purchaseView(lines(), { view, query: "trypsin" });
    assert.equal(r.matched, 3, view); near(r.totals.total, 802, view);
  }
  const none = E.purchaseView(lines(), { view: "items", query: "zzz" });
  assert.equal(none.rows.length, 0); assert.equal(none.totals.lines, 0);
});

test("CSV rows follow the shown columns and every row; text is formula-safe", () => {
  const r = E.purchaseView(lines(), { view: "suppliers" });
  const rows = E.purchaseRows(r);
  assert.deepEqual(rows[0], r.columns.map(c => c.label));
  assert.equal(rows.length, 3);
  const bad = E.decodePurchases(makePurchases([L({ date: "2024-01-01", po: "P", supplier: "=HYPERLINK(1)", item: "x", qty: 1, unit: 1, total: 1 })]));
  assert.match(E.toCsv(E.purchaseRows(E.purchaseView(bad, { view: "lines" }))), /'=HYPERLINK/);
});

test("no requester or person field is carried", () => {
  const p = pack();
  assert.ok(!p.cols.includes("requester"));
  assert.ok(!Object.keys(p.dict).includes("requester"));
});

test("5,000 order lines: all three views and a search run in well under a second", () => {
  const specs = [];
  for (let i = 0; i < 5000; i++) {
    const m = 1 + (i % 12), d = 1 + (i % 27);
    specs.push(L({ date: `2024-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`, po: "PO" + Math.floor(i / 3), supplier: "Supplier " + (i % 150),
      item: "Item " + (i % 700), catalog: i % 2 ? "C" + (i % 700) : "", qty: 1 + (i % 9), unit: 5 + (i % 40), tax: 1, total: 6 + (i % 40) }));
  }
  const l = E.decodePurchases(makePurchases(specs));
  const t0 = process.hrtime.bigint();
  for (const view of ["lines", "items", "suppliers"]) E.purchaseView(l, { view, query: '"item 1" -supplier' });
  E.purchaseView(l, { view: "items" }); E.purchaseView(l, { view: "suppliers", sort: { col: "pos", dir: 1 } });
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  console.log(`# 5,000 order lines, five views: ${ms.toFixed(0)} ms`);
  assert.ok(ms < 1000, ms + " ms");
});

const hit = (q, text) => E.matchQuery(E.parseQuery(q), text.toLowerCase());

test("search combines words with AND, OR, NOT and brackets", () => {
  const n = q => E.searchPurchases(lines(), q).length;
  assert.equal(n("microtubes OR trypsin"), 6);
  assert.equal(n("microtubes or trypsin"), 6);                       // any case
  assert.equal(n("microtubes AND trypsin"), 0);
  assert.equal(n("acme NOT microtubes"), 1);
  assert.equal(n("acme NOT microtubes"), n("acme -microtubes"));
  assert.equal(n("(microtubes OR trypsin) po3"), 2);
  assert.equal(n("po1 OR trypsin po4"), 2);                          // AND binds tighter than OR
  assert.equal(n("-(microtubes OR trypsin)"), 1);
  assert.equal(n('"sequencing grade" OR po1'), 4);
  assert.ok(hit("NOT NOT tips", "tips") && !hit("NOT NOT tips", "tubes"));
});

test("a half-typed search never fails and never hides everything", () => {
  for (const q of ["", "OR", "AND", "NOT", "(", ")(", "()", "tubes OR", "OR tubes", "tubes AND", "tubes NOT", "(tubes", "tubes AND OR tubes", "NOT (", "((tubes))"]) {
    if (q === ")(") { E.parseQuery(q); continue; }
    assert.ok(hit(q, "micro tubes"), q);
  }
  assert.ok(hit('"or"', "this or that") && !hit('"or"', "tips"));     // quotes make an operator an ordinary word
  assert.ok(hit("rpt(10)", "tips rpt(10)") && hit("(rpt(10) OR x)", "tips rpt(10)"));
});

test("bars cover the whole range, keep empty months, and add up to the total", () => {
  const l = lines(), v = { total: x => x.total }, sum = b => b.reduce((a, x) => a + x.total, 0);
  const m = E.timeBars(l, { step: "month", from: "2024-01-05", to: "2025-01-15", values: v });
  assert.equal(m[0].key, "2023-10"); assert.equal(m.length, 16);       // widened to the older order
  assert.equal(m.find(b => b.key === "2023-12").total, 0);
  for (const step of ["month", "quarter", "fy"]) near(sum(E.timeBars(l, { step, values: v })), E.purchaseTotals(l).total, step);
  assert.deepEqual(E.timeBars(l, { step: "fy", values: v }).map(b => [b.label, b.count]), [["FY2024", 5], ["FY2025", 2]]);
  assert.equal(E.timeBars(l, { step: "quarter", values: v })[0].label, "Q2 FY2024");
  assert.deepEqual(E.timeBars([], { step: "month", values: v }), []);
});

test("the agent prompt names the folder, every file, the view and the question", () => {
  const o = { core: "Example Core", built: "2026-12-01", folder: "/data/core/out/", question: "Why did tips cost more?", view: ["Tab: Purchases", "Search: tips"],
    files: [{ path: "internal/data/purchases.csv", what: "What was bought" }, { path: "checks.md", what: "Checks" }] };
  const t = E.agentPrompt(o);
  for (const x of ["/data/core/out/AGENTS.md", "/data/core/out/internal/data/purchases.csv", "What was bought", "- Search: tips", "Why did tips cost more?", "internal"]) assert.ok(t.includes(x), x);
  assert.ok(E.agentPrompt({ ...o, folder: "C:\\core\\out", question: "" }).includes("C:\\core\\out\\AGENTS.md"));
  const staff = E.agentPrompt({ ...o, staff: true, page: "dashboard_STAFF.html" });
  assert.ok(staff.includes("/data/core/out/dashboard_STAFF.html") && !staff.includes("purchases.csv") && !staff.includes("AGENTS.md"));
  assert.ok(staff.includes("Don't open"));
});

test("the category view adds up, shares sum to 1, and small categories are drawn together", () => {
  const l = E.decodePurchases(makePurchases(["A", "B", "C", "D"].flatMap((g, i) => [
    L({ date: "2025-01-0" + (i + 1), po: "P" + i, supplier: "Acme", item: "Thing " + g, qty: 1, unit: 10, tax: 1, total: 100 - i * 20, group: g })])));
  const v = E.purchaseView(l, { view: "groups" });
  assert.deepEqual(v.rows.map(r => r.v.group), ["A", "B", "C", "D"]);
  near(v.rows.reduce((a, r) => a + r.v.total, 0), v.totals.total); near(v.rows.reduce((a, r) => a + r.v.share, 0), 1);
  const t = E.topCategories(l, 3);
  assert.deepEqual(t.names, ["A", "B", "All other categories"]); assert.equal(t.of(l[3]), "All other categories");
  assert.equal(E.topCategories(l, 4).names.length, 4);
  assert.equal(E.purchaseRows(v)[1][6], 35.7);
  assert.equal(E.searchPurchases(l, "thing d").length, 1);
  assert.ok(E.purchaseView(l, {}).columns.some(c => c.id === "group") && !E.purchaseView(lines(), {}).columns.some(c => c.id === "group"));
});
