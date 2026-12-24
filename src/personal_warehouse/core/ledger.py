"""The stock ledger: one place that writes a movement, on its own day, and keeps every balance after it right.

* ``movement_date`` is when the goods moved, ``created_at`` when it was typed. A movement of an earlier day is put at
  the end of that day: the rows after it, and the stock of today, move by the same amount.
* No balance may drop below zero on any day in between, or the whole entry is refused.
* A count (opening stock or an adjustment) says how much really was there, goods moved before it included. So nothing
  can be written on a day before the item's last count.
* ``unit_cost`` is the purchase price of the item at the moment of writing. Gross profit uses it, so changing the price
  of an item later does not change the profit of past sales.
"""
from datetime import date, datetime

from personal_warehouse.core.formatting import qty_fmt
from personal_warehouse.i18n import tr, unit_t

STAMP = "%Y-%m-%d %H:%M:%S"
DAY_END = " 23:59:59"
_ORDER = "ORDER BY movement_date,id"


def parse_day(text):
    """A day chosen by the user as ``YYYY-MM-DD``, or None for today."""
    text = str(text or "").strip()
    if not text:
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise ValueError(tr("mv_err_date")) from None
    if day > date.today():
        raise ValueError(tr("mv_err_future"))
    if day.year < 2000:
        raise ValueError(tr("mv_err_date"))
    return None if day == date.today() else day.isoformat()


def day_text(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def shown(row):
    """Date of a movement for a list: without the time when only the day was given."""
    stamp = row["movement_date"]
    return stamp[:10] if stamp.endswith(DAY_END) else stamp


def last_count(con, item_id):
    """When the item was last counted: its opening stock, its newest adjustment (not one made by an undo) or a stocktake
    that found it right."""
    return con.execute("""SELECT MAX(at) FROM (SELECT movement_date at FROM movements WHERE item_id=? AND
        (movement_type='Opening stock' OR (movement_type='Adjustment' AND COALESCE(reason,'') NOT LIKE 'Undo #%'))
        UNION ALL SELECT c.finished_at FROM count_lines l JOIN counts c ON c.id=l.count_id WHERE l.item_id=? AND c.status='done')""",
                       (item_id, item_id)).fetchone()[0]


def _clean(v):
    v = round(v, 9)
    return 0.0 if abs(v) < 1e-9 else v


def post(con, item_id, typ, qty, delta, reason=None, price=None, day=None, slip_id=None, cost=None, at=None):
    """Write one movement and move the stock by ``delta``. Returns (item row, movement id, before, after, stock now).

    ``day`` is an earlier day (``YYYY-MM-DD``); without it the movement happens now. ``at`` gives the exact time of an
    earlier movement that this one takes back.
    """
    r = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if r is None:
        raise ValueError("Item does not exist")
    stamp = at or (day + DAY_END if day else datetime.now().strftime(STAMP))
    later = []
    if day or at:
        counted = last_count(con, item_id)
        if counted and counted > stamp:
            raise ValueError(tr("mv_err_counted", r["name"], day_text(counted), day_text(stamp)))
        later = con.execute(f"SELECT * FROM movements WHERE item_id=? AND movement_date>? {_ORDER}", (item_id, stamp)).fetchall()
    else:                                                    # never sorted before what is already there (clock set back)
        newest = con.execute("SELECT MAX(movement_date) FROM movements WHERE item_id=?", (item_id,)).fetchone()[0]
        stamp = max(stamp, newest or stamp)
    known = [m for m in later if m["qty_before"] is not None and m["qty_after"] is not None]
    before = known[0]["qty_before"] if known else r["quantity"]
    after, now = before + delta, r["quantity"] + delta
    if after < -1e-9:
        if later:
            raise ValueError(tr("mv_err_short_then", r["name"], day_text(stamp), qty_fmt(before), unit_t(r["unit"])))
        raise ValueError(tr("err_not_enough", qty_fmt(before), unit_t(r["unit"])))
    for m in known:
        if m["qty_after"] + delta < -1e-9:
            raise ValueError(tr("mv_err_short_later", r["name"], day_text(m["movement_date"])))
    if now < -1e-9:
        raise ValueError(tr("err_not_enough", qty_fmt(r["quantity"]), unit_t(r["unit"])))
    for m in known:
        con.execute("UPDATE movements SET qty_before=?,qty_after=?,quantity=? WHERE id=?",
                    (_clean(m["qty_before"] + delta), _clean(m["qty_after"] + delta),
                     _clean(m["quantity"] + delta) if m["movement_type"] == "Adjustment" else m["quantity"], m["id"]))
    before, after, now = _clean(before), _clean(after), _clean(now)
    con.execute("UPDATE items SET quantity=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (now, item_id))
    mid = con.execute("""INSERT INTO movements(item_id,movement_type,quantity,reason,movement_date,qty_before,qty_after,
                         unit_price,slip_id,unit_cost,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                      (item_id, typ, qty, reason, stamp, before, after, price, slip_id,
                       r["purchase_price"] if cost is None else cost, datetime.now().strftime(STAMP))).lastrowid
    return r, mid, before, after, now


def take_back(con, movement_id, entry_id):
    """Undo a stock-in or stock-out: the same movement with the opposite sign, on the same day, so that reports of that
    day come out right too. When that day is closed by a count or by later sales, it is written today instead.

    Returns the id of the new row, or None when the movement is not there (or is a count, which has no opposite)."""
    m = con.execute("SELECT * FROM movements WHERE id=?", (movement_id,)).fetchone()
    if m is None or m["movement_type"] not in ("Stock In", "Stock Out"):
        return None
    args = (con, m["item_id"], m["movement_type"], -m["quantity"], m["qty_before"] - m["qty_after"], f"Undo #{entry_id}", m["unit_price"])
    con.execute("SAVEPOINT back")
    try:
        mid = post(*args, slip_id=m["slip_id"], cost=m["unit_cost"], at=m["movement_date"])[1]
    except ValueError:
        con.execute("ROLLBACK TO back")
        mid = post(*args, slip_id=m["slip_id"], cost=m["unit_cost"])[1]
    con.execute("RELEASE back")
    return mid
