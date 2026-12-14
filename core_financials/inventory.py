"""Find which reports are in a folder, what dates they cover, and what is still needed."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import aggie, coreomics, gl as glmod, ppms
from .io_util import locate, pulled_at

KINDS = {
    "gl_page": (glmod.PAGE_SIG, None),
    "gl_wide": (glmod.WIDE_SIG, None),
    "po_spend": (aggie.PO_SIG, None),
    "pnl_balances": (aggie.PNL_SIG, "Balances"),
    "glide": (aggie.GLIDE_SIG, None),
    "ppms_orders": (ppms.ORDERS_SIG, None),
    "coreomics": (coreomics.SUBMISSIONS_SIG, None),
}
NAMES = {
    "gl_page": "GL Transaction Listing (standard export)",
    "gl_wide": "GL and Subledger Detail (wide export with suppliers)",
    "po_spend": "PO spend report (UCD Comprehensive Spend Report)",
    "pnl_balances": "Department P&L with Balances tab",
    "glide": "GLIDE report",
    "ppms_orders": "PPMS Order details report",
    "coreomics": "CoreOmics submissions export (optional)",
}
ADDS = {
    "gl": "the whole financial dashboard: income and expense, campus assessment, Sankey, per-$1 split, "
          "cost recovery, fund balance, forecast",
    "po_spend": "which companies were paid, for each expense account, supplier concentration, items purchased with sales tax and freight, and the price history of each item",
    "pnl_balances": "the official fund balances table and the bridge chart's beginning balance",
    "glide": "card, travel and freight spending by category, and the vendors the cards were used at",
    "ppms_orders": "every usership figure, the RCCI tables, turnaround, backlog and the unbilled-orders check",
}
DATA_EXT = {".xlsx", ".xls", ".csv"}


def detect(path) -> str | None:
    path = Path(path)
    if path.suffix.lower() not in DATA_EXT or path.name.startswith(("~$", ".")):
        return None
    for kind, (sig, sheet) in KINDS.items():
        try:
            if locate(path, sig, sheet) is not None:
                return kind
        except Exception:
            continue
    return None


def _coverage(path, kind):
    if kind in ("gl_page", "gl_wide"):
        df = glmod.read_gl_file(path)
        dates = df["date"] if df is not None else pd.Series(dtype="datetime64[ns]")
    elif kind == "po_spend":
        df = aggie.read_table(path, aggie.PO_SIG)
        dates = pd.to_datetime(df["PO Creation Date"], errors="coerce", format="mixed")
    elif kind == "glide":
        df = aggie.read_table(path, aggie.GLIDE_SIG)
        dates = pd.to_datetime(df["Accounting Date"], errors="coerce")
    elif kind == "ppms_orders":
        df = ppms.load_orders([path])
        dates = df["ordered"]
    elif kind == "coreomics":
        dates = coreomics.load_submissions([path])["submitted"]
    else:
        return None, None, len(aggie.load_balances(path)), []
    dates = pd.to_datetime(dates, errors="coerce").dropna()
    if dates.empty:
        return None, None, 0, []
    months = sorted({d.strftime("%Y-%m") for d in dates})
    return dates.min().strftime("%Y-%m-%d"), dates.max().strftime("%Y-%m-%d"), int(len(dates)), months


def scan(folder) -> list:
    out = []
    for p in sorted(Path(folder).iterdir()):
        if not p.is_file() or p.suffix.lower() not in DATA_EXT or p.name in ("affiliations.csv", "lab_matches.csv"):
            continue
        kind = detect(p)
        rec = {"path": str(p), "file": p.name, "kind": kind, "start": None, "end": None, "rows": 0, "months": []}
        if kind:
            rec["start"], rec["end"], rec["rows"], rec["months"] = _coverage(p, kind)
        out.append(rec)
    return out


def _label(ym: str) -> str:
    return pd.Period(ym, "M").strftime("%b-%Y")


def _missing_in_newer(old_path, new_path, lo, hi) -> str:
    """Funds, then accounts, that the older pull has in the shared dates and the newer one lacks."""
    a, b = glmod.read_gl_file(old_path), glmod.read_gl_file(new_path)
    if a is None or b is None:
        return ""
    a = a[a["date"].between(pd.Timestamp(lo), pd.Timestamp(hi) + pd.Timedelta(days=1))]
    b = b[b["date"].between(pd.Timestamp(lo), pd.Timestamp(hi) + pd.Timedelta(days=1))]
    funds = sorted(set(a["fund"]) - set(b["fund"]) - {""})
    if funds:
        return "fund " + ", ".join(funds[:5]) + (" and others" if len(funds) > 5 else "")
    accounts = sorted(set(a["account"]) - set(b["account"]) - {""})
    if accounts:
        return f"{len(accounts)} account(s) such as " + ", ".join(accounts[:3])
    return ""


def _gl_overlap_notes(inv) -> list:
    """Two GL pulls covering the same dates: say which one the build uses there."""
    gls = sorted((r for r in inv if r["kind"] in ("gl_page", "gl_wide") and r["start"]),
                 key=lambda r: (pulled_at(r["path"]), r["file"]))
    notes = []
    for i, old in enumerate(gls):
        for new in gls[i + 1:]:
            if new["kind"] != old["kind"]:
                continue
            lo, hi = max(old["start"], new["start"]), min(old["end"], new["end"])
            if lo <= hi:
                notes.append(f"- {old['file']} and {new['file']} overlap from {lo} to {hi}. The build uses "
                             f"the more recently pulled one, {new['file']}, for those dates (only for the "
                             f"funds and accounts it contains). If that's not the one you want, move the "
                             f"other out of this folder.")
                missing = _missing_in_newer(old["path"], new["path"], lo, hi)
                if missing:
                    notes.append(f"  - {new['file']} looks filtered: in those dates it has no lines for "
                                 f"{missing}, which {old['file']} has. Those lines are still counted from "
                                 f"{old['file']}, but re-pull with every fund and account to be sure.")
    return (["## GL pulls that overlap", ""] + notes + [""]) if notes else []


def _ppms_overlap_notes(inv) -> list:
    """Two PPMS exports covering the same order dates: say which one the build uses there."""
    notes = []
    for old, new, lo, hi, replaced in ppms.overlapping_exports([r["path"] for r in inv if r["kind"] == "ppms_orders"]):
        a, b = Path(old).name, Path(new).name
        if replaced:
            notes.append(f"- {a} and {b} overlap from {lo:%Y-%m-%d} to {hi:%Y-%m-%d}. For the dates {b} covers, "
                         f"the build uses only {b}, the newer export, so orders removed from PPMS since {a} "
                         f"stay out. If that's not the one you want, move the other out of this folder.")
        else:
            notes.append(f"- {a} and {b} overlap from {lo:%Y-%m-%d} to {hi:%Y-%m-%d}. {b} looks filtered: it "
                         f"lacks many of the orders {a} has in its dates, so both are used. Orders removed "
                         f"from PPMS since {a} will still be counted; re-export the full report to be sure.")
    return (["## PPMS exports that overlap", ""] + notes + [""]) if notes else []


def reports_needed_md(inv, cfg) -> str:
    kinds = {r["kind"] for r in inv if r["kind"]}
    dept = cfg.financial_department or "<your Financial Department code>"
    funds = ", ".join(cfg.funds) or "<your funds>"
    lines = [f"# Reports still needed — {cfg.core_name}", ""]
    lines += ["## What is in the folder", "", "| File | Report | Covers | Rows |", "|---|---|---|---|"]
    for r in inv:
        name = NAMES.get(r["kind"], "not recognised")
        cover = f"{r['start']} → {r['end']}" if r["start"] else "—"
        lines.append(f"| {r['file']} | {name} | {cover} | {r['rows']} |")
    lines.append("")
    lines += _gl_overlap_notes(inv)
    lines += _ppms_overlap_notes(inv)
    todo = []
    has_gl = bool(kinds & {"gl_page", "gl_wide"})
    if not has_gl:
        todo.append(("GL Transaction Listing", ADDS["gl"]))
    for k in ["po_spend", "pnl_balances", "glide", "ppms_orders"]:
        if k not in kinds:
            todo.append((NAMES[k], ADDS[k]))
    gaps = []
    if has_gl:
        gl_kind = "gl_page" if "gl_page" in kinds else "gl_wide"
        months = sorted({m for r in inv if r["kind"] == gl_kind for m in r["months"]})
        if months:
            full = pd.period_range(months[0], months[-1], freq="M").strftime("%Y-%m")
            missing = [m for m in full if m not in set(months)]
            if missing:
                gaps.append("GL Transaction Listing is missing these months: "
                            + ", ".join(_label(m) for m in missing) + ". Pull them so totals are complete.")
        gl_end = max(pd.Timestamp(r["end"]) for r in inv if r["kind"] in ("gl_page", "gl_wide") and r["end"])
        for r in inv:
            if r["kind"] == "po_spend" and r["end"] and (gl_end - pd.Timestamp(r["end"])).days > 60:
                gaps.append(f"PO spend report ends {r['end']} but the ledger runs to {gl_end:%Y-%m-%d}: "
                            "re-run it through today so supplier detail covers the same period.")
    lines.append("## Still needed")
    lines.append("")
    if not todo and not gaps:
        lines.append("All six report types are present and their dates line up. Nothing else to pull.")
    else:
        if not todo:
            lines.append("All six report types are present.")
        for name, adds in todo:
            lines.append(f"- **{name}** — adds {adds}.")
        for g in gaps:
            lines.append(f"- {g}")
        lines += ["", "## Request you can send to your finance staff", "",
                  f"> For **Financial Department {dept}**, funds **{funds}**, could you please export:"]
        for name, _ in todo:
            lines.append(f"> - the {name}")
        for g in gaps:
            lines.append(f"> - {g}")
        lines.append("> as Excel files? Thank you.")
    lines += ["", "Step-by-step instructions for each report are in `reference/pulling-reports.md`."]
    return "\n".join(lines) + "\n"
