// node tests/js/page_perf.js <dashboard.html>: pulls the embedded lines out of a built page and times the pivots on them.
const fs = require("fs");
const E = require("../../assets/explorer.js");
const html = fs.readFileSync(process.argv[2], "utf8");
const m = /const DATA = (\{.*?\});\n/s.exec(html);
const data = JSON.parse(m[1]), X = data.explorer;
const t0 = process.hrtime.bigint();
const lines = E.decode(X);
const f = { funds: null, nFunds: X.funds.length, roles: "all", dataMin: X.data_min, dataMax: X.data_max };
const ctx = { coverage: X.coverage };
const base = { from: X.data_min, to: X.data_max, filter: f, ctx };
const a = E.pivot(lines, { ...base, dim: "category", split: "month", measure: "opcost" });
const b = E.pivot(lines, { ...base, dim: "vendor", split: "fy", measure: "out" });
const c = E.pivot(lines, { ...base, dim: "account", split: "yoy", from: "2025-07-01", to: "2026-06-30", measure: "net", percentOnly: true });
const d = E.statement(lines, { from: "2025-07-01", to: "2026-06-30", filter: f, ctx, fyOpening: {} });
const t1 = process.hrtime.bigint();
console.log(JSON.stringify({ lines: lines.length, pivot_ms: Number(t1 - t0) / 1e6, rows: [a.rows.length, b.rows.length, c.rows.length],
  percent_total: c.totals.cells[0], statement_months: d.months.length }));
