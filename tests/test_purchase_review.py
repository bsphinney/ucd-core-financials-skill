"""The core's own purchase categories and the "Check these" list. Every order here is invented."""
import json
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from conftest import SAMPLE
from core_financials import purchase_review as pr
from core_financials.config import Config, load_coa, load_config, write_config_template
from core_financials.pipeline import run_build
from core_financials.query import matches, parse

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def po(*rows):
    base = {"po": "PO1", "status": "CLOSED", "supplier": "Acme", "item": "Tips", "catalog": "", "category": "41120000-Laboratory supplies",
            "qty": 1.0, "uom": "EA", "unit_price": 100.0, "tax": 0.0, "line_amount": 100.0, "line_no": "1", "dist_no": "1", "account": "522400",
            "fund": "12100", "amount": 100.0, "line_total": 100.0, "fy": 2025}
    out = pd.DataFrame([{**base, **r} for r in rows])
    out["created"] = pd.to_datetime(out["created"])
    return out


def cfg(rules=()):
    return Config(core_name="Example Core", coa=load_coa(), purchase_categories=[{"name": n, "match": m} for n, m in rules])


SEARCHES = ["", "tips", "tips OR columns", "tips columns", "acme NOT tips", "-tips", "acme -(tips OR columns)", "(tips OR columns) beta",
            "tips or columns beta", '"filter tips" OR po9', "NOT NOT tips", "tips OR", "OR tips", "(tips", "tips)", "()", "NOT", "rpt(10)",
            "(rpt(10) OR x)", '"or"', 'a"b', "- -", "tips AND OR columns", 'NOT "filter tips"', "NOT (", "((tips) OR (beta NOT rpt(10)))", '"unfinished phrase']
TEXTS = ["filter tips acme", "columns beta po9", "acme tips rpt(10)", "this or that", "unfinished phrase here", "x", ""]


@pytest.mark.skipif(NODE is None, reason="node is not installed, so the two search languages were NOT compared")
def test_rules_and_the_search_box_match_the_same_things():
    js = ("const E=require(process.argv[1]);const [q,t]=JSON.parse(process.argv[2]);"
          "console.log(JSON.stringify(q.map(x=>t.map(y=>E.matchQuery(E.parseQuery(x),y)))))")
    r = subprocess.run([NODE, "-e", js, str(ROOT / "assets/explorer.js"), json.dumps([SEARCHES, TEXTS])], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    for q, got in zip(SEARCHES, json.loads(r.stdout)):
        assert got == [matches(parse(q), t) for t in TEXTS], q


def test_first_rule_wins_freight_is_sorted_and_the_rest_is_uncategorized():
    lines = po({"created": "2025-01-01", "item": "Column 10 cm"}, {"created": "2025-01-01", "item": "Column holder"},
               {"created": "2025-01-01", "item": "Estimated shipping, columns"}, {"created": "2025-01-01", "item": "Gloves"})
    got = pr.categorize(lines, cfg([("Parts", "holder"), ("Columns", "column")]))
    assert list(got) == ["Columns", "Parts", "Freight and shipping", "Uncategorized"]
    assert list(pr.categorize(lines, cfg()))[0] == "Laboratory supplies"          # no rules: the campus category, without its code


def test_a_bad_rule_stops_the_build_with_the_rule_number(tmp_path):
    p = tmp_path / "core-config.yaml"
    write_config_template(p)
    assert load_config(p).purchase_categories == []
    text = p.read_text(encoding="utf-8")
    p.write_text(text.replace("purchase_categories: []", 'purchase_categories:\n  - {name: "Tips", match: "tips"}\n  - {name: "Oops"}'), encoding="utf-8")
    with pytest.raises(ValueError, match="rule 2"):
        load_config(p)


def test_software_in_lab_supplies_is_flagged_and_warranties_and_service_accounts_are_not():
    lines = po({"created": "2025-01-01", "item": "5 Seat Software License", "po": "A"}, {"created": "2025-01-01", "item": "Pump w/ 1 year warranty", "po": "B"},
               {"created": "2025-01-01", "item": "Annual service contract", "account": "532302", "po": "C"},
               {"created": "2025-01-01", "item": "Annual service contract", "account": "522400", "po": "D", "status": "CANCELED"})
    r = pr.review(lines, cfg())
    assert [(x["check"], x["po"]) for x in r] == [(pr.MISCODED, "A")]


def test_duplicates_need_another_po_the_same_price_and_a_month():
    same = {"item": "Trap  Column", "unit_price": 500.0, "line_total": 500.0}
    lines = po({**same, "created": "2025-01-01", "po": "A"}, {**same, "created": "2025-01-20", "po": "B", "item": "trap column"},
               {**same, "created": "2025-03-20", "po": "C"}, {**same, "created": "2025-03-25", "po": "D", "unit_price": 510.0},
               {"created": "2025-01-01", "po": "E", "item": "Cheap", "line_total": 5.0}, {"created": "2025-01-02", "po": "F", "item": "Cheap", "line_total": 5.0})
    r = [x for x in pr.review(lines, cfg()) if x["check"] == pr.DUPLICATE]
    assert [x["po"] for x in r] == ["B"] and "as A, ordered 19 days earlier" in r[0]["why"]


def test_open_orders_are_listed_once_each_with_their_whole_total():
    lines = po({"created": "2024-01-01", "po": "A", "status": "OPEN", "line_total": 10.0}, {"created": "2024-01-01", "po": "A", "status": "OPEN", "line_total": 90.0, "line_no": "2"},
               {"created": "2025-05-01", "po": "B", "status": "OPEN"}, {"created": "2025-06-01", "po": "C"})
    r = pr.review(lines, cfg())
    assert [(x["po"], x["total"]) for x in r] == [("A", 100.0)] and "1 more line)" in r[0]["item"]
    assert pr.review(lines.assign(account="501000"), cfg(), staff=True) == [] and pr.review(None, cfg()) == []


def test_categories_and_checks_reach_the_agent_files(tmp_path):
    folder = tmp_path / "core"
    shutil.copytree(SAMPLE, folder, ignore=shutil.ignore_patterns("out"))
    run_build(folder)
    data = folder / "out/internal/data"
    lines = pd.read_csv(data / "purchases.csv")
    assert {"Enzymes", "Solvents", "Freight and shipping", "Uncategorized"} <= set(lines["core_category"])
    assert list(pd.read_csv(data / "purchase_checks.csv").columns) == ["check", "date", "po", "supplier", "item", "account", "total", "why"]
    guide = (folder / "out/AGENTS.md").read_text(encoding="utf-8")
    assert "purchase_checks.csv" in guide and "from the rules in `core-config.yaml`" in guide
    assert "only\nthese are complete: FY2025." in guide                             # the sample's orders run from Dec 2023 to Apr 2026
