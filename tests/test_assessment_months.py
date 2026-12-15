"""Month-by-month campus assessment table, and the opening balances the Department P&L can honestly give."""
import pandas as pd
import pytest

from conftest import make_gl
from core_financials import finance as F


def test_no_balance_without_the_pnl(sample):
    fin = F.compute_finance(sample["gl"], sample["cfg"], None)
    assert fin["fy_opening"] == {}


def test_a_year_missing_a_month_gets_no_opening_balance(cfg):
    rows = []
    for m in pd.date_range("2024-07-01", "2025-06-01", freq="MS"):
        if m.month != 11:                                                  # no lines at all in Nov 2024
            rows += [("12100", "410000", m + pd.Timedelta(days=9), -1000), ("12100", "522400", m + pd.Timedelta(days=9), 400)]
    gl = make_gl(rows, cfg)
    pnl = [{"fund": "12100", "project": "", "beginning": -500.0, "revenue": -10000.0, "expense": 4400.0, "ending": -6100.0}]
    assert F.fy_opening(gl, pnl) == {}


def _assessment_gl(cfg):
    gl = make_gl([("12100", "410000", "2024-02-10", -1000), ("12100", "410000", "2024-03-10", -2000),
                  ("12100", "770009", "2024-03-31", 150), ("12100", "770009", "2024-03-31", 299),
                  ("12100", "410000", "2024-04-10", -500), ("12100", "410000", "2024-01-10", -400),
                  ("12100", "770009", "2024-02-29", 60), ("12100", "770009", "2023-12-31", 20)], cfg)
    mask = gl["account"] == "770009"
    gl.loc[mask, "journal_name"] = ["Campus Income Assessment - February 2024 X", "Campus Income Assessment - March 2024 X",
                                    "Campus Income Assessment - January 2024 X", "Campus Income Assessment - December 2023 X"]
    return gl


def test_assessment_month_table(cfg):
    a = F.assessment(_assessment_gl(cfg), cfg)
    rows = {r["month"]: r for r in a["by_month"]}
    feb = rows["2024-02"]
    assert (feb["sales"], feb["expected"], feb["charged"], feb["difference"], feb["status"], feb["posted"]) == \
        (1000.0, 150.0, 150.0, 0.0, "matches", "2024-03-31")
    mar = rows["2024-03"]
    assert (mar["expected"], mar["charged"], mar["difference"], mar["status"]) == (300.0, 299.0, -1.0, "differs")
    apr = rows["2024-04"]
    assert (apr["sales"], apr["expected"], apr["charged"], apr["status"], apr["posted"]) == (500.0, 75.0, 0.0, "not yet charged", "")
    jan = rows["2024-01"]
    assert (jan["expected"], jan["charged"], jan["status"]) == (60.0, 60.0, "matches")
    dec = rows["2023-12"]                                                     # a charge for a month with no sales
    assert dec["sales"] == 0.0 and dec["charged"] == 20.0 and dec["status"] == "differs" and not dec["has_sales"]
    assert list(rows) == sorted(rows)


def test_assessment_table_and_match_counts_agree(cfg, sample):
    for gl in (_assessment_gl(cfg), sample["gl"]):
        a = F.assessment(gl, sample["cfg"] if gl is sample["gl"] else cfg)
        sales = [r for r in a["by_month"] if r["has_sales"]]
        charged = [r for r in sales if r["status"] != "not yet charged"]
        assert a["match"]["months"] == len(charged)
        assert a["match"]["matched"] == sum(r["status"] == "matches" for r in charged)
        assert a["match"]["not_yet_posted"] == [r["month"] for r in sales if r["status"] == "not yet charged"]
        for r in a["by_month"]:
            assert r["difference"] == pytest.approx(r["charged"] - r["expected"])


def test_sample_assessment_table_has_the_planted_mismatch(sample):
    rows = F.assessment(sample["gl"], sample["cfg"])["by_month"]
    bad = [r for r in rows if r["status"] == "differs"]
    assert [r["month"] for r in bad] == ["2024-06"] and bad[0]["difference"] == pytest.approx(12.34)




def test_opening_balances_for_the_sample_come_from_the_pnl(sample):
    fin = F.compute_finance(sample["gl"], sample["cfg"], None, pnl=sample["balances"])
    # FY2024 is partial, so nothing can be rolled back to its start; FY2025-FY2027 roll through complete years
    assert set(fin["fy_opening"]) == {2025, 2026, 2027}
    assert fin["fy_opening"][2026] == pytest.approx(F.pnl_beginning(sample["gl"], sample["balances"], 2026)[0])
    assert fin["fy_opening"][2027] == pytest.approx(fin["fy_opening"][2026]
                                                  + next(r["net"] for r in fin["series_fy"] if r["key"] == "FY2026"))


def test_ledger_lines_carry_their_project(sample):
    gl = sample["gl"]
    assert set(gl["project"]) == {"AR09999901", "AR09999902"}
    assert set(gl[gl["project"] == "AR09999902"]["account"]) == {"525900"}
