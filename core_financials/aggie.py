"""Other Aggie Enterprise exports: PO spend report, Department P&L (Balances), GLIDE."""
from __future__ import annotations

import re

import pandas as pd

from .fiscal import fiscal_year
from .io_util import norm_code, read_table

PO_SIG = {"Supplier Name", "Charge Account", "PO Line Distribution Amount", "PO Creation Date"}
GLIDE_SIG = {"Report Type", "GL Natural Account Name", "Debit Amount", "Credit Amount", "Accounting Date"}
PNL_SIG = {"Fund", "Project Description"}


def _code(v) -> str:
    """'522400 - Lab Supplies' -> '522400'."""
    s = norm_code(v)
    m = re.match(r"^\s*([0-9A-Za-z]+)\s*-", s)
    return m.group(1) if m else s


# ---------------------------------------------------------------- PO spend report
PO_COLUMNS = ["po", "status", "created", "supplier", "item", "catalog", "category", "qty", "uom", "unit_price",
              "tax", "line_amount", "line_no", "dist_no", "amount", "fund", "account", "requester"]


def _text(df, col) -> pd.Series:
    if col not in df:
        return pd.Series("", index=df.index)
    return df[col].map(norm_code)


def _number(df, col) -> pd.Series:
    if col not in df:
        return pd.Series(float("nan"), index=df.index)
    return pd.to_numeric(df[col], errors="coerce")


def load_po(paths, cfg) -> pd.DataFrame:
    """One row per order-line distribution. `amount` is the distribution amount (what the older
    supplier tables sum); the purchase tables use `line_total`, `status`, `unit_price` and `catalog`."""
    frames = []
    for p in paths:
        df = read_table(p, PO_SIG)
        if df is None:
            continue
        catalog = _text(df, "Supplier Item Number")
        catalog = catalog.where(catalog != "", _text(df, "Item Number"))
        out = pd.DataFrame({
            "po": _text(df, "Purchase Order"),
            "status": _text(df, "PO Status").str.upper(),
            "supplier": df["Supplier Name"].fillna("").astype(str).str.strip(),
            "item": df.get("Item Description", pd.Series("", index=df.index)).fillna("").astype(str),
            "catalog": catalog,
            "category": _text(df, "Purchase Category"),
            "qty": _number(df, "Item Qty"),
            "uom": _text(df, "Item UoM"),
            "unit_price": _number(df, "Item Unit Price"),
            "tax": _number(df, "Tax Amount"),
            "line_amount": _number(df, "PO Line Amount"),
            "line_no": _text(df, "PO Line Number"),
            "dist_no": _text(df, "PO Line Distribution Number"),
            "account": df["Charge Account"].map(_code),
            "fund": df["Charge Fund"].map(_code) if "Charge Fund" in df else "",
            "amount": pd.to_numeric(df["PO Line Distribution Amount"], errors="coerce").fillna(0.0),
            "requester": _text(df, "Requester"),
            "created": pd.to_datetime(df["PO Creation Date"], errors="coerce", format="mixed"),
        })
        # A line in two pulls counts once; identical lines inside one pull are separate purchases, all kept.
        out["_occ"] = out.groupby(list(out.columns), dropna=False).cumcount()
        frames.append(out)
    if not frames:
        return pd.DataFrame(columns=PO_COLUMNS + ["fy", "line_total"])
    po = pd.concat(frames, ignore_index=True).drop_duplicates().drop(columns="_occ")
    po = po[po["created"].notna() & (po["account"] != "")]
    if cfg.funds:
        po = po[po["fund"].isin(set(cfg.funds))]
    po["fy"] = po["created"].map(fiscal_year).astype(int)
    # Distribution amount when the export has one, else the whole line's amount.
    dist = pd.to_numeric(po["amount"], errors="coerce")
    po["line_total"] = dist.where(dist.notna() & (dist != 0), po["line_amount"]).fillna(0.0)
    return po.reset_index(drop=True)


FREIGHT_RE = re.compile(r"freight|shipping|handling", re.I)
# A price change this large is more likely a different pack size or unit than a real price move.
PRICE_JUMP_UP, PRICE_JUMP_DOWN = 100.0, -50.0   # percent
CHECK_PACK = "check unit or pack size"


