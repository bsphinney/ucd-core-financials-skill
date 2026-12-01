"""CoreOmics submissions lined up with PPMS orders: which submissions have an order behind them.

CoreOmics (the sample-submission system) and PPMS (the billing system) share no ID, so a submission is
tied to a PPMS lab by the PI's name and to an order by date. Every link is a lead to check, not proof:
the user confirms lab matches in lab_matches.csv, next to core-config.yaml. Submitter and PI emails and
phone numbers are never read. Output contains lab and person names: internal.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from .fiscal import complete_fys, fiscal_year
from .io_util import read_table
from .ppms import group_key

SUBMISSIONS_SIG = {"Internal ID", "PI Last Name", "PI First Name", "Institute"}
DATE_COLS = ("Submitted", "Created")  # CoreOmics renamed the column during 2026
COLUMNS = ["id", "type", "submitted", "pi", "institute", "submitter", "samples", "s10", "organism", "status"]
MATCH_COLS = ["pi", "institute", "ppms_group", "confidence", "reason", "confirmed"]
FOUND, SHARED, NO_ORDER, NO_LAB = "Order found", "Shares an order", "No order found", "Lab not in PPMS"
UNSURE = "Lab match to confirm"  # a low-confidence guess: shown, but no order is tied to it until confirmed
BEFORE, AFTER = 30, 90  # days before and after a submission in which the lab's order counts as its order


def _txt(df, name):
    s = df[name] if name in df.columns else pd.Series("", index=df.index)
    return s.fillna("").astype(str).str.strip()


def _person(last, first) -> str:
    return f"{last}, {first}".strip(", ") if last else first


def load_submissions(paths) -> pd.DataFrame:
    """Submissions with a submission date, one row each (the newest export wins). Rows without a date are
    records imported from older systems and are left out."""
    frames = []
    for p in paths:
        df = read_table(p, SUBMISSIONS_SIG)
        if df is None:
            continue
        col = next((c for c in DATE_COLS if c in df.columns), None)
        if col is None:
            continue
        when = pd.to_datetime(df[col], errors="coerce", format="mixed", utc=True).dt.tz_localize(None)
        frames.append(pd.DataFrame({
            "id": _txt(df, "Internal ID"), "type": _txt(df, "Type"), "submitted": when,
            "pi": [_person(l, f) for l, f in zip(_txt(df, "PI Last Name"), _txt(df, "PI First Name"))],
            "institute": _txt(df, "Institute"),
            "submitter": [_person(l, f) for l, f in zip(_txt(df, "Last Name"), _txt(df, "First Name"))],
            "samples": pd.to_numeric(df["samples"] if "samples" in df.columns else None, errors="coerce"),
            "s10": _txt(df, "nih_s10_user"), "organism": _txt(df, "organism"), "status": _txt(df, "Status"),
        }))
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    frames.sort(key=lambda f: f["submitted"].max())
    s = pd.concat(frames, ignore_index=True)
    s = s[s["submitted"].notna() & (s["id"] != "")].drop_duplicates("id", keep="last")
    return s.sort_values(["submitted", "id"])[COLUMNS].reset_index(drop=True)


# ---------- which PPMS lab is this PI? ----------

def _tokens(name) -> list:
    t = "".join(c for c in unicodedata.normalize("NFKD", str(name)) if not unicodedata.combining(c))
    return re.findall(r"[a-z]+", t.casefold())


def _alike(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _firsts(a: list, b: list) -> str:
    """How two given names (as word lists) agree: exact, prefix, initial, missing, similar or ''."""
    if not a or not b:
        return "missing"
    if a[0] == b[0] and len(a[0]) > 1:
        return "exact"
    full = [(x, y) for x in a for y in b if len(x) > 1 and len(y) > 1]
    if any(x.startswith(y) or y.startswith(x) for x, y in full):       # J. Kent / Kent, Pamela / Pam
        return "prefix"
    if any(x[0] == y[0] for x in a for y in b if len(x) == 1 or len(y) == 1):
        return "initial"
    x, y = a[0], b[0]
    if len(x) > 1 and len(y) > 1 and x[0] == y[0] and _alike(x, y) >= (0.7 if x[:3] == y[:3] else 0.85):   # Angela / Angie
        return "similar"
    return ""


def _surnames(a: str, b: str) -> str:
    """'same', 'near' (one is part of the other, or a letter or two apart) or ''."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return ""
    if "".join(ta) == "".join(tb):
        return "same"
    if set(ta) <= set(tb) or set(tb) <= set(ta):                         # half of a double surname
        return "near"
    x, y = "".join(ta), "".join(tb)
    return "near" if min(len(x), len(y)) >= 5 and _alike(x, y) >= 0.85 else ""


