"""Aggie Enterprise GL Transaction Listing: load (34-col 'page' or 58-col wide) and classify."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .fiscal import fiscal_year
from .io_util import norm_code, pulled_at, read_table

PAGE_SIG = {"Fund", "Account", "Journal Accounting Date", "Actuals"}
WIDE_SIG = {"Fund", "Account", "JE Accounting Date", "Accounted Net"}

PAGE_MAP = {"Fund": "fund", "Fund Description": "fund_desc", "Account": "account",
            "Account Description": "account_desc", "Journal Category": "journal_category",
            "Journal Name": "journal_name", "Journal Source": "journal_source", "Accounting Period": "period", "Journal Accounting Date": "date",
            "Actuals": "amount", "Journal Line Description": "line_desc", "Project": "project"}
WIDE_MAP = {"Fund": "fund", "Fund Description": "fund_desc", "Account": "account",
            "Account Description": "account_desc", "JE Category": "journal_category", "JE Name": "journal_name",
            "JE Source": "journal_source", "JE Accounting Period": "period", "JE Accounting Date": "date", "Accounted Net": "amount",
            "Supplier/Customer Name": "supplier", "Transaction Line Description": "line_desc", "Project": "project"}
COLUMNS = ["fund", "fund_desc", "account", "account_desc", "journal_category", "journal_name", "journal_source", "period",
           "date", "amount", "supplier", "line_desc", "project", "source_file", "layout"]


def _normalise(df: pd.DataFrame, mapping: dict, layout: str, source: str) -> pd.DataFrame:
    out = pd.DataFrame({new: df[old] if old in df.columns else "" for old, new in mapping.items()})
    for col in COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out["fund"] = out["fund"].map(norm_code)
    out["account"] = out["account"].map(norm_code)
    for col in ["fund_desc", "account_desc", "journal_category", "journal_name", "journal_source", "period",
                "supplier", "line_desc", "project"]:
        out[col] = out[col].fillna("").astype(str).str.strip()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce").fillna(0.0).astype(float)
    out["source_file"] = source
    out["layout"] = layout
    return out[COLUMNS]


def read_gl_file(path) -> pd.DataFrame | None:
    path = Path(path)
    df = read_table(path, PAGE_SIG)
    if df is not None:
        return _normalise(df, PAGE_MAP, "page", path.name)
    df = read_table(path, WIDE_SIG)
    if df is not None:
        return _normalise(df, WIDE_MAP, "wide", path.name)
    return None


def _newest_pull_wins(frames: list) -> list:
    """Where two exports of the same layout cover the same dates, keep only the more recently
    pulled one there. Two pulls can split the same journals into different rows (one summary row
    per receivables journal in one, each invoice in the other), so matching rows alone would count
    the overlap twice. A newer pull replaces only the fund and account pairs it contains, so a
    narrow re-pull (one fund, one account) can't hide the rest of the ledger."""
    frames = sorted(frames, key=lambda f: (f.attrs["pulled"], f["source_file"].iat[0]))
    kept = []
    for i, f in enumerate(frames):
        layout = f["layout"].iat[0]
        for newer in frames[i + 1:]:
            if f.empty:  # already replaced in full
                break
            if newer["layout"].iat[0] != layout:
                continue
            lo, hi = newer["date"].min(), newer["date"].max()
            pairs = set(zip(newer["fund"], newer["account"]))
            covered = pd.Series([p in pairs for p in zip(f["fund"], f["account"])], index=f.index, dtype=bool)
            f = f[~(f["date"].between(lo, hi) & covered)]
        kept.append(f)
    return kept


def _read_all(paths, cfg) -> pd.DataFrame:
    frames = []
    for p in paths:
        f = read_gl_file(p)
        if f is None:
            continue
        f = f[f["date"].notna()]
        if f.empty:
            continue
        f.attrs["pulled"] = pulled_at(p)
        frames.append(f)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    gl = pd.concat(_newest_pull_wins(frames), ignore_index=True)
    if cfg.funds:
        gl = gl[gl["fund"].isin(set(cfg.funds))]
    # The same rows pulled in two files are counted once, but genuinely repeated lines inside one
    # file are kept: number each repeat within its file, then de-duplicate on (row, repeat number).
    gl = gl.assign(amt_c=gl["amount"].round(2))
    full = [c for c in COLUMNS if c not in ("source_file", "amount")] + ["amt_c"]
    gl["_occ"] = gl.groupby(full + ["source_file"], dropna=False).cumcount()
    gl = gl.drop_duplicates(subset=full + ["_occ"]).drop(columns=["amt_c", "_occ"])
    return gl.sort_values(["date", "account"], kind="stable").reset_index(drop=True)


