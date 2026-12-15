// node tests/js/page_purchases.js <dashboard.html>: what the Purchases explorer computes from the lines embedded in a built page.
const fs = require("fs");
const E = require("../../assets/explorer.js");
const data = JSON.parse(/const DATA = (\{.*?\});\n/s.exec(fs.readFileSync(process.argv[2], "utf8"))[1]);
const P = data.purchase_x, X = data.explorer;
const t0 = process.hrtime.bigint();
const lines = E.decodePurchases(P);
const out = { lines: lines.length, years: {}, items: null };
for (const r of (data.aggie.purchases || [])) {
  const fy = r.fy, t = E.purchaseTotals(E.selectPurchases(lines, { from: `${fy - 1}-07-01`, to: `${fy}-06-30` }));
  out.years[fy] = { got: t, want: r };
}
const allTime = E.selectPurchases(lines, { from: X ? X.data_min : "", to: X ? X.data_max : "", openBelow: X ? X.data_min : "" });
out.all_time_lines = allTime.length;
out.all_lines = lines.length;
out.items = E.purchaseView(lines, { view: "items" }).rows.map(r => r.v);
out.price_history = data.aggie.price_history || [];
const big = E.purchaseView(lines, { view: "items", query: "reagent -cat-1" });
E.purchaseView(lines, { view: "suppliers", sort: { col: "pos", dir: 1 } });
E.purchaseView(lines, { view: "lines", query: '"item number 12"', sort: { col: "total", dir: -1 } });
out.ms = Number(process.hrtime.bigint() - t0) / 1e6;
out.searched = big.matched;
console.log(JSON.stringify(out));
