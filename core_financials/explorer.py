"""The ledger lines behind the dashboard's explorer, packed small enough to embed in the page.

The page never loads files: this module turns the classified GL frame into a compact table (one array
per line, text stored once in dictionaries) that assets/explorer.js sums, filters and pivots in the
browser. All money rules live in finance.py and gl.py; this only carries each line's role and group.

Staff edition: personnel lines never leave Python. Each (fiscal year, personnel group) becomes ONE
yearly total, the same figure the staff edition already shows, and every line loses its free text
(journal name, line description, supplier), which can name people on travel and card lines.
"""
from __future__ import annotations

import pandas as pd

from .fiscal import complete_fys, fy_months
from .gl import CYCLE_LABELS, pay_cycle

# Order of the values in each packed line. assets/explorer.js reads the same names.
COLS = ["date", "fund", "account", "source", "jcat", "supplier", "project", "journal", "desc", "amount", "cycle", "fy_total"]
ROLE_LABELS = {"assessment": "Campus income assessment", "contra": "Bad-debt write-offs",
               "carryforward": "Carry-forward (balance brought forward)", "other": "Other (non-operating)"}
YEAR_TOTAL = "(all personnel accounts combined)"


def _personnel_account(code: str, prefixes) -> bool:
    return str(code).startswith(tuple(prefixes))


def _is_personnel(gl: pd.DataFrame, cfg) -> pd.Series:
    pers_groups = {g["name"] for g in cfg.coa["expense_groups"] if g.get("personnel")}
    prefixed = gl["account"].map(lambda a: _personnel_account(a, cfg.personnel_prefixes))
    return (gl["role"] == "expense") & (prefixed | gl["group"].isin(pers_groups))


class _Dict:
    """Index each distinct value once; index 0 is always the empty string."""

    def __init__(self):
        self.values = [""]
        self.index = {"": 0}

    def add(self, value) -> int:
        value = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value)
        i = self.index.get(value)
        if i is None:
            i = self.index[value] = len(self.values)
            self.values.append(value)
        return i


def build_explorer(gl: pd.DataFrame, cfg, fin: dict, staff: bool) -> dict | None:
    """The explorer data block for dashboard.html (staff=False) or dashboard_STAFF.html (staff=True)."""
    if gl is None or not len(gl):
        return None
    gl = gl.copy()
    for col in ("supplier", "project", "line_desc", "journal_name", "journal_source", "journal_category"):
        if col not in gl:
            gl[col] = ""
        gl[col] = gl[col].fillna("").astype(str)
    personnel = _is_personnel(gl, cfg)
    op = gl[gl["role"].isin(("income", "assessment", "contra", "expense"))]
    coverage = {int(fy): len(months) for fy, months in fy_months(op["date"]).items()}

    accounts, acct_index = [], {}   # [code, description, role, category, personnel]
    sources, jcats, suppliers, projects, journals, descs = (_Dict() for _ in range(6))
    funds = sorted(gl["fund"].unique())
    fund_index = {f: i for i, f in enumerate(funds)}
    rows = []

    def account(code, desc, role, category, pers) -> int:
        key = (code, desc, role, category, pers)
        if key not in acct_index:
            acct_index[key] = len(accounts)
            accounts.append([code, desc, role, category, 1 if pers else 0])
        return acct_index[key]

    def category(row_role, row_group) -> str:
        return row_group or ROLE_LABELS.get(row_role, row_role.title())

    keep = gl[~personnel] if staff else gl
    keep = keep.assign(pers_flag=personnel.loc[keep.index])
    cycles = _Dict()
    for r in keep.itertuples():
        a = account(r.account, r.account_desc, r.role, category(r.role, r.group), r.pers_flag)
        cyc = 0
        if r.pers_flag and not staff:
            cyc = cycles.add(pay_cycle(r.journal_name, r.journal_source))
        rows.append([
            r.date.strftime("%Y-%m-%d"), fund_index[r.fund], a, sources.add(r.journal_source),
            jcats.add(r.journal_category), 0 if staff else suppliers.add(r.supplier), projects.add(r.project),
            0 if staff else journals.add(r.journal_name), 0 if staff else descs.add(r.line_desc),
            round(float(r.amount), 2), cyc, 0])
    if staff:
        # One line per fiscal year and personnel group, equal to the yearly group totals the staff edition shows.
        pers = gl[personnel]
        for (fy, group), sub in pers.groupby(["fy", "group"]):
            a = account("", f"{group or 'Personnel'} {YEAR_TOTAL}", "expense", group or "Personnel", True)
            rows.append(["", 0, a, 0, 0, 0, 0, 0, 0, round(float(sub["amount"].sum()), 2), 0, int(fy)])
    rows.sort(key=lambda r: (r[0] == "", r[0], r[2]))
    out = {
        "cols": COLS,
        "funds": funds,
        "accounts": accounts,
        "dict": {"source": sources.values, "jcat": jcats.values, "supplier": suppliers.values, "project": projects.values,
                 "journal": journals.values, "desc": descs.values},
        "rows": rows,
        "data_min": gl["date"].min().strftime("%Y-%m-%d"),
        "data_max": gl["date"].max().strftime("%Y-%m-%d"),
        "coverage": coverage,
        "complete_fys": complete_fys(op["date"]) if len(op) else [],
        "fy_opening": {str(k): v for k, v in (fin.get("fy_opening") or {}).items()},
        "rate": cfg.coa.get("assessment_rate"),
        "store_id": f"{cfg.core_name}|{cfg.financial_department}",
        "year_total_rows": bool(staff),
    }
    if not staff:
        out["dict"]["cycle"] = cycles.values
        out["cycle_labels"] = {k: CYCLE_LABELS[k] for k in CYCLE_LABELS}
    return out


