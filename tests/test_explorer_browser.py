"""The Explore panel and the grouped navigation in a real browser (headless Chrome). Skipped when Chrome is not installed."""
import html as htmllib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import SAMPLE
from core_financials.pipeline import run_build

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"]
CHROME = next((c for c in (shutil.which(x) or (x if Path(x).exists() else None) for x in CANDIDATES) if c), None)
needs_chrome = pytest.mark.skipif(CHROME is None, reason="Chrome is not installed, so the page was NOT run in a browser")
GROUP_ORDER = ["Explore", "Money in and out", "Balances and outlook", "Spending detail", "Customers", "Help"]


def _run(page: Path, tmp: Path) -> dict:
    scenario = (ROOT / "tests" / "js" / "browser_scenario.js").read_text(encoding="utf-8")
    test_page = tmp / ("run_" + page.stem + ".html")
    test_page.write_text(page.read_text(encoding="utf-8").replace("</body>", "<script>\n" + scenario + "\n</script></body>"), encoding="utf-8")
    res = subprocess.run([CHROME, "--headless=new", f"--user-data-dir={tmp / 'profile'}", "--no-first-run", "--disable-extensions",
                          "--disable-gpu", "--window-size=1300,1000", "--virtual-time-budget=25000", "--dump-dom", test_page.as_uri()],
                         capture_output=True, text=True, timeout=180)
    found = re.findall(r'<pre id="__result">(.*?)</pre>', res.stdout, re.S)
    m = found[-1] if found else None
    assert m, "the page did not finish its script in Chrome:\n" + res.stderr[-800:]
    return json.loads(htmllib.unescape(m))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    base = tmp_path_factory.mktemp("browser")
    full = base / "full"
    shutil.copytree(SAMPLE, full, ignore=shutil.ignore_patterns("out"))
    run_build(full)
    glonly = base / "glonly"
    glonly.mkdir()
    shutil.copy(SAMPLE / "core-config.yaml", glonly)
    shutil.copy(SAMPLE / "gl_page_2024-01_to_2026-09.xlsx", glonly)
    run_build(glonly)
    out = {}
    for name, page in (("full", full / "out/dashboard.html"), ("staff", full / "out/dashboard_STAFF.html"), ("glonly", glonly / "out/dashboard.html")):
        d = base / ("run_" + name)
        d.mkdir()
        shutil.copy(page, d / page.name)
        out[name] = _run(d / page.name, d)
    return out


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff", "glonly"])
def test_navigation_lists_every_section_once_and_every_link_points_at_an_id(runs, name):
    r = runs[name]
    assert not r.get("error"), r.get("error")
    assert r["errors"] == []
    ids = r["navIds"]
    assert len(ids) == len(set(ids)), "a section is linked twice"
    assert set(r["sectionIds"]) <= set(ids), set(r["sectionIds"]) - set(ids)
    assert set(ids) - set(r["sectionIds"]) <= {"checks-banner"}
    assert r["badLinks"] == []                                             # every link (including the Explore ones) has a target
    names = [g.split(":")[0] for g in r["groups"]]
    assert names == [g for g in GROUP_ORDER if g in names] and names[0] == "Explore"
    assert r["firstGroupTop"] < 300                                        # visible without scrolling
    # page order follows the navigation order
    order = r["sectionIds"]
    assert order.index("overview") < order.index("net") < order.index("purchases" if "purchases" in order else "assessment") < order.index("notes")
    assert r["checksBeforeExplore"] and r["exploreBeforeContent"]


@needs_chrome
def test_the_staff_edition_only_links_sections_that_exist_there(runs):
    assert "payroll" not in runs["staff"]["sectionIds"] and "payroll" in runs["full"]["sectionIds"]
    assert "payroll" not in runs["staff"]["navIds"]
    assert "usership" in runs["glonly"]["navIds"]               # a section that only says "add the report" is still a section, and is linked
    assert [t for t in runs["glonly"]["tabs"]] == ["Statement", "Transactions", "Analyze", "Assessment by month"]


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff"])
def test_each_tab_renders_and_one_is_visible_at_a_time(runs, name):
    r = runs[name]
    assert r["tabs"] == ["Statement", "Transactions", "Analyze", "Purchases", "Assessment by month"]
    for tab, t in r["tab"].items():
        assert t["visible"] and t["openPanels"] == 1 and t["sel"] == "true" and t["rows"] > 5 and t["hash"].startswith("#explore/" + tab), tab
    assert r["tab"]["statement"]["canvas"] == 1
    assert r["sticky"] == "sticky"
    assert r["arrow"] == "Transactions" and r["navTab"] == "Analyze"        # arrow keys move between tabs; a nav link opens its tab
    assert any(k.startswith("ucdcf-ui") for k in r["stored"])


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff"])
def test_clicking_a_month_or_bar_or_category_filters_the_transactions_grid(runs, name):
    r = runs[name]
    assert r["chart"]["labels"] == 12 and r["chart"]["datasets"][:2] == ["Money in", "Money out"]
    if name == "full":
        assert r["chart"]["datasets"][2].startswith("Running balance")     # the P&L backs a balance for FY2026
    m = r["afterMonth"]
    assert m["tab"] == "Transactions" and m["chip"].startswith("Showing: Month: Jul 2025") and m["rows"] > 5 and m["allInMonth"]
    assert r["afterClear"]["chip"] is False
    assert r["afterBar"]["tab"] == "Transactions" and r["afterBar"]["chip"].startswith("Showing: Month: Sep 2025")
    assert r["afterCategory"]["tab"] == "Transactions" and r["afterCategory"]["chip"].startswith("Showing: Category: ")


