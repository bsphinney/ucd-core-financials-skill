"""Builders for tiny export files in the real Aggie Enterprise / PPMS layouts."""
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook

from core_financials.config import load_config

PAGE_COLS = ['Entity', 'Entity Description', 'Fund', 'Fund Description', 'Financial Department',
             'Financial Department Description', 'Account', 'Account Description', 'Purpose', 'Purpose Description',
             'Program', 'Program Description', 'Project', 'Project Description', 'Activity', 'Activity Description',
             'Document Type', 'Accounting Sequence Number', 'Tracking Number', 'Reference', 'Journal Source',
             'Journal Category', 'Journal Batch Name', 'Journal Name', 'Journal Line Description',
             'Journal Reference', 'Accounting Period', 'Journal Accounting Date', 'Journal Type',
             'Encumbrance Type Code', 'Journal Status', 'Commitments', 'Obligations', 'Actuals']

WIDE_COLS = ['Entity', 'Entity Description', 'Fund', 'Fund Description', 'Financial Department',
             'Financial Department Description', 'Parent A Account', 'Account', 'Account Description', 'Purpose',
             'Purpose Description', 'Program', 'Program Description', 'Project', 'Project Description', 'Activity',
             'Activity Description', 'Inter Entity', 'Inter Entity Description', 'Document Type',
             'Accounting Sequence Number', 'Tracking Number', 'Reference', 'JE Source', 'JE Category',
             'JE Batch Name', 'JE Batch Description', 'JE Name', 'JE Description', 'Journal Reference',
             'PPM User Expenditure Batch', 'PPM Original Transaction Reference', 'PPM Comments',
             'JE Accounting Period', 'JE Accounting Date', 'JE Type', 'JE Status', 'JE Creation Date',
             'JE Created By', 'JE Posted Date', 'JE Last Approved By', 'Accounted Dr ', 'Accounted Cr ',
             'Accounted Net', 'JE Line Number', 'JE Line Description', 'Transaction Number',
             'Transaction Description', 'Transaction Line Description', 'AP/AR Invoice Number',
             'AP/AR Invoice Date', 'Requester', 'Check ', 'Payment Date', 'PO Number', 'PO Buyer',
             'Supplier/Customer Name', 'Supplier/Customer Number']


def write_sheet(path: Path, header: list, rows: list, sheet="page", preamble: list | None = None):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for line in preamble or []:
        ws.append(line)
    ws.append(header)
    for r in rows:
        ws.append([r.get(c) for c in header])
    wb.save(path)
    return path


def page_row(fund, account, date, amount, desc="", jname="J1", cat="Payables"):
    d = pd.Timestamp(date)
    return {"Fund": fund, "Fund Description": "Fund " + str(fund), "Account": account,
            "Account Description": desc or f"Acct {account}", "Journal Category": cat, "Journal Name": jname,
            "Journal Line Description": "line", "Accounting Period": d.strftime("%b-%y"),
            "Journal Accounting Date": d.to_pydatetime(), "Actuals": amount}


def wide_row(fund, account, date, amount, supplier="", jname="J1"):
    d = pd.Timestamp(date)
    return {"Fund": fund, "Fund Description": "Fund " + str(fund), "Account": account,
            "Account Description": f"Acct {account}", "JE Category": "Purchase Invoices", "JE Name": jname,
            "JE Accounting Period": d.strftime("%b-%y"), "JE Accounting Date": d.to_pydatetime(),
            "Accounted Net": amount, "Supplier/Customer Name": supplier, "Transaction Line Description": "item"}


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "core-config.yaml"
    p.write_text('core_name: "Test Core"\nshort_name: "Test Core"\nfinancial_department: "XTST001"\n'
                 'funds:\n  "12100": {label: Revenue, role: operating}\n  "16200": {label: Reserve, role: reserve}\n')
    return load_config(p)


def make_gl(rows, cfg):
    """rows: (fund, account, date, amount) -> classified normalised GL frame."""
    from core_financials.gl import COLUMNS, classify
    recs = []
    for i, (fund, acct, date, amt) in enumerate(rows):
        recs.append({"fund": fund, "fund_desc": "", "account": acct, "account_desc": f"Acct {acct}",
                     "journal_category": "Test", "journal_name": f"J{i}", "period": "", "date": pd.Timestamp(date),
                     "amount": float(amt), "supplier": "", "line_desc": "", "source_file": "t", "layout": "page"})
    return classify(pd.DataFrame(recs, columns=COLUMNS), cfg)


