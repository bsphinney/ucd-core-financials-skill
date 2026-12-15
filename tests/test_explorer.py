"""The dashboard's explorer: the ledger lines it carries, the staff edition's limits, the assessment table, page size."""
import json
import re

import pandas as pd
import pytest

from conftest import make_gl
from core_financials import finance as F
from core_financials.dashboard import build_dashboard_data, write_dashboard
from core_financials.explorer import COLS, YEAR_TOTAL


def _data(html):
    return json.loads(re.search(r"const DATA = (\{.*?\});\n", html, flags=re.S).group(1))


def _unpack(x):
    """Packed lines back into a frame, the way assets/explorer.js reads them."""
    ix = {c: i for i, c in enumerate(x["cols"])}
    out = []
    for r in x["rows"]:
        a = x["accounts"][r[ix["account"]]]
        out.append({"date": r[ix["date"]], "fund": x["funds"][r[ix["fund"]]], "account": a[0], "desc": a[1], "role": a[2],
                    "category": a[3], "personnel": a[4], "source": x["dict"]["source"][r[ix["source"]]],
                    "supplier": x["dict"]["supplier"][r[ix["supplier"]]], "journal": x["dict"]["journal"][r[ix["journal"]]],
                    "ldesc": x["dict"]["desc"][r[ix["desc"]]], "project": x["dict"]["project"][r[ix["project"]]],
                    "amount": r[ix["amount"]], "fy_total": r[ix["fy_total"]]})
    return pd.DataFrame(out)


@pytest.fixture(scope="module")
def pages(sample, tmp_path_factory):
    s, out = sample, tmp_path_factory.mktemp("explorer")
    fin = F.compute_finance(s["gl"], s["cfg"], None, pnl=s["balances"])
    res = {}
    for staff in (False, True):
        d = build_dashboard_data(fin, s["use"], {}, [], s["cfg"], staff=staff, gl=s["gl"])
        html = write_dashboard(d, s["cfg"], out / f"d{int(staff)}.html").read_text(encoding="utf-8")
        res[staff] = (_data(html), html)            # what the browser reads, after JSON
    return res, fin, s


# ---------------------------------------------------------------- the lines
def test_full_edition_carries_every_ledger_line_once(pages):
    (full, _), fin, s = pages[0][False], pages[1], pages[2]
    ex = _unpack(full["explorer"])
    gl = s["gl"]
    assert len(ex) == len(gl)
    assert ex["amount"].sum() == pytest.approx(gl["amount"].sum())
    for role in gl["role"].unique():
        assert ex[ex["role"] == role]["amount"].sum() == pytest.approx(gl[gl["role"] == role]["amount"].sum()), role
    # "operating costs net of credits" is the repo's own expense total: nothing else is added or left out
    assert ex[ex["role"] == "expense"]["amount"].sum() == pytest.approx(fin["expense_total"])
    assert set(full["explorer"]["cols"]) == set(COLS)
    assert (ex["fy_total"] == 0).all()
    assert set(ex["project"]) == {"AR09999901", "AR09999902"}          # the sample has two projects
    assert full["explorer"]["data_min"] == "2024-01-05" and full["explorer"]["data_max"] == "2026-09-28"


def test_lines_are_packed_not_one_object_each(pages):
    full = pages[0][False][0]["explorer"]
    assert all(isinstance(r, list) for r in full["rows"])
    # every distinct text is stored once
    assert len(full["dict"]["journal"]) == len(set(full["dict"]["journal"]))
    assert len(full["accounts"]) == len({tuple(a) for a in full["accounts"]})


def test_fiscal_year_coverage_and_balances_come_from_python(pages):
    full = pages[0][False][0]["explorer"]
    assert full["coverage"] == {"2024": 6, "2025": 12, "2026": 12, "2027": 3}
    assert full["complete_fys"] == [2025, 2026]
    # the Department P&L gives opening balances where every year in between is complete, and only there
    assert set(full["fy_opening"]) == {"2025", "2026", "2027"}
    assert full["fy_opening"]["2026"] == pytest.approx(F.pnl_beginning(pages[2]["gl"], pages[2]["balances"], 2026)[0])


# ---------------------------------------------------------------- the staff edition
def test_staff_edition_has_no_personnel_lines_and_the_yearly_totals_it_already_shows(pages):
    (_, _), fin, s = pages[0][False], pages[1], pages[2]
    staff, _ = pages[0][True]
    full, _ = pages[0][False]
    ex = _unpack(staff["explorer"])
    pre = s["cfg"].personnel_prefixes
    lines, totals = ex[ex["fy_total"] == 0], ex[ex["fy_total"] > 0]
    assert not lines["account"].str.startswith(tuple(pre)).any() and not lines["personnel"].any()
    assert len(totals) and (totals["account"] == "").all() and totals["desc"].str.contains(YEAR_TOTAL, regex=False).all()
    # each yearly total equals the group's yearly total the staff edition shows elsewhere
    for g in staff["fin"]["expense_groups"]:
        for fy, amount in g["by_fy"].items():
            got = totals[(totals["category"] == g["name"]) & (totals["fy_total"] == int(fy))]["amount"]
            if len(got):
                assert got.sum() == pytest.approx(amount), (g["name"], fy)
    pers_groups = [g["name"] for g in staff["fin"]["expense_groups"] if g["name"] in set(totals["category"])]
    assert pers_groups
    # nothing was lost or added: the staff lines and the full lines add up to the same ledger
    assert ex["amount"].sum() == pytest.approx(_unpack(full["explorer"])["amount"].sum())
    assert ex[ex["role"] == "expense"]["amount"].sum() == pytest.approx(fin["expense_total"])


