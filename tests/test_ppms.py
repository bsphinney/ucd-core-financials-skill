import pandas as pd

from conftest import order_row, write_orders
from core_financials.ppms import load_orders


def test_dates_parsed_from_strings_and_blanks(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [order_row(1, "Kim Lab", 100, "2022/09/27 09:41:18", completed=None)])
    o = load_orders([p])
    assert o.loc[0, "ordered"] == pd.Timestamp("2022-09-27 09:41:18")
    assert pd.isna(o.loc[0, "completed"])
    assert o.loc[0, "fy"] == 2023


def test_is_revenue_rule(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [
        order_row(1, "A", 100, "2025/01/02 10:00:00"),
        order_row(2, "A", 50, "2025/01/02 10:00:00", accepted=None, completed=None),
        order_row(3, "A", 70, "2025/01/02 10:00:00", accepted=None, completed="2025/01/09 10:00:00")])
    assert list(load_orders([p])["is_revenue"]) == [True, False, True]


def test_group_key_casefold(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [order_row(1, "Kim Lab", 1, "2025/01/02 10:00:00"),
                                           order_row(2, "kim lab ", 1, "2025/01/02 10:00:00")])
    assert load_orders([p])["group_key"].nunique() == 1


def test_invoiced_parsed(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [order_row(1, "A", 1, "2025/01/02 10:00:00", invoiced="N")])
    assert list(load_orders([p])["invoiced"]) == [False]


def test_newer_export_replaces_older_in_its_dates(tmp_path):
    """An order removed from PPMS, or a line edited there, after the older export must not come back."""
    d = "2025/01/0{} 10:00:00"
    old = write_orders(tmp_path / "old.xlsx", [order_row(1, "A", 100, d.format(2)), order_row(2, "A", 50, d.format(3)),
                                               order_row(3, "A", 70, d.format(4))] +
                       [order_row(10 + i, "B", 10, d.format(5)) for i in range(20)])
    new = write_orders(tmp_path / "new.xlsx", [order_row(1, "A", 100, d.format(2)), order_row(3, "A", 75, d.format(4)),
                                               order_row(4, "A", 20, "2025/02/01 10:00:00")] +
                       [order_row(10 + i, "B", 10, d.format(5)) for i in range(20)])
    o = load_orders([old, new])
    assert "2" not in set(o["order"])                       # removed in PPMS
    assert list(o[o["order"] == "3"]["price"]) == [75]      # edited in PPMS: one line, the new price
    assert len(o) == 23


def test_filtered_newer_export_does_not_hide_older_orders(tmp_path):
    d = "2025/01/0{} 10:00:00"
    old = write_orders(tmp_path / "old.xlsx", [order_row(i, "A", 10, d.format(1 + i % 8)) for i in range(1, 21)])
    new = write_orders(tmp_path / "new.xlsx", [order_row(i, "A", 10, d.format(1 + i % 8)) for i in (1, 9)] +
                       [order_row(99, "A", 5, "2025/03/01 10:00:00")])
    assert len(load_orders([old, new])) == 21


def test_inactive_prefix_is_a_flag_not_part_of_the_group_name(tmp_path):
    p = write_orders(tmp_path / "o.xlsx", [order_row(1, "Kim, Ana", 1, "2024/01/02 10:00:00"),
                                           order_row(2, "(Inactive) Kim, Ana", 1, "2025/01/02 10:00:00"),
                                           order_row(3, "Lee, Bo (Chemistry)", 1, "2025/01/02 10:00:00")])
    o = load_orders([p])
    assert sorted(o["group"].unique()) == ["Kim, Ana", "Lee, Bo (Chemistry)"]
    assert o["group_key"].nunique() == 2
    assert o.set_index("order")["inactive"].to_dict() == {"1": True, "2": True, "3": False}
