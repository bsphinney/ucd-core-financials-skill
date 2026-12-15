// Builds a packed explorer table (the shape core_financials/explorer.py writes) from readable line specs.
const COLS = ["date", "fund", "account", "source", "jcat", "supplier", "project", "journal", "desc", "amount", "cycle", "fy_total"];

function makePack(specs, extra = {}) {
  const funds = [...new Set(specs.map(s => s.fund).filter(Boolean))].sort();
  const accounts = [], aIdx = new Map();
  const dicts = { source: [""], jcat: [""], supplier: [""], project: [""], journal: [""], desc: [""], cycle: [""] };
  const seen = { source: new Map(), jcat: new Map(), supplier: new Map(), project: new Map(), journal: new Map(), desc: new Map(), cycle: new Map() };
  const idx = (name, v) => {
    v = v || "";
    if (!v) return 0;
    let i = seen[name].get(v);
    if (i === undefined) { i = dicts[name].length; dicts[name].push(v); seen[name].set(v, i); }
    return i;
  };
  const rows = specs.map(s => {
    const key = [s.acct, s.desc, s.role, s.cat, s.pers ? 1 : 0].join("|");
    if (!aIdx.has(key)) { aIdx.set(key, accounts.length); accounts.push([s.acct || "", s.desc || "", s.role, s.cat, s.pers ? 1 : 0]); }
    return [s.date || "", s.fyTotal ? 0 : funds.indexOf(s.fund), aIdx.get(key), idx("source", s.source), idx("jcat", s.jcat), idx("supplier", s.supplier),
      idx("project", s.project), idx("journal", s.journal), idx("desc", s.ldesc), s.amt, idx("cycle", s.cycle), s.fyTotal || 0];
  });
  return { cols: COLS, funds, accounts, dict: dicts, rows, data_min: "", data_max: "", coverage: {}, ...extra };
}

const ex = (date, fund, acct, role, cat, amt, more = {}) => ({ date, fund, acct, desc: "Acct " + acct, role, cat, amt, ...more });

module.exports = { makePack, ex, COLS };
