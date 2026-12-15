"""The core's own purchase categories, and the order lines worth a second look.

Both work on the PO spend report's counted order lines (canceled purchase orders left out). Nothing here says an order
is wrong: a check is a reason to look, and the person decides.
"""
from __future__ import annotations

import re

import pandas as pd

from . import aggie
from .gl import _match_group
from .query import matches, parse

FREIGHT, UNSORTED = "Freight and shipping", "Uncategorized"
SEARCH_FIELDS = ["item", "catalog", "supplier", "po", "category", "account"]   # same fields, same order, as explorer.js
DUPLICATE_DAYS, DUPLICATE_MIN = 30, 50.0
OPEN_DAYS = 180
SUPPLIES_GROUP = "Lab Supplies & Chemicals"
CONTRACT_RE = re.compile(r"\b(software|licen[sc]es?|subscriptions?|contract term|"
                         r"(service|maintenance|support|coverage)\W+(and support )?(contract|agreement|plan))\b", re.I)
MISCODED, DUPLICATE, STILL_OPEN = "Contract or software in lab supplies", "Possible duplicate order", "Purchase order still open"


def has_rules(cfg) -> bool:
    return bool(cfg.purchase_categories)


def categorize(lines: pd.DataFrame, cfg) -> pd.Series:
    """One category per order line. Freight lines are always Freight and shipping. Otherwise the first rule in
    core-config.yaml that matches wins, and a line no rule matches is Uncategorized. With no rules, the campus
    purchase category without its code."""
    freight = aggie._is_freight(lines)
    if not has_rules(cfg):
        own = lines["category"].str.replace(r"^[A-Z0-9]+-\s*", "", regex=True).replace("", UNSORTED)
        return own.where(~freight, FREIGHT)
    rules = [(r["name"], parse(r["match"])) for r in cfg.purchase_categories]

    def pick(row) -> str:
        hay = "\u0001".join(str(v) for v in row).lower()
        return next((name for name, tree in rules if matches(tree, hay)), UNSORTED)

    found = [pick(row) for row in lines[SEARCH_FIELDS].itertuples(index=False, name=None)]
    return pd.Series(found, index=lines.index, dtype=object).where(~freight, FREIGHT)


def _one_line(text, n=140) -> str:
    t = " ".join(str(text).split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def review(po: pd.DataFrame | None, cfg, staff: bool = False) -> list:
    """Order lines to look at: {check, date, po, supplier, item, total, account, why}, the newest first in each check."""
    if po is None or not len(po):
        return []
    p = aggie._live(po)
    p = p[~aggie._repeat_of_line(p)]
    if staff:
        p = p[~p["account"].str.startswith(tuple(cfg.personnel_prefixes))]
    if not len(p):
        return []
    goods = p[~aggie._is_freight(p)]
    newest = p["created"].max()
    out = []

    def add(check, r, why, item=None, total=None):
        out.append({"check": check, "date": r.created.strftime("%Y-%m-%d"), "po": r.po, "supplier": r.supplier,
                    "item": _one_line(r.item if item is None else item), "account": r.account,
                    "total": round(float(r.line_total if total is None else total), 2), "why": why})

    # 1. Software, subscriptions and service contracts charged to a lab supplies account.
    groups = cfg.coa.get("expense_groups", [])
    for r in goods.sort_values("created", ascending=False, kind="stable").itertuples():
        if r.line_total and _match_group(r.account, groups) == SUPPLIES_GROUP and CONTRACT_RE.search(r.item):
            add(MISCODED, r, f"The description reads like software or a contract, but it is charged to lab supplies (account {r.account}).")

    # 2. The same item, supplier, quantity and price on another purchase order within a month.
    d = goods[(goods["line_total"].abs() >= DUPLICATE_MIN) & (goods["item"] != "") & (goods["po"] != "")]
    d = d.assign(_i=d["item"].str.lower().str.split().str.join(" "), _s=d["supplier"].str.lower())
    dupes = []
    for _, g in d.groupby(["_s", "_i", "qty", "unit_price"], sort=False):
        rows = list(g.sort_values(["created", "po"], kind="stable").itertuples())
        for a, b in zip(rows, rows[1:]):
            days = (b.created - a.created).days
            if a.po != b.po and days <= DUPLICATE_DAYS:
                dupes.append((b, f"Same item, quantity and price as {a.po}, ordered {f'{days} day' + ('s' if days != 1 else '') + ' earlier' if days else 'the same day'}. It may be a normal reorder."))
    for r, why in sorted(dupes, key=lambda x: x[0].created, reverse=True):
        add(DUPLICATE, r, why)

    # 3. Purchase orders still open long after they were made, measured from the newest order in the report.
    old = p[p["status"].str.upper().str.startswith("OPEN") & ((newest - p["created"]).dt.days > OPEN_DAYS) & (p["po"] != "")]
    for _, g in sorted(old.groupby("po"), key=lambda x: x[1]["created"].min()):
        g = g.sort_values("line_total", ascending=False, kind="stable")
        r = next(g.itertuples())
        more = f" (and {len(g) - 1} more line{'s' if len(g) > 2 else ''})" if len(g) > 1 else ""
        add(STILL_OPEN, r, f"Still open {(newest - r.created).days} days after it was made, as of the newest order in the report "
            f"({newest:%Y-%m-%d}). Check that it arrived and was invoiced, or ask for it to be closed.",
            item=_one_line(r.item, 110) + more, total=g["line_total"].sum())
    return out
