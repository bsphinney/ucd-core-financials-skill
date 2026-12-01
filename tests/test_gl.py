import pandas as pd

from conftest import PAGE_COLS, WIDE_COLS, page_row, wide_row, write_sheet
from core_financials.gl import classify, load_gl, load_subledger
from core_financials.io_util import norm_code

PREAMBLE = [["UCD Transaction Listing Report - GL and Subledger Detail"]] + [[f"Param {i}"] for i in range(27)]


def test_norm_code():
    assert norm_code(410000.0) == "410000"
    assert norm_code(" 775B00 ") == "775B00"
    assert norm_code(None) == ""
    assert norm_code("13U00") == "13U00"


def test_header_row_found_below_parameter_block(tmp_path, cfg):
    rows = [wide_row("12100", "522400", "2025-03-0%d" % i, 10.0 * i, jname=f"J{i}") for i in (1, 2, 3)]
    p = write_sheet(tmp_path / "wide.xlsx", WIDE_COLS, rows, sheet="Sheet1", preamble=PREAMBLE)
    gl = load_gl([p], cfg)
    assert len(gl) == 3
    assert gl["amount"].sum() == 60.0


def test_codes_normalised(tmp_path, cfg):
    p = write_sheet(tmp_path / "page.xlsx", PAGE_COLS, [page_row(12100.0, 410000, "2025-01-05", -100.0)])
    gl = load_gl([p], cfg)
    assert gl.loc[0, "account"] == "410000"
    assert gl.loc[0, "fund"] == "12100"


def test_duplicate_month_files_not_double_counted(tmp_path, cfg):
    rows = [page_row("12100", "522400", "2025-01-05", 50.0), page_row("12100", "410000", "2025-01-06", -80.0)]
    a = write_sheet(tmp_path / "a.xlsx", PAGE_COLS, rows)
    b = write_sheet(tmp_path / "b.xlsx", PAGE_COLS, rows)
    assert load_gl([a, b], cfg)["amount"].sum() == load_gl([a], cfg)["amount"].sum()


def test_page_and_wide_overlap_keeps_supplier(tmp_path, cfg):
    a = write_sheet(tmp_path / "a.xlsx", PAGE_COLS, [page_row("12100", "522400", "2025-03-04", 42.5, jname="JX")])
    b = write_sheet(tmp_path / "b.xlsx", WIDE_COLS,
                    [wide_row("12100", "522400", "2025-03-04", 42.5, supplier="ACME LAB SUPPLY", jname="JX")],
                    sheet="Sheet1", preamble=PREAMBLE)
    gl = load_gl([a, b], cfg)
    assert len(gl) == 1 and gl.iloc[0]["layout"] == "page"
    sub = load_subledger([a, b], cfg)
    assert list(sub["supplier"]) == ["ACME LAB SUPPLY"]


def test_page_summary_rows_not_double_counted_with_wide_lines(tmp_path, cfg):
    """Real exports: the standard listing has one row per journal, the wide one has its individual lines."""
    a = write_sheet(tmp_path / "a.xlsx", PAGE_COLS, [page_row("12100", "522400", "2024-01-03", 4075.50, jname="JX")])
    b = write_sheet(tmp_path / "b.xlsx", WIDE_COLS,
                    [wide_row("12100", "522400", "2024-01-03", v, supplier="ACME", jname="JX")
                     for v in (551.00, 3800.00, -275.50)] +
                    [wide_row("12100", "522400", "2023-09-03", 999.0, supplier="ACME", jname="JOLD")],
                    sheet="Sheet1", preamble=PREAMBLE)
    gl = load_gl([a, b], cfg)
    assert gl["amount"].sum() == 4075.50
    assert load_subledger([a, b], cfg)["amount"].sum() == 4075.50 + 999.0


def test_funds_filtered_to_config(tmp_path, cfg):
    p = write_sheet(tmp_path / "p.xlsx", PAGE_COLS,
                    [page_row("12100", "522400", "2025-01-05", 5.0), page_row("20700", "522400", "2025-01-05", 9.0)])
    gl = load_gl([p], cfg)
    assert list(gl["fund"]) == ["12100"]


def test_classify_roles(tmp_path, cfg):
    accts = ["300001", "770009", "775004", "445100", "410000", "775000", "522400", "500100", "775B12", "599999"]
    p = write_sheet(tmp_path / "p.xlsx", PAGE_COLS,
                    [page_row("12100", a, "2025-01-05", 1.0 + i, jname=f"J{i}") for i, a in enumerate(accts)])
    gl = classify(load_gl([p], cfg), cfg).set_index("account")
    assert list(gl.loc[accts, "role"]) == ["carryforward", "assessment", "assessment", "contra", "income",
                                           "income", "expense", "expense", "income", "expense"]
    assert gl.loc["410000", "group"] == "External Sales & Services"
    assert gl.loc["775B12", "group"] == "Appropriations / Institutional Support"
    assert gl.loc["522400", "group"] == "Lab Supplies & Chemicals"
    assert gl.loc["599999", "group"] == "Other Operating"
    assert gl.loc["500100", "group"] == "Salaries & Wages"
    assert gl.loc["522400", "fy"] == 2025


