"""SQLite access: connection, schema, migrations, movement log, backups."""

from contextlib import contextmanager
from datetime import datetime
import errno
import os
from pathlib import Path
import shutil
import sqlite3

from personal_warehouse import config
from personal_warehouse.config import KEEP_AUTO_BACKUPS, SCHEMA_VERSION
from personal_warehouse.core import options, places


_blocked = False


class BackupCheckFailed(RuntimeError):
    """A fresh copy of the database could not be read back, which usually means the database itself is damaged."""


def block(flag):
    """While the recovery screen is showing nothing may open the database (opening a missing file would create it)."""
    global _blocked
    _blocked = bool(flag)


@contextmanager
def db():
    if _blocked:
        raise RuntimeError("The database is closed until a backup is restored")
    con = sqlite3.connect(config.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA synchronous=FULL")             # a power cut must not lose or corrupt committed work
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def _add_column(con, table, col, ddl):
    if col not in [r["name"] for r in con.execute(f"PRAGMA table_info({table})")]:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, item_code TEXT UNIQUE, name TEXT NOT NULL,
            category TEXT, description TEXT, engine_application TEXT,
            section TEXT NOT NULL, part TEXT NOT NULL, condition TEXT NOT NULL DEFAULT 'New',
            quantity REAL NOT NULL DEFAULT 0, unit TEXT NOT NULL DEFAULT 'pcs',
            purchase_price REAL NOT NULL DEFAULT 0, selling_price REAL NOT NULL DEFAULT 0,
            photo_path TEXT, date_added TEXT, supplier TEXT, notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL,
            movement_type TEXT NOT NULL, quantity REAL NOT NULL, reason TEXT, movement_date TEXT NOT NULL,
            FOREIGN KEY(item_id) REFERENCES items(id));
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, action TEXT NOT NULL, item_id INTEGER,
            label TEXT, before TEXT, after TEXT, undone INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS slips (
            id INTEGER PRIMARY KEY AUTOINCREMENT, slip_type TEXT NOT NULL, slip_date TEXT NOT NULL,
            partner TEXT, note TEXT, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS counts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, note TEXT, status TEXT NOT NULL DEFAULT 'open',
            started_at TEXT NOT NULL, finished_at TEXT);
        CREATE TABLE IF NOT EXISTS count_lines (
            count_id INTEGER NOT NULL, item_id INTEGER NOT NULL, expected REAL NOT NULL, counted REAL,
            counted_at TEXT, PRIMARY KEY(count_id, item_id));
        CREATE INDEX IF NOT EXISTS idx_history_item ON history(item_id, id);
        CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);
        CREATE INDEX IF NOT EXISTS idx_items_location ON items(section, part);
        """)
        version = con.execute("PRAGMA user_version").fetchone()[0]
        # Columns are checked on every start (idempotent), so a database whose version number
        # is ahead of its real structure is repaired instead of crashing.
        _add_column(con, "items", "min_stock", "REAL NOT NULL DEFAULT 0")
        _add_column(con, "items", "is_active", "INTEGER NOT NULL DEFAULT 1")
        _add_column(con, "items", "barcode", "TEXT")
        _add_column(con, "items", "name_ar", "TEXT")
        _add_column(con, "movements", "qty_before", "REAL")
        _add_column(con, "movements", "qty_after", "REAL")
        _add_column(con, "movements", "unit_price", "REAL")
        _add_column(con, "movements", "slip_id", "INTEGER")
        _add_column(con, "movements", "unit_cost", "REAL")           # purchase price when the goods left
        _add_column(con, "movements", "created_at", "TEXT")          # when it was typed; movement_date is when it happened
        con.execute("CREATE INDEX IF NOT EXISTS idx_movements_date ON movements(movement_date)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_movements_item ON movements(item_id, id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_items_barcode ON items(barcode)")
        if version < 2:                                    # v2 parts A/B/C -> 1/2/3 (one-time data change)
            con.execute("UPDATE items SET part='1' WHERE part='A'")
            con.execute("UPDATE items SET part='2' WHERE part='B'")
            con.execute("UPDATE items SET part='3' WHERE part='C'")
        options.load(con, version)
        places.load(con)
        con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def pre_migration_backup():
    """Keep a copy of the old database before the schema is upgraded."""
    if config.DB_PATH.exists():
        con = sqlite3.connect(config.DB_PATH)
        try:
            ver = con.execute("PRAGMA user_version").fetchone()[0]
        finally:
            con.close()
        if ver > SCHEMA_VERSION:
            raise RuntimeError("Database belongs to a newer application version")
        if ver < SCHEMA_VERSION:
            target = config.BACKUP_DIR / f"before_v{SCHEMA_VERSION}_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            temporary = target.with_suffix(".tmp")
            try:
                if not verified_backup(temporary):
                    raise BackupCheckFailed("Pre-migration backup verification failed")
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)


def record_movement(con, item_id, typ, qty, reason, price, before, after):
    """A row that happens now and changes no stock itself: opening stock, or the adjustment of an undo. Everything else
    goes through ``core/ledger.py``."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    con.execute("""INSERT INTO movements(item_id,movement_type,quantity,reason,movement_date,qty_before,qty_after,
                   unit_price,unit_cost,created_at) VALUES(?,?,?,?,?,?,?,?,(SELECT purchase_price FROM items WHERE id=?),?)""",
                (item_id, typ, qty, reason, now, before, after, price, item_id, now))


def backup_db_to(path):
    with db() as src:
        dst = sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            dst.close()


def verify_db(path):
    """True when ``path`` is a healthy warehouse database (SQLite integrity check + our tables exist)."""
    try:
        con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return False
            if con.execute("PRAGMA foreign_key_check").fetchone() is not None:
                return False
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return {"items", "movements"} <= names
        finally:
            con.close()
    except sqlite3.Error:
        return False


def verified_backup(path):
    """Back up to ``path`` and prove the copy is readable; a bad copy is deleted and reported as False."""
    path = Path(path)
    backup_db_to(path)
    if verify_db(path):
        return True
    path.unlink(missing_ok=True)
    return False


def prune_backups(folder=None, today=None):
    """Grandfather-father-son retention for ``warehouse_YYYYMMDD.db``: newest daily + one per week + one per month.

    Safety copies (``before_*``) are trimmed separately, newest KEEP_SAFETY_BACKUPS of each kind.
    """
    folder = Path(folder or config.BACKUP_DIR)
    keep, weeks, months = set(), set(), set()
    dated = []
    for f in folder.glob("warehouse_*.db"):
        try:
            dated.append((datetime.strptime(f.stem.split("_")[1], "%Y%m%d").date(), f))
        except (ValueError, IndexError):
            pass
    dated.sort(reverse=True)
    for n, (d, f) in enumerate(dated):
        wk, mo = d.isocalendar()[:2], (d.year, d.month)
        if n < config.KEEP_AUTO_BACKUPS:
            keep.add(f)
        if wk not in weeks and len(weeks) < config.KEEP_WEEKLY_BACKUPS:
            weeks.add(wk)
            keep.add(f)
        if mo not in months and len(months) < config.KEEP_MONTHLY_BACKUPS:
            months.add(mo)
            keep.add(f)
    for _, f in dated:
        if f not in keep:
            f.unlink(missing_ok=True)
    for kind in ("before_delete_*.db", "before_import_*.db", "before_v*.db", "before_restore_*.pwbak"):
        for old in sorted(folder.glob(kind))[:-config.KEEP_SAFETY_BACKUPS]:
            old.unlink(missing_ok=True)


_last_problem = None                                         # also kept here: a full disk cannot save settings either


def _why(e):
    text = str(e).lower()
    if isinstance(e, BackupCheckFailed):
        return "check"
    if getattr(e, "errno", None) in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)) or "disk is full" in text:
        return "full"
    if isinstance(e, PermissionError) or "readonly" in text or "unable to open" in text:
        return "denied"
    return "other"


def _note_backup(error=None):
    """Remember how the last automatic backup went, for the next screen or the next start."""
    global _last_problem
    from personal_warehouse.settings import load_settings, save_settings
    _last_problem = None if error is None else {
        "at": datetime.now().strftime("%Y-%m-%d %H:%M"), "code": _why(error), "detail": str(error)[:300]}
    if _last_problem or load_settings().get("backup_problem"):
        try:
            save_settings(backup_problem=_last_problem)
        except Exception:                                    # noqa: BLE001 - _last_problem still tells this session
            pass


def backup_problem():
    """{at, code, detail} of a failed automatic backup that no later backup has made good, or None."""
    from personal_warehouse.settings import load_settings
    p = _last_problem or load_settings().get("backup_problem")
    return p if isinstance(p, dict) else None


def auto_backup(overwrite):
    """Today's local backup. Never raises: a failure is remembered, shown to the user and tried again at the next start."""
    target = config.BACKUP_DIR / f"warehouse_{datetime.now():%Y%m%d}.db"
    try:
        if overwrite or not target.exists() or backup_problem():
            tmp = target.with_name(target.name + ".tmp")        # never replace a good backup with a half-written one
            try:
                if not verified_backup(tmp):
                    raise BackupCheckFailed("The copy could not be read back")
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
            _note_backup()
    except Exception as e:                                      # noqa: BLE001 - reported on the dashboard
        _note_backup(e)
        return False
    try:
        prune_backups()
    except Exception:                                           # noqa: BLE001 - old copies can wait
        pass
    return True
