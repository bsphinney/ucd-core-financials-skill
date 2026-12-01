"""CoreOmics submissions joined to PPMS orders. Every name and number here is invented."""
import shutil

import pandas as pd

from conftest import order_row, write_orders
from core_financials import coreomics as C
from core_financials.ppms import load_orders

COLS = ["ID", "Internal ID", "Type", "Submitted", "First Name", "Last Name", "Submitter Email", "Submitter Phone",
        "PI First Name", "PI Last Name", "PI Email", "PI Phone", "Institute", "Status", "samples", "nih_s10_user",
        "organism"]


def sub_row(n, first, last, submitted, samples=4, kind="Proteomics", s10="No", submitter=("Sam", "Tech")):
    return dict(zip(COLS, [f"h{n}", f"PROT_{n:04d}", kind, submitted, *submitter, "s@x.edu", "555", first, last,
                           "pi@x.edu", "555", "Example University", "Submitted", samples, s10, "Human"]))


def write_subs(path, rows):
    pd.DataFrame(rows, columns=COLS).to_csv(path, index=False)
    return path


def _orders(tmp_path, rows):
    return load_orders([write_orders(tmp_path / "o.xlsx", rows)])


def test_submissions_load_without_archives_or_contact_details(tmp_path):
    p = write_subs(tmp_path / "s.csv", [sub_row(1, "Chidi", "Okafor", "2025-03-01 10:00:00.123456", samples=12, s10="Yes"),
                                        sub_row(2, "Old", "Import", None, kind="PROT_ARCHIVE")])
    s = C.load_submissions([p])
    assert list(s["id"]) == ["PROT_0001"]
    assert s.loc[0, "samples"] == 12 and s.loc[0, "s10"] == "Yes" and s.loc[0, "pi"] == "Okafor, Chidi"
    assert s.loc[0, "submitted"] == pd.Timestamp("2025-03-01 10:00:00.123456")
    assert not any("mail" in c.lower() or "phone" in c.lower() for c in s.columns)
    assert not s.astype(str).apply(lambda col: col.str.contains("@|555")).any().any()


def test_a_submission_in_two_exports_counts_once(tmp_path):
    a = write_subs(tmp_path / "a.csv", [sub_row(1, "Chidi", "Okafor", "2025-03-01 10:00:00")])
    b = write_subs(tmp_path / "b.csv", [sub_row(1, "Chidi", "Okafor", "2025-03-01 10:00:00"),
                                        sub_row(2, "Chidi", "Okafor", "2025-04-01 10:00:00")])
    assert list(C.load_submissions([a, b])["id"]) == ["PROT_0001", "PROT_0002"]


def test_pi_names_match_ppms_labs_with_a_confidence(tmp_path):
    o = _orders(tmp_path, [order_row(1, "Okafor, Chidi", 10, "2025/01/02 10:00:00"),
                           order_row(2, "Lindqvist, Astrid (Chem)", 10, "2025/01/02 10:00:00"),
                           order_row(3, "Ngata", 10, "2025/01/02 10:00:00"),
                           order_row(4, "Ruiz, Maria", 10, "2025/01/02 10:00:00"),
                           order_row(5, "Ruiz, Mateo", 10, "2025/01/02 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", [
        sub_row(1, "Chidi", "Okafor", "2025-03-01"), sub_row(2, "A.", "Lindqvist", "2025-03-01"),
        sub_row(3, "Tane", "Ngata", "2025-03-01"), sub_row(4, "Bianca", "Okafor", "2025-03-01"),
        sub_row(5, "Mateo", "Ruiz", "2025-03-01"), sub_row(6, "Zed", "Nobody", "2025-03-01")])])
    m = C.build_or_update_matches(s, o, tmp_path / "lab_matches.csv").set_index("pi")
    assert (m.loc["Okafor, Chidi", "ppms_group"], m.loc["Okafor, Chidi", "confidence"]) == ("Okafor, Chidi", "high")
    assert (m.loc["Lindqvist, A.", "ppms_group"], m.loc["Lindqvist, A.", "confidence"]) == (
        "Lindqvist, Astrid (Chem)", "medium")                       # only an initial to go on
    assert (m.loc["Ngata, Tane", "ppms_group"], m.loc["Ngata, Tane", "confidence"]) == ("Ngata", "low")
    assert m.loc["Okafor, Bianca", "ppms_group"] == ""              # same surname, a different person
    assert m.loc["Ruiz, Mateo", "ppms_group"] == "Ruiz, Mateo"      # two Ruiz labs: the first name decides
    assert m.loc["Nobody, Zed", "ppms_group"] == "" and set(m["confirmed"]) == {"N"}


