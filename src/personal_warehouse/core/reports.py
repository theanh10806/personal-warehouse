"""Stock in, stock out, stock and gross profit between two days.

* Revenue is the selling price written on each stock-out. Cost is ``unit_cost``: the purchase price the item had when the
  stock-out was saved. Sales saved before version 5 of the database have no such price, so the item's present purchase
  price is used for them, and the report says how many there are.
* A stock-out without a price (or with price 0) is not a sale: its cost is shown on its own and never lowers the profit.
* An undone movement has its opposite in the ledger, so the two cancel out.
* Stock of any day is the stock of today minus everything that happened after that day.
"""
from datetime import date

from personal_warehouse.core.database import db
from personal_warehouse.core.formatting import item_name, make_location
from personal_warehouse.i18n import tr

_DELTA = """CASE WHEN m.qty_after IS NOT NULL AND m.qty_before IS NOT NULL THEN m.qty_after-m.qty_before
    WHEN m.movement_type='Stock Out' THEN -m.quantity WHEN m.movement_type='Adjustment' THEN 0 ELSE m.quantity END"""
_SUMS = ("in_qty", "in_value", "out_qty", "revenue", "cost", "free_cost", "other_qty")


def parse_range(first, last):
    try:
        a, b = date.fromisoformat(str(first)), date.fromisoformat(str(last))
    except ValueError:
        raise ValueError(tr("rep_err_date")) from None
    if a > b:
        raise ValueError(tr("rep_err_order"))
    return a.isoformat(), b.isoformat()


def build(first, last):
    """{rows: one per item with stock or movements in the range, total, free_lines, old_cost_lines, from, to}."""
    a, b = parse_range(first, last)
    end = b + " 99"                                          # after every time of the last day
    cost = "COALESCE(m.unit_cost,i.purchase_price)"
    sale = "m.movement_type='Stock Out' AND COALESCE(m.unit_price,0)>0"
    free = "m.movement_type='Stock Out' AND COALESCE(m.unit_price,0)<=0"
    with db() as con:
        items = con.execute("SELECT id,item_code,name,name_ar,section,part,unit,quantity,purchase_price,is_active FROM items "
                            "ORDER BY name COLLATE NOCASE,id").fetchall()
        after = dict(con.execute(f"SELECT m.item_id,SUM({_DELTA}) FROM movements m WHERE m.movement_date>? GROUP BY m.item_id", (end,)).fetchall())
        moved = {r["item_id"]: r for r in con.execute(f"""SELECT m.item_id, SUM({_DELTA}) delta,
            SUM(CASE WHEN m.movement_type='Stock In' THEN m.quantity ELSE 0 END) in_qty,
            SUM(CASE WHEN m.movement_type='Stock In' THEN m.quantity*COALESCE(m.unit_price,{cost}) ELSE 0 END) in_value,
            SUM(CASE WHEN m.movement_type='Stock Out' THEN m.quantity ELSE 0 END) out_qty,
            SUM(CASE WHEN {sale} THEN m.quantity*m.unit_price ELSE 0 END) revenue,
            SUM(CASE WHEN {sale} THEN m.quantity*{cost} ELSE 0 END) cost,
            SUM(CASE WHEN {free} THEN m.quantity*{cost} ELSE 0 END) free_cost,
            SUM(CASE WHEN {free} AND m.quantity>0 THEN 1 WHEN {free} AND m.quantity<0 THEN -1 ELSE 0 END) free_lines,
            SUM(CASE WHEN {sale} AND m.unit_cost IS NULL THEN 1 ELSE 0 END) old_cost
            FROM movements m JOIN items i ON i.id=m.item_id WHERE m.movement_date>=? AND m.movement_date<=? GROUP BY m.item_id""", (a, end))}
    rows, total = [], dict.fromkeys((*_SUMS, "open_qty", "close_qty", "close_value"), 0.0)
    free_lines = old_cost = 0
    for it in items:
        m = moved.get(it["id"])
        close = _clean(it["quantity"] - (after.get(it["id"]) or 0))
        r = {k: _clean(m[k]) if m and k != "other_qty" else 0.0 for k in _SUMS}
        delta = m["delta"] if m else 0
        r["other_qty"] = _clean(delta - r["in_qty"] + r["out_qty"])
        r["open_qty"], r["close_qty"], r["close_value"] = _clean(close - delta), close, close * it["purchase_price"]
        if m:
            free_lines += m["free_lines"]
            old_cost += m["old_cost"]
        elif not close:
            continue
        for k in total:
            total[k] += r[k]
        rows.append({**r, "profit": r["revenue"] - r["cost"], "id": it["id"], "code": it["item_code"], "name": item_name(it),
                     "unit": it["unit"], "place": make_location(it["section"], it["part"]), "moved": bool(m)})
    total["profit"] = total["revenue"] - total["cost"]
    return {"from": a, "to": b, "rows": rows, "total": total, "free_lines": max(0, free_lines), "old_cost_lines": old_cost}


def _clean(v):
    v = round(float(v or 0), 6)
    return 0.0 if v == 0 else v