# ---------------------------------------------------------------- order lines (PO spend report)
PURCHASE_COLS = ["date", "po", "supplier", "item", "catalog", "category", "account", "fund", "uom", "status",
                 "qty", "unit_price", "tax", "total", "freight", "repeat", "group"]


def _num(v):
    return None if v is None or pd.isna(v) else round(float(v), 4)


def build_purchases(po: pd.DataFrame | None, cfg, staff: bool) -> dict | None:
    """Every counted order line (canceled purchase orders left out) for the Purchases explorer.

    Same lines and same definitions as aggie.purchases_summary and aggie.price_history, so the page's totals and
    price changes match the tables Python writes. The spend report's requester is never carried. In the staff
    edition lines charged to a personnel account are left out, as they already are from the suppliers-by-account
    table; `hidden_lines` says how many."""
    from . import aggie, purchase_review
    if po is None or not len(po):
        return None
    p = aggie._live(po)
    hidden = 0
    if staff:
        keep = ~p["account"].map(lambda a: _personnel_account(a, cfg.personnel_prefixes))
        hidden = int((~keep).sum())
        p = p[keep]
    if not len(p):
        return None
    # Counted-once tax needs the repeat flag over the same lines the summary uses (all live lines).
    rep = aggie._repeat_of_line(aggie._live(po)).reindex(p.index)
    freight = aggie._is_freight(p)
    order = p.assign(frt=freight, rpt=rep, grp=purchase_review.categorize(p, cfg)).sort_values(["created", "po", "line_no"], kind="stable")
    names = {k: _Dict() for k in ("po", "supplier", "item", "catalog", "category", "account", "uom", "status", "group")}
    funds = _Dict()
    rows = []
    for r in order.itertuples(index=False):
        rows.append([r.created.strftime("%Y-%m-%d"), names["po"].add(r.po), names["supplier"].add(r.supplier),
                     names["item"].add(r.item), names["catalog"].add(r.catalog), names["category"].add(r.category),
                     names["account"].add(r.account), funds.add(r.fund), names["uom"].add(r.uom),
                     names["status"].add(r.status), _num(r.qty), _num(r.unit_price), _num(r.tax),
                     _num(r.line_total) or 0, 1 if r.frt else 0, 1 if r.rpt else 0, names["group"].add(r.grp)])
    return {"cols": PURCHASE_COLS, "rows": rows, "dict": {k: v.values for k, v in names.items()},
            "funds": funds.values, "hidden_lines": hidden,
            "own_groups": purchase_review.has_rules(cfg), "unsorted": purchase_review.UNSORTED,
            "checks": purchase_review.review(po, cfg, staff),
            "jump_up": aggie.PRICE_JUMP_UP, "jump_down": aggie.PRICE_JUMP_DOWN, "check_label": aggie.CHECK_PACK}