@pytest.fixture
def small_gl(cfg):
    """FY2025 complete (Jul-24..Jun-25) and FY2026 Jul-Sep 2025.

    Monthly: external sales 1000, assessment 150, internal recharge 2000, salary 1800 (2100 in FY26),
    supplies 500. One-offs: contra 40 (Jan-25), campus recharge paid 25 (Feb-25, an expense), carry-forward -5000 (Jul-24).
    """
    rows = []
    for m in pd.date_range("2024-07-01", "2025-09-01", freq="MS"):
        d = m + pd.Timedelta(days=9)
        sal = 2100 if d >= pd.Timestamp("2025-07-01") else 1800
        rows += [("12100", "410000", d, -1000), ("12100", "770009", d, 150), ("12100", "775000", d, -2000),
                 ("12100", "500100", d, sal), ("12100", "522400", d, 500)]
    rows += [("12100", "445100", "2025-01-12", 40), ("12100", "770006", "2025-02-12", 25),
             ("12100", "300001", "2024-07-01", -5000)]
    return make_gl(rows, cfg)


PO_COLS = ['Purchase Order', 'Purchase Order Description', 'PO Status', 'Buyer', 'PO Creation Date', 'PO End Date',
           'Supplier Number', 'Supplier Name', 'Purchase Category', 'Item Description', 'PO Amount',
           'PO Line Number', 'PO Line Distribution Amount', 'Charge Entity', 'Charge Fund',
           'Charge Financial Department', 'Charge Account', 'Charge Purpose', 'Charge Program', 'Charge Project']
PO_PREAMBLE = [["UCD Comprehensive Spend Report"], [], ["Report Run Date", "2026-04-02"], [],
               ["Procurement BU"], ["PO Number", "All"], ["PO Amount Range From"], ["Charge Entity"],
               ["Charge Program"], ["Project Expenditure Type"], []]
PNL_COLS = ['Financial Department', 'Fund', 'Project Description', 'Sum of 3XXXXX-Beginning Balance',
            'Sum of 4XXXXX-All Revenue', 'Sum of 5XXXXX-All Expenses', 'Sum of Ending Balance (3X + 4X + 5X + 8X)']
GLIDE_COLS = ['Report Type', 'Journal Source', 'Accounting Date', 'GL Fund', 'GL Financial Department',
              'GL Natural Account', 'GL Natural Account Name', 'PPM Comment', 'Debit Amount', 'Credit Amount',
              'Description', 'udfString1', 'udfString2']


def po_row(supplier, account, fund, amount, created="03-15-2025", item="widget"):
    return {"Supplier Name": supplier, "Charge Account": f"{account} - Acct name",
            "Charge Fund": f"{fund} - Fund name", "PO Line Distribution Amount": amount,
            "PO Creation Date": created, "Item Description": item, "Purchase Order": "1000"}


ORDER_COLS = ['Order Number', 'User', 'Group', 'Fin Account', 'Service Name', 'Service Group', 'Project Name',
              'Unit price', 'Quantity ordered', 'Price', 'Invoiced - Y/N,', 'Date Ordered', 'Date Accepted',
              'Date Completed', 'Assigned to', 'Additional Info-attached manifest']


def order_row(order, group, price, ordered, accepted="same", completed="same", fin="EXTERNAL - a@ucla.edu",
              service="Service A", invoiced="Y", user="U One", sgroup=""):
    accepted = ordered if accepted == "same" else accepted
    completed = accepted if completed == "same" else completed
    return {"Order Number": str(order), "User": user, "Group": group, "Fin Account": fin, "Service Name": service,
            "Service Group": sgroup, "Unit price": price, "Quantity ordered": 1, "Price": price,
            "Invoiced - Y/N,": invoiced, "Date Ordered": ordered, "Date Accepted": accepted,
            "Date Completed": completed, "Assigned to": "Staff"}


def write_orders(path, rows):
    return write_sheet(path, ORDER_COLS, rows, sheet="Order details report")


SAMPLE = Path(__file__).resolve().parents[1] / "sample_data" / "example_core"


@pytest.fixture(scope="session")
def sample():
    """Everything computed from the committed sample core."""
    from core_financials import aggie, finance, usership
    from core_financials.gl import classify, load_gl
    from core_financials.ppms import load_orders
    from core_financials.affiliation import guess
    from core_financials.ppms import group_key

    c = load_config(SAMPLE / "core-config.yaml")
    files = sorted(SAMPLE.glob("*.xlsx"))
    gl = classify(load_gl(files, c), c)
    orders = load_orders(files)
    aff = {}
    for key, sub in orders.groupby("group_key"):
        a, conf, _ = guess(sub["fin_account"].iloc[0], c.coa)
        aff[key] = {"affiliation": a, "college": "CBS" if a == "UC Davis" else "", "department": ""}
    po = aggie.load_po(files, c)
    balances = aggie.load_balances(SAMPLE / "pnl_fy2026.xlsx")
    fin = finance.compute_finance(gl, c, balances_beginning=-aggie.balances_total(balances)["beginning"])
    use = usership.compute_usership(orders, aff)
    return {"cfg": c, "gl": gl, "orders": orders, "aff": aff, "po": po, "balances": balances,
            "glide": aggie.load_glide(files), "fin": fin, "use": use, "files": files}