def _readings(group: str) -> list:
    """The (surname, given-name words) a PPMS group name can mean. Without a comma, either order."""
    name = re.sub(r"\(.*?\)", "", str(group)).strip()
    if "," in name:
        last, first = name.split(",", 1)
        return [(last, _tokens(first))]
    parts = name.split()
    if len(parts) < 2:
        return [(name, [])]
    return [(parts[-1], _tokens(" ".join(parts[:-1]))), (parts[0], _tokens(" ".join(parts[1:])))]


# rank: (confidence, reason). A higher rank wins; two labs at the top rank is no match.
RANKS = {6: ("high", "surname and first name match"), 5: ("high", "surname matches; first names agree"),
         4: ("medium", "surname and first initial match"),
         3: ("medium", "first and last name are the other way round in CoreOmics"),
         2: ("low", "surname matches; a first name is missing on one side"),
         1: ("low", "similar spelling: check it is the same person")}


def _rank(last: str, first: list, group: str) -> int:
    best = 0
    for gl, gf in _readings(group):
        sur, giv = _surnames(last, gl), _firsts(first, gf)
        if sur == "same":
            r = {"exact": 6, "prefix": 5, "initial": 4, "missing": 2, "similar": 1}.get(giv, 0)
        elif sur == "near":
            r = 1 if giv in ("exact", "prefix") else 0
        else:
            r = 0
        if not r and "," in str(group) and first and gf:                 # 'Chidi, Okafor' for Okafor, Chidi
            if _surnames(" ".join(first), gl) == "same" and _firsts(_tokens(last), gf) in ("exact", "prefix"):
                r = 3
        best = max(best, r)
    return best


def guess_lab(pi: str, groups, institute: str = "") -> tuple[str, str, str]:
    """(PPMS group, confidence, reason) for a CoreOmics PI 'Last, First'; ('', 'none', why) when unsure."""
    last, first = (pi.split(",", 1) + [""])[:2]
    best, rank = [], 0
    for g in groups if _tokens(last) else []:
        r = _rank(last, _tokens(first), g)
        if r > rank:
            best, rank = [g], r
        elif r == rank and r:
            best.append(g)
    if not best:
        return "", "none", "no PPMS lab with this PI's name"
    if len(best) > 1:
        inst = set(_tokens(institute))
        named = [g for g in best if {w for n in re.findall(r"\((.*?)\)", g) for w in _tokens(n) if len(w) > 2} & inst]
        if len(named) == 1:
            return named[0], "medium", "several PPMS labs fit; the institute matches this one"
        return "", "none", "several PPMS labs fit: " + "; ".join(best)
    return best[0], *RANKS[rank]


def _via_submitter(submitters, groups) -> tuple[str, str, str]:
    """A PI with no lab of their own in PPMS, whose submitter has one: a lead, at low confidence."""
    found = {}
    for who in submitters:
        g, conf, _ = guess_lab(who, groups)
        if g and conf == "high":
            found[g] = who
    if len(found) == 1:
        g, who = next(iter(found.items()))
        return g, "low", f"no lab with the PI's name; the submitter {who} has this one"
    return "", "none", "no PPMS lab with this PI's name"


def build_or_update_matches(subs: pd.DataFrame, orders: pd.DataFrame, path) -> pd.DataFrame:
    """lab_matches.csv: one row per CoreOmics PI. Rows the user confirmed (confirmed = Y) are kept as they
    are; every other row is guessed again, so a lab that has since appeared in PPMS is picked up."""
    path = Path(path)
    old = pd.read_csv(path, dtype=str, keep_default_na=False) if path.exists() else pd.DataFrame(columns=MATCH_COLS)
    for c in MATCH_COLS:
        if c not in old.columns:
            old[c] = ""
    kept = {r["pi"].casefold(): r for r in old[MATCH_COLS].to_dict("records") if r["confirmed"].strip().upper() == "Y"}
    groups = sorted(set(orders["group"]))
    rows = []
    for pi, sub in subs.groupby("pi"):
        if pi.casefold() in kept:
            rows.append(kept[pi.casefold()])
            continue
        inst = sub["institute"].mode().iat[0] if len(sub) else ""
        g, conf, why = guess_lab(pi, groups, inst)
        if not g and not why.startswith("several"):
            g, conf, why = _via_submitter(sorted(set(sub["submitter"]) - {pi, ""}), groups)
        rows.append({"pi": pi, "institute": inst, "ppms_group": g,
                     "confidence": conf, "reason": why, "confirmed": "N"})
    df = pd.DataFrame(rows, columns=MATCH_COLS)
    df.to_csv(path, index=False, encoding="utf-8")
    return df


# ---------- which order goes with this submission? ----------