def test_staff_edition_lines_carry_no_free_text_and_no_pay_cycle(pages):
    staff = pages[0][True][0]["explorer"]
    assert staff["dict"]["journal"] == [""] and staff["dict"]["desc"] == [""] and staff["dict"]["supplier"] == [""]
    assert "cycle" not in staff["dict"] and "cycle_labels" not in staff
    ex = _unpack(staff)
    assert (ex[["journal", "ldesc", "supplier"]] == "").all().all()
    ix = {c: i for i, c in enumerate(staff["cols"])}
    assert all(r[ix["cycle"]] == 0 for r in staff["rows"])


def test_staff_page_does_not_leak_personnel_detail(pages):
    s = pages[2]
    staff_html, full_html = pages[0][True][1], pages[0][False][1]
    gl = s["gl"]
    pers = gl[gl["account"].str.startswith(tuple(s["cfg"].personnel_prefixes))]
    assert len(pers)
    for code in set(pers["account"]):
        assert code not in staff_html, code
        assert code in full_html, code                                      # the control: the full edition does carry them
    names = {n for n in pers["journal_name"] if n} - set(gl[~gl.index.isin(pers.index)]["journal_name"])
    assert len(names) > 20
    for n in names:
        assert n not in staff_html, n
    assert sum(n in full_html for n in names) == len(names)
    # a line description that only personnel lines carry; and the default text every line has is gone from the staff page
    assert "Journal Import Created" in full_html and "Journal Import Created" not in staff_html
    assert "Payroll correction" in full_html and "Payroll correction" not in staff_html
    d = _data(staff_html)
    assert "payroll_by_cycle" not in d["aggie"]
    assert not any(v["transactions"] for v in d["fin"]["account_details"].values())


def test_full_page_drops_the_duplicate_per_account_transactions(pages):
    d = _data(pages[0][False][1])
    assert all(v["transactions"] == [] for v in d["fin"]["account_details"].values())
    # the same data without the explorer keeps them (old behaviour, used by tests and tools that pass no ledger)
    s = pages[2]
    plain = build_dashboard_data(pages[1], s["use"], {}, [], s["cfg"], staff=False)
    assert plain["explorer"] is None
    assert any(v["transactions"] for v in plain["fin"]["account_details"].values())


def test_dashboard_json_for_agents_has_no_explorer_lines(tmp_path):
    import shutil
    from core_financials.pipeline import run_build
    folder = tmp_path / "core"
    shutil.copytree("sample_data/example_core", folder, ignore=shutil.ignore_patterns("out"))
    run_build(folder)
    j = json.loads((folder / "out/internal/data/dashboard.json").read_text(encoding="utf-8"))
    assert j["explorer"] is None
    page = (folder / "out/dashboard.html").read_text(encoding="utf-8")
    assert _data(page)["explorer"]["rows"]
    led = pd.read_csv(folder / "out/internal/data/ledger.csv", dtype=str)
    assert "project" in led.columns and set(led["project"].dropna()) == {"AR09999901", "AR09999902"}


# ---------------------------------------------------------------- the assessment table
def test_assessment_table_is_in_the_page_data(pages):
    for staff in (False, True):
        d = _data(pages[0][staff][1])
        assert d["fin"]["assessment"]["by_month"], staff


# ---------------------------------------------------------------- escaping and size
def test_ledger_text_cannot_break_out_of_the_script(cfg):
    gl = make_gl([("12100", "410000", "2025-01-10", -1000), ("12100", "522400", "2025-01-11", 50)], cfg)
    gl["supplier"] = "</script><img src=x onerror=alert(1)>"
    gl["journal_name"] = "<!--<script>"
    gl["line_desc"] = "a & b <b>bold</b>"
    fin = F.compute_finance(gl, cfg, None)
    from core_financials.dashboard import write_dashboard as w
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as t:
        html = w(build_dashboard_data(fin, None, {}, [], cfg, staff=False, gl=gl), cfg, pathlib.Path(t) / "d.html").read_text(encoding="utf-8")
    assert "<!--<script>" not in html and "</script><img" not in html
    d = _data(html)
    assert "</script><img src=x onerror=alert(1)>" in d["explorer"]["dict"]["supplier"]
    assert "<!--<script>" in d["explorer"]["dict"]["journal"]


