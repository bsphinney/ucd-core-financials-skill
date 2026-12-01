"""The publications check's web page: publications.html, written next to the workbook."""
import json
import re

import pandas as pd

from core_financials import paper_page as PP
from core_financials import publications as P

S = P.settings({"core_names": ["Example Proteomics Core"], "other_facilities": ["Example Metabolomics Center"],
                "technique_terms": ["mass spectrometry"], "core_staff": ["Varga", "Halloran"],
                "core_grants": [{"instrument": "Lumos", "ack": ["S10OD000001"]}]})


def _row(pmid, status, staff="", group="Okafor, Grace", title=None):
    return {"group": group, "matched": "Okafor G (PI)", "date": "2026-01-05", "title": title or f"T{pmid}",
            "journal": "J", "pmid": pmid, "pmcid": "", "doi": "", "link": f"https://example.org/{pmid}",
            "status": status, "lab_orders": "2024-01-01 → 2025-01-01", "staff": staff, "preprint": False}


FU = pd.DataFrame([{"group": "Ngata, Ann", "submitters": "Ann Ngata", "first_order": pd.Timestamp("2024-02-01"),
                    "last_order": pd.Timestamp("2025-03-01"), "services": "LC-MSMS", "papers_before": 0}])
ASK = {"verdict": "likely_core", "confidence": "high", "where": "Davis, Lumos", "evidence": "e",
       "action": "Ask the lab"}


def test_page_data_codes_each_paper():
    rows = [_row("1", P.NAMED), _row("2", P.NOT_NAMED), _row("3", P.NAMED, staff="Varga")]
    methods = {"3": {"methods": P.MC_NOT, "methods_detail": "Read: one line"}}
    d = PP.page_data(rows, FU, verdicts={"2": ASK}, methods=methods)
    p = {x["pmid"]: x for x in d["papers"]}
    assert (p["1"]["s"], p["1"]["cr"], p["1"]["st"]) == ("named", True, "")
    assert (p["2"]["s"], p["2"]["v"], p["2"]["va"], p["2"]["cr"]) == ("flag", "likely_core", "Ask the lab", False)
    assert (p["3"]["m"], p["3"]["md"], p["3"]["st"]) == ("not", "Read: one line", "Varga")
    assert d["follow"] == [{"lab": "Ngata, Ann", "sub": "Ann Ngata", "f": "2024-02-01", "l": "2025-03-01",
                            "svc": "LC-MSMS"}]


def test_library_leaves_out_papers_already_reviewed():
    lib = [{"key": "2", "title": "T2", "lab": "x", "date": "2026", "journal": "J", "pmid": "2", "doi": ""},
           {"key": "9", "title": "T9", "lab": "x", "date": "2026", "journal": "J", "pmid": "9", "doi": "10.1/9"}]
    d = PP.page_data([_row("2", P.CANT_CHECK)], FU, verdicts={"2": ASK}, library=lib)
    assert [x["t"] for x in d["library"]] == ["T9"]


def test_page_is_one_self_contained_file_with_the_cores_own_names(tmp_path):
    rows = [_row("1", P.NAMED, title="Odd </script> title"), _row("2", P.NOT_NAMED)]
    path = tmp_path / "publications.html"
    PP.write_page(path, rows, FU, S, "Example Proteomics Core", verdicts={"2": ASK}, n_people=12,
                  orders_span=("2020-07-01", "2026-04-30"))
    html = path.read_text()
    assert "fetch(" not in html
    assert html.count("</script>") == html.count("<script")
    for text in ("Example Proteomics Core", "Varga", "Halloran", "Example Metabolomics Center", "Lumos",
                 "mass spectrometry", "July 2020", "April 2026"):
        assert text in html, text
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
                      .group(1).replace("<\\/", "</"))
    assert len(data["papers"]) == 2 and data["meta"]["people"] == 12


def test_methods_judged_from_excerpts_are_labelled():
    recs = [{"key": "a", "date": "2024-01-01", "grant_instruments": ["Lumos"], "grant_lines": [],
             "n_ms_paragraphs": 2, "instruments": ["Lumos"]}]
    reviews = {"a": {"our_core": "yes", "methods": "core_written", "evidence": "full text", "basis": "excerpts"}}
    assert P.classify_methods(recs, reviews)["a"]["methods_detail"] == "From excerpts only: full text"


def test_example_page_in_docs_is_current(tmp_path):
    """docs/paper-check-example.html is what sample_data/paper_check_example.py writes today."""
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("ex", root / "sample_data" / "paper_check_example.py")
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    out = ex.write(tmp_path / "x.html")
    assert out.read_text() == (root / "docs" / "paper-check-example.html").read_text()
    assert "simulated data" in out.read_text()


def test_markup_or_missing_values_in_the_data_cannot_break_the_page(tmp_path):
    r = _row("1", P.NAMED, title="Odd <!--<script> title")
    r["journal"] = float("nan")
    path = PP.write_page(tmp_path / "p.html", [r], FU, S, "X Core", orders_span=(pd.NaT, pd.NaT))
    blob = re.search(r'<script id="data" type="application/json">(.*?)</script>', path.read_text(), re.S).group(1)
    assert "<" not in blob and "NaN" not in blob
    data = json.loads(blob)
    assert data["papers"][0]["t"] == "Odd <!--<script> title" and data["papers"][0]["j"] == ""
    assert data["meta"]["from"] == ""


def test_page_has_summary_figures_each_with_a_table_view(tmp_path):
    path = PP.write_page(tmp_path / "p.html", [_row("1", P.NAMED)], FU, S, "X Core")
    html = path.read_text()
    for fig in ("fig-landed", "fig-years", "fig-follow", "fig-methods", "fig-staff", "fig-lag"):
        assert f'id="{fig}"' in html, fig
    assert html.count('class="tv"') == 6


def test_meta_carries_the_export_start_date_for_the_charts(tmp_path):
    path = PP.write_page(tmp_path / "p.html", [_row("1", P.NAMED)], FU, S, "X Core",
                         orders_span=(pd.Timestamp("2020-07-01"), pd.Timestamp("2026-04-30")))
    blob = re.search(r'<script id="data" type="application/json">(.*?)</script>', path.read_text(), re.S).group(1)
    meta = json.loads(blob)["meta"]
    assert meta["from_date"] == "2020-07-01" and meta["built_date"]


def test_the_five_groups_in_the_summary_bar_are_defined_on_the_page():
    html = PP.TEMPLATE.read_text(encoding="utf-8")
    assert 'id="fig-landed-defs"' in html
    for name in ("Credits the core", "Most likely ours, not credited", "Done elsewhere",
                 "No new data of the core's kind", "Not settled: unread or unclear"):
        assert html.count(f'["{name}","') == 1                    # one name and its meaning, used for both
    assert "What each group means" in html
