import shutil

import pandas as pd
from openpyxl import load_workbook

from conftest import SAMPLE
from core_financials.config import load_config
from core_financials.inventory import detect, reports_needed_md, scan

EXPECTED = {"gl_page_2024-01_to_2026-09.xlsx": "gl_page", "gl_wide_2025-03.xlsx": "gl_wide",
            "po_spend_2023-12_to_2026-04.xlsx": "po_spend", "pnl_fy2026.xlsx": "pnl_balances",
            "glide_fy2026.xlsx": "glide", "ppms_order_details.xlsx": "ppms_orders"}


def test_detect_each_sample_file():
    for name, kind in EXPECTED.items():
        assert detect(SAMPLE / name) == kind, name


def test_scan_reports_coverage():
    inv = {r["kind"]: r for r in scan(SAMPLE)}
    assert inv["gl_page"]["start"] == "2024-01-02" or inv["gl_page"]["start"].startswith("2024-01")
    assert inv["gl_page"]["end"].startswith("2026-09")
    assert inv["ppms_orders"]["rows"] > 100


def _drop_month(src, dst, year, month):
    wb = load_workbook(src)
    ws = wb["page"]
    header = [c.value for c in ws[1]]
    col = header.index("Journal Accounting Date") + 1
    for row in range(ws.max_row, 1, -1):
        v = ws.cell(row, col).value
        if v is not None and v.year == year and v.month == month:
            ws.delete_rows(row)
    wb.save(dst)


def test_reports_needed_lists_missing_po_and_gl_gap(tmp_path):
    for f in SAMPLE.iterdir():
        if f.is_file() and f.name not in ("po_spend_2023-12_to_2026-04.xlsx", "gl_page_2024-01_to_2026-09.xlsx"):
            shutil.copy(f, tmp_path / f.name)
    _drop_month(SAMPLE / "gl_page_2024-01_to_2026-09.xlsx", tmp_path / "gl.xlsx", 2025, 3)
    cfg = load_config(tmp_path / "core-config.yaml")
    text = reports_needed_md(scan(tmp_path), cfg)
    assert "PO spend report" in text
    assert "Mar-2025" in text
    assert "XEXC001" in text


def test_reports_needed_none_missing(tmp_path):
    cfg = load_config(SAMPLE / "core-config.yaml")
    text = reports_needed_md(scan(SAMPLE), cfg)
    assert "All six report types are present" in text


def test_reports_needed_says_which_gl_pull_is_used_where_two_overlap(tmp_path):
    for f in SAMPLE.iterdir():
        if f.is_file():
            shutil.copy(f, tmp_path / f.name)
    shutil.copy(SAMPLE / "gl_page_2024-01_to_2026-09.xlsx", tmp_path / "gl_older_copy.xlsx")
    cfg = load_config(tmp_path / "core-config.yaml")
    text = reports_needed_md(scan(tmp_path), cfg)
    assert "overlap" in text and "gl_older_copy.xlsx" in text and "more recently pulled" in text


def test_reports_needed_flags_a_newer_gl_pull_with_fewer_funds(tmp_path):
    from conftest import PAGE_COLS, page_row, write_sheet
    import os
    for f in SAMPLE.iterdir():
        if f.is_file():
            shutil.copy(f, tmp_path / f.name)
    one_fund = write_sheet(tmp_path / "gl_one_fund.xlsx", PAGE_COLS,
                           [page_row("12100", "522400", "2025-03-04", 6.0)])
    later = pd.Timestamp("2030-01-01").timestamp()
    os.utime(one_fund, (later, later))
    cfg = load_config(tmp_path / "core-config.yaml")
    text = reports_needed_md(scan(tmp_path), cfg)
    assert "gl_one_fund.xlsx" in text and "filtered" in text


def test_reports_needed_says_which_ppms_export_is_used_where_two_overlap(tmp_path):
    from conftest import order_row, write_orders
    for f in SAMPLE.iterdir():
        if f.is_file() and "ppms" not in f.name.lower() and "order" not in f.name.lower():
            shutil.copy(f, tmp_path / f.name)
    d = "2025/01/0{} 10:00:00"
    write_orders(tmp_path / "orders_old.xlsx", [order_row(i, "A", 10, d.format(1 + i % 8)) for i in range(1, 21)])
    write_orders(tmp_path / "orders_new.xlsx", [order_row(i, "A", 10, d.format(1 + i % 8)) for i in range(2, 22)] +
                 [order_row(99, "A", 5, "2025/03/01 10:00:00")])
    write_orders(tmp_path / "orders_one_lab.xlsx", [order_row(5, "A", 10, d.format(6)),
                                                    order_row(100, "A", 5, "2025/04/01 10:00:00")])
    text = reports_needed_md(scan(tmp_path), load_config(tmp_path / "core-config.yaml"))
    assert "## PPMS exports that overlap" in text
    assert "orders_old.xlsx and orders_new.xlsx" in text and "uses only orders_new.xlsx" in text
    assert "orders_one_lab.xlsx looks filtered" in text
