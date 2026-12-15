"""AGENTS.md and tidy data tables, so an AI agent can answer questions about a core's build.

Written into out/ by every build. AGENTS.md says what each file holds, how the numbers are signed and
grouped, and what must stay inside the core. The tables in internal/data/ are the same rows the
dashboard was computed from, one row per ledger line and per order line, ready for pandas or SQL.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

LEDGER_COLS = ["date", "month", "fy", "fund", "fund_desc", "account", "account_desc", "role", "group", "amount",
               "report_amount", "fixed", "journal_category", "journal_name", "journal_source", "supplier", "line_desc", "project", "source_file"]

GUIDE = """# {core}: answering questions from this folder

Built {built} by the ucd-core-financials skill from the core's Aggie Enterprise and PPMS exports.
You are helping the core's director understand its finances and customers. Everything here is
**internal**: it has dollar amounts, salaries, and lab and person names. Don't send it to outside
services or paste it into anything shared, and see "What can leave the core" below.

## Start here

1. Read `checks.md`. If any check failed, say so before giving numbers.
2. Read `reports-needed.md`: it lists the dates each export covers and anything missing.{skipped}
3. For a headline number, use `facts.json` or `internal/data/dashboard.json` (the figures the
   dashboard shows). For anything else, compute it from the tables below and say you computed it.

## Where the answers are

| Question | File |
|---|---|
| Headline figures, each with its source | `facts.json` |
| Every figure and chart series on the dashboard | `internal/data/dashboard.json` |
{table_rows}| Pass or fail of each reconciliation check | `checks.md` |
| The dashboard itself, for a person to open | `dashboard.html` |

## Rules for the numbers

- **Fiscal year** runs July 1 to June 30 and is named for the year it ends: FY2026 is July 2025
  to June 2026. Fiscal years with all 12 months: {complete}. Any other year is partial: label it
  "partial" and never compare its total with a full year's.
- **Data ends** {ends}. Nothing after that is known.
- Give dollar figures to the dollar, say which fiscal years or months they cover, and name the
  file and filter you used so the director can check it.
- If the data can't answer a question, say so. Don't estimate or fill gaps from memory.
- A forecast is a projection: call it one.
{ledger}{orders}
## What can leave the core

Slides or text for other cores, campus meetings or anything public: percentages, ratios, counts
and days only. No dollar amounts and no lab, PI, person or supplier names. The charts in `share/`
already follow this. Everything else in this folder stays with the director and the core's
finance staff.
"""

LEDGER = """
## The ledger: `internal/data/ledger.csv`

One row per general-ledger line in the core's funds ({funds}). Read `fund` and `account` as text.

- `amount` is as posted: expenses are positive, income is negative.
- `report_amount` is the same with income flipped positive. Use it for totals a person will read.
- `role` is what the line is: `expense`, `income`, `assessment` (the campus income assessment, a
  cost), `contra` (deductions from revenue such as write-offs), `carryforward` (balance brought
  forward: leave it out of every operating total) or `other`.
- `group` is the expense or revenue category: {groups}.
- `month` is YYYY-MM; `fy` is the fiscal year. `supplier`, `line_desc` and `project` are filled only
  where the export carries them.

**Biggest expenses and how they change:** filter `role == "expense"`, sum `amount` by `group` (or by
`account_desc` for more detail), then by `fy` or `month`. Single months are lumpy: an annual service
contract or a bulk order lands in one month, so compare fiscal years, or a rolling 12 months, before
calling something a trend.

**Fixed and variable costs:** the ledger itself doesn't say which costs are fixed, so the core set
the definition in `core-config.yaml` (`fixed_costs`) and the `fixed` column applies it. Fixed means
an expense line in {fixed}. Every other expense line is variable.
Always use the `fixed` column, never your own list, so the answer is the same every time: percent
fixed = sum of `amount` where `fixed` ÷ sum of `amount` where `role == "expense"`, per complete fiscal
year. State the definition with the number. If the director wants a different definition, tell them
to change `fixed_costs` and rebuild rather than recomputing it your own way.
"""

ORDERS = """
## Orders: `internal/data/orders.csv`

