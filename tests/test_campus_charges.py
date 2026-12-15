"""Charges from other campus units: which ledger lines count, who they are from, and what gets marked."""
import pandas as pd
import pytest

from core_financials import campus_charges as C
from core_financials.config import load_config
from core_financials.gl import COLUMNS, classify


def ledger(cfg, rows):
    """rows: dicts with account, date, amount and any of name, line, source, cat, supplier."""
    recs = [{**{c: "" for c in COLUMNS}, "fund": "12100", "account": r["account"], "account_desc": "A",
             "journal_name": r.get("name", ""), "line_desc": r.get("line", ""), "journal_source": r.get("source", "Manual"),
             "journal_category": r.get("cat", "X"), "supplier": r.get("supplier", ""), "date": pd.Timestamp(r["date"]),
             "amount": float(r["amount"]), "layout": "page"} for r in rows]
    return classify(pd.DataFrame(recs), cfg)


def by_name(cfg, rows, staff=False):
    gl = ledger(cfg, rows)
    s = C.summarize(C.find(gl, cfg), gl, staff)
    return {p["provider"]: p for p in s["providers"]} if s else {}


def monthly(start, amounts, name="PPMS18-HPCCore-1"):
    return [{"account": "770003", "date": d, "amount": a, "name": name}
            for d, a in zip(pd.date_range(start, periods=len(amounts), freq="MS"), amounts)]


def test_only_campus_lines_count(cfg):
    got = C.find(ledger(cfg, [
        {"account": "770003", "date": "2025-03-01", "amount": 10, "name": "PPMS18-HPCCore-1"},
        {"account": "530601", "date": "2025-03-02", "amount": 11, "source": "UCD Touch Net"},
        {"account": "522400", "date": "2025-03-03", "amount": 12, "cat": "870000D_EXPENSE_TRANSFER", "name": "Gas"},
        {"account": "522400", "date": "2025-03-04", "amount": 13, "source": "Payables", "supplier": "Regents of the University of California"},
        {"account": "770009", "date": "2025-03-05", "amount": 99},                                   # the income assessment
        {"account": "508000", "date": "2025-03-06", "amount": 99, "source": "UCD UCPath"},           # payroll
        {"account": "540100", "date": "2025-03-07", "amount": 99, "source": "UCD Concur"},           # travel, cards
        {"account": "522400", "date": "2025-03-08", "amount": 99, "source": "Payables", "supplier": "Acme"},
        {"account": "775000", "date": "2025-03-09", "amount": -99, "source": "UCD Internal Transfers"},  # our own income
    ]), cfg)
    assert list(got["amount"]) == [10, 11, 12, 13]


def test_senders_are_named_and_the_unknown_stay_unknown(cfg):
    p = by_name(cfg, [
        {"account": "770003", "date": "2025-03-01", "amount": 10, "name": "PPMS18-HPCCore-1"},
        {"account": "770003", "date": "2025-03-01", "amount": 10, "name": "PPMS7-FlowCyt-22"},
        {"account": "770003", "date": "2025-03-01", "amount": 10, "name": "XQBILL October2024 UCD Recharge"},
        {"account": "522400", "date": "2025-03-01", "amount": 5, "cat": "XTST001_EXPENSE_TRANSFER", "source": "UCD Internal Transfers"}])
    assert p["High Performance Computing Core (HPC)"]["identified"]
    assert p["FlowCyt (campus core, billed in PPMS)"]["identified"]
    unknown = [n for n, r in p.items() if not r["identified"]]
    assert len(unknown) == 1 and "XQBILL" in unknown[0]
    assert p[C.OWN]["own"] and not p[C.OWN]["new"]