def test_a_corrected_match_is_kept_on_the_next_build(tmp_path):
    o = _orders(tmp_path, [order_row(1, "Okafor, Chidi", 10, "2025/01/02 10:00:00"),
                           order_row(2, "Okafor Lab West", 10, "2025/01/02 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", [sub_row(1, "Chidi", "Okafor", "2025-03-01")])])
    path = tmp_path / "lab_matches.csv"
    m = C.build_or_update_matches(s, o, path)
    m.loc[0, ["ppms_group", "confirmed"]] = ["Okafor Lab West", "Y"]
    m.to_csv(path, index=False)
    again = C.build_or_update_matches(s, o, path)
    assert list(again["ppms_group"]) == ["Okafor Lab West"] and list(again["confirmed"]) == ["Y"]


def test_each_submission_is_lined_up_with_the_labs_nearest_order(tmp_path):
    o = _orders(tmp_path, [order_row(11, "Okafor, Chidi", 100, "2025/03/06 10:00:00"),
                           order_row(11, "Okafor, Chidi", 50, "2025/03/06 10:00:00", service="Service B"),
                           order_row(12, "Okafor, Chidi", 70, "2025/12/01 10:00:00"),
                           order_row(13, "Ruiz, Maria", 70, "2025/03/02 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", [
        sub_row(1, "Chidi", "Okafor", "2025-03-01"), sub_row(2, "Chidi", "Okafor", "2025-07-01"),
        sub_row(3, "Zed", "Nobody", "2025-03-01")])])
    m = C.build_or_update_matches(s, o, tmp_path / "lab_matches.csv")
    x = C.link_orders(s, o, m).set_index("id")
    assert x.loc["PROT_0001", ["finding", "order", "days_to_order", "order_price"]].tolist() == [C.FOUND, "11", 5, 150.0]
    assert x.loc["PROT_0002", "finding"] == C.NO_ORDER and x.loc["PROT_0002", "order"] == ""
    assert x.loc["PROT_0003", "finding"] == C.NO_LAB


def test_build_with_a_coreomics_export_writes_the_submissions_check(tmp_path):
    from core_financials.inventory import reports_needed_md, scan
    from core_financials.config import load_config
    from core_financials.pipeline import run_build
    folder = tmp_path / "core"
    shutil.copytree("sample_data/example_core", folder, ignore=shutil.ignore_patterns("out"))
    o = load_orders([folder / "ppms_order_details.xlsx"])
    lab = o["group"].iloc[0]
    last, first = [x.strip() for x in lab.split(",")][:2] if "," in lab else (lab, "")
    day = o[o["group"] == lab]["ordered"].min()
    write_subs(folder / "coreomics_submissions.csv", [
        sub_row(1, first.split()[0] if first else "", last, f"{day - pd.Timedelta(days=3):%Y-%m-%d %H:%M:%S}"),
        sub_row(2, "Zed", "Nobody", "2025-03-01 09:00:00")])
    res = run_build(folder)
    out = folder / "out"
    book = pd.read_excel(out / "internal" / "submissions.xlsx", sheet_name=None)
    assert {"All submissions", "No order found", "Lab not in PPMS", "Lab matches", "About"} <= set(book)
    assert list(book["Lab not in PPMS"]["Submission"]) == ["PROT_0002"]
    assert str(out / "internal" / "submissions.xlsx") in res["outputs"]
    subs = pd.read_csv(out / "internal/data/submissions.csv", dtype=str)
    assert subs.set_index("id").loc["PROT_0001", "finding"] == C.FOUND
    text = (out / "AGENTS.md").read_text(encoding="utf-8")
    assert "`internal/data/submissions.csv`" in text and "lab_matches.csv" in text
    inv = scan(folder)
    assert {r["file"]: r["kind"] for r in inv}["coreomics_submissions.csv"] == "coreomics"
    assert "lab_matches.csv" not in {r["file"] for r in inv}
    assert "CoreOmics submissions export" in reports_needed_md(inv, load_config(folder / "core-config.yaml"))