def link_orders(subs: pd.DataFrame, orders: pd.DataFrame, matches: pd.DataFrame, before: int = BEFORE,
                after: int = AFTER) -> pd.DataFrame:
    """Each submission with one of its lab's orders placed from `before` days before to `after` days after
    it. An order goes to one submission only, the closest in time; a submission left with only orders
    already given to others is marked SHARED, so a lab that orders often can't hide unbilled submissions."""
    lab = {r["pi"].casefold(): (r["ppms_group"], r["confidence"],
                                r["confidence"] != "low" or str(r.get("confirmed", "")).strip().upper() == "Y")
           for r in matches.to_dict("records")}
    first = orders.groupby(["group_key", "order"], as_index=False).agg(when=("ordered", "min"), total=("price", "sum"))
    by_lab = {k: g for k, g in first.groupby("group_key")}
    recs, pairs = [], []  # pairs: (|days|, days, submission index, order row)
    for i, r in enumerate(subs.to_dict("records")):
        group, conf, sure = lab.get(r["pi"].casefold(), ("", "none", False))
        o = by_lab.get(group_key(group)) if group and sure else None
        recs.append({**r, "ppms_group": group, "match_confidence": conf if group else "none",
                     "finding": UNSURE if group and not sure else NO_LAB if o is None else NO_ORDER, "order": "", "order_date": pd.NaT,
                     "days_to_order": pd.NA, "order_price": float("nan")})
        if o is not None:
            days = (o["when"].dt.normalize() - r["submitted"].normalize()).dt.days
            for j in days[(days >= -before) & (days <= after)].index:
                pairs.append((abs(int(days[j])), int(days[j]), i, o.loc[j]))
    taken = set()
    for _, days, i, o in sorted(pairs, key=lambda t: t[:3]):       # closest pairs first
        rec, key = recs[i], (o["group_key"], o["order"])
        if rec["finding"] == FOUND or (key in taken and rec["finding"] == SHARED):
            continue
        rec.update(finding=SHARED if key in taken else FOUND, order=o["order"], order_date=o["when"],
                   days_to_order=days, order_price=float(o["total"]))
        taken.add(key)
    df = pd.DataFrame(recs, columns=COLUMNS + ["ppms_group", "match_confidence", "finding", "order", "order_date",
                                               "days_to_order", "order_price"])
    df["days_to_order"] = df["days_to_order"].astype("Int64")
    return df


# ---------- cost and revenue per sample ----------

PER_SAMPLE_COLS = ["fy", "submissions", "samples", "revenue", "other_revenue", "expenses", "cost_share",
                   "sample_expenses", "revenue_per_sample", "cost_per_sample"]


def per_sample(subs: pd.DataFrame, orders: pd.DataFrame, gl: pd.DataFrame, settings: dict | None) -> pd.DataFrame:
    """One row per fiscal year complete in both the ledger and the submissions. Revenue is PPMS revenue from
    every service except `other_services` (work that never comes through CoreOmics). The ledger does not
    split expenses by service, so submitted-sample work is given `cost_share` of them: the set share, or
    its share of PPMS revenue that year."""
    settings = settings or {}
    other = [str(x).casefold() for x in settings.get("other_services") or [] if str(x).strip()]
    fys = sorted(set(complete_fys(gl["date"])) & set(complete_fys(subs["submitted"])))
    rev = orders[orders["is_revenue"]]
    is_other = rev["service"].fillna("").str.casefold().map(lambda s: any(x in s for x in other))
    rev_fy, sub_fy, gl_fy = rev["ordered"].map(fiscal_year), subs["submitted"].map(fiscal_year), gl["date"].map(fiscal_year)
    rows = []
    for fy in fys:
        mine = float(rev.loc[(rev_fy == fy) & ~is_other, "price"].sum())
        others = float(rev.loc[(rev_fy == fy) & is_other, "price"].sum())
        s = subs[sub_fy == fy]
        n = float(s["samples"].sum())
        exp = float(gl.loc[(gl_fy == fy) & (gl["role"] == "expense"), "amount"].sum())
        share = settings.get("cost_share")
        if share is None:
            share = mine / (mine + others) if mine + others else 1.0
        rows.append({"fy": fy, "submissions": len(s), "samples": n, "revenue": mine, "other_revenue": others,
                     "expenses": exp, "cost_share": float(share), "sample_expenses": exp * share,
                     "revenue_per_sample": mine / n if n else float("nan"),
                     "cost_per_sample": exp * share / n if n else float("nan")})
    return pd.DataFrame(rows, columns=PER_SAMPLE_COLS)


