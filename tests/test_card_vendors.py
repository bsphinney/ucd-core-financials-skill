import json

import pandas as pd
import pytest

from conftest import GLIDE_COLS, write_sheet
from core_financials import aggie as A

COLS = GLIDE_COLS + ["udfString3", "udfString4"]


def row(date, amount, merchant, source="UCD Concur", holder="Pat Cardholder", credit=None, rtype="GL Expense"):
    return {"Report Type": rtype, "Journal Source": source, "Accounting Date": pd.Timestamp(date).to_pydatetime(),
            "GL Fund": "12100", "GL Natural Account": "522400", "GL Natural Account Name": "Supplies",
            "Debit Amount": None if credit else amount, "Credit Amount": credit, "udfString1": holder,
            "udfString4": merchant}


@pytest.mark.parametrize("raw, clean", [
    ("SQ *CORNER CAFE", "Corner Cafe"),
    ("TST* SAMPLE BISTRO", "Sample Bistro"),
    ("PAYPAL *LAB GADGETS", "Lab Gadgets"),
    ("12345678901 OFFICE DEPOT", "Office Depot"),
    ("1234567 Not A Reference Number", "1234567 Not A Reference Number"),     # only 8+ digit strings are removed
    ("  Mixed   Case   Shop ", "Mixed Case Shop"),                           # mixed case is left as typed
    ("AMAZON.COM", "Amazon.com"),
    ("LOWE'S HOME STORE LLC", "Lowe's Home Store LLC"),
    ("", ""), (None, ""), (float("nan"), ""),
])
def test_clean_vendor(raw, clean):
    assert A.clean_vendor(raw) == clean


def test_vendors_by_fiscal_year_with_counts_totals_and_last_date(tmp_path):
    p = write_sheet(tmp_path / "g.xlsx", COLS, [
        row("2025-08-01", 40.0, "SQ *CORNER CAFE"), row("2025-09-15", 60.0, "CORNER CAFE"),
        row("2025-10-01", 10.0, "x", credit=10.0, rtype="GL Expense"),     # a refund line
        row("2026-08-01", 25.0, "TST* CORNER CAFE"), row("2025-08-02", 300.0, "OFFICE DEPOT"),
    ])
    v = A.glide_vendors(A.load_glide_vendors([p]))
    by = {(r["fy"], r["vendor"]): r for r in v}
    cafe = by[(2026, "Corner Cafe")]
    assert (cafe["charges"], cafe["total"], cafe["last"]) == (2, 100.0, "2025-09-15")
    assert by[(2027, "Corner Cafe")]["total"] == 25.0
    assert [r["vendor"] for r in v if r["fy"] == 2026][0] == "Office Depot"      # largest first


def test_a_concur_line_without_a_merchant_is_kept_under_its_own_label(tmp_path):
    p = write_sheet(tmp_path / "g.xlsx", COLS, [row("2025-08-01", 40.0, None), row("2025-08-02", 5.0, "  ")])
    v = A.glide_vendors(A.load_glide_vendors([p]))
    assert v == [{"fy": 2026, "vendor": A.NO_MERCHANT, "charges": 2, "total": 45.0, "last": "2025-08-02"}]


def test_only_concur_lines_are_vendor_rows_and_cardholders_are_never_read(tmp_path):
    p = write_sheet(tmp_path / "g.xlsx", COLS, [
        row("2025-08-01", 40.0, "OFFICE DEPOT", holder="Jane Cardholder"),
        row("2025-08-01", 99.0, "SOME LAB SERVICE", source="UCD SC Logic"),
        row("2025-08-01", 7.0, "FREIGHT CO", source="UCD Card")])
    g = A.load_glide_vendors([p])
    assert list(g.columns) == ["vendor", "date", "debit", "amount", "fy"]
    assert "jane" not in json.dumps(A.glide_vendors(g)).lower() and "jane" not in g.to_csv().lower()
    assert list(g["vendor"]) == ["Office Depot"]


def test_a_missing_merchant_column_still_loads(tmp_path):
    cols = [c for c in GLIDE_COLS if c != "udfString4"]
    p = write_sheet(tmp_path / "g.xlsx", cols, [row("2025-08-01", 40.0, "X")])
    assert A.glide_vendors(A.load_glide_vendors([p]))[0]["vendor"] == A.NO_MERCHANT


def test_the_same_lines_pulled_twice_count_once(tmp_path):
    (tmp_path / "a").mkdir()
    rows = [row("2025-08-01", 40.0, "OFFICE DEPOT"), row("2025-08-01", 40.0, "OFFICE DEPOT")]
    one = write_sheet(tmp_path / "g.xlsx", COLS, rows)
    two = write_sheet(tmp_path / "a" / "g.xlsx", COLS, rows)
    v = A.glide_vendors(A.load_glide_vendors([one, two]))
    assert v[0]["charges"] == 2          # two real lines in one file, the second file adds nothing


def test_no_files_gives_an_empty_table():
    assert A.glide_vendors(A.load_glide_vendors([])) == []


def test_no_cardholder_value_reaches_any_output(tmp_path):
    """Every value in the cardholder and traveller columns is unique here, so any leak shows up."""
    holders = [f"Zq{n}Holder Surname{n}" for n in range(4)]
    rows = [row(f"2025-08-0{n + 1}", 10.0 + n, f"MERCHANT {n}", holder=h) for n, h in enumerate(holders)]
    for r, h in zip(rows, holders):
        r.update({"udfString2": h + " trip", "udfString3": h, "PPM Comment": h + " purchase", "Description": h})
    p = write_sheet(tmp_path / "g.xlsx", COLS, rows)
    outs = [A.load_glide([p]).to_csv(), A.load_glide_vendors([p]).to_csv(), json.dumps(A.glide_vendors(
        A.load_glide_vendors([p]))), json.dumps(A.glide_by_category(A.load_glide([p])))]
    for text in outs:
        for h in holders:
            assert h.split()[0] not in text and h.split()[1] not in text
        assert "Holder" not in text