def test_a_20000_line_ledger_builds_a_page_under_6_mb(big):
    gl, paths = big
    for staff, p in paths.items():
        size = p.stat().st_size
        print(f"20,000-line page, staff={staff}: {size / 1e6:.2f} MB")
        assert size < 6_000_000, (staff, size)
    d = _data(paths[False].read_text(encoding="utf-8"))
    assert len(d["explorer"]["rows"]) == 20000


# ---------------------------------------------------------------- the purchases explorer
def _po_frame(rows):
    cols = ["po", "status", "supplier", "item", "catalog", "category", "qty", "uom", "unit_price", "tax", "line_amount", "line_no",
            "dist_no", "account", "fund", "amount", "requester", "created"]
    df = pd.DataFrame(rows, columns=cols)
    df["created"] = pd.to_datetime(df["created"])
    df["fy"] = df["created"].map(lambda d: d.year + (1 if d.month >= 7 else 0))
    df["line_total"] = df["amount"]
    return df


def test_purchase_pack_matches_the_summary_rules(cfg):
    from core_financials import aggie
    from core_financials.explorer import build_purchases
    po = _po_frame([
        ["P1", "CLOSED", "Acme", "Tubes", "T1", "Lab", 2.0, "EA", 10.0, 1.5, 21.5, "1", "1", "522400", "12100", 12.0, "Pat Example", "2025-01-05"],
        ["P1", "CLOSED", "Acme", "Tubes", "T1", "Lab", 2.0, "EA", 10.0, 1.5, 21.5, "1", "2", "522400", "12100", 9.5, "Pat Example", "2025-01-05"],
        ["P2", "CANCELED", "Acme", "Gone", "", "Lab", 1.0, "EA", 5.0, 0.0, 5.0, "1", "1", "522400", "12100", 5.0, "Pat Example", "2025-02-05"],
        ["P3", "CLOSED", "Acme", "Shipping", "", "Freight", float("nan"), "", float("nan"), 0.0, 8.0, "1", "1", "539000", "12100", 8.0, "Pat Example", "2025-03-05"],
        ["P4", "CLOSED", "Temp Agency", "Temp worker", "", "Staffing", 1.0, "EA", 900.0, 0.0, 900.0, "1", "1", "501000", "12100", 900.0, "Pat Example", "2025-03-06"],
    ])
    for staff in (False, True):
        pack = build_purchases(po, cfg, staff)
        rows = pack["rows"]
        names = [pack["dict"]["item"][r[pack["cols"].index("item")]] for r in rows]
        assert "Gone" not in names                                           # canceled orders are left out
        assert len(rows) == (3 if staff else 4) and pack["hidden_lines"] == (1 if staff else 0)
        assert "Temp worker" not in names or not staff                       # personnel account lines hidden in staff
        ix = {c: i for i, c in enumerate(pack["cols"])}
        assert [r[ix["repeat"]] for r in rows if r[ix["po"]] and pack["dict"]["po"][r[ix["po"]]] == "P1"] == [0, 1]
        assert [r[ix["freight"]] for r in rows if pack["dict"]["po"][r[ix["po"]]] == "P3"] == [1]
        assert [r[ix["qty"]] for r in rows if pack["dict"]["po"][r[ix["po"]]] == "P3"] == [None]   # NaN never reaches the JSON
        json.dumps(pack, allow_nan=False)
        assert "requester" not in json.dumps(pack) and "Pat Example" not in json.dumps(pack)
    assert aggie.purchases_summary(po)[0]["lines"] == 4


def test_no_purchases_without_the_po_report(cfg):
    from core_financials.explorer import build_purchases
    assert build_purchases(None, cfg, False) is None
    assert build_purchases(_po_frame([]), cfg, False) is None


def test_sample_page_embeds_the_order_lines_in_both_editions_without_names(sample, tmp_path):
    from core_financials import aggie
    fin = F.compute_finance(sample["gl"], sample["cfg"], None, pnl=sample["balances"])
    ag = {"purchases": aggie.purchases_summary(sample["po"]), "price_history": aggie.price_history(sample["po"])}
    live = sample["po"][sample["po"]["status"] != "CANCELED"]
    people = {n for n in sample["po"]["requester"] if n}
    assert people
    for staff in (False, True):
        d = build_dashboard_data(fin, None, ag, [], sample["cfg"], staff=staff, gl=sample["gl"], po=sample["po"])
        html = write_dashboard(d, sample["cfg"], tmp_path / f"s{staff}.html").read_text(encoding="utf-8")
        px = _data(html)["purchase_x"]
        assert len(px["rows"]) == len(live)                                  # staff: same view, no personnel-account PO lines in the sample
        assert px["hidden_lines"] == 0
        assert not any(n in html for n in people), "a requester name reached the page"
        assert "buildPurchasesView" in html and "Search purchases" in html     # the UI code ships; labels come from explorer.js
        assert "Every order line" in html and "By supplier" in html
    assert _data(html)["explorer"] is not None


def test_dashboard_json_for_agents_carries_no_purchase_lines(sample):
    d = build_dashboard_data(F.compute_finance(sample["gl"], sample["cfg"], None), None, {}, [], sample["cfg"], staff=False)
    assert d["purchase_x"] is None
