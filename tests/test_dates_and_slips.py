"""Movements written for an earlier day, and slips with several items."""
from datetime import date, timedelta

import pytest

from personal_warehouse.core.database import db
from personal_warehouse.core.formatting import make_location  # noqa: F401
from personal_warehouse.webui.api import Api


def day(n):
    return (date.today() - timedelta(days=n)).isoformat()


@pytest.fixture
def api(data_dir):
    a = Api()
    a.set_language("en")
    return a


def item(api, name="Bolt", quantity="0", opened=None, **over):
    v = {"name": name, "name_ar": "", "category": "", "description": "", "engine_application": "", "section": "A", "part": "1",
         "condition": "New", "quantity": quantity, "unit": "pcs", "purchase_price": "10", "selling_price": "15", "min_stock": "0",
         "barcode": "", "supplier": "", "notes": "", "photo_new": None, "photo_remove": False, **over}
    r = api.save_item(v)
    assert r["ok"], r
    if opened is not None:                                             # as if the item had been added days ago
        with db() as con:
            con.execute("UPDATE movements SET movement_date=? WHERE item_id=?", (day(opened) + " 08:00:00", r["id"]))
    return r["id"]


def move(api, iid, typ, qty, when="", price=""):
    return api.save_movement({"item_id": iid, "type": typ, "qty": qty, "price": price, "date": when})


def ledger_rows(iid):
    with db() as con:
        return [tuple(r) for r in con.execute("SELECT movement_type,quantity,qty_before,qty_after,substr(movement_date,1,10) FROM movements "
                                              "WHERE item_id=? ORDER BY movement_date,id", (iid,))]


def stock(iid):
    with db() as con:
        return con.execute("SELECT quantity FROM items WHERE id=?", (iid,)).fetchone()[0]


def balanced(iid):
    """Every row starts where the one before it ended, and the last one ends at the stock of today."""
    rows = ledger_rows(iid)
    return all(a[3] == b[2] for a, b in zip(rows, rows[1:])) and rows[-1][3] == stock(iid) and all(r[3] >= 0 for r in rows)


def last(api):
    return api.history_list()["rows"][0]


def test_yesterdays_movement_goes_in_order_and_moves_the_balances_after_it(api):
    iid = item(api, quantity="10", opened=5)
    assert move(api, iid, "Stock Out", "4")["ok"]
    r = move(api, iid, "Stock In", "5", day(1))
    assert r["ok"] and "6 → 11" in r["message"]
    assert ledger_rows(iid) == [("Opening stock", 10, 0, 10, day(5)), ("Stock In", 5, 10, 15, day(1)), ("Stock Out", 4, 15, 11, day(0))]
    assert balanced(iid)
    assert api.movements(iid)["rows"][1]["date"] == day(1)                # only the day, no invented hour
    assert day(1)[8:10] + "/" in last(api)["detail"]


def test_two_movements_of_the_same_past_day_keep_the_order_they_were_typed(api):
    iid = item(api, quantity="1", opened=5)
    assert move(api, iid, "Stock In", "5", day(2))["ok"] and move(api, iid, "Stock Out", "6", day(2))["ok"]
    assert balanced(iid) and stock(iid) == 0


def test_no_day_may_end_below_zero(api):
    iid = item(api, quantity="3", opened=5)
    assert move(api, iid, "Stock In", "10")["ok"]
    r = move(api, iid, "Stock Out", "5", day(1))                          # 13 today, but only 3 yesterday
    assert not r["ok"] and "only 3" in r["error"]
    assert move(api, iid, "Stock In", "2", day(3))["ok"] and move(api, iid, "Stock Out", "5", day(1))["ok"]
    r = move(api, iid, "Stock Out", "1", day(2))                          # there on that day, but gone the day after
    assert not r["ok"] and "below zero" in r["error"]
    assert balanced(iid) and stock(iid) == 10


