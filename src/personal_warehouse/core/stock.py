"""Stock rules: changing quantities (always logged) and finding an item from a scanned / typed code."""
from datetime import datetime
import math

from personal_warehouse.config import CODE_RE
from personal_warehouse.core import ledger
from personal_warehouse.core.database import db
from personal_warehouse.core.history import log
from personal_warehouse.i18n import tr

MAX_SLIP_LINES = 500


def apply_movement(iid, typ, q, price, reason, day=None):
    """Change stock and log it. Returns (row, before, after); raises ValueError with a readable message.

    ``typ`` is "Stock In", "Stock Out" or "Adjustment" (for an adjustment ``q`` is the counted quantity).
    ``day`` (``YYYY-MM-DD``) writes it on an earlier day; ``before`` and ``after`` are always the stock of today.
    """
    if typ not in ("Stock In", "Stock Out", "Adjustment"):
        raise ValueError("Invalid movement type")
    _check_numbers(typ, q, price)
    day = ledger.parse_day(day)
    if day and typ == "Adjustment":
        raise ValueError(tr("mv_err_adj_day"))
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        r, entry = _write(con, iid, typ, q, price, reason, day)
        log(con, "movement", iid, f'{r["item_code"]} {r["name"]}', None, {**entry, **({"date": day} if day else {})})
    return r, entry["qty_before"], entry["qty_after"]


def _check_numbers(typ, q, price):
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool)
               and math.isfinite(value) and value >= 0 for value in ((q,) if price is None else (q, price))):
        raise ValueError("Quantity and price must be finite non-negative numbers")
    if typ != "Adjustment" and q == 0:
        raise ValueError("Movement quantity must be positive")


def _write(con, iid, typ, q, price, reason, day=None, slip_id=None):
    r = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
    if r is None:
        raise ValueError("Item does not exist")
    delta = q if typ == "Stock In" else -q if typ == "Stock Out" else q - r["quantity"]
    if not math.isfinite(r["quantity"] + delta):
        raise ValueError("Stock quantity exceeds the supported range")
    if typ == "Adjustment" and abs(delta) < 1e-9:
        raise ValueError(tr("err_nochange"))
    r, mid, _, _, now = ledger.post(con, iid, typ, q, delta, reason, price, day, slip_id)
    return r, {"type": typ, "qty": q, "qty_before": r["quantity"], "qty_after": now, "movement_id": mid}


def apply_slip(typ, lines, day=None, partner="", note=""):
    """Write a slip with several items: all lines, or none. ``lines`` holds (item id, quantity, price or None).

    Returns (slip id, [(row, before, after)]). A line that cannot be written raises ValueError with its number.
    """
    if typ not in ("Stock In", "Stock Out"):
        raise ValueError("Invalid slip type")
    if not lines:
        raise ValueError(tr("sl_err_empty"))
    if len(lines) > MAX_SLIP_LINES:
        raise ValueError(tr("sl_err_many", MAX_SLIP_LINES))
    day = ledger.parse_day(day)
    partner, note = str(partner or "").strip()[:200], str(note or "").strip()[:500]
    done, entries = [], []
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        now = datetime.now()
        slip = con.execute("INSERT INTO slips(slip_type,slip_date,partner,note,created_at) VALUES(?,?,?,?,?)",
                           (typ, day or now.date().isoformat(), partner, note, now.strftime(ledger.STAMP))).lastrowid
        for n, (iid, q, price) in enumerate(lines, 1):
            try:
                _check_numbers(typ, q, price)
                r, entry = _write(con, iid, typ, q, price, " · ".join(filter(None, (partner, note))), day, slip)
            except ValueError as e:
                raise ValueError(tr("sl_err_line", n, e)) from None
            done.append((r, entry["qty_before"], entry["qty_after"]))
            entries.append({**entry, "item_id": iid})
        log(con, "slip", None, f"#{slip}" + (f" {partner}" if partner else ""), None,
            {"type": typ, "slip_id": slip, "lines": entries, **({"date": day} if day else {})})
    return slip, done


def find_item(text):
    """Match an item code, a custom barcode, a full QR payload or a bare number. Returns (row, code)."""
    text = (text or "").strip()
    if not text:
        return None, None
    with db() as con:
        r = con.execute("SELECT * FROM items WHERE item_code=? COLLATE NOCASE OR barcode=?",
                        (text, text)).fetchone()
        if r:
            return r, r["item_code"]
        m = CODE_RE.search(text.upper())
        code = m.group(0) if m else (f"WH-{int(text):05d}" if text.isdigit() and len(text) < 9 else None)
        if code:
            r = con.execute("SELECT * FROM items WHERE item_code=?", (code,)).fetchone()
    return r, code