def test_an_order_is_given_to_one_submission_and_the_rest_are_flagged(tmp_path):
    """A lab that orders often always has some order nearby; one order must not hide two more submissions."""
    o = _orders(tmp_path, [order_row(11, "Okafor, Chidi", 100, "2025/03/06 10:00:00"),
                           order_row(12, "Okafor, Chidi", 100, "2025/03/20 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", [
        sub_row(1, "Chidi", "Okafor", "2025-03-01"), sub_row(2, "Chidi", "Okafor", "2025-03-04"),
        sub_row(3, "Chidi", "Okafor", "2025-03-05"), sub_row(4, "Chidi", "Okafor", "2025-03-19")])])
    x = C.link_orders(s, o, C.build_or_update_matches(s, o, tmp_path / "lab_matches.csv")).set_index("id")
    assert x["finding"].tolist() == [C.SHARED, C.SHARED, C.FOUND, C.FOUND]
    assert x["order"].tolist() == ["11", "11", "11", "12"]       # the closest submission gets the order
    assert x.loc["PROT_0001", "days_to_order"] == 5


def test_the_date_column_may_be_called_created(tmp_path):
    """CoreOmics renamed 'Submitted' to 'Created' during 2026; both exports must load."""
    from core_financials.inventory import detect
    df = pd.DataFrame([sub_row(1, "Chidi", "Okafor", "2025-03-01 10:00:00")], columns=COLS)
    df.rename(columns={"Submitted": "Created"}).to_csv(tmp_path / "s.csv", index=False)
    assert detect(tmp_path / "s.csv") == "coreomics"
    assert C.load_submissions([tmp_path / "s.csv"]).loc[0, "submitted"] == pd.Timestamp("2025-03-01 10:00:00")


def _match(tmp_path, labs, subs):
    o = _orders(tmp_path, [order_row(i + 1, g, 10, "2025/01/02 10:00:00") for i, g in enumerate(labs)])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", subs)])
    m = C.build_or_update_matches(s, o, tmp_path / "lab_matches.csv").set_index("pi")
    return {pi: (r["ppms_group"], r["confidence"]) for pi, r in m.iterrows()}


def test_a_ppms_lab_typed_without_a_comma_matches_in_either_order(tmp_path):
    m = _match(tmp_path, ["Okafor Chidi", "Astrid Lindqvist"],
               [sub_row(1, "Chidi", "Okafor", "2025-03-01"), sub_row(2, "Astrid", "Lindqvist", "2025-03-01")])
    assert m == {"Okafor, Chidi": ("Okafor Chidi", "high"), "Lindqvist, Astrid": ("Astrid Lindqvist", "high")}


def test_a_pi_entered_with_first_and_last_name_swapped_is_a_medium_match(tmp_path):
    m = _match(tmp_path, ["Okafor, Chidi"], [sub_row(1, "Okafor", "Chidi", "2025-03-01")])
    assert m == {"Chidi, Okafor": ("Okafor, Chidi", "medium")}


def test_the_exact_first_name_beats_a_longer_one_that_starts_the_same(tmp_path):
    m = _match(tmp_path, ["Ruiz, Mar", "Ruiz, Maria"], [sub_row(1, "Mar", "Ruiz", "2025-03-01")])
    assert m == {"Ruiz, Mar": ("Ruiz, Mar", "high")}


