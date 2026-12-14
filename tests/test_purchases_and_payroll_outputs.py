"""The purchases, payroll-by-pay-cycle and card-vendor tables as they reach the dashboard and the agent files."""
import json
import re
import shutil

import pandas as pd
import pytest

from conftest import SAMPLE
from core_financials.pipeline import run_build

PEOPLE = ["Pat Example", "Sam Placeholder", "Requester Example", "Buyer Example"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("core") / "core"
    shutil.copytree(SAMPLE, folder, ignore=shutil.ignore_patterns("out"))
    run_build(folder)
    return folder / "out"


def _data(path):
    m = re.search(r"const DATA = (\{.*?\});\n", path.read_text(encoding="utf-8"), flags=re.S)
    return json.loads(m.group(1))


def test_sample_exercises_every_new_table(built):
    ag = json.loads((built / "internal/data/dashboard.json").read_text(encoding="utf-8"))["aggie"]
    assert len(ag["purchases"]) >= 2 and all(r["freight"] > 0 for r in ag["purchases"][:2])
    flags = {r["item"]: r["flag"] for r in ag["price_history"]}
    assert flags["Acetonitrile, LC-MS grade"] == "check unit or pack size"
    assert flags["Formic acid, ampule"] == "check unit or pack size"
    assert flags["Trypsin, sequencing grade, 100 ug"] == ""
    assert any(r["catalog"] == "" for r in ag["price_history"]) and any(r["catalog"] for r in ag["price_history"])
    assert {r["cycle"] for r in ag["payroll_by_cycle"]} == {"monthly", "biweekly", "other"}
    vendors = {r["vendor"] for r in ag["glide_vendors"]}
    assert {"Corner Cafe", "Amazon.com", "Sample Bistro", "Office Depot", "(no merchant listed)"} <= vendors


def test_canceled_order_is_not_in_purchases(built):
    lines = pd.read_csv(built / "internal/data/purchases.csv")
    assert "Autosampler vials, pack of 100" not in set(lines["item"])
    assert "CANCELED" not in set(lines["status"]) and len(lines) > 50
    assert {"created", "po", "supplier", "item", "catalog", "unit_price", "tax", "line_total", "freight"} <= set(lines)


def test_payroll_table_adds_up_to_the_ledger(built):
    pay = pd.read_csv(built / "internal/data/payroll_by_cycle.csv")
    led = pd.read_csv(built / "internal/data/ledger.csv", dtype={"account": str})
    pers = led[(led["role"] == "expense") & led["account"].str.startswith("50")]
    assert pay["total"].sum() == pytest.approx(pers["amount"].sum(), abs=0.01)
    assert (pay[["wages", "benefits", "other"]].sum(axis=1) - pay["total"]).abs().max() < 0.01
    # the vacation usage credit makes monthly benefits smaller than the sum of its debit lines
    m = pay[(pay["cycle"] == "monthly") & (pay["fy"] == 2025)].iloc[0]
    debits = pers[(pers["fy"] == 2025) & (pers["account"].str.startswith("508")) & (pers["amount"] > 0)]
    assert m["benefits"] < debits["amount"].sum()


def test_full_dashboard_has_payroll_and_says_it_is_a_pay_group_staff_edition_has_none(built):
    full, staff = _data(built / "dashboard.html"), _data(built / "dashboard_STAFF.html")
    assert full["aggie"]["payroll_by_cycle"] and "payroll_by_cycle" not in staff["aggie"]
    html = (built / "dashboard.html").read_text(encoding="utf-8")
    assert "a pay group, not a named person" in html and "UCPath labor report" in html
    assert "Monthly payroll (salaried)" in html
    assert "Monthly payroll (salaried)" not in (built / "dashboard_STAFF.html").read_text(encoding="utf-8")
    # purchases and card vendors are in both editions
    assert staff["aggie"]["purchases"] and staff["aggie"]["glide_vendors"] and staff["aggie"]["price_history"]
    assert 'section("purchases"' in html and "ph-q" in html


def test_agents_file_documents_the_new_tables_and_warns_about_pack_size_and_pay_groups(built):
    text = (built / "AGENTS.md").read_text(encoding="utf-8")
    for name in ["purchases.csv", "price_history.csv", "payroll_by_cycle.csv", "card_vendors.csv"]:
        assert f"`internal/data/{name}`" in text and (built / "internal/data" / name).exists()
    assert "check unit or pack size" in text
    assert "a pay group, not a person" in text and "UCPath labor report" in text
    assert "Cardholder names are never read" in text


def test_no_person_names_from_the_exports_reach_any_text_output(built):
    for p in built.rglob("*"):
        if p.is_file() and p.suffix in {".html", ".csv", ".json", ".md"}:
            text = p.read_text(encoding="utf-8", errors="ignore")
            for name in PEOPLE:
                assert name not in text, f"{name} in {p.relative_to(built)}"


def test_a_build_without_the_po_report_says_what_is_missing(tmp_path):
    folder = tmp_path / "core"
    shutil.copytree(SAMPLE, folder, ignore=shutil.ignore_patterns("out"))
    for f in folder.glob("po_spend*"):
        f.unlink()
    run_build(folder)
    d = _data(folder / "out/dashboard.html")
    assert "purchases" in d["missing"] and "price_history" not in d["aggie"]
    assert not (folder / "out/internal/data/purchases.csv").exists()
    assert (folder / "out/internal/data/payroll_by_cycle.csv").exists()
