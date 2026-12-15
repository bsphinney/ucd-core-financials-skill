/* The dashboard's grouped navigation, as pure logic (no DOM) so Node can test it. dashboard.py inlines this file next to
 * explorer.js; the page code in the template draws what it returns. */
const Nav = (function () {
"use strict";
/* Group order is page order. A section not listed anywhere lands in "More", so every section is in exactly one group. */
const GROUPS = [
  { id: "explore", name: "Explore", ids: [] },
  { id: "money", name: "Money in and out", ids: ["overview", "sankey", "revenue", "expenses", "trend", "accounts"] },
  { id: "balances", name: "Balances and outlook", ids: ["net", "balance", "balances", "recovery", "carryforward"] },
  { id: "spending", name: "Spending detail", ids: ["campus", "purchases", "suppliers", "glide", "payroll", "assessment"] },
  { id: "customers", name: "Customers", ids: ["usership", "turnaround", "seasonality", "groups", "unbilled"] },
  { id: "help", name: "Help", ids: ["checks-banner", "notes"] },
];
const MORE = { id: "more", name: "More", ids: [] };
/* Shorter labels: the group heading already gives the context. The section keeps its full title. */
const SHORT = {
  overview: "Overview", sankey: "Follow the money", revenue: "Where money comes from", expenses: "What drives expenses",
  trend: "Over time", accounts: "Top accounts", net: "Net by year and fund", balance: "Balance, bridge, forecast",
  balances: "Official fund balances", recovery: "Cost recovery, per-dollar split", carryforward: "Carry-forward",
  campus: "Charges from campus units", purchases: "Purchases summary", suppliers: "Supplier concentration", glide: "Card, travel, freight", payroll: "Payroll by pay cycle",
  assessment: "Campus assessment", usership: "Customers and usage", turnaround: "Turnaround", seasonality: "Busy and quiet months",
  groups: "Top lab groups, services", unbilled: "Completed, not invoiced", notes: "Reading this dashboard", "checks-banner": "Reconciliation checks",
};
const EXPLORE_TABS = [
  { tab: "statement", label: "Statement" }, { tab: "transactions", label: "Transactions" }, { tab: "analyze", label: "Analyze" },
  { tab: "purchases", label: "Purchases" }, { tab: "assessment", label: "Assessment by month" },
];
const groupOf = id => GROUPS.find(g => g.ids.includes(id)) || MORE;
/** Sort key for putting sections in group order, then in the order each group lists them. */
function rank(id) {
  const g = groupOf(id), gi = g === MORE ? GROUPS.length : GROUPS.indexOf(g);
  const i = g.ids.indexOf(id);
  return gi * 1000 + (i < 0 ? 999 : i);
}
/**
 * present: [{id, title}] for the sections this build has, in any order. exploreTabs: the tab ids that exist (empty or null when
 * the build has no Explore panel). Returns the groups to draw: [{id, name, prominent, links: [{id, label, title, tab?}]}].
 * Only groups with links are returned. The Explore group's links all point at #explore, one per tab.
 */
function model(present, exploreTabs, hasChecks) {
  const ids = new Set(present.map(p => p.id));
  const title = Object.fromEntries(present.map(p => [p.id, p.title]));
  const out = [];
  const tabs = (exploreTabs || []);
  if (tabs.length) {
    out.push({ id: "explore", name: "Explore", prominent: true, links: [
      { id: "explore", label: "Explore your data", title: "Explore your data" },
      ...EXPLORE_TABS.filter(t => tabs.includes(t.tab)).map(t => ({ id: "explore", label: t.label, title: t.label, tab: t.tab }))] });
  }
  for (const g of [...GROUPS.slice(1), MORE]) {
    const mine = [...ids].filter(id => groupOf(id) === g && id !== "explore");
    if (g.id === "help" && hasChecks) mine.push("checks-banner");
    mine.sort((a, b) => rank(a) - rank(b));
    if (mine.length) out.push({ id: g.id, name: g.name, links: mine.map(id => ({ id, label: SHORT[id] || title[id] || id, title: title[id] || SHORT[id] || id })) });
  }
  return out;
}
return { GROUPS, SHORT, EXPLORE_TABS, groupOf, rank, model };
})();
if (typeof module !== "undefined" && module.exports) module.exports = Nav;
