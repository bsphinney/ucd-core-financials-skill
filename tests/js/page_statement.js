// node tests/js/page_statement.js <dashboard.html> <from> <to>: the statement the page would show for a period.
const fs = require("fs");
const E = require("../../assets/explorer.js");
const data = JSON.parse(/const DATA = (\{.*?\});\n/s.exec(fs.readFileSync(process.argv[2], "utf8"))[1]);
const X = data.explorer, lines = E.decode(X);
const filter = { funds: null, nFunds: X.funds.length, roles: "all", dataMin: X.data_min, dataMax: X.data_max };
const st = E.statement(lines, { from: process.argv[3], to: process.argv[4], filter, ctx: { coverage: X.coverage }, fyOpening: X.fy_opening, yearTotals: !!X.year_total_rows });
console.log(JSON.stringify({ opening: st.opening, closing: st.closing, in: st.in, out: st.out, net: st.net, why: st.balanceWhy }));