def _is_freight(po) -> pd.Series:
    return po["item"].str.contains(FREIGHT_RE) | po["category"].str.contains(FREIGHT_RE)


def _repeat_of_line(p) -> pd.Series:
    """True for the second and later distributions of one order line (needs a PO and line number)."""
    return p.duplicated(["po", "line_no"], keep="first") & (p["po"] != "") & (p["line_no"] != "")


def _live(po) -> pd.DataFrame:
    """Order lines that count: everything except canceled purchase orders."""
    return po[po["status"] != "CANCELED"]


def purchases_summary(po) -> list:
    """Per fiscal year: order lines, goods, sales tax, freight and shipping, total.

    The line amount in the export includes its tax, so total = goods + tax + freight, where
    freight is a freight line's amount without its tax, and goods is every other line without its tax.
    Tax is counted once per order line even when the line has several distributions."""
    if po is None or not len(po):
        return []
    p = _live(po).copy()
    first = ~_repeat_of_line(p)
    p["tax_c"] = p["tax"].fillna(0.0).where(first, 0.0)
    p["net"] = p["line_total"] - p["tax_c"]
    p["freight"] = _is_freight(p)
    rows = []
    for fy, sub in p.groupby("fy"):
        freight = float(sub.loc[sub["freight"], "net"].sum())
        goods = float(sub.loc[~sub["freight"], "net"].sum())
        tax = float(sub["tax_c"].sum())
        rows.append({"fy": int(fy), "lines": int(len(sub)), "goods": goods, "tax": tax,
                     "tax_pct_of_goods": (tax / goods) if goods else None, "freight": freight,
                     "total": float(sub["line_total"].sum())})
    return rows


def price_history(po) -> list:
    """Per item and supplier: how often it was ordered and how its unit price moved.

    Items are grouped by catalog number when the export has one, else by item description
    (ignoring case), always together with the supplier. Freight lines, canceled orders and lines
    with no unit price are skipped. A change of more than +100% or less than -50% is flagged, not
    hidden: a different pack size looks the same as a price change."""
    if po is None or not len(po):
        return []
    p = _live(po)
    p = p[~_is_freight(p) & p["unit_price"].notna() & (p["unit_price"] > 0)]
    p = p[~_repeat_of_line(p)]
    if p.empty:
        return []
    p = p.assign(_key=[c if c else " ".join(i.lower().split()) for c, i in zip(p["catalog"], p["item"])],
                 _sup=p["supplier"].str.lower())
    p = p[p["_key"] != ""].sort_values(["created", "po", "line_no"], kind="stable")
    out = []
    for (_, _), sub in p.groupby(["_key", "_sup"], sort=False):
        first, last = float(sub["unit_price"].iloc[0]), float(sub["unit_price"].iloc[-1])
        change = (last / first - 1.0) * 100.0
        flag = CHECK_PACK if (change > PRICE_JUMP_UP or change < PRICE_JUMP_DOWN) else ""
        out.append({"item": sub["item"].iloc[-1], "catalog": sub["catalog"].iloc[-1], "supplier": sub["supplier"].iloc[-1],
                    "uom": sub["uom"].iloc[-1], "times_ordered": int(len(sub)),
                    "total_qty": float(sub["qty"].fillna(0).sum()), "first_price": first, "latest_price": last,
                    "pct_change": change, "lowest": float(sub["unit_price"].min()),
                    "highest": float(sub["unit_price"].max()),
                    "last_ordered": sub["created"].iloc[-1].strftime("%Y-%m-%d"), "flag": flag})
    return sorted(out, key=lambda r: (-r["times_ordered"], r["item"].lower()))


def purchase_lines(po, cfg) -> pd.DataFrame:
    """Every counted order line as a flat table for the agent files (no requester names)."""
    from .purchase_review import categorize
    p = _live(po)
    p = p.assign(core_category=categorize(p, cfg))
    p = p.assign(freight=_is_freight(p), created=p["created"].dt.strftime("%Y-%m-%d"))
    cols = ["fy", "created", "po", "status", "supplier", "item", "catalog", "core_category", "category", "qty", "uom", "unit_price",
            "tax", "line_total", "freight", "fund", "account"]
    return p[cols].sort_values(["created", "po", "item"], kind="stable").reset_index(drop=True)


