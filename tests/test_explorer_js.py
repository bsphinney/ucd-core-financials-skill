"""Runs the explorer's JavaScript tests in Node, and checks the finished page's script. Skipped when node is not installed."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed, so the explorer's JavaScript was NOT tested")


@needs_node
def test_explorer_logic_in_node():
    r = subprocess.run([NODE, "--test", "--test-reporter=tap", str(ROOT / "tests" / "js" / "explorer.test.js")], capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1500:]
    summary = re.findall(r"^# (tests|pass|fail) (\d+)", r.stdout, flags=re.M)
    print(dict(summary))
    assert dict(summary)["fail"] == "0" and int(dict(summary)["pass"]) >= 20


def _scripts(html):
    return re.findall(r"<script>\n(.*?)</script>", html, flags=re.S)


@needs_node
def test_the_inlined_script_is_valid_javascript(tmp_path, sample):
    from core_financials import finance as F
    from core_financials.dashboard import build_dashboard_data, write_dashboard
    fin = F.compute_finance(sample["gl"], sample["cfg"], None, pnl=sample["balances"])
    for staff in (False, True):
        html = write_dashboard(build_dashboard_data(fin, sample["use"], {}, [], sample["cfg"], staff=staff, gl=sample["gl"]),
                               sample["cfg"], tmp_path / f"d{staff}.html").read_text(encoding="utf-8")
        scripts = _scripts(html)
        assert len(scripts) == 5                                           # chart.js, treemap, sankey, explorer logic, the page
        for i, js in enumerate(scripts):
            f = tmp_path / f"s{staff}{i}.js"
            f.write_text(js, encoding="utf-8")
            r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
            assert r.returncode == 0, (staff, i, r.stderr[:1500])
        assert "/*__" not in html and "<!--__" not in html                 # every template marker was filled


@needs_node
def test_pivot_over_the_built_20000_line_page_is_fast(big):
    _, paths = big
    r = subprocess.run([NODE, str(ROOT / "tests" / "js" / "page_perf.js"), str(paths[False])], capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    print(out)
    assert out["lines"] == 20000
    assert out["pivot_ms"] < 500, out
    assert out["percent_total"] == pytest.approx(1.0)


def test_explorer_code_makes_no_network_requests():
    for name in ("explorer.js", "explorer_ui.js"):
        text = (ROOT / "assets" / name).read_text(encoding="utf-8")
        for bad in ("fetch(", "XMLHttpRequest", "http://", "https://", "import(", "eval(", "new Function", "document.write",
                    "sendBeacon", "WebSocket"):
            assert bad not in text, (name, bad)
        assert "</script" not in text and "<!--" not in text, name


@needs_node
def test_statement_closing_balance_is_the_departments_own_ending_balance(tmp_path, sample):
    """For the whole fiscal year the P&L covers, the page's closing balance must equal the P&L's ending balance."""
    from core_financials import finance as F
    from core_financials.dashboard import build_dashboard_data, write_dashboard
    fin = F.compute_finance(sample["gl"], sample["cfg"], None, pnl=sample["balances"])
    assert fin["bridge"]["pnl_fy"] == 2026
    for staff in (False, True):
        html = write_dashboard(build_dashboard_data(fin, None, {}, [], sample["cfg"], staff=staff, gl=sample["gl"]),
                               sample["cfg"], tmp_path / f"s{staff}.html")

        def run(a, b):
            r = subprocess.run([NODE, str(ROOT / "tests" / "js" / "page_statement.js"), str(html), a, b], capture_output=True,
                               text=True, timeout=60)
            assert r.returncode == 0, r.stderr
            return json.loads(r.stdout)

        year = run("2025-07-01", "2026-06-30")
        assert year["opening"] == pytest.approx(fin["bridge"]["steps"][0]["amount"])
        assert year["closing"] == pytest.approx(fin["bridge"]["pnl_ending"], abs=1.0), staff
        # two years in a row chain: the second year opens where the first closes
        nxt = run("2024-07-01", "2025-06-30")
        assert nxt["closing"] == pytest.approx(year["opening"])
        # months part-way through a year get a balance in the full edition and an honest "no" in the staff edition
        mid = run("2026-01-01", "2026-03-31")
        if staff:
            assert mid["opening"] is None and "yearly totals" in mid["why"]
        else:
            assert mid["closing"] == pytest.approx(mid["opening"] + mid["net"])
        # the first, partial fiscal year can't be given a balance
        assert run("2024-01-05", "2024-06-30")["opening"] is None
