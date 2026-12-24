"""A database exactly as version 3.8.2 made it (schema 4), for upgrade tests."""
import sqlite3

SCHEMA_4 = """
CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT, item_code TEXT UNIQUE, name TEXT NOT NULL, category TEXT,
  description TEXT, engine_application TEXT, section TEXT NOT NULL, part TEXT NOT NULL, condition TEXT NOT NULL DEFAULT 'New',
  quantity REAL NOT NULL DEFAULT 0, unit TEXT NOT NULL DEFAULT 'pcs', purchase_price REAL NOT NULL DEFAULT 0,
  selling_price REAL NOT NULL DEFAULT 0, photo_path TEXT, date_added TEXT, supplier TEXT, notes TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  min_stock REAL NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 1, barcode TEXT, name_ar TEXT);
CREATE TABLE movements (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, movement_type TEXT NOT NULL,
  quantity REAL NOT NULL, reason TEXT, movement_date TEXT NOT NULL, qty_before REAL, qty_after REAL, unit_price REAL,
  FOREIGN KEY(item_id) REFERENCES items(id));
CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, action TEXT NOT NULL, item_id INTEGER,
  label TEXT, before TEXT, after TEXT, undone INTEGER NOT NULL DEFAULT 0);
"""


def make(path, items=1):
    """``items`` items in A1 with 10 pieces bought at 12.50, sold at 20, one of them sold on 2026-01-05."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA_4)
    for n in range(1, items + 1):
        con.execute("INSERT INTO items(id,item_code,name,section,part,quantity,purchase_price,selling_price) "
                    "VALUES(?,?,?,'A','1',9,12.5,20)", (n, f"WH-{n:05d}", f"Item {n}"))
        con.execute("INSERT INTO movements(item_id,movement_type,quantity,reason,movement_date,qty_before,qty_after,unit_price) "
                    "VALUES(?,'Opening stock',10,'','2026-01-01 08:00:00',0,10,12.5)", (n,))
        con.execute("INSERT INTO movements(item_id,movement_type,quantity,reason,movement_date,qty_before,qty_after,unit_price) "
                    "VALUES(?,'Stock Out',1,'','2026-01-05 08:00:00',10,9,20)", (n,))
    con.execute("PRAGMA user_version=4")
    con.commit()
    con.close()