def test_a_leading_initial_or_short_form_of_the_first_name_still_matches(tmp_path):
    m = _match(tmp_path, ["Okafor, Kent", "Lindqvist Pam"],
               [sub_row(1, "J. Kent", "Okafor", "2025-03-01"), sub_row(2, "Pamela", "Lindqvist", "2025-03-01")])
    assert m == {"Okafor, J. Kent": ("Okafor, Kent", "high"), "Lindqvist, Pamela": ("Lindqvist Pam", "high")}


def test_similar_spellings_are_low_matches_to_check(tmp_path):
    m = _match(tmp_path, ["Lindqvist, Astrid", "Ngata-Whaanga, Tane", "Okafor, Angie", "Ruiz, Mateo"],
               [sub_row(1, "Astrid", "Lindqivst", "2025-03-01"),     # two letters swapped in the surname
                sub_row(2, "Tane", "Ngata", "2025-03-01"),           # half of a double surname
                sub_row(3, "Angela", "Okafor", "2025-03-01"),        # Angela / Angie
                sub_row(4, "Bianca", "Ruiz", "2025-03-01")])         # a different person
    assert m == {"Lindqivst, Astrid": ("Lindqvist, Astrid", "low"), "Ngata, Tane": ("Ngata-Whaanga, Tane", "low"),
                 "Okafor, Angela": ("Okafor, Angie", "low"), "Ruiz, Bianca": ("", "none")}


def test_the_institute_picks_between_two_labs_of_the_same_pi(tmp_path):
    m = _match(tmp_path, ["Okafor, Chidi (Northfield)", "Okafor, Chidi (UCD)"],
               [{**sub_row(1, "Chidi", "Okafor", "2025-03-01"), "Institute": "Northfield University"}])
    assert m == {"Okafor, Chidi": ("Okafor, Chidi (Northfield)", "medium")}


def test_a_submitter_with_a_ppms_lab_of_their_own_is_a_low_match(tmp_path):
    m = _match(tmp_path, ["Tech, Sam"], [sub_row(1, "Zed", "Nobody", "2025-03-01")])
    assert m == {"Nobody, Zed": ("Tech, Sam", "low")}


def _year_of_subs(fy, samples=10):
    """One submission in each month of fiscal year `fy`."""
    months = [(fy - 1, m) for m in range(7, 13)] + [(fy, m) for m in range(1, 7)]
    return [sub_row(fy * 100 + i, "Chidi", "Okafor", f"{y}-{m:02d}-15", samples=samples) for i, (y, m) in enumerate(months)]


def _ledger(fy, expense):
    months = [(fy - 1, m) for m in range(7, 13)] + [(fy, m) for m in range(1, 7)]
    return pd.DataFrame({"date": [pd.Timestamp(y, m, 20) for y, m in months], "role": "expense",
                         "amount": expense / 12})


def test_cost_and_revenue_per_sample_for_a_complete_fiscal_year(tmp_path):
    o = _orders(tmp_path, [order_row(1, "Okafor, Chidi", 6000, "2024/09/02 10:00:00", service="LC-MS run"),
                           order_row(2, "Okafor, Chidi", 2000, "2025/02/02 10:00:00", service="Amino acid panel"),
                           order_row(3, "Okafor, Chidi", 999, "2025/09/02 10:00:00", service="LC-MS run")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", _year_of_subs(2025) + [
        sub_row(9, "Chidi", "Okafor", "2025-08-01", samples=50)])])           # FY2026: one month only, left out
    t = C.per_sample(s, o, _ledger(2025, 12000.0), {"other_services": ["amino acid"], "cost_share": None})
    assert list(t["fy"]) == [2025]
    r = t.iloc[0]
    assert (r["submissions"], r["samples"], r["revenue"], r["other_revenue"]) == (12, 120, 6000, 2000)
    assert r["cost_share"] == 0.75 and r["expenses"] == 12000 and r["sample_expenses"] == 9000
    assert (r["revenue_per_sample"], r["cost_per_sample"]) == (50, 75)


