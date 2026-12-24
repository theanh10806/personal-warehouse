"""The report between two days: stock in, stock out, stock and gross profit."""
from datetime import date, timedelta

import pytest

from personal_warehouse.core import reports
from personal_warehouse.core.database import db
from test_dates_and_slips import api, day, item, last, move, slip  # noqa: F401


def rep(a, b):
    r = reports.build(day(a), day(b))
    return r, {x["name"]: x for x in r["rows"]}


def test_figures_of_a_range(api):
    a = item(api, "A", quantity="10", opened=20)                                      # buy 10, sell 15
    b = item(api, "B", quantity="3", opened=20, purchase_price="100", selling_price="120")
    move(api, a, "Stock In", "5", day(9), "12")
    move(api, a, "Stock Out", "4", day(8), "15")
    slip(api, "Stock Out", [(a, "1", "20"), (b, "1", "150")], day(5))
    move(api, a, "Stock In", "7", day(1), "10")
    r, x = rep(9, 5)
    assert (x["A"]["open_qty"], x["A"]["in_qty"], x["A"]["out_qty"], x["A"]["other_qty"], x["A"]["close_qty"]) == (10, 5, 5, 0, 10)
    assert (x["A"]["in_value"], x["A"]["revenue"], x["A"]["cost"], x["A"]["profit"], x["A"]["close_value"]) == (60, 80, 50, 30, 100)
    assert x["B"]["profit"] == 50 and x["B"]["close_qty"] == 2
    assert r["total"]["profit"] == 80 and r["total"]["revenue"] == 230 and r["total"]["close_value"] == 300 and r["total"]["in_value"] == 60
    r, x = rep(4, 2)                                                                 # nothing moved: the stock is still there
    assert not x["A"]["moved"] and x["A"]["open_qty"] == x["A"]["close_qty"] == 10 and r["total"]["profit"] == 0
    r, x = rep(30, 21)
    assert not x                                                                     # before the first item existed
    r, x = rep(20, 20)
    assert x["A"]["other_qty"] == 10 and x["A"]["in_qty"] == 0                       # opening stock is not a purchase


def test_ranges_join_up(api):
    a = item(api, "A", quantity="10", opened=20)
    for n, (typ, q) in enumerate([("Stock In", "3"), ("Stock Out", "5"), ("Stock In", "1.5"), ("Stock Out", "2")]):
        move(api, a, typ, q, day(12 - 3 * n), "9")
    move(api, a, "Adjustment", "6")
    whole = rep(30, 0)[1]["A"]
    parts = [rep(30, 10)[1]["A"], rep(9, 4)[1]["A"], rep(3, 0)[1]["A"]]
    assert all(p["close_qty"] == q["open_qty"] for p, q in zip(parts, parts[1:]))
    assert all(sum(p[k] for p in parts) == pytest.approx(whole[k]) for k in ("in_qty", "out_qty", "other_qty", "profit", "revenue"))
    assert whole["open_qty"] == 0 and whole["close_qty"] == 6


def test_changing_the_purchase_price_does_not_change_past_profit(api):
    a = item(api, "A", quantity="10", opened=20)
    move(api, a, "Stock Out", "2", day(3), "15")
    with db() as con:
        con.execute("UPDATE items SET purchase_price=14")
    assert rep(5, 0)[0]["total"]["profit"] == 10
    with db() as con:
        con.execute("UPDATE movements SET unit_cost=NULL")                             # saved by 3.8.2
    r = api.report(day(5), day(0))
    assert r["kpis"][2]["value"] == "$2.00" and any("1 sales were saved by an older version" in n for n in r["notes"])


def test_goods_that_left_without_a_price_do_not_look_like_a_loss(api):
    a = item(api, "A", quantity="10", opened=20)
    move(api, a, "Stock Out", "2", day(3), "")
    move(api, a, "Stock Out", "1", day(3), "0")
    r = api.report(day(5), day(0))
    assert r["kpis"][2]["value"] == "$0.00" and any("2 stock-outs without a price (cost $30.00)" in n for n in r["notes"])


def test_an_undone_sale_leaves_no_trace_in_its_period(api):
    a = item(api, "A", quantity="10", opened=20)
    move(api, a, "Stock Out", "2", day(3), "15")
    assert api.history_undo(last(api)["id"], True)["ok"]
    x = rep(3, 3)[1]["A"]
    assert (x["out_qty"], x["revenue"], x["cost"], x["profit"], x["close_qty"]) == (0, 0, 0, 0, 10)


def test_bad_ranges(api):
    assert not api.report(day(1), day(3))["ok"] and not api.report("", day(3))["ok"] and not api.report("2025-02-30", "x")["ok"]


def test_export_has_every_item_and_the_notes(api, data_dir):
    openpyxl = pytest.importorskip("openpyxl")
    a = item(api, "A", quantity="10", opened=20)
    item(api, "Still", quantity="4", opened=20)
    move(api, a, "Stock Out", "2", day(3), "15")
    assert api.report(day(5), day(0))["count"] == 1 and api.report(day(5), day(0), True)["count"] == 2
    r = api.report_export(day(5), day(0))
    assert r["ok"]
    wb = openpyxl.load_workbook(next((data_dir / "Export").glob("Report_*.xlsx")))
    rows = list(wb.worksheets[0].values)
    assert len(rows) == 4 and rows[-1][0] == "Total" and rows[-1][12] == 10 and rows[1][10] == 30
    assert "Gross profit" in " ".join(str(c) for row in wb.worksheets[1].values for c in row)


def test_a_big_ledger_is_quick(api):
    import time
    ids = [item(api, f"I{n}") for n in range(50)]
    with db() as con:
        con.executemany("INSERT INTO movements(item_id,movement_type,quantity,movement_date,qty_before,qty_after,unit_price) VALUES(?,?,1,?,1,2,5)",
                        [(ids[n % 50], "Stock In", (date.today() - timedelta(days=n % 700)).isoformat() + " 10:00:00") for n in range(100000)])
    t = time.perf_counter()
    reports.build(day(365), day(0))
    assert time.perf_counter() - t < 3
