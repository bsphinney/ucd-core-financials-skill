"""Charges to the core from other UC Davis units: who they are from, when they started, and whether they went up.

Internal charges arrive without a purchase order or an invoice, so they are easy to miss. They reach the ledger four ways:
  1. on a campus recharge account (chart of accounts: campus_charge_prefixes), other than the income assessment;
  2. from a campus billing system (journal source "UCD ..."), on any expense account. Payroll and the travel and card
     system are left out: those pay people and outside vendors;
  3. by another department's expense transfer (the journal category starts with that department's code);
  4. on an invoice from a UC unit.
The campus income assessment has its own section and is not repeated here.
"""
from __future__ import annotations

import re
from statistics import median

import pandas as pd

from .query import matches, parse

NOT_CAMPUS_SOURCES = ("ucd ucpath", "ucd concur")
UC_SUPPLIER = re.compile(r"\b(regents of the univ|univ(ersity)? of calif|uc davis\b|ucd\b)", re.I)
JOURNAL_UNIT = re.compile(r"^([A-Z0-9]{5,8})_")
PPMS_CORE = re.compile(r"PPMS\d+-([A-Za-z][A-Za-z0-9]*)-", re.I)
OWN, OTHER = "Your own department (moves and corrections)", "Other campus charges"
NEW_MONTHS, REGULAR_MONTHS, STEADY, RISE = 12, 4, 0.05, 0.05
COLS = ["type", "provider", "identified", "date", "fund", "account", "account_desc", "journal", "line", "source", "amount"]


def _own_prefix(cfg) -> str:
    m = re.match(r"[A-Z]+", str(cfg.financial_department).upper())
    return m.group(0) if m else ""


def _unit(journal_category: str) -> str:
    m = JOURNAL_UNIT.match(str(journal_category).upper())
    return m.group(1) if m else ""


def _clean(name: str) -> str:
    """A journal name without dates, counters and boilerplate, so each month's bill gets the same label."""
    t = re.sub(r"UCD Recharge|[A-Z0-9]{5,8}_(EXPENSE|REVENUE)_TRANSFER", " ", str(name))
    t = re.sub(r"\b\d{1,2}-[A-Z]{3}-\d{4}\b|\d{2}:\d{2}:\d{2}|\d{3,}", " ", t)
    return re.sub(r"[\s_#-]+", " ", t).strip()[:60]


def find(gl: pd.DataFrame | None, cfg) -> pd.DataFrame:
    """One row per ledger line charged (or credited) by another campus unit."""
    if gl is None or not len(gl):
        return pd.DataFrame(columns=COLS)
    g = gl[(gl["role"] == "expense") & ~gl["account"].str.startswith(tuple(cfg.personnel_prefixes))].copy()
    for c in ("journal_source", "journal_category", "journal_name", "line_desc", "supplier", "account_desc"):
        g[c] = g[c].fillna("").astype(str) if c in g else ""
    src, unit, own = g["journal_source"].str.strip().str.lower(), g["journal_category"].map(_unit), _own_prefix(cfg)
    ours = unit.map(lambda u: bool(own) and u.startswith(own))
    on_account = g["account"].str.startswith(tuple(cfg.coa.get("campus_charge_prefixes") or ["\0"]))
    system = src.str.startswith("ucd ") & ~src.isin(NOT_CAMPUS_SOURCES)
    moved_in = g["journal_category"].str.upper().str.contains("_TRANSFER", regex=False) & (unit != "") & ~ours
    invoice = src.eq("payables") & g["supplier"].map(lambda s: bool(UC_SUPPLIER.search(s)))
    keep = on_account | system | moved_in | invoice
    g, ours, unit = g[keep], ours[keep], unit[keep]
    rules = [(r["name"], parse(r["match"])) for r in [*cfg.campus_charge_providers, *(cfg.coa.get("campus_providers") or [])]]

    def provider(r, is_ours, dept) -> tuple:
        hay = "\u0001".join((r.journal_name, r.line_desc, r.journal_source, r.journal_category, r.supplier)).lower()
        hit = next((name for name, tree in rules if matches(tree, hay)), None)
        if hit:
            return hit, True
        if is_ours:
            return OWN, True
        core = PPMS_CORE.search(r.journal_name)
        if core:
            return f"{core.group(1)} (campus core, billed in PPMS)", True
        if r.supplier and UC_SUPPLIER.search(r.supplier):
            return r.supplier, True
        what = _clean(r.journal_name) or _clean(r.line_desc) or r.journal_source
        return f"Not identified: {what}" + (f" (department {dept})" if dept else ""), False

    kinds = [(r["name"], parse(r["match"])) for r in [*cfg.campus_charge_types, *(cfg.coa.get("campus_charge_types") or [])]]

    def kind(r, name) -> str:
        if name == OWN:
            return "Corrections"
        hay = "\u0001".join((name, r.journal_name, r.line_desc, r.journal_source, r.account_desc)).lower()
        return next((k for k, tree in kinds if matches(tree, hay)), "Other")

    who = [provider(r, o, u) for r, o, u in zip(g.itertuples(), ours, unit)]
    out = pd.DataFrame({"type": [kind(r, w[0]) for r, w in zip(g.itertuples(), who)], "provider": [w[0] for w in who], "identified": [w[1] for w in who], "date": g["date"].values,
                        "fund": g["fund"].values, "account": g["account"].values, "account_desc": g["account_desc"].values,
                        "journal": g["journal_name"].values, "line": g["line_desc"].values,
                        "source": g["journal_source"].values, "amount": g["amount"].astype(float).round(2).values}, columns=COLS)
    return out.sort_values(["date", "provider"], kind="stable").reset_index(drop=True)