def load_gl(paths, cfg) -> pd.DataFrame:
    """The ledger used for every total.

    The standard export carries one summary row per journal; the wide "GL and Subledger Detail"
    export splits the same journal into its individual invoice lines, and is usually pulled only for
    a few months. Mixing the two double-counts, so when any standard export is present it is the
    ledger and wide rows are used only for supplier detail (load_subledger). A core that only has
    wide exports uses them as the ledger.
    """
    gl = _read_all(paths, cfg)
    if (gl["layout"] == "page").any():
        gl = gl[gl["layout"] == "page"]
    return gl.reset_index(drop=True)


def load_subledger(paths, cfg) -> pd.DataFrame:
    """Invoice-level lines with supplier names, from the wide export only."""
    gl = _read_all(paths, cfg)
    sub = gl[gl["layout"] == "wide"]
    return sub[["fund", "account", "date", "supplier", "line_desc", "amount"]].reset_index(drop=True)


def _match_group(account: str, groups: list) -> str:
    for g in groups:
        if account in g.get("accounts", []) or any(account.startswith(p) for p in g.get("prefixes", [])):
            return g["name"]
    for g in groups:
        if g.get("catch_all"):
            return g["name"]
    return ""


def classify(gl: pd.DataFrame, cfg) -> pd.DataFrame:
    coa = cfg.coa
    campus = tuple(coa.get("campus_charge_prefixes") or ["\0"])
    gl = gl.copy()
    gl["acct_class"] = gl["account"].str[:1]
    gl["fy"] = gl["date"].map(fiscal_year).astype(int) if len(gl) else pd.Series(dtype=int)

    def role(row):
        a, c = row["account"], row["acct_class"]
        if a in coa["carryforward_accounts"]:
            return "carryforward"
        if a in coa["assessment_accounts"]:
            return "assessment"
        if a in coa["contra_accounts"]:
            return "contra"
        if a.startswith(campus):  # recharges paid to other campus units: class 7, but a cost
            return "expense"
        if c in ("4", "7"):
            return "income"
        if c == "5":
            return "expense"
        return "other"

    gl["role"] = gl.apply(role, axis=1) if len(gl) else pd.Series(dtype=str)
    rev, exp = coa["revenue_groups"], coa["expense_groups"]
    gl["group"] = [
        _match_group(a, rev) if r == "income" else _match_group(a, exp) if r == "expense" else ""
        for a, r in zip(gl["account"], gl["role"])
    ]
    return gl


# ---------------------------------------------------------------- payroll by pay cycle
# UCPath journal names carry the pay date and a pay-cycle code after it, e.g. ..._240106B2X_...
# (B = biweekly, hourly staff; M = monthly, salaried).
PAY_CYCLE_RE = re.compile(r"_(\d{6})([BM])[0-9A-Z]{2}_")
CYCLE_LABELS = {"monthly": "Monthly payroll (salaried)", "biweekly": "Biweekly payroll (hourly)",
                "other": "Other payroll journals and adjustments"}


def pay_cycle(journal_name, journal_source="") -> str:
    """'monthly', 'biweekly' or 'other' for one ledger line's journal."""
    source = "" if journal_source is None or (isinstance(journal_source, float) and pd.isna(journal_source)) \
        else str(journal_source)
    if source.strip() and "ucpath" not in source.lower():
        return "other"
    m = PAY_CYCLE_RE.search("" if journal_name is None else str(journal_name))
    return {"B": "biweekly", "M": "monthly"}[m.group(2)] if m else "other"


def payroll_by_cycle(gl: pd.DataFrame, cfg) -> list:
    """Payroll expense per fiscal year and pay cycle, split into wages, benefits and other personnel.

    Every expense line on a personnel account counts. Amounts are net, so credits (vacation usage,
    reversals) reduce the total. This identifies a pay group, not a person: the ledger has no names."""
    if gl is None or not len(gl):
        return []
    pre = tuple(cfg.personnel_prefixes)
    p = gl[(gl["role"] == "expense") & gl["account"].str.startswith(pre)].copy()
    if p.empty:
        return []
    names = [g["name"] for g in cfg.coa["expense_groups"] if g.get("personnel")]
    benefits = {n for n in names if "benefit" in n.lower()}
    wages = {n for n in names if "salar" in n.lower() or "wage" in n.lower()}
    src = p["journal_source"] if "journal_source" in p else [""] * len(p)
    p["cycle"] = [pay_cycle(n, s) for n, s in zip(p["journal_name"], src)]
    p["kind"] = ["benefits" if g in benefits else "wages" if g in wages else "other" for g in p["group"]]
    rows = []
    for fy in sorted(p["fy"].unique()):
        for cycle in CYCLE_LABELS:
            sub = p[(p["fy"] == fy) & (p["cycle"] == cycle)]
            if sub.empty:
                continue
            by = sub.groupby("kind")["amount"].sum()
            rows.append({"fy": int(fy), "cycle": cycle, "label": CYCLE_LABELS[cycle], "lines": int(len(sub)),
                         "wages": float(by.get("wages", 0.0)), "benefits": float(by.get("benefits", 0.0)),
                         "other": float(by.get("other", 0.0)), "total": float(sub["amount"].sum())})
    return rows
