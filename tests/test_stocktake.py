"""The stocktake: numbers are saved one by one, the stock changes once at the end, and one undo takes it all back."""
import pytest

from personal_warehouse.core import stock
from personal_warehouse.core.database import db
from test_dates_and_slips import api, day, item, last, move  # noqa: F401


def qty(iid):
    with db() as con:
        return con.execute("SELECT quantity FROM items WHERE id=?", (iid,)).fetchone()[0]


def code(iid):
    with db() as con:
        return con.execute("SELECT item_code FROM items WHERE id=?", (iid,)).fetchone()[0]


@pytest.fixture
def shelf(api):
    return [item(api, "A", "10", 9), item(api, "B", "5", 9), item(api, "C", "3", 9, section="B"), item(api, "D", "0", 9)]


def test_a_whole_stocktake(api, shelf):
    a, b, c, d = shelf
    assert api.count_start("", "Cuối năm")["ok"] and "already" in api.count_start()["error"]
    s = api.count_state()["open"]
    assert (s["total"], s["done"], s["note"]) == (4, 0, "Cuối năm")
    assert api.count_set(a, "8")["line"]["diff"] == "-2"
    assert api.count_set(b, "5")["line"]["diff"] == "0"
    assert api.count_set(d, "1.5")["line"]["diff"] == "+1.5"
    assert [qty(i) for i in shelf] == [10, 5, 3, 0]                                  # nothing changed yet
    r = api.count_rows("todo")
    assert [x["id"] for x in r["rows"]] == [c] and (r["done"], r["diff"]) == (3, 2)
    assert "2 items will be corrected: 1.5 over, 2 short, value change -$5.00" in r["finish"].replace("The stock of ", "")
    assert len(api.count_rows("diff")["rows"]) == 2 and len(api.count_rows("all", "c")["rows"]) == 1
    r = api.count_finish()
    assert r["ok"] and "3 items counted, 2 corrected" in r["message"]
    assert [qty(i) for i in shelf] == [8, 5, 3, 1.5]
    p = api.count_state()["past"][0]
    assert (p["n"], p["diff"], p["status"]) == (3, 2, "Done") and len(api.count_info(p["id"])["lines"]) == 2
    h = last(api)
    assert h["action"] == "count" and "2 items" in h["detail"]
    assert api.history_undo(h["id"], True)["ok"] and [qty(i) for i in shelf] == [10, 5, 3, 0]
    assert api.count_state()["past"][0]["status"] == "Undone"
    assert api.history_undo(last(api)["id"], True)["ok"] and [qty(i) for i in shelf] == [8, 5, 3, 1.5]     # and redo
    assert api.count_state()["past"][0]["status"] == "Done"


def test_scanning_one_after_another(api, shelf):
    a, _, c, _ = shelf
    api.count_start("A")
    assert api.count_state()["open"]["total"] == 3
    for n in (1, 2, 3):
        r = api.scan(code(a), "count:add")
        assert r["found"] and r["changed"] and r["line"]["counted"] == str(n)
    r = api.scan(code(a), "count:type")                                              # only finds it
    assert r["found"] and not r["changed"] and "Counted 3" in r["line"]["was"]
    assert not api.scan("nothing", "count:add")["found"]
    r = api.scan(code(c), "count:add")                                               # found on the wrong shelf
    assert r["found"] and "B1" in r["line"]["note"] and api.count_state()["open"]["total"] == 4
    assert qty(a) == 10


def test_goods_that_move_during_the_count(api, shelf):
    a, b, *_ = shelf
    api.count_start()
    api.count_set(a, "9")                                                            # one missing
    assert move(api, a, "Stock Out", "4")["ok"]
    assert "moved" in api.count_rows("done")["rows"][0]["note"]
    api.count_set(b, "1")
    assert move(api, b, "Stock Out", "3")["ok"]                                      # 5 - 3 = 2 left, but 4 were missing
    r = api.count_finish()
    assert not r["ok"] and "B" in r["error"] and qty(a) == 6 and api.count_state()["open"]     # nothing half done
    api.count_set(b, "1")
    assert api.count_finish()["ok"] and qty(a) == 5 and qty(b) == 1


def test_items_nobody_counted(api, shelf):
    api.count_start("A")
    assert "Nothing has been counted" in api.count_finish()["error"]
    api.count_set(shelf[0], "10")
    assert api.count_finish(True)["ok"]
    assert [qty(i) for i in shelf] == [10, 0, 3, 0]                                  # C is in another section


def test_taking_a_number_back_and_discarding(api, shelf):
    api.count_start()
    api.count_set(shelf[0], "1")
    assert api.count_set(shelf[0], "")["ok"] and api.count_state()["open"]["done"] == 0
    for bad in ("-1", "abc", "1e999"):
        assert not api.count_set(shelf[0], bad)["ok"]
    api.count_set(shelf[0], "1")
    assert api.count_cancel()["ok"] and qty(shelf[0]) == 10
    assert api.count_state()["open"] is None and api.count_state()["past"][0]["status"] == "Discarded"
    assert not api.count_set(shelf[0], "1")["ok"] and not api.count_rows()["ok"] and not api.count_finish()["ok"]


def test_a_right_count_also_closes_the_days_before_it(api, shelf):
    api.count_start()
    api.count_set(shelf[0], "10")
    api.count_finish()
    assert not move(api, shelf[0], "Stock In", "1", day(2))["ok"]
    assert move(api, shelf[1], "Stock In", "1", day(2))["ok"]                        # not counted


def test_a_correction_shows_in_the_report_as_adjusted(api, shelf):
    api.count_start()
    api.count_set(shelf[0], "7")
    api.count_finish()
    x = next(r for r in api.report(day(0), day(0))["rows"] if r["id"] == shelf[0])
    assert (x["other_qty"], x["out_qty"], x["close_qty"]) == ("-3", "", "7")


def test_archived_or_deleted_items(api, shelf):
    with db() as con:
        con.execute("UPDATE items SET is_active=0 WHERE id=?", (shelf[1],))
    api.count_start()
    r = api.scan(code(shelf[1]), "count:add")
    assert not r["found"] and "archived" in r["head"]
    api.count_set(shelf[0], "1")
    api.count_finish()
    with db() as con:
        con.execute("DELETE FROM movements WHERE item_id=?", (shelf[0],))
        con.execute("DELETE FROM items WHERE id=?", (shelf[0],))
    r = api.history_undo(last(api)["id"], True)
    assert not r["ok"] and "cannot be undone" in r["error"]