# ---- a 20,000-line ledger made up on the spot, for size and speed tests (never written to the repo)
def synthetic_ledger(cfg, n):
    import random
    from core_financials.gl import COLUMNS, classify
    rng = random.Random(11)
    accts = [("522400", 0.30), ("522401", 0.1), ("530102", 0.1), ("532302", 0.05), ("540100", 0.1), ("500100", 0.1),
             ("508000", 0.05), ("410000", 0.1), ("775000", 0.1)]
    days = pd.date_range("2022-07-01", "2026-09-28")
    rows = []
    for i in range(n):
        a = rng.choices([x for x, _ in accts], [w for _, w in accts])[0]
        sign = -1 if a in ("410000", "775000") else 1
        rows.append({"fund": rng.choice(["12100", "12100", "12100", "13U00"]), "fund_desc": "", "account": a,
                     "account_desc": f"Account {a} description", "journal_category": rng.choice(["Payables", "Receivables"]),
                     "journal_name": f"Journal {i} {rng.randint(0, 10**8)}", "journal_source": rng.choice(["Payables", "Spreadsheet"]),
                     "period": "", "date": days[rng.randrange(len(days))], "amount": round(sign * rng.uniform(5, 4000), 2),
                     "supplier": f"Supplier number {rng.randint(1, 400)} Scientific Ltd" if a.startswith("5") else "",
                     "line_desc": f"Invoice line {i} for item {rng.randint(1, 9999)}", "project": rng.choice(["AR1", "AR2"]),
                     "source_file": "t", "layout": "page"})
    return classify(pd.DataFrame(rows, columns=COLUMNS), cfg)


@pytest.fixture(scope="session")
def big(cfg_module, tmp_path_factory):
    from core_financials import finance as F
    from core_financials.dashboard import build_dashboard_data, write_dashboard
    gl = synthetic_ledger(cfg_module, 20000)
    po = synthetic_po(4000)
    fin = F.compute_finance(gl, cfg_module, None)
    out = tmp_path_factory.mktemp("big")
    paths = {}
    for staff in (False, True):
        d = build_dashboard_data(fin, None, {}, [], cfg_module, staff=staff, gl=gl, po=po)
        paths[staff] = write_dashboard(d, cfg_module, out / f"big{int(staff)}.html")
    return gl, paths


@pytest.fixture(scope="session")
def cfg_module(tmp_path_factory):
    from core_financials.config import load_config
    p = tmp_path_factory.mktemp("cfg") / "core-config.yaml"
    p.write_text('core_name: "Test Core"\nshort_name: "Test Core"\nfinancial_department: "XTST001"\n'
                 'funds:\n  "12100": {label: Revenue, role: operating}\n  "13U00": {label: General, role: general}\n')
    return load_config(p)




def synthetic_po(n):
    """About n made-up PO distribution rows in the shape aggie.load_po returns (for size and speed tests)."""
    import random
    rng = random.Random(5)
    days = pd.date_range("2022-07-01", "2026-09-28")
    rows = []
    for i in range(n):
        item = rng.randint(1, 900)
        qty, unit = rng.randint(1, 20), round(rng.uniform(3, 400), 2)
        tax = round(qty * unit * 0.0775, 2)
        rows.append({"po": f"UCDPO{i // 3:08d}", "status": rng.choice(["CLOSED", "CLOSED", "OPEN", "CANCELED"]),
                     "supplier": f"Supplier number {rng.randint(1, 150)} Scientific Ltd", "item": f"Reagent item number {item} 100 mL",
                     "catalog": f"CAT-{item}" if item % 2 else "", "category": rng.choice(["Lab Supplies", "Chemicals", "Freight"]),
                     "qty": float(qty), "uom": "EA", "unit_price": unit, "tax": tax, "line_amount": round(qty * unit + tax, 2),
                     "line_no": str(i % 3 + 1), "dist_no": "1", "account": rng.choice(["522400", "522401", "530102"]),
                     "fund": rng.choice(["12100", "13U00"]), "amount": round(qty * unit + tax, 2), "requester": "Pat Example",
                     "created": days[rng.randrange(len(days))]})
    po = pd.DataFrame(rows)
    po["fy"] = po["created"].map(lambda d: d.year + (1 if d.month >= 7 else 0))
    po["line_total"] = po["amount"]
    return po