PER_SAMPLE_HEADS = {"fy": "Fiscal year", "submissions": "Submissions", "samples": "Samples submitted",
                    "revenue": "PPMS revenue, submitted-sample services", "other_revenue": "PPMS revenue, other services",
                    "expenses": "All expenses (ledger)", "cost_share": "Share of expenses given to submitted samples",
                    "sample_expenses": "Expenses for submitted samples", "revenue_per_sample": "Revenue per sample",
                    "cost_per_sample": "Cost per sample"}


# ---------- output ----------

HEADS = {"id": "Submission", "submitted": "Submitted", "pi": "PI (CoreOmics)", "institute": "Institute",
         "submitter": "Submitter", "samples": "Samples", "s10": "NIH S10 user", "organism": "Organism",
         "ppms_group": "PPMS lab", "match_confidence": "Lab match", "finding": "Finding", "order": "PPMS order",
         "order_date": "Order date", "days_to_order": "Days from submission to order", "order_price": "Order total"}


def write_workbook(linked: pd.DataFrame, matches: pd.DataFrame, path, before: int = BEFORE, after: int = AFTER,
                   per: pd.DataFrame | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t = linked.copy()
    t["submitted"] = t["submitted"].dt.strftime("%Y-%m-%d")
    t["order_date"] = t["order_date"].dt.strftime("%Y-%m-%d").fillna("")
    t = t[list(HEADS)].rename(columns=HEADS).sort_values("Submitted", ascending=False)
    n = linked["finding"].value_counts()
    about = pd.DataFrame({"": [
        "CoreOmics submissions lined up with PPMS orders. The two systems share no ID: a submission is tied to "
        "a PPMS lab by the PI's name, and to that lab's nearest order placed from "
        f"{before} days before to {after} days after the submission.",
        f"{len(linked)} submissions: {n.get(FOUND, 0)} with an order of their own, {n.get(SHARED, 0)} sharing "
        f"an order, {n.get(NO_ORDER, 0)} with none in that window, {n.get(NO_LAB, 0)} whose PI matched no PPMS lab, "
        f"{n.get(UNSURE, 0)} whose lab match is a weak guess.",
        f"'{UNSURE}': the PPMS lab shown is a low-confidence guess, so no order was looked for. In "
        "lab_matches.csv set confirmed to Y if the lab is right (or correct ppms_group first), and build again.",
        f"An order is given to one submission, the closest in time. '{SHARED}': the only orders near this "
        "submission were already given to other submissions from the lab. One order can properly cover "
        "several submissions, so check the order's lines against the samples submitted.",
        f"'{NO_ORDER}' is a lead to check, not proof of unbilled work: the order may have been placed late, "
        "under another lab or person, or the samples may never have arrived.",
        f"'{NO_LAB}': the PI's name matched no PPMS lab, or several. Fill in ppms_group in lab_matches.csv "
        "(next to core-config.yaml), set confirmed to Y, and build again.",
        "Lab matches: 'high' = surname and first name; 'medium' = an initial, swapped names or the institute "
        "decided; 'low' = surname only, a similar spelling, or the submitter's own lab. The Why column says "
        "which. High and medium matches are used straight away, so check the medium ones; a low match is "
        "used only once confirmed. Confirmed rows are never changed by a build.",
        "Per sample (only when a fiscal year is complete in both the ledger and CoreOmics): PPMS revenue and "
        "ledger expenses divided by samples submitted. Services named in submissions: other_services in "
        "core-config.yaml are left out of the revenue. The ledger does not split expenses by service, so "
        "submitted-sample work is given a share of them: cost_share if set, otherwise its share of PPMS revenue. "
        "PPMS revenue is by order date and samples by submission date, so treat these as yearly averages.",
        "Contains lab and person names and order totals: keep inside the core.",
        f"Built {date.today():%Y-%m-%d}."]})
    names = {"pi": "PI (CoreOmics)", "institute": "Institute", "ppms_group": "PPMS lab", "confidence": "Lab match",
             "reason": "Why", "confirmed": "Confirmed"}
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        t[t["Finding"] == NO_ORDER].to_excel(xw, sheet_name=NO_ORDER, index=False)
        t[t["Finding"] == SHARED].to_excel(xw, sheet_name=SHARED, index=False)
        t[t["Finding"] == NO_LAB].to_excel(xw, sheet_name=NO_LAB, index=False)
        t[t["Finding"] == UNSURE].to_excel(xw, sheet_name=UNSURE, index=False)
        t.to_excel(xw, sheet_name="All submissions", index=False)
        if per is not None and len(per):
            per.round(4).rename(columns=PER_SAMPLE_HEADS).to_excel(xw, sheet_name="Per sample", index=False)
        matches.rename(columns=names).to_excel(xw, sheet_name="Lab matches", index=False)
        about.to_excel(xw, sheet_name="About", index=False, header=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 60)
    return path