One row per PPMS order line, {n_orders:,} lines from {o_start} to {o_end}.

- `price` is the line's charge. `is_revenue` is true once a line was accepted or completed; false
  lines are quotes that never went ahead, so leave them out of revenue.
- `group` is the PI's lab (`inactive` is true when PPMS has marked the lab inactive; the "(Inactive)" prefix
  is taken off the name); `user` the person who submitted. `affiliation` is the customer type
  (UC Davis, Ext-UC = another UC campus, Ext-NP = non-profit, Ext-FP = industry, Unknown).
- `ordered`, `accepted`, `completed` are dates; `fy` is the fiscal year of `ordered`.
- `invoiced` says whether PPMS has billed the line.

PPMS prices are what was charged; the ledger is what was booked. They differ in timing, so don't
expect a fiscal year's PPMS revenue to equal its ledger revenue.
"""

SUBMISSIONS = """
## Submissions: `internal/data/submissions.csv`

One row per CoreOmics sample submission, {n:,} from {start} to {end}. CoreOmics and PPMS share no ID, so
each submission was tied to a PPMS lab by the PI's name (`ppms_group`, with `match_confidence` high,
medium, low or none) and to one of that lab's orders placed from {before} days before to {after} days
after it (`order`, `order_date`, `days_to_order`, `order_price` = that order's total). An order is
given to one submission only, the closest in time.

- `finding` is "{found}", "{shared}" (the only nearby orders were already given to the lab's other
  submissions), "{no_order}", "{no_lab}" or "{unsure}" (the lab in `ppms_group` is a weak guess the
  director hasn't confirmed, so no order was looked for).
- "{no_order}" and "{shared}" are leads to check, never proof of unbilled work: the order may be late
  or under another lab, one order can cover several submissions, or the samples may never have
  arrived. Say that whenever you report them.
- `samples` is the number of samples submitted; `s10` is the submitter's answer to "NIH S10 user?".
- To join to orders, use `order` (the PPMS order number) or `ppms_group` (= `group` in orders.csv).
- The director corrects lab matches in `lab_matches.csv`, one folder up, next to core-config.yaml.
  If a match looks wrong, say so and point there; don't re-match labs yourself.
"""

CAMPUS = """
## Charges from other campus units: `internal/data/campus_charges.csv`

One row per ledger line another UC Davis unit charged to the core: `type` (what it was for), `provider`, `identified`, `date`, `fund`, `account`,
`journal`, `line`, `source`, `amount` (a charge is positive, a credit negative). These lines are also in `internal/data/ledger.csv`, so
never add the two files together. Most are in the group "Campus Services (UC Davis)"; a few, such as card processing
fees and cloud computing, sit in other expense groups. Where `identified` is false, say the sender is unknown and quote the
journal; don't guess. The campus income assessment is not in this file (see `role == "assessment"` in the ledger).
"""

PURCHASES = """
## Purchases: `internal/data/purchases.csv` and `internal/data/price_history.csv`

From the PO spend report. `internal/data/purchases.csv` has one row per purchase-order line ({n_lines:,} lines,
{p_start} to {p_end}), canceled purchase orders left out: `created` (PO creation date), `po`, `status`,
`supplier`, `item`, `catalog` (supplier item number; often blank), `core_category`, `category` (campus's own), `qty`, `uom`, `unit_price`,
`tax`, `line_total` (includes the tax), `freight` (true for freight, shipping and handling lines), `fund`
and `account`. For "what did we pay for X", filter `item` (and `catalog` when it is filled in), not
`supplier` alone, and report unit prices with their `uom`.

**These lines have their own dates.** The complete fiscal years named above are the ledger's. For purchases, only
these are complete: {po_complete}. Label any other year partial, whatever the ledger covers, and say that orders after
{p_end} are not in the file.

`internal/data/price_history.csv` has one row per item and supplier: `times_ordered`, `total_qty`, `first_price`,
`latest_price`, `pct_change`, `lowest`, `highest`, `last_ordered`. Items are grouped by catalog number
when there is one, else by item description. Freight lines and lines with no unit price are left out.
A `flag` of "check unit or pack size" means the price rose more than 100% or fell more than 50%: that is
usually a different pack size or unit, not a price change. Say so, and don't report it as a price move
until someone has checked the order.

`core_category` is {cats}. Use it when asked to categorize
purchases, so the answer matches the dashboard; if the director wants different categories, offer rules for
`purchase_categories` in `core-config.yaml` and a rebuild rather than sorting lines your own way.

`internal/data/purchase_checks.csv` lists orders worth a second look (`check`, `why`): software or contracts charged
to lab supplies, possible duplicates, and purchase orders open for a long time. They are questions, not errors:
never report one as a mistake until someone has checked it.
"""

PAYROLL = """
## Payroll by pay cycle: `internal/data/payroll_by_cycle.csv`

One row per fiscal year and pay cycle, from UCPath payroll journals in the ledger (every expense line on
a personnel account: {prefixes}). `cycle` is `monthly` (salaried staff), `biweekly` (hourly staff) or
`other` (payroll-account lines whose journal name has no pay-cycle code, such as adjustments and manual
journals). `wages`, `benefits` and `other` split `total` by the expense group of the account.
Amounts are **net**: credits such as vacation usage reduce them.

This is a pay group, not a person. The ledger carries no employee names, so never say what any person
costs from this file. Cost per person needs a UCPath labor report. This table is in the full dashboard
only, never the staff edition, and never goes on a slide for other cores.
"""

CARD_VENDORS = """
## Card vendors: `internal/data/card_vendors.csv`

From the Concur lines of the GLIDE report: per fiscal year and vendor, `charges` (debit lines), net
`total` and `last` date. Vendor names are tidied (reference numbers and payment-processor prefixes removed). A Concur
line with no merchant is listed as "(no merchant listed)". Cardholder names are never read.
"""

PER_SAMPLE = """
## Cost and revenue per sample: `internal/data/per_sample.csv`

One row per fiscal year that is complete in both the ledger and CoreOmics. Use this file for any "per
sample" question; don't recompute it another way.

- `samples` and `submissions` are counted by submission date; `revenue` is PPMS revenue by order date
  from every service except those with no CoreOmics submission ({other}), which are in `other_revenue`.
- `expenses` is every ledger expense line. The ledger doesn't split expenses by service, so
  submitted-sample work is given `cost_share` of them ({share}): `sample_expenses`.
- `revenue_per_sample` = `revenue` ÷ `samples`; `cost_per_sample` = `sample_expenses` ÷ `samples`.
- These are yearly averages resting on that cost split. Say so, and give the `cost_share` used, whenever
  you report them. A sample here is one submitted sample, whatever was done to it.
"""



def fixed_definition(cfg) -> dict:
    """The expense groups and single accounts (number or name) that count as fixed costs."""
    fc = cfg.fixed_costs or {"groups": [g["name"] for g in cfg.coa["expense_groups"] if g.get("personnel")],
                             "accounts": []}
    return {"groups": list(fc.get("groups") or []), "accounts": list(fc.get("accounts") or [])}


def _ledger(gl: pd.DataFrame, cfg) -> pd.DataFrame:
    g = gl.copy()
    fx = fixed_definition(cfg)
    accts = {a.casefold() for a in fx["accounts"]}
    g["fixed"] = (g["role"] == "expense") & (g["group"].isin(fx["groups"]) | g["account"].str.casefold().isin(accts)
                                             | g["account_desc"].fillna("").str.strip().str.casefold().isin(accts))
    g["month"] = g["date"].dt.strftime("%Y-%m")
    g["report_amount"] = g["amount"].where(g["role"] != "income", -g["amount"])
    g["date"] = g["date"].dt.strftime("%Y-%m-%d")
    return g[[c for c in LEDGER_COLS if c in g.columns]].sort_values(["date", "fund", "account"])


def _fixed_words(fx: dict) -> str:
    parts = []
    if fx["groups"]:
        parts.append("the groups " + ", ".join(fx["groups"]))
    if fx["accounts"]:
        parts.append("the accounts " + ", ".join(fx["accounts"]))
    return " or ".join(parts) or "no group or account (none set)"


def _orders(orders: pd.DataFrame, aff: dict | None) -> pd.DataFrame:
    o = orders.copy()
    o["affiliation"] = o["group_key"].map(lambda k: ((aff or {}).get(k) or {}).get("affiliation", "Unknown"))
    for c in ("ordered", "accepted", "completed"):
        o[c] = o[c].dt.strftime("%Y-%m-%d")
    return o.drop(columns=["group_key"])


def write_agent_files(out, cfg, gl, orders, aff, fin, dash: dict, skipped: list, subs=None, per=None,
                      purchases=None, purchase_checks=None, campus=None) -> list:
    """Write internal/data/*.csv, internal/data/dashboard.json and AGENTS.md; return their paths."""
    out = Path(out)
    data = out / "internal" / "data"
    data.mkdir(parents=True, exist_ok=True)
    for old in ("ledger.csv", "orders.csv", "submissions.csv", "per_sample.csv", "purchases.csv",
                "price_history.csv", "payroll_by_cycle.csv", "card_vendors.csv", "purchase_checks.csv", "campus_charges.csv"):  # a table from an earlier build must not outlive its export
        (data / old).unlink(missing_ok=True)
    paths, rows, ledger_md, orders_md, ends = [], "", "", "", []
    (data / "dashboard.json").write_text(json.dumps(dash, indent=1, default=str), encoding="utf-8")
    paths.append(data / "dashboard.json")
    if gl is not None and len(gl):
        led = _ledger(gl, cfg)
        led.to_csv(data / "ledger.csv", index=False, encoding="utf-8")
        paths.append(data / "ledger.csv")
        rows += ("| Any spending or income question: by category, account, supplier, month or year "
                 "| `internal/data/ledger.csv` |\n")
        coa = cfg.coa
        groups = [g["name"] for g in coa["expense_groups"]] + [g["name"] for g in coa["revenue_groups"]]
        ledger_md = LEDGER.format(
            funds=", ".join(cfg.funds) or "all funds in the export", groups="; ".join(dict.fromkeys(groups)),
            fixed=_fixed_words(fixed_definition(cfg)))
        ends.append(f"{led['date'].max()} for the ledger")
    if orders is not None and len(orders):
        _orders(orders, aff).to_csv(data / "orders.csv", index=False, encoding="utf-8")
        paths.append(data / "orders.csv")
        rows += ("| Customers, labs, services, turnaround, unbilled work | `internal/data/orders.csv` |\n"
                 "| RCCI usership tables and customer-type totals | `usership.xlsx` |\n")
        orders_md = ORDERS.format(n_orders=len(orders), o_start=f"{orders['ordered'].min():%Y-%m-%d}",
                                  o_end=f"{orders['ordered'].max():%Y-%m-%d}")
        ends.append(f"{orders['ordered'].max():%Y-%m-%d} for PPMS orders")
    subs_md = ""
    if subs is not None and len(subs):
        from .coreomics import AFTER, BEFORE, FOUND, NO_LAB, NO_ORDER, SHARED, UNSURE
        t = subs.copy()
        for c in ("submitted", "order_date"):
            t[c] = t[c].dt.strftime("%Y-%m-%d")
        t.to_csv(data / "submissions.csv", index=False, encoding="utf-8")
        paths.append(data / "submissions.csv")
        rows += ("| Sample submissions (CoreOmics): samples, S10 users, which have a PPMS order "
                 "| `internal/data/submissions.csv` |\n")
        subs_md = SUBMISSIONS.format(n=len(subs), start=t["submitted"].min(), end=t["submitted"].max(),
                                     before=BEFORE, after=AFTER, found=FOUND, shared=SHARED, no_order=NO_ORDER, no_lab=NO_LAB, unsure=UNSURE)
    if per is not None and len(per):
        per.round(4).to_csv(data / "per_sample.csv", index=False, encoding="utf-8")
        paths.append(data / "per_sample.csv")
        rows += "| Cost and revenue per sample, by fiscal year | `internal/data/per_sample.csv` |\n"
        sub = cfg.submissions
        subs_md += PER_SAMPLE.format(
            other=", ".join(sub["other_services"]) or "none set, so every service counts",
            share=(f"set to {sub['cost_share']:.0%} in core-config.yaml" if sub["cost_share"] is not None
                   else "its share of PPMS revenue that year"))
    ag = (dash or {}).get("aggie") or {}
    if campus is not None and len(campus):
        c = campus.assign(date=campus["date"].dt.strftime("%Y-%m-%d"))
        c.to_csv(data / "campus_charges.csv", index=False, encoding="utf-8")
        paths.append(data / "campus_charges.csv")
        rows += "| What other UC Davis units charge us (HPC, library, IT, shipping) | `internal/data/campus_charges.csv` |\n"
        subs_md += CAMPUS
    if purchases is not None and len(purchases):
        purchases.to_csv(data / "purchases.csv", index=False, encoding="utf-8")
        paths.append(data / "purchases.csv")
        rows += "| What was bought, from whom, sales tax and freight | `internal/data/purchases.csv` |\n"
        pd.DataFrame(purchase_checks or [], columns=["check", "date", "po", "supplier", "item", "account", "total", "why"]).to_csv(
            data / "purchase_checks.csv", index=False, encoding="utf-8")
        paths.append(data / "purchase_checks.csv")
        rows += "| Orders worth a second look | `internal/data/purchase_checks.csv` |\n"
        cats = ("the core's own category, from the rules in `core-config.yaml`" if cfg.purchase_categories
                else "the campus purchase category without its code, because the core has set no categories of its own")
        first, last = purchases["created"].min(), purchases["created"].max()
        whole = [f for f in range(int(first[:4]), int(last[:4]) + 2) if first <= f"{f - 1}-07-31" and last >= f"{f}-06-01"]
        subs_md += PURCHASES.format(cats=cats, po_complete=", ".join(f"FY{f}" for f in whole) or "none", n_lines=len(purchases), p_start=purchases["created"].min(),
                                    p_end=purchases["created"].max())
    if ag.get("price_history"):
        pd.DataFrame(ag["price_history"]).to_csv(data / "price_history.csv", index=False, encoding="utf-8")
        paths.append(data / "price_history.csv")
        rows += "| What we paid for an item, and how its price changed | `internal/data/price_history.csv` |\n"
    if ag.get("payroll_by_cycle"):
        pd.DataFrame(ag["payroll_by_cycle"]).drop(columns=["label"]).to_csv(
            data / "payroll_by_cycle.csv", index=False, encoding="utf-8")
        paths.append(data / "payroll_by_cycle.csv")
        rows += "| Payroll by pay cycle (monthly, biweekly), wages and benefits | `internal/data/payroll_by_cycle.csv` |\n"
        subs_md += PAYROLL.format(prefixes=", ".join(cfg.personnel_prefixes))
    if ag.get("glide_vendors"):
        pd.DataFrame(ag["glide_vendors"]).to_csv(data / "card_vendors.csv", index=False, encoding="utf-8")
        paths.append(data / "card_vendors.csv")
        rows += "| Which vendors the cards were used at | `internal/data/card_vendors.csv` |\n"
        subs_md += CARD_VENDORS
    complete = ", ".join(f"FY{f}" for f in (fin or {}).get("complete_fys", [])) or "none yet"
    skip = ""
    if skipped:
        skip = "\n   These parts were left out of this build: " + "; ".join(
            f"{s['section']} ({s['reason']})" for s in skipped) + "."
    text = GUIDE.format(core=cfg.core_name, built=date.today().isoformat(), skipped=skip, table_rows=rows,
                        complete=complete, ends=" and ".join(ends) or "unknown", ledger=ledger_md,
                        orders=orders_md + subs_md)
    (out / "AGENTS.md").write_text(text, encoding="utf-8")
    return paths + [out / "AGENTS.md"]


def agent_pointers(out) -> dict:
    """{folder, files: [{path, what}]} for the dashboard's Export to Agent button, read from the AGENTS.md just written."""
    text = (Path(out) / "AGENTS.md").read_text(encoding="utf-8")
    files = [{"path": p, "what": w} for w, p in re.findall(r"^\| ([^|]+?) \| `([^`|]+)` \|$", text, flags=re.M)]
    return {"folder": str(Path(out).resolve()), "files": files}
