"""PPMS (Stratocore) Order details report -> normalised orders frame."""
from __future__ import annotations

import re

import pandas as pd

from .fiscal import fiscal_year
from .io_util import read_table

ORDERS_SIG = {"Order Number", "Group", "Fin Account", "Price", "Date Ordered"}
COMPLETE = 0.9  # share of an older export's orders a newer one must hold to replace it
COLUMNS = ["order", "user", "group", "group_key", "fin_account", "service", "service_group", "unit_price", "qty",
           "price", "invoiced", "ordered", "accepted", "completed", "assigned_to", "fy", "is_revenue", "inactive"]
_INACTIVE = re.compile(r"^\s*\(inactive\)\s*", re.I)  # PPMS puts this in front of a group it has switched off


def clean_group(name) -> str:
    return _INACTIVE.sub("", str(name or "")).strip()


def group_key(name) -> str:
    return " ".join(clean_group(name).casefold().split())


def _dates(s):
    return pd.to_datetime(s.replace({"": None}), errors="coerce", format="mixed")


def _col(df, name, default=""):
    return df[name] if name in df.columns else pd.Series(default, index=df.index)


def _span(f):
    return f["ordered"].min(), f["ordered"].max()


def _covers(new, old_rows) -> bool:
    """True when `new` holds nearly every order `old_rows` has, so it is a full export, not a filtered one."""
    orders = set(old_rows["order"])
    return bool(orders) and len(orders & set(new["order"])) >= COMPLETE * len(orders)


def _newest_export_wins(frames) -> list:
    """Where two exports cover the same order dates, keep the newer one's lines only: an order removed from
    PPMS, or a line edited there, since the older export must not come back. A newer export that lacks many
    of the older one's orders in those dates was filtered, and replaces nothing."""
    frames = sorted(frames, key=lambda f: (f["_fresh"].iloc[0] if len(f) else pd.NaT, f["_src"].iloc[0] if len(f) else -1),
                    reverse=True)  # newest first
    kept = []
    for f in frames:
        for new in kept:
            lo, hi = _span(new)
            inside = f["ordered"].between(lo, hi)
            if inside.any() and _covers(new, f[inside]):
                f = f[~inside]
        kept.append(f)
    return kept


def overlapping_exports(paths) -> list:
    """(older file, newer file, first date, last date, replaced) for each pair of exports sharing order dates."""
    files = []
    for p in paths:
        o = load_orders([p])
        if len(o):
            files.append((pd.concat([o["ordered"], o["accepted"], o["completed"]]).max(), str(p), o))
    files.sort(key=lambda t: t[:2])
    out = []
    for i, (_, old_p, old) in enumerate(files):
        for _, new_p, new in files[i + 1:]:
            lo, hi = max(old["ordered"].min(), new["ordered"].min()), min(old["ordered"].max(), new["ordered"].max())
            if lo <= hi:
                out.append((old_p, new_p, lo, hi, _covers(new, old[old["ordered"].between(*_span(new))])))
    return out


def load_orders(paths) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = read_table(p, ORDERS_SIG)
        if df is None:
            continue
        inv_col = next((c for c in df.columns if str(c).startswith("Invoiced")), None)
        o = pd.DataFrame({
            "order": df["Order Number"].map(lambda v: str(int(v)) if isinstance(v, float) and v.is_integer()
                                            else str(v).strip()),
            "user": _col(df, "User").fillna("").astype(str).str.strip(),
            "group": df["Group"].fillna("").astype(str).map(clean_group),
            "inactive": df["Group"].fillna("").astype(str).map(lambda g: bool(_INACTIVE.match(g))),
            "fin_account": df["Fin Account"].fillna("").astype(str).str.strip(),
            "service": _col(df, "Service Name").fillna("").astype(str).str.strip(),
            "service_group": _col(df, "Service Group").fillna("").astype(str).str.strip(),
            "unit_price": pd.to_numeric(_col(df, "Unit price", 0), errors="coerce").fillna(0.0),
            "qty": pd.to_numeric(_col(df, "Quantity ordered", 0), errors="coerce").fillna(0.0),
            "price": pd.to_numeric(df["Price"], errors="coerce").fillna(0.0),
            "invoiced": (df[inv_col].astype(str).str.strip().str.upper().str.startswith("Y") if inv_col
                         else pd.Series(True, index=df.index)),
            "ordered": _dates(df["Date Ordered"]),
            "accepted": _dates(_col(df, "Date Accepted", None)),
            "completed": _dates(_col(df, "Date Completed", None)),
            "assigned_to": _col(df, "Assigned to").fillna("").astype(str).str.strip(),
        })
        o["_src"] = len(frames)
        o["_fresh"] = pd.concat([o["ordered"], o["accepted"], o["completed"]]).max()
        frames.append(o)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    o = pd.concat(_newest_export_wins(frames), ignore_index=True)
    # A line still in two exports (a filtered newer one) counts once, from the newer export (its status may
    # have moved on); identical lines inside one export (the same service twice on one order) are all kept.
    key = ["order", "service", "unit_price", "qty", "ordered"]
    o["_occ"] = o.groupby(key + ["_src"], dropna=False).cumcount()
    o = o.sort_values(["_fresh", "_src"], ascending=False, kind="stable").drop_duplicates(subset=key + ["_occ"])
    o = o.sort_index()
    o = o[o["ordered"].notna() & (o["group"] != "")].copy()
    o["group_key"] = o["group"].map(group_key)
    # one display spelling per group: the most common one
    display = o.groupby("group_key")["group"].agg(lambda s: s.value_counts().index[0])
    o["group"] = o["group_key"].map(display)
    o["inactive"] = o.groupby("group_key")["inactive"].transform("any")
    o["fy"] = o["ordered"].map(fiscal_year).astype(int)
    o["is_revenue"] = o["accepted"].notna() | o["completed"].notna()
    return o[COLUMNS].reset_index(drop=True)