def _rise(monthly: pd.Series, newest: pd.Period) -> dict | None:
    """A steady monthly bill that went up: the last three bills agree with each other and are higher than those before."""
    m = monthly[monthly > 0.005]
    if len(m) < 6 or m.index[-1] < newest - 2:
        return None
    now = m.iloc[-3:]
    new = median(now)
    if (now.max() - now.min()) > STEADY * new:
        return None
    start = len(m) - 3                      # go back to the first bill at the new price, so old prices aren't mixed with it
    while start and abs(m.iloc[start - 1] - new) <= STEADY * new:
        start -= 1
    before = m.iloc[max(0, start - 6):start]
    if len(before) < 3 or new <= median(before) * (1 + RISE):
        return None
    old = median(before)
    return {"from": round(float(old), 2), "to": round(float(new), 2), "pct": round(float(new / old - 1), 4), "since": str(m.index[start])}


def summarize(lines: pd.DataFrame, gl: pd.DataFrame, staff: bool = False) -> dict | None:
    """Everything the dashboard section shows. Staff edition: totals only, with unidentified providers merged, because
    journal text can name people."""
    if lines is None or not len(lines):
        return None
    d = lines.copy()
    if staff:
        d.loc[~d["identified"], "provider"] = OTHER
        d["identified"] = True
    newest, first_ledger = gl["date"].max().to_period("M"), gl["date"].min().to_period("M")
    d["m"] = d["date"].dt.to_period("M")
    d["fy"] = d["date"].dt.year + (d["date"].dt.month >= 7).astype(int)
    last12 = newest - (NEW_MONTHS - 1)
    rows = []
    for (what, name), g in d.groupby(["type", "provider"], sort=False):
        monthly = g.groupby("m")["amount"].sum().sort_index()
        paid = monthly[monthly > 0.005]
        start = g["m"].min()
        row = {"type": what, "provider": name, "identified": bool(g["identified"].all()), "own": name == OWN,
               "lines": int(len(g)), "charged": round(float(g.loc[g["amount"] > 0, "amount"].sum()), 2),
               "credits": round(float(g.loc[g["amount"] < 0, "amount"].sum()), 2), "total": round(float(g["amount"].sum()), 2),
               "last12": round(float(g.loc[g["m"] >= last12, "amount"].sum()), 2),
               "by_fy": {int(k): round(float(v), 2) for k, v in g.groupby("fy")["amount"].sum().items()},
               "first": g["date"].min().strftime("%Y-%m-%d"), "last": g["date"].max().strftime("%Y-%m-%d"),
               "months": int(len(paid)), "months12": int((paid.index >= last12).sum()),
               "new": bool(start >= last12 and start > first_ledger and name != OWN), "rise": _rise(monthly, newest),
               "accounts": sorted(g["account"].unique())}
        row["regular"] = row["months12"] >= REGULAR_MONTHS
        if not staff:
            row["detail"] = [{"date": r.date.strftime("%Y-%m-%d"), "fund": r.fund, "account": r.account, "journal": r.journal,
                              "line": "" if r.line == "Journal Import Created" else r.line, "amount": round(float(r.amount), 2)}
                             for r in g.sort_values("date", ascending=False, kind="stable").itertuples()]
        rows.append(row)
    fys = sorted({fy for r in rows for fy in r["by_fy"]})
    types = []
    for t in dict.fromkeys(r["type"] for r in rows):
        mine = [r for r in rows if r["type"] == t]
        types.append({"type": t, "last12": round(sum(r["last12"] for r in mine), 2), "total": round(sum(r["total"] for r in mine), 2)})
    types.sort(key=lambda t: (t["type"] == "Corrections", -t["last12"], -t["total"]))
    place = {t["type"]: i for i, t in enumerate(types)}
    rows.sort(key=lambda r: (place[r["type"]], -r["last12"], -r["total"]))
    return {"providers": rows, "types": types, "fys": fys, "by_fy": {fy: round(sum(r["by_fy"].get(fy, 0) for r in rows), 2) for fy in fys},
            "total": round(sum(r["total"] for r in rows), 2), "last12": round(sum(r["last12"] for r in rows), 2),
            "last12_from": str(last12), "last12_to": str(newest), "staff": staff}
