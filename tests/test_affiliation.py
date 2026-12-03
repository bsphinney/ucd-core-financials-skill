import pandas as pd

from conftest import order_row, write_orders
from core_financials.affiliation import build_or_update, guess, load_affiliations
from core_financials.config import load_coa
from core_financials.ppms import load_orders

COA = load_coa()


def test_guess_table():
    assert guess("EXTERNAL - pi@ucla.edu", COA)[:2] == ("Ext-UC", "high")
    assert guess("EXTERNAL - pi@chem.berkeley.edu", COA)[:2] == ("Ext-UC", "high")
    assert guess("EXTERNAL - pi@ucdavis.edu", COA)[:2] == ("UC Davis", "low")
    assert guess("EXTERNAL - pi@stanford.edu", COA)[:2] == ("Ext-NP", "medium")
    assert guess("EXTERNAL - pi@uni.ac.uk", COA)[:2] == ("Ext-NP", "medium")
    assert guess("EXTERNAL - pi@acmebio.com", COA)[:2] == ("Ext-FP", "medium")
    assert guess("EXTERNAL - pi@somewhere.de", COA)[:2] == ("Unknown", "low")
    assert guess("3-ABCDEF1", COA)[:2] == ("UC Davis", "medium")
    assert guess("2-SFCMP-52203-4000-102006", COA)[:2] == ("UC Davis", "medium")
    assert guess("FPMORT5095-SU0002-4305901-770003", COA)[:2] == ("UC Davis", "medium")
    assert guess("4981764654", COA)[:2] == ("Unknown", "low")
    assert guess("Seevix", COA)[:2] == ("Unknown", "low")


def test_build_or_update_preserves_user_edits(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [order_row(1, "Alpha Lab", 1, "2025/01/02 10:00:00"),
                                           order_row(2, "Beta Lab", 1, "2025/01/02 10:00:00", fin="3-XYZ123")])
    orders = load_orders([p])
    csv = tmp_path / "affiliations.csv"
    pd.DataFrame([{"group": "Alpha Lab", "affiliation": "Ext-FP", "college": "", "department": "",
                   "confidence": "high", "reason": "checked by hand", "confirmed": "Y"}]).to_csv(csv, index=False)
    df = build_or_update(orders, csv, COA)
    alpha = df[df["group"] == "Alpha Lab"].iloc[0]
    assert (alpha["affiliation"], alpha["confirmed"]) == ("Ext-FP", "Y")
    beta = df[df["group"] == "Beta Lab"].iloc[0]
    assert (beta["affiliation"], beta["confirmed"]) == ("UC Davis", "N")
    aff = load_affiliations(csv)
    assert aff["beta lab"]["affiliation"] == "UC Davis"


def test_majority_vote(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [
        order_row(1, "G", 1, "2025/01/02 10:00:00", fin="EXTERNAL - a@ucla.edu"),
        order_row(2, "G", 1, "2025/01/02 10:00:00", fin="EXTERNAL - a@ucla.edu"),
        order_row(3, "G", 1, "2025/01/02 10:00:00", fin="12345678")])
    df = build_or_update(load_orders([p]), tmp_path / "a.csv", COA)
    assert df.iloc[0]["affiliation"] == "Ext-UC"


def test_institution_is_guessed_from_the_billing_email(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [
        order_row(1, "Alpha Lab", 1, "2025/01/02 10:00:00", fin="EXTERNAL - a@chem.stanford.edu"),
        order_row(2, "Alpha Lab", 1, "2025/02/02 10:00:00", fin="EXTERNAL - b@chem.stanford.edu"),
        order_row(3, "Alpha Lab", 1, "2025/03/02 10:00:00", fin="EXTERNAL - a@gmail.com"),
        order_row(4, "Beta Lab", 1, "2025/01/02 10:00:00", fin="3-XYZ123"),
        order_row(5, "Gamma Lab", 1, "2025/01/02 10:00:00", fin="4981764654")])
    df = build_or_update(load_orders([p]), tmp_path / "affiliations.csv", COA).set_index("group")
    assert df.loc["Alpha Lab", "institution"] == "chem.stanford.edu"
    assert df.loc["Beta Lab", "institution"] == "UC Davis"
    assert df.loc["Gamma Lab", "institution"] == ""


def test_older_affiliations_file_gains_institution_and_keeps_confirmed_rows(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [
        order_row(1, "Alpha Lab", 1, "2025/01/02 10:00:00", fin="EXTERNAL - a@ucla.edu"),
        order_row(2, "Beta Lab", 1, "2025/01/02 10:00:00", fin="EXTERNAL - a@acmebio.com")])
    csv = tmp_path / "affiliations.csv"
    pd.DataFrame([{"group": "(Inactive) Alpha Lab", "affiliation": "Ext-NP", "college": "", "department": "",
                   "confidence": "high", "reason": "checked", "confirmed": "Y"},
                  {"group": "Beta Lab", "affiliation": "Ext-FP", "college": "", "department": "",
                   "confidence": "medium", "reason": "company domain acmebio.com", "confirmed": "N"}]).to_csv(csv, index=False)
    df = build_or_update(load_orders([p]), csv, COA)
    assert len(df) == 2  # the lab marked inactive in the old file is the same lab
    assert load_affiliations(csv)["alpha lab"]["affiliation"] == "Ext-NP"
    by = df.set_index("affiliation")["institution"]
    assert by["Ext-NP"] == "ucla.edu" and by["Ext-FP"] == "acmebio.com"