def suppliers_by_account(po) -> dict:
    out: dict = {}
    for (acct, fy), sub in po.groupby(["account", "fy"]):
        s = sub.groupby("supplier")["amount"].sum().sort_values(ascending=False)
        out.setdefault(acct, {})[int(fy)] = [{"supplier": k, "amount": float(v)} for k, v in s.items()]
    return out


def supplier_concentration(po, cfg, n: int = 10) -> dict:
    nonpers = po[~po["account"].str.startswith(tuple(cfg.personnel_prefixes))]
    s = nonpers.groupby("supplier")["amount"].sum().sort_values(ascending=False)
    total = float(s.sum())
    if total <= 0:
        return {"top": [], "top_n_share": None, "n_suppliers": 0}
    top = [{"supplier": k, "share": float(v) / total} for k, v in s.head(n).items()]
    return {"top": top, "top_n_share": sum(t["share"] for t in top), "n_suppliers": int(len(s))}


def po_vs_gl(po, gl) -> list:
    posted = gl[gl["role"] == "expense"].groupby("account")["amount"].sum()
    committed = po.groupby("account")["amount"].sum()
    return [{"account": a, "po_committed": float(committed[a]), "gl_posted": float(posted[a])}
            for a in sorted(set(committed.index) & set(posted.index))]


# ---------------------------------------------------------------- Department P&L, Balances sheet
def _find(cols, prefix):
    for c in cols:
        if str(c).startswith(prefix):
            return c
    return None


def _num(v) -> float:
    """A cell as a number; blank or text counts as 0."""
    n = pd.to_numeric(v, errors="coerce")
    return 0.0 if pd.isna(n) else float(n)


def load_balances(path) -> list:
    df = read_table(path, PNL_SIG, sheet="Balances")
    if df is None:
        return []
    cols = {k: _find(df.columns, p) for k, p in
            [("beginning", "Sum of 3"), ("revenue", "Sum of 4"), ("expense", "Sum of 5"), ("ending", "Sum of Ending")]}
    if None in cols.values():
        return []
    dept = df.columns[0]
    df = df[~df[dept].astype(str).str.strip().str.lower().eq("grand total")].copy()
    df["Fund"] = df["Fund"].ffill().map(norm_code)
    rows = []
    for r in df.itertuples(index=False):
        rec = dict(zip(df.columns, r))
        rows.append({"fund": rec["Fund"], "project": str(rec.get("Project Description") or "").strip(),
                     **{k: _num(rec[c]) for k, c in cols.items()}})
    return rows


def balances_total(rows) -> dict:
    keys = ["beginning", "revenue", "expense", "ending"]
    return {k: float(sum(r[k] for r in rows)) for k in keys}


# ---------------------------------------------------------------- GLIDE (card / travel / freight)
GLIDE_MERCHANT_COL = "udfString4"   # merchant, on Concur card and expense-report lines
NO_MERCHANT = "(no merchant listed)"


def _glide_expense_files(paths):
    """Yield the GL Expense rows of each GLIDE file, leaving out lines already seen in an earlier file."""
    seen = []
    for p in paths:
        df = read_table(p, GLIDE_SIG)
        if df is None:
            continue
        df = df[df["Report Type"].astype(str).str.strip() == "GL Expense"]
        # The same lines pulled in two files count once; repeated lines inside one file are kept.
        # The key uses no person-name columns.
        key = [c for c in ["Journal Source", "Accounting Date", "GL Fund", "GL Natural Account",
                           "GL Natural Account Name", "Debit Amount", "Credit Amount"] if c in df.columns]
        k = df[key].apply(lambda r: "|".join("" if pd.isna(v) else str(v) for v in r), axis=1)
        k = k + "#" + k.groupby(k).cumcount().astype(str)
        df = df[~k.isin(set().union(*seen))] if seen else df
        seen.append(set(k))
        yield df


