import pandas as pd
import pytest

from conftest import PO_COLS, PO_PREAMBLE, write_sheet
from core_financials import aggie as A

COLS = PO_COLS + ["Purchase Category", "Item Number", "Supplier Item Number", "Item Qty", "Item UoM",
                  "Item Unit Price", "Tax Amount", "PO Line Amount", "PO Line Distribution Number", "Requester"]
FREIGHT = "781000SF-Shipping and freight Nontaxable"


def line(po, created, item, price, qty=1, supplier="ACME", catalog=None, status="CLOSED FOR INVOICING",
         tax=0.0, category="522000-Lab supplies", line_no="1", dist="1", dist_amount="auto", acct="522400"):
    amount = round((price or 0.0) * qty + tax, 2) if price is not None else 40.0
    return {"Purchase Order": po, "PO Status": status, "PO Creation Date": created, "Supplier Name": supplier,
            "Purchase Category": category, "Item Description": item, "Supplier Item Number": catalog,
            "Item Qty": qty, "Item UoM": "EA", "Item Unit Price": price, "Tax Amount": tax,
            "PO Line Amount": amount, "PO Line Number": line_no, "PO Line Distribution Number": dist,
            "PO Line Distribution Amount": amount if dist_amount == "auto" else dist_amount,
            "Charge Fund": "12100 - Sales and Services Rate Based", "Charge Account": f"{acct} - Lab supplies",
            "Requester": "Req Example"}


def load(tmp_path, cfg, rows):
    p = write_sheet(tmp_path / "po.xlsx", COLS, rows, sheet="Sheet1", preamble=PO_PREAMBLE)
    return A.load_po([p], cfg)


def test_load_po_keeps_the_order_line_columns(tmp_path, cfg):
    po = load(tmp_path, cfg, [line("1001", "12-19-2023", "Widget", 10.0, qty=3, catalog="EX-1", tax=2.5)])
    r = po.iloc[0]
    assert (r["po"], r["status"], r["supplier"], r["item"], r["catalog"]) == ("1001", "CLOSED FOR INVOICING",
                                                                                "ACME", "Widget", "EX-1")
    assert (r["qty"], r["unit_price"], r["tax"], r["uom"]) == (3, 10.0, 2.5, "EA")
    assert r["created"] == pd.Timestamp("2023-12-19") and r["fy"] == 2024     # a text date in MM-DD-YYYY form
    assert r["line_total"] == 32.5 and r["amount"] == 32.5
    assert r["category"] == "522000-Lab supplies" and r["requester"] == "Req Example"


def test_older_exports_without_the_new_columns_still_load(tmp_path, cfg):
    from conftest import po_row
    p = write_sheet(tmp_path / "po.xlsx", PO_COLS, [po_row("ACME", "522400", "12100", 100.0)], sheet="Sheet1",
                    preamble=PO_PREAMBLE)
    po = A.load_po([p], cfg)
    assert po.loc[0, "amount"] == 100.0 and po.loc[0, "line_total"] == 100.0
    assert po.loc[0, "catalog"] == "" and pd.isna(po.loc[0, "unit_price"])
    assert A.price_history(po) == []
    assert A.purchases_summary(po)[0]["goods"] == 100.0


def test_summary_splits_goods_tax_and_freight_and_leaves_out_canceled(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "07-10-2024", "Widget", 100.0, qty=2, tax=15.5),                     # 215.50 incl. tax
        line("2", "08-10-2024", "Shipping and handling", 20.0, category=FREIGHT),     # freight by category
        line("3", "09-10-2024", "FREIGHT charge", 5.0, tax=0.39),                      # freight by description
        line("4", "10-10-2024", "Cancelled thing", 999.0, status="CANCELED"),
        line("5", "07-02-2025", "Widget", 100.0, tax=7.75),                            # FY2025 vs FY2026 above
    ], )
    s = {r["fy"]: r for r in A.purchases_summary(po)}
    assert set(s) == {2025, 2026}
    r = s[2025]
    assert r["lines"] == 3                                          # the canceled line is not counted
    assert r["freight"] == pytest.approx(20.0 + 5.0)               # freight without its tax
    assert r["goods"] == pytest.approx(200.0)
    assert r["tax"] == pytest.approx(15.5 + 0.39)
    assert r["total"] == pytest.approx(215.5 + 20.0 + 5.39)
    assert r["goods"] + r["tax"] + r["freight"] == pytest.approx(r["total"])
    assert r["tax_pct_of_goods"] == pytest.approx(15.89 / 200.0)
    assert s[2026]["lines"] == 1


def test_summary_counts_tax_once_when_a_line_has_two_distributions(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        {**line("1", "03-10-2025", "Widget", 100.0, tax=10.0, dist="1", dist_amount=60.0)},
        {**line("1", "03-10-2025", "Widget", 100.0, tax=10.0, dist="2", dist_amount=50.0, acct="522401")},
    ])
    r = A.purchases_summary(po)[0]
    assert r["tax"] == pytest.approx(10.0) and r["total"] == pytest.approx(110.0)
    assert r["goods"] == pytest.approx(100.0)


