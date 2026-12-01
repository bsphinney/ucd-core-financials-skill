"""AGENTS.md and tidy data tables, so an AI agent can answer questions about a core's build.

Written into out/ by every build. AGENTS.md says what each file holds, how the numbers are signed and
grouped, and what must stay inside the core. The tables in internal/data/ are the same rows the
dashboard was computed from, one row per ledger line and per order line, ready for pandas or SQL.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

LEDGER_COLS = ["date", "month", "fy", "fund", "fund_desc", "account", "account_desc", "role", "group", "amount",
               "report_amount", "fixed", "journal_category", "journal_name", "supplier", "line_desc", "source_file"]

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
- `month` is YYYY-MM; `fy` is the fiscal year. `supplier` and `line_desc` are filled only where the
  export carries them.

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
- `group` is the PI's lab; `user` the person who submitted. `affiliation` is the customer type
  (UC Davis, Ext-UC = another UC campus, Ext-NP = non-profit, Ext-FP = industry, Unknown).
- `ordered`, `accepted`, `completed` are dates; `fy` is the fiscal year of `ordered`.
- `invoiced` says whether PPMS has billed the line.

PPMS prices are what was charged; the ledger is what was booked. They differ in timing, so don't
expect a fiscal year's PPMS revenue to equal its ledger revenue.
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


def write_agent_files(out, cfg, gl, orders, aff, fin, dash: dict, skipped: list) -> list:
    """Write internal/data/*.csv, internal/data/dashboard.json and AGENTS.md; return their paths."""
    out = Path(out)
    data = out / "internal" / "data"
    data.mkdir(parents=True, exist_ok=True)
    for old in ("ledger.csv", "orders.csv"):  # a table from an earlier build must not outlive its export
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
        ends.append(f"{orders['ordered'].max():%Y-%m-%d} for orders")
    complete = ", ".join(f"FY{f}" for f in (fin or {}).get("complete_fys", [])) or "none yet"
    skip = ""
    if skipped:
        skip = "\n   These parts were left out of this build: " + "; ".join(
            f"{s['section']} ({s['reason']})" for s in skipped) + "."
    text = GUIDE.format(core=cfg.core_name, built=date.today().isoformat(), skipped=skip, table_rows=rows,
                        complete=complete, ends=" and ".join(ends) or "unknown", ledger=ledger_md,
                        orders=orders_md)
    (out / "AGENTS.md").write_text(text, encoding="utf-8")
    return paths + [out / "AGENTS.md"]