def test_nothing_is_written_before_the_last_count(api):
    iid = item(api, quantity="5")                                          # opening stock counted today
    r = move(api, iid, "Stock In", "2", day(1))
    assert not r["ok"] and "counted" in r["error"] and stock(iid) == 5
    old = item(api, "Nut", quantity="5", opened=9)
    assert move(api, old, "Adjustment", "7")["ok"]
    assert not move(api, old, "Stock Out", "1", day(1))["ok"]
    assert move(api, old, "Stock Out", "1")["ok"]
    assert move(api, item(api, "New today"), "Stock In", "4", day(1))["ok"]      # no count yet: goods of yesterday are fine


@pytest.mark.parametrize("bad", [(date.today() + timedelta(days=1)).isoformat(), "31/12/2025", "2025-02-30", "1999-01-01", "x"])
def test_bad_days_are_refused(api, bad):
    iid = item(api)
    assert not move(api, iid, "Stock In", "1", bad)["ok"] and stock(iid) == 0


def test_an_adjustment_is_always_today(api):
    iid = item(api, quantity="5", opened=9)
    assert not move(api, iid, "Adjustment", "7", day(1))["ok"]
    assert move(api, iid, "Adjustment", "7", day(0))["ok"]


def test_undo_of_a_past_movement_lands_on_the_same_day_and_can_be_redone(api):
    iid = item(api, quantity="10", opened=5)
    move(api, iid, "Stock Out", "4", day(2))
    entry = last(api)["id"]
    assert api.history_undo(entry, True)["ok"]
    rows = ledger_rows(iid)
    assert rows[1:] == [("Stock Out", 4, 10, 6, day(2)), ("Stock Out", -4, 6, 10, day(2))] and balanced(iid)
    assert move(api, iid, "Stock Out", "3", day(2))["ok"]                  # the corrected entry can go on the same day
    assert api.history_undo(last(api)["id"], True)["ok"]
    redo = [h for h in api.history_list()["rows"] if h["source_id"] == entry][0]["id"]
    assert api.history_undo(redo, True)["ok"]
    assert stock(iid) == 6 and balanced(iid)


def test_undo_after_a_later_count_is_written_today(api):
    iid = item(api, quantity="10", opened=5)
    move(api, iid, "Stock Out", "4", day(2))
    entry = last(api)["id"]
    move(api, iid, "Adjustment", "8")
    assert api.history_undo(entry, True)["ok"]
    assert ledger_rows(iid)[-1] == ("Stock Out", -4, 8, 12, day(0)) and balanced(iid)


def test_undo_of_a_stock_in_that_was_sold_is_refused(api):
    iid = item(api)
    move(api, iid, "Stock In", "5", day(2))
    entry = last(api)["id"]
    move(api, iid, "Stock Out", "3", day(1))
    assert not api.history_undo(entry, True)["ok"]
    assert stock(iid) == 2 and balanced(iid)


def test_movement_entries_of_the_old_version_can_still_be_undone(api):
    iid = item(api, quantity="10", opened=5)
    with db() as con:
        con.execute("INSERT INTO history(ts,action,item_id,label,after) VALUES('2025-01-01 10:00:00','movement',?,'x',?)",
                    (iid, '{"type": "Stock Out", "qty": 4, "qty_before": 14, "qty_after": 10}'))
    assert api.history_undo(last(api)["id"], True)["ok"] and stock(iid) == 14


# ------------------------------------------------------------------ slips
def slip(api, typ, lines, when="", **over):
    return api.save_slip({"type": typ, "date": when, "partner": "Shop", "note": "bill 7",
                          "lines": [{"item_id": i, "qty": q, "price": p} for i, q, p in lines], **over})