def test_line_total_falls_back_to_the_line_amount(tmp_path, cfg):
    po = load(tmp_path, cfg, [line("1", "03-10-2025", "Widget", 40.0, dist_amount=None)])
    assert po.loc[0, "amount"] == 0.0 and po.loc[0, "line_total"] == 40.0


def test_price_history_groups_by_catalog_number_across_wordings(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "01-10-2024", "Trypsin 100 ug", 100.0, qty=2, catalog="EX-T1"),
        line("2", "06-10-2024", "Trypsin, sequencing grade", 110.0, qty=1, catalog="EX-T1"),
        line("3", "01-10-2025", "Trypsin 100 ug", 125.0, qty=3, catalog="EX-T1"),
        line("4", "01-10-2025", "Trypsin 100 ug", 90.0, catalog="EX-T1", supplier="OTHER CO"),   # other supplier
    ])
    h = {r["supplier"]: r for r in A.price_history(po)}
    r = h["ACME"]
    assert r["times_ordered"] == 3 and r["total_qty"] == 6
    assert (r["first_price"], r["latest_price"], r["lowest"], r["highest"]) == (100.0, 125.0, 100.0, 125.0)
    assert r["pct_change"] == pytest.approx(25.0) and r["flag"] == ""
    assert r["last_ordered"] == "2025-01-10" and r["catalog"] == "EX-T1"
    assert h["OTHER CO"]["times_ordered"] == 1


def test_price_history_without_catalog_groups_by_description_ignoring_case(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "01-10-2024", "Pipette tips  200 ul", 9.4),
        line("2", "02-10-2024", "PIPETTE TIPS 200 UL", 9.9),
        line("3", "03-10-2024", "Something else", 5.0),
    ])
    h = A.price_history(po)
    tips = next(r for r in h if "ipette" in r["item"] or "IPETTE" in r["item"])
    assert tips["times_ordered"] == 2 and tips["latest_price"] == 9.9 and tips["catalog"] == ""
    assert len(h) == 2


def test_price_history_flags_a_pack_size_jump_but_keeps_the_row(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "01-10-2024", "Solvent", 20.0, catalog="EX-S"), line("2", "01-10-2025", "Solvent", 80.0, catalog="EX-S"),
        line("3", "01-10-2024", "Reagent", 50.0, catalog="EX-R"), line("4", "01-10-2025", "Reagent", 20.0, catalog="EX-R"),
        line("5", "01-10-2024", "Steady", 50.0, catalog="EX-Y"), line("6", "01-10-2025", "Steady", 99.0, catalog="EX-Y"),
        line("7", "01-10-2024", "Edge", 50.0, catalog="EX-E"), line("8", "01-10-2025", "Edge", 100.0, catalog="EX-E"),
    ])
    h = {r["catalog"]: r for r in A.price_history(po)}
    assert h["EX-S"]["pct_change"] == pytest.approx(300.0) and h["EX-S"]["flag"] == A.CHECK_PACK
    assert h["EX-R"]["pct_change"] == pytest.approx(-60.0) and h["EX-R"]["flag"] == A.CHECK_PACK
    assert h["EX-Y"]["flag"] == "" and h["EX-E"]["flag"] == ""        # +98% and exactly +100% are not flagged


def test_price_history_skips_freight_canceled_and_unpriced_lines(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "01-10-2024", "Shipping and handling", 12.0),
        line("2", "01-10-2024", "Widget", 12.0, category=FREIGHT),
        line("3", "01-10-2024", "Canceled widget", 12.0, status="CANCELED"),
        line("4", "01-10-2024", "Service contract", None),
        line("5", "01-10-2024", "Kept", 3.0),
    ])
    assert [r["item"] for r in A.price_history(po)] == ["Kept"]


def test_price_history_counts_a_split_line_once(tmp_path, cfg):
    po = load(tmp_path, cfg, [
        line("1", "01-10-2024", "Widget", 100.0, qty=2, dist="1", dist_amount=100.0),
        line("1", "01-10-2024", "Widget", 100.0, qty=2, dist="2", dist_amount=100.0, acct="522401"),
    ])
    r = A.price_history(po)[0]
    assert r["times_ordered"] == 1 and r["total_qty"] == 2


def test_purchase_lines_table_has_no_requester(tmp_path, cfg):
    po = load(tmp_path, cfg, [line("1", "01-10-2024", "Widget", 10.0), line("2", "01-10-2024", "Gone", 1.0,
                                                                          status="CANCELED")])
    t = A.purchase_lines(po, cfg)
    assert list(t["item"]) == ["Widget"] and "requester" not in t.columns
    assert t.loc[0, "created"] == "2024-01-10" and bool(t.loc[0, "freight"]) is False


def test_existing_supplier_tables_are_unchanged_by_the_new_columns(tmp_path, cfg):
    po = load(tmp_path, cfg, [line("1", "01-10-2025", "Widget", 100.0, supplier="ACME"),
                              line("2", "01-10-2025", "Widget", 50.0, supplier="BETA")])
    assert A.suppliers_by_account(po)["522400"][2025][0] == {"supplier": "ACME", "amount": 100.0}