def test_per_sample_uses_all_expenses_unless_told_otherwise_and_takes_a_set_share(tmp_path):
    o = _orders(tmp_path, [order_row(1, "Okafor, Chidi", 6000, "2024/09/02 10:00:00", service="LC-MS run"),
                           order_row(2, "Okafor, Chidi", 2000, "2025/02/02 10:00:00", service="Amino acid panel")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", _year_of_subs(2025))])
    gl = _ledger(2025, 12000.0)
    assert C.per_sample(s, o, gl, None).iloc[0]["cost_per_sample"] == 100          # nothing carved out
    t = C.per_sample(s, o, gl, {"other_services": ["amino acid"], "cost_share": 0.5})
    assert (t.iloc[0]["cost_share"], t.iloc[0]["cost_per_sample"], t.iloc[0]["revenue_per_sample"]) == (0.5, 50, 50)


def test_per_sample_is_empty_without_a_fiscal_year_complete_in_both(tmp_path):
    o = _orders(tmp_path, [order_row(1, "Okafor, Chidi", 6000, "2024/09/02 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", _year_of_subs(2025)[:5])])
    assert C.per_sample(s, o, _ledger(2025, 12000.0), None).empty


def test_submission_settings_are_read_from_the_config(tmp_path):
    from core_financials.config import load_config
    p = tmp_path / "core-config.yaml"
    p.write_text('core_name: X\nsubmissions:\n  other_services: ["Amino acid"]\n  cost_share: 0.8\n', encoding="utf-8")
    assert load_config(p).submissions == {"other_services": ["Amino acid"], "cost_share": 0.8}
    p.write_text("core_name: X\n", encoding="utf-8")
    assert load_config(p).submissions == {"other_services": [], "cost_share": None}


def test_a_build_with_a_full_year_of_submissions_writes_the_per_sample_table(tmp_path):
    from core_financials.fiscal import complete_fys
    from core_financials.pipeline import run_build
    folder = tmp_path / "core"
    shutil.copytree("sample_data/example_core", folder, ignore=shutil.ignore_patterns("out"))
    run_build(folder)
    led = pd.read_csv(folder / "out/internal/data/ledger.csv", parse_dates=["date"])
    fy = complete_fys(led["date"])[-1]
    write_subs(folder / "coreomics_submissions.csv", _year_of_subs(fy))
    run_build(folder)
    per = pd.read_csv(folder / "out/internal/data/per_sample.csv")
    assert list(per["fy"]) == [fy] and per.loc[0, "samples"] == 120 and per.loc[0, "cost_share"] == 1
    assert round(per.loc[0, "cost_per_sample"], 2) == round(led[(led["fy"] == fy) & (led["role"] == "expense")]["amount"].sum() / 120, 2)
    assert "Per sample" in pd.read_excel(folder / "out/internal/submissions.xlsx", sheet_name=None)
    assert "`internal/data/per_sample.csv`" in (folder / "out/AGENTS.md").read_text(encoding="utf-8")
    (folder / "coreomics_submissions.csv").unlink()
    run_build(folder)
    assert not (folder / "out/internal/data/per_sample.csv").exists()   # no export, no stale table


def test_a_low_match_is_only_a_suggestion_until_it_is_confirmed(tmp_path):
    """A weak guess must not tie a submission to another lab's order and so hide an unbilled one."""
    o = _orders(tmp_path, [order_row(1, "Tech, Sam", 10, "2025/03/02 10:00:00")])
    s = C.load_submissions([write_subs(tmp_path / "s.csv", [sub_row(1, "Zed", "Nobody", "2025-03-01")])])
    path = tmp_path / "lab_matches.csv"
    m = C.build_or_update_matches(s, o, path)
    r = C.link_orders(s, o, m).iloc[0]
    assert (r["finding"], r["order"], r["ppms_group"], r["match_confidence"]) == (C.UNSURE, "", "Tech, Sam", "low")
    m["confirmed"] = "Y"
    m.to_csv(path, index=False)
    r = C.link_orders(s, o, C.build_or_update_matches(s, o, path)).iloc[0]
    assert (r["finding"], r["order"]) == (C.FOUND, "1")
