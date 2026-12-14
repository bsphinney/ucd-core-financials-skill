import pytest

from conftest import make_gl
from core_financials import gl as G

MONTHLY = "3716_240131M0X_00003294_EXPENSE_3110_20240117200605324 UCD Recharge"
BIWEEKLY = "3716_240106B2X_00003294_EXPENSE_3110_20240117200605324 UCD Recharge"


@pytest.mark.parametrize("name, source, cycle", [
    (MONTHLY, "UCD UCPath", "monthly"),
    ("3716_240131M0Y_00003294_EXPENSE_3110_20240117200605324", "UCD UCPath", "monthly"),
    (BIWEEKLY, "UCD UCPath", "biweekly"),
    ("3716_240120B1X_1_EXPENSE", "ucd ucpath", "biweekly"),
    ("Payroll correction", "UCD UCPath", "other"),
    ("3716_240106X2X_00003294_EXPENSE", "UCD UCPath", "other"),          # unknown cycle letter
    ("3716_24010B2X_00003294_EXPENSE", "UCD UCPath", "other"),           # a five-digit date
    (MONTHLY, "Spreadsheet", "other"),                                    # a code-like name from another source
    (MONTHLY, "", "monthly"),                                             # no source column: the name decides
    (None, None, "other"),
])
def test_pay_cycle(name, source, cycle):
    assert G.pay_cycle(name, source) == cycle


def _gl(cfg, rows):
    gl = make_gl([(f, a, d, amt) for f, a, d, amt, _, _ in rows], cfg)
    gl["journal_name"] = [r[4] for r in rows]
    gl["journal_source"] = [r[5] for r in rows]
    return gl


def test_payroll_by_cycle_nets_credits_and_splits_wages_from_benefits(cfg):
    ucp = "UCD UCPath"
    gl = _gl(cfg, [
        ("12100", "500100", "2024-01-31", 5000.0, MONTHLY, ucp),
        ("12100", "508000", "2024-01-31", 1500.0, MONTHLY, ucp),
        ("12100", "508301", "2024-01-31", -200.0, MONTHLY, ucp),          # vacation credit lowers benefits
        ("12100", "501000", "2024-01-06", 800.0, BIWEEKLY, ucp),
        ("12100", "508000", "2024-01-06", 100.0, BIWEEKLY, ucp),
        ("12100", "500100", "2024-01-20", 300.0, "Payroll correction", "Spreadsheet"),
        ("12100", "522400", "2024-01-20", 999.0, MONTHLY, ucp),           # not a payroll account
        ("20700", "500100", "2024-01-20", 999.0, MONTHLY, ucp),           # outside the core's funds? kept only if in gl
        ("12100", "500100", "2024-08-31", 5100.0, MONTHLY.replace("240131", "240831"), ucp),
    ])
    gl = gl[gl["fund"] == "12100"]
    rows = {(r["fy"], r["cycle"]): r for r in G.payroll_by_cycle(gl, cfg)}
    m = rows[(2024, "monthly")]
    assert (m["wages"], m["benefits"], m["other"]) == (5000.0, 1300.0, 0.0)
    assert m["total"] == 6300.0 and m["lines"] == 3
    b = rows[(2024, "biweekly")]
    assert (b["wages"], b["benefits"], b["total"]) == (800.0, 100.0, 900.0)
    o = rows[(2024, "other")]
    assert o["total"] == 300.0 and o["label"] == "Other payroll journals and adjustments"
    assert rows[(2025, "monthly")]["total"] == 5100.0
    assert (2025, "biweekly") not in rows
    total = sum(r["total"] for r in G.payroll_by_cycle(gl, cfg))
    assert total == pytest.approx(gl[gl["account"].str.startswith("50")]["amount"].sum())   # nothing lost or doubled


def test_payroll_by_cycle_with_no_payroll_lines(cfg):
    gl = _gl(cfg, [("12100", "522400", "2024-01-20", 10.0, "J", "Payables")])
    assert G.payroll_by_cycle(gl, cfg) == []
    assert G.payroll_by_cycle(gl.iloc[0:0], cfg) == []


def test_a_ledger_with_no_source_column_values_still_works(cfg):
    from conftest import make_gl as mk
    gl = mk([("12100", "500100", "2024-01-31", 10.0)], cfg)       # journal_source is blank
    gl["journal_name"] = MONTHLY
    assert G.payroll_by_cycle(gl, cfg)[0]["cycle"] == "monthly"


def test_the_gl_loader_reads_the_journal_source(tmp_path):
    from conftest import PAGE_COLS, page_row, write_sheet
    r = page_row("12100", "500100", "2024-01-31", 10.0, jname=MONTHLY)
    r["Journal Source"] = "UCD UCPath"
    df = G.read_gl_file(write_sheet(tmp_path / "gl.xlsx", PAGE_COLS, [r]))
    assert df.loc[0, "journal_source"] == "UCD UCPath"
