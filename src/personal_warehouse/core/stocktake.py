"""Stocktake: count what is really there, one item after another, then correct the stock in one step.

* One stocktake is open at a time. Every number is saved at once, so it goes on after the app was closed.
* ``expected`` is the stock in the app at the moment an item was counted. What changes in the end is the difference, so
  goods that moved after an item was counted stay counted.
* Nothing in the stock changes before ``finish``. It writes one adjustment for each difference and one history entry
  that undoes them all.
"""
from datetime import datetime

from personal_warehouse.core.database import db
from personal_warehouse.core.history import log
from personal_warehouse.core.ledger import STAMP, post
from personal_warehouse.i18n import tr

EPS = 1e-9
_ROWS = """SELECT i.*,l.expected,l.counted,l.counted_at FROM items i LEFT JOIN count_lines l ON l.item_id=i.id AND l.count_id=?
           WHERE (l.item_id IS NOT NULL OR (i.is_active=1 AND (?='' OR i.section=?))) ORDER BY i.section COLLATE NOCASE,LENGTH(i.part),i.part,i.name COLLATE NOCASE,i.id"""


def current(con):
    return con.execute("SELECT * FROM counts WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()


def _open(con):
    c = current(con)
    if c is None:
        raise ValueError(tr("ct_err_none"))
    return c


def rows(con, count):
    """Items of the area, and items counted although they belong somewhere else."""
    return con.execute(_ROWS, (count["id"], count["scope"] or "", count["scope"] or "")).fetchall()


def start(scope="", note=""):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        if current(con):
            raise ValueError(tr("ct_err_open"))
        scope = str(scope or "")
        if not con.execute("SELECT 1 FROM items WHERE is_active=1 AND (?='' OR section=?)", (scope, scope)).fetchone():
            raise ValueError(tr("ct_err_empty"))
        return con.execute("INSERT INTO counts(scope,note,started_at) VALUES(?,?,?)",
                           (scope, str(note or "").strip()[:200], datetime.now().strftime(STAMP))).lastrowid


def record(item_id, counted, add=False):
    """Save the counted quantity of an item (None takes it back, ``add`` adds to what is there). Returns the new number."""
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        c = _open(con)
        it = con.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if it is None:
            raise ValueError(tr("mv_pick2"))
        if counted is None:
            con.execute("DELETE FROM count_lines WHERE count_id=? AND item_id=?", (c["id"], item_id))
            return None
        if add:
            old = con.execute("SELECT counted FROM count_lines WHERE count_id=? AND item_id=?", (c["id"], item_id)).fetchone()
            counted += old["counted"] if old else 0
        con.execute("INSERT OR REPLACE INTO count_lines(count_id,item_id,expected,counted,counted_at) VALUES(?,?,?,?,?)",
                    (c["id"], item_id, it["quantity"], counted, datetime.now().strftime(STAMP)))
        return counted


def finish(zero_missing=False):
    """Write the differences. ``zero_missing`` counts items of the area that nobody counted as gone (0).

    Returns (count id, items counted, items corrected)."""
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        c = _open(con)
        now, lines, n = datetime.now().strftime(STAMP), [], 0
        for r in rows(con, c):
            counted, expected = r["counted"], r["expected"]
            if counted is None:
                if not zero_missing:
                    continue
                counted, expected = 0.0, r["quantity"]
                con.execute("INSERT INTO count_lines VALUES(?,?,?,?,?)", (c["id"], r["id"], expected, counted, now))
            n += 1
            delta = counted - expected
            if abs(delta) < EPS:
                continue
            if r["quantity"] + delta < -EPS:
                raise ValueError(tr("ct_err_moved", r["name"]))
            new = max(0.0, r["quantity"] + delta)
            _, mid, before, after, _ = post(con, r["id"], "Adjustment", new, new - r["quantity"], tr("ct_reason", c["id"]))
            lines.append({"item_id": r["id"], "qty_before": before, "qty_after": after, "movement_id": mid})
        if not n:
            raise ValueError(tr("ct_err_nothing"))
        con.execute("UPDATE counts SET status='done',finished_at=? WHERE id=?", (now, c["id"]))
        if lines:
            log(con, "count", None, f"#{c['id']}" + (f" {c['note']}" if c["note"] else ""), None, {"count_id": c["id"], "counted": n, "lines": lines})
        return c["id"], n, len(lines)


def cancel():
    with db() as con:
        con.execute("UPDATE counts SET status='cancelled',finished_at=? WHERE id=?", (datetime.now().strftime(STAMP), _open(con)["id"]))