def test_identical_lines_within_one_file_are_kept(tmp_path, cfg):
    row = page_row("12100", "522400", "2025-01-05", 46.66, jname="JSAME")
    a = write_sheet(tmp_path / "a.xlsx", PAGE_COLS, [row, row])
    b = write_sheet(tmp_path / "b.xlsx", PAGE_COLS, [row, row])
    assert load_gl([a], cfg)["amount"].sum() == 93.32
    assert load_gl([a, b], cfg)["amount"].sum() == 93.32


def _aged(path, when):
    import os
    t = pd.Timestamp(when).timestamp()
    os.utime(path, (t, t))
    return path


def test_newer_pull_replaces_older_one_that_splits_journals_differently(tmp_path, cfg):
    """Real exports: an older pull had one summary row per receivables journal, a newer pull of the
    same months lists each invoice. Same money, different rows, so row-level de-duplication misses it."""
    old = _aged(write_sheet(tmp_path / "old.xlsx", PAGE_COLS,
                            [page_row("12100", "129002", "2024-04-03", 100.0, jname="Sales Invoices"),
                             page_row("12100", "522400", "2024-05-02", 30.0, jname="J2")]), "2026-07-21")
    new = _aged(write_sheet(tmp_path / "new.xlsx", PAGE_COLS,
                            [page_row("12100", "129002", "2024-04-03", 60.0, jname="Sales Invoices"),
                             page_row("12100", "129002", "2024-04-03", 40.0, jname="Sales Invoices"),
                             page_row("12100", "522400", "2024-05-02", 30.0, jname="J2"),
                             page_row("12100", "522400", "2024-11-05", 7.0, jname="J3")]), "2026-12-01")
    gl = load_gl([old, new], cfg)
    assert gl["amount"].sum() == 137.0
    assert set(gl["source_file"]) == {"new.xlsx"}
    assert load_gl([new, old], cfg)["amount"].sum() == 137.0  # order of files doesn't matter


def test_older_pull_kept_outside_the_newer_pulls_dates(tmp_path, cfg):
    old = _aged(write_sheet(tmp_path / "old.xlsx", PAGE_COLS,
                            [page_row("12100", "522400", "2024-01-10", 5.0, jname="JA"),
                             page_row("12100", "522400", "2024-03-10", 9.0, jname="JB")]), "2026-01-01")
    new = _aged(write_sheet(tmp_path / "new.xlsx", PAGE_COLS,
                            [page_row("12100", "522400", "2024-03-01", 9.0, jname="JB"),
                             page_row("12100", "522400", "2024-04-10", 2.0, jname="JC")]), "2026-06-01")
    assert load_gl([old, new], cfg)["amount"].sum() == 16.0


def test_report_date_line_beats_file_time(tmp_path, cfg):
    """Aggie Enterprise writes 'Date: <when it ran>' above the header; a copied file's time can be newer."""
    ran = [["UCD Transaction Listing Report"], [], ["Date: 2026-12-01 10:42:06 AM"], [], ["Parameters"]]
    fresh = _aged(write_sheet(tmp_path / "fresh.xlsx", PAGE_COLS,
                              [page_row("12100", "522400", "2024-02-02", 11.0, jname="JF")], preamble=ran),
                  "2026-12-01")
    stale = _aged(write_sheet(tmp_path / "stale.xlsx", PAGE_COLS,
                              [page_row("12100", "522400", "2024-02-02", 99.0, jname="JS")],
                              preamble=[["UCD Transaction Listing Report"], [], ["Date: 2026-07-21 09:00:00 AM"]]),
                  "2026-12-02")
    assert load_gl([fresh, stale], cfg)["amount"].sum() == 11.0


def test_narrow_repull_replaces_only_the_funds_and_accounts_it_has(tmp_path, cfg):
    """A quick re-pull of one fund (or one account) for one month must not hide everything else."""
    full = _aged(write_sheet(tmp_path / "full.xlsx", PAGE_COLS,
                             [page_row("12100", "522400", "2025-03-04", 10.0, jname="JA"),
                              page_row("12100", "410000", "2025-03-05", -50.0, jname="JB"),
                              page_row("16200", "522400", "2025-03-06", 4.0, jname="JC"),
                              page_row("12100", "522400", "2025-04-02", 1.0, jname="JD")]), "2026-01-01")
    narrow = _aged(write_sheet(tmp_path / "narrow.xlsx", PAGE_COLS,
                               [page_row("12100", "522400", "2025-03-04", 6.0, jname="JA"),
                                page_row("12100", "522400", "2025-03-04", 4.0, jname="JA"),
                                page_row("12100", "522400", "2025-03-31", 0.0, jname="JZ")]), "2026-06-01")
    gl = load_gl([full, narrow], cfg)
    assert round(gl["amount"].sum(), 2) == -35.0
    assert len(gl[(gl["account"] == "522400") & (gl["fund"] == "12100") & (gl["date"].dt.month == 3)]) == 3


def test_three_overlapping_pulls_where_the_oldest_is_fully_replaced(tmp_path, cfg):
    rows = [page_row("12100", "522400", "2024-05-02", 30.0, jname="J2")]
    a = _aged(write_sheet(tmp_path / "a.xlsx", PAGE_COLS, rows), "2026-07-21")
    b = _aged(write_sheet(tmp_path / "b.xlsx", PAGE_COLS, rows), "2026-09-01")
    c = _aged(write_sheet(tmp_path / "c.xlsx", PAGE_COLS, rows), "2026-12-01")
    assert load_gl([a, b, c], cfg)["amount"].sum() == 30.0