def _glide_amount(df) -> pd.Series:
    return pd.to_numeric(df["Debit Amount"], errors="coerce").fillna(0.0) \
        - pd.to_numeric(df["Credit Amount"], errors="coerce").fillna(0.0)


def load_glide(paths) -> pd.DataFrame:
    """Only category, fiscal year and amount are kept; person-name columns are never read into the result."""
    frames = []
    for df in _glide_expense_files(paths):
        dates = pd.to_datetime(df["Accounting Date"], errors="coerce")
        frames.append(pd.DataFrame({
            "category": df["GL Natural Account Name"].fillna("Uncategorised").astype(str).str.strip(),
            "fy": dates.map(lambda d: fiscal_year(d) if pd.notna(d) else None),
            "amount": _glide_amount(df).astype(float),
        }).dropna(subset=["fy"]))
    if not frames:
        return pd.DataFrame(columns=["category", "fy", "amount"])
    g = pd.concat(frames, ignore_index=True)
    g["fy"] = g["fy"].astype(int)
    return g


def glide_by_category(glide) -> list:
    out = []
    for cat, sub in glide.groupby("category"):
        out.append({"category": cat, "amount": float(sub["amount"].sum()),
                    "by_fy": {int(k): float(v) for k, v in sub.groupby("fy")["amount"].sum().items()}})
    return sorted(out, key=lambda r: -r["amount"])


_KEEP_UPPER = {"LLC", "LLP", "USA", "UPS", "DHL", "UCD", "UC", "VWR"}


def clean_vendor(name) -> str:
    """A card merchant as people would write it: no leading reference number, no payment-processor
    prefix, one space between words, and Title Case when the export shouts in capitals."""
    s = "" if name is None or (isinstance(name, float) and pd.isna(name)) else str(name)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^\d{8,}[\s\-_:]*", "", s)
    s = re.sub(r"^(?:SQ|TST|PAYPAL|PP)\s*\*\s*", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -*")
    if s and s == s.upper() and re.search(r"[A-Z]", s):
        s = re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)?", lambda m: m.group(0) if m.group(0) in _KEEP_UPPER
                   else m.group(0).capitalize(), s)
        s = re.sub(r"\.Com\b", ".com", s)
    return s


def load_glide_vendors(paths) -> pd.DataFrame:
    """Card merchants from the Concur lines of the GLIDE report: vendor, date, fiscal year, amount.
    Only the merchant column is read; the cardholder column (udfString1) never is. A Concur line with
    no merchant is kept under NO_MERCHANT so the table still adds up to the Concur total."""
    frames = []
    for df in _glide_expense_files(paths):
        if "Journal Source" not in df:
            continue
        df = df[df["Journal Source"].fillna("").astype(str).str.contains("concur", case=False)]
        dates = pd.to_datetime(df["Accounting Date"], errors="coerce")
        merchant = df[GLIDE_MERCHANT_COL] if GLIDE_MERCHANT_COL in df else pd.Series("", index=df.index)
        frames.append(pd.DataFrame({
            "vendor": merchant.map(clean_vendor).replace("", NO_MERCHANT),
            "date": dates, "debit": pd.to_numeric(df["Debit Amount"], errors="coerce").fillna(0.0) > 0,
            "amount": _glide_amount(df).astype(float),
        }).dropna(subset=["date"]))
    if not frames:
        return pd.DataFrame(columns=["vendor", "date", "fy", "debit", "amount"])
    g = pd.concat(frames, ignore_index=True)
    g["fy"] = g["date"].map(fiscal_year).astype(int)
    return g


def glide_vendors(vendors, top: int = 200) -> list:
    """Per fiscal year and vendor: charges (debit lines), net total and last date; largest first."""
    rows = []
    if vendors is None or not len(vendors):
        return rows
    v = vendors.assign(_k=vendors["vendor"].str.casefold())
    for fy, sub in v.groupby("fy"):
        part = []
        for _, s in sub.groupby("_k"):
            part.append({"fy": int(fy), "vendor": s["vendor"].iloc[0], "charges": int(s["debit"].sum()),
                         "total": float(s["amount"].sum()), "last": s["date"].max().strftime("%Y-%m-%d")})
        rows += sorted(part, key=lambda r: -r["total"])[:top]
    return rows