def test_a_slip_writes_all_lines_on_its_day(api):
    a, b = item(api, "A"), item(api, "B")
    r = slip(api, "Stock In", [(a, "5", "12"), (b, "2.5", ""), (a, "1", "12")], day(1))
    assert r["ok"] and "3 lines" in r["message"]
    assert stock(a) == 6 and stock(b) == 2.5 and balanced(a) and balanced(b)
    rows = api.movements()["rows"]
    assert {m["slip"] for m in rows} == {r["slip_id"]} and rows[0]["reason"] == "Shop · bill 7" and rows[0]["date"] == day(1)
    info = api.slip_info(r["slip_id"])
    assert len(info["lines"]) == 3 and info["total"] == "$72.00" and info["partner"] == "Shop" and not info["undone"]


def test_one_bad_line_stops_the_whole_slip(api):
    a, b = item(api, "A", quantity="5", opened=3), item(api, "B", quantity="1", opened=3)
    for lines in ([(a, "2", ""), (b, "3", "")], [(a, "2", ""), (b, "1.500", "")], [(a, "2", ""), (b, "0", "")], [(a, "2", ""), (999, "1", "")]):
        r = slip(api, "Stock Out", lines)
        assert not r["ok"] and "Line 2" in r["error"]
    assert not slip(api, "Stock Out", [(a, "3", ""), (a, "3", "")])["ok"]        # together more than there is
    assert not slip(api, "Stock Out", [])["ok"] and not slip(api, "Adjustment", [(a, "1", "")])["ok"]
    assert stock(a) == 5 and stock(b) == 1
    with db() as con:
        assert con.execute("SELECT COUNT(*) FROM slips").fetchone()[0] == 0


def test_a_slip_is_undone_and_redone_as_a_whole(api):
    a, b = item(api, "A"), item(api, "B")
    r = slip(api, "Stock In", [(a, "5", "1"), (b, "2", "1")], day(1))
    entry = last(api)
    assert entry["action"] == "slip" and "2 lines" in entry["detail"] and "#1 Shop" in entry["label"]
    assert api.history_undo(entry["id"])["needs_confirm"]
    assert api.history_undo(entry["id"], True)["ok"]
    assert stock(a) == stock(b) == 0 and api.slip_info(r["slip_id"])["undone"]
    assert api.history_undo(last(api)["id"], True)["ok"]
    assert (stock(a), stock(b)) == (5, 2) and not api.slip_info(r["slip_id"])["undone"]
    assert move(api, b, "Stock Out", "2")["ok"]
    before = ledger_rows(a)
    assert not api.history_undo([h for h in api.history_list()["rows"] if h["action"] == "slip"][0]["id"], True)["ok"]
    assert ledger_rows(a) == before and stock(a) == 5                      # not even the line that would have worked


def test_checking_a_line_writes_nothing(api):
    a = item(api, quantity="5", opened=1)
    r = api.slip_line({"item_id": a, "qty": "2", "price": "1.500"})
    assert r["ok"] and r["line"]["price_text"] == "$1,500.00" and r["line"]["sum"] == 3000 and stock(a) == 5
    assert not api.slip_line({"item_id": a, "qty": "0"})["ok"] and not api.slip_line({"qty": "1"})["ok"]


def test_cost_is_kept_with_the_sale(api):
    a = item(api, quantity="5", opened=1)
    move(api, a, "Stock Out", "1", price="15")
    with db() as con:
        con.execute("UPDATE items SET purchase_price=99")
        assert con.execute("SELECT unit_cost FROM movements WHERE movement_type='Stock Out'").fetchone()[0] == 10


def test_many_lines_and_a_long_ledger_stay_quick(api):
    import time
    ids = [item(api, f"I{n}") for n in range(100)]
    with db() as con:
        con.executemany("INSERT INTO movements(item_id,movement_type,quantity,movement_date,qty_before,qty_after) VALUES(?,'Stock In',1,?,?,?)",
                        [(ids[0], day(0) + " 00:00:01", n, n + 1) for n in range(5000)])
        con.execute("UPDATE items SET quantity=5000 WHERE id=?", (ids[0],))
    t = time.perf_counter()
    assert slip(api, "Stock In", [(i, "1", "1") for i in ids], day(1))["ok"]
    assert time.perf_counter() - t < 5 and stock(ids[0]) == 5001