@needs_chrome
def test_fund_cards_select_a_fund_and_the_view_follows(runs):
    r = runs["full"]
    assert len(r["cards"]) == 4 and r["cards"][0].startswith("All funds") and "closing $88,170" in r["cards"][0]
    assert r["fundClick"]["pressed"] == ["false", "true", "false", "false"] and "fund=12100" in r["fundClick"]["hash"]
    assert "net before personnel costs" in " ".join(runs["staff"]["cards"][1:])


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff"])
def test_analyze_tab_extras(runs, name):
    a = runs[name]["analyze"]
    assert a["rows"] >= 5 and a["sbar"] == a["rows"] and a["lc"] == a["rows"] and a["largest"] == 15
    assert runs[name]["selbar"].startswith("2 rows selected") and runs[name]["selList"]["tab"] == "Transactions"
    assert "selected rows" in runs[name]["selList"]["chip"]
    assert runs[name]["expanded"] > 0 and runs[name]["showtx"]["tab"] == "Transactions"
    assert runs[name]["yoy"]["cols"][-2:] == ["Change", "Change %"] and runs[name]["yoy"]["colored"] > 0
    assert "split=yoy" in runs[name]["yoy"]["hash"] and runs[name]["dim"]["hashHasDim"]
    p = runs[name]["pct"]
    assert p == {"dollar": False, "selbar": True, "lists": 0, "clickRows": 0, "boxes": 0}      # percentages only: no dollars, no selection, no lists
    if name == "full":
        assert a["recurring"] > 0 and a["spark"] == a["rows"]
    else:
        assert a["recurring"] == 0                                         # no vendor names or line text to recognise a repeat by


@needs_chrome
def test_global_search_follows_the_tab(runs):
    r = runs["full"]
    assert r["search"]["tab"] == "Transactions" and r["search"]["count"].startswith("60 matching lines")
    assert r["purchases"]["n0"].startswith("24 order lines") and r["purchases"]["n1"].startswith("0 order lines")


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff"])
def test_search_results_are_drawn_as_bars_that_add_up(runs, name):
    r = runs[name]
    assert r["txBars"]["title"].startswith("Matching lines by month") and r["txBars"]["sets"][0] == "Money out" and r["txBars"]["n"] >= 12
    px = r["pxBars"]
    assert px["month"]["n"] > px["fy"]["n"] >= 1 and abs(px["month"]["sum"] - px["fy"]["sum"]) < 0.01
    assert px["total"] == f"${px['month']['sum']:,.0f}"                     # the bars add up to the Total above them


@needs_chrome
def test_export_to_agent_points_at_the_data_and_the_staff_edition_only_at_itself(runs):
    full, staff = runs["full"]["agent"]["text"], runs["staff"]["agent"]["text"]
    assert "What changed?" in full and "lab supplies" in full and "AGENTS.md" in full and "internal/data/ledger.csv" in full
    assert "dashboard_STAFF.html" in staff and "AGENTS.md" not in staff and "internal/data" not in staff
    assert "Saved" in runs["full"]["agent"]["msg"]


def test_the_folder_path_is_never_in_the_staff_edition(tmp_path):
    folder = tmp_path / "agentcore"
    shutil.copytree(Path(__file__).resolve().parents[1] / "sample_data" / "example_core", folder)
    run_build(folder)
    full, staff = ((folder / "out" / n).read_text(encoding="utf-8") for n in ("dashboard.html", "dashboard_STAFF.html"))
    assert '"agent":{"folder":' in full and "agentcore" in full
    assert '"agent":{' not in staff and "agentcore" not in staff


@needs_chrome
@pytest.mark.parametrize("name", ["full", "staff"])
def test_purchases_by_category_and_the_check_these_list(runs, name):
    g = runs[name]["pxGroups"]
    assert "Uncategorized" in g["names"] and g["detail"] >= 1 and set(g["bars"]["sets"]) <= set(g["names"])
    assert f"${g['bars']['sum']:,.0f}" == runs[name]["pxBars"]["total"]
    c = runs[name]["pxChecks"]
    if not c["hidden"]:
        assert c["text"].startswith("Check these: ") and c["after"] != c["text"] and c["kept"]