def test_the_cores_own_names_win(tmp_path):
    f = tmp_path / "core-config.yaml"
    f.write_text('core_name: "T"\nfinancial_department: "XTST001"\nfunds:\n  "12100": {label: R, role: operating}\n'
                 'campus_charge_providers:\n  - {name: "Glass Shop", match: "glsshp"}\n')
    cfg = load_config(f)
    p = by_name(cfg, [{"account": "770002", "date": "2025-03-01", "amount": 10, "name": "GLSSHP 0301"}])
    assert list(p) == ["Glass Shop"]


def test_every_charge_gets_a_type_even_when_the_sender_is_unknown(cfg):
    gl = ledger(cfg, [
        {"account": "770003", "date": "2025-03-01", "amount": 10, "name": "PPMS18-HPCCore-1"},
        {"account": "770003", "date": "2025-03-02", "amount": 20, "name": "Request 1", "line": "INCORRECT CHARGE. REF: ORDER 5"},
        {"account": "770011", "date": "2025-03-03", "amount": 30, "name": "ZZ_WKSHP_0303"},
        {"account": "770002", "date": "2025-03-04", "amount": 40, "name": "QQQ"}])
    d = C.find(gl, cfg)
    assert list(d["type"]) == ["Computing and data", "Refunds of our own bills", "Courses and workshops", "Other"]
    s = C.summarize(d, gl)
    assert sum(t["total"] for t in s["types"]) == s["total"] == 100
    assert list(dict.fromkeys(p["type"] for p in s["providers"])) == [t["type"] for t in s["types"]]


def test_a_bad_rule_names_the_setting(tmp_path):
    f = tmp_path / "core-config.yaml"
    f.write_text('core_name: "T"\nfunds:\n  "12100": {label: R, role: operating}\ncampus_charge_providers: "HPC"\n')
    with pytest.raises(ValueError, match="campus_charge_providers"):
        load_config(f)


def test_a_steady_increase_is_marked_and_a_varying_bill_is_not(cfg):
    up = by_name(cfg, monthly("2025-01-01", [100] * 8 + [120] * 4))["High Performance Computing Core (HPC)"]
    assert up["rise"] == {"from": 100, "to": 120, "pct": 0.2, "since": "2025-09"}
    assert up["regular"]
    assert by_name(cfg, monthly("2025-01-01", [100, 20, 300, 80, 90, 10, 200, 100, 400]))["High Performance Computing Core (HPC)"]["rise"] is None


def test_an_increase_is_measured_from_the_old_price_even_after_months_at_the_new_one(cfg):
    p = by_name(cfg, monthly("2025-01-01", [100, 100, 200, 100, 100, 120, 120, 120, 120, 120]))
    assert p["High Performance Computing Core (HPC)"]["rise"] == {"from": 100, "to": 120, "pct": 0.2, "since": "2025-06"}


def test_new_needs_an_earlier_ledger(cfg):
    late = {"account": "770005", "date": "2025-11-01", "amount": 50, "name": "PG Farm"}
    name = "Library (PG Farm databases)"
    assert by_name(cfg, [{"account": "522400", "date": "2024-01-01", "amount": 1}, late])[name]["new"]
    assert not by_name(cfg, [late])[name]["new"]          # the ledger starts here, so "new" can't be known


def test_totals_match_the_lines_and_credits_show(cfg):
    p = by_name(cfg, monthly("2025-01-01", [100, -30, 50]))["High Performance Computing Core (HPC)"]
    assert (p["charged"], p["credits"], p["total"], p["months"]) == (150, -30, 120, 2)
    assert p["total"] == sum(d["amount"] for d in p["detail"]) == sum(p["by_fy"].values())


def test_staff_edition_has_no_journal_text(cfg):
    p = by_name(cfg, [{"account": "770003", "date": "2025-03-01", "amount": 10, "name": "Refund Pat Example", "line": "Pat Example"}], staff=True)
    assert list(p) == [C.OTHER]
    assert "Pat" not in str(p) and "detail" not in p[C.OTHER]


def test_no_campus_charges_means_no_section(cfg):
    assert by_name(cfg, [{"account": "522400", "date": "2025-03-01", "amount": 10}]) == {}
