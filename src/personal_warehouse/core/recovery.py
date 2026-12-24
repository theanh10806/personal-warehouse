"""When the database file cannot be used: say so, and let the user choose a copy to go back to.

``main`` calls ``check()`` before anything else opens the database. When it is damaged, or gone while backups exist,
``begin()`` closes the database to the rest of the app and the window shows the recovery screen instead of the pages.
The damaged file is never written to or deleted: it moves, with the files SQLite keeps beside it, to
``Database/damaged_<time>``. No GUI code here.
"""
from datetime import datetime
import os
from pathlib import Path
import shutil
import sqlite3
import threading

from personal_warehouse import config
from personal_warehouse.core import database, transfer
from personal_warehouse.core.transfer import PackageError

_SIDE_FILES = ("-journal", "-wal", "-shm")                   # an old journal beside a restored file would damage it
_lock = threading.Lock()
_reason = ""


def open_data():
    """The normal start-up work on a healthy database."""
    from personal_warehouse.core.history import purge_trash
    database.pre_migration_backup()
    database.init_db()
    database.auto_backup(overwrite=False)
    purge_trash()


def _good_db(path):
    """How many items a backup holds, or None when it cannot be used."""
    try:
        return transfer._counts(path)[0] if database.verify_db(path) else None
    except sqlite3.Error:
        return None


def check():
    """'' when the database can be opened, 'damaged', or 'missing' (no data although backups with items exist).

    A locked file or a folder without permission is not damage: those errors are raised as before.
    """
    path = config.DB_PATH
    tables = set()
    if path.exists() and path.stat().st_size:
        try:
            con = sqlite3.connect(path, timeout=10)
            try:
                if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                    return "damaged"
                tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                con.close()
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError:
            return "damaged"
        if tables:
            return "" if {"items", "movements"} <= tables else "damaged"
    return "missing" if any(_good_db(f) for f in config.BACKUP_DIR.glob("*.db")) else ""


def begin(reason):
    global _reason
    _reason = reason
    database.block(True)


def active():
    """The reason the recovery screen is showing, or ''."""
    return _reason


# ------------------------------------------------------------------ what can be restored
def points():
    """Usable copies, newest first: the Backup folder and the cloud folder. Broken copies are left out."""
    from personal_warehouse.settings import load_settings
    out = []
    for r in transfer.restore_points(limit=100):
        if r["items"] is None or (r["name"].endswith(".db") and _good_db(config.BACKUP_DIR / r["name"]) is None):
            continue
        out.append({"id": "backup:" + r["name"], "name": r["name"], "kind": r["kind"], "when": r["when"],
                    "items": r["items"]})
    folder = load_settings().get("sync_dir")
    for f in transfer.cloud_copies(folder) if folder else []:
        m = transfer.read_manifest(f)
        if m:
            out.append({"id": "cloud:" + f.name, "name": f.name, "kind": "cloud", "when": str(m.get("created", ""))[:16],
                        "items": m.get("items", 0)})
    out.sort(key=lambda r: r["when"], reverse=True)
    return out


def point_path(point_id):
    """The file behind an id from ``points()``; only a file name inside the two folders, never a path."""
    from personal_warehouse.settings import load_settings
    where, _, name = str(point_id).partition(":")
    folder = {"backup": config.BACKUP_DIR, "cloud": load_settings().get("sync_dir")}.get(where)
    path = Path(folder) / Path(name).name if folder and name else None
    return path if path and path.is_file() else None


# ------------------------------------------------------------------ going back
def _set_aside():
    """Move the unusable database and its side files to a new folder. Returns that folder, or None if nothing was there."""
    files = [p for p in (Path(str(config.DB_PATH) + ext) for ext in ("",) + _SIDE_FILES) if p.exists()]
    if not files:
        return None
    base = f"damaged_{datetime.now():%Y%m%d_%H%M%S}"
    folder, n = config.DB_DIR / base, 1
    while folder.exists():
        n += 1
        folder = config.DB_DIR / f"{base}_{n}"
    folder.mkdir(parents=True)
    try:
        for p in files:
            os.replace(p, folder / p.name)
    except OSError:                                          # in use by another program: leave everything as it was
        _put_back(folder)
        raise
    return folder


def _put_back(folder):
    for p in list(folder.iterdir()):
        os.replace(p, config.DB_PATH.with_name(p.name))
    folder.rmdir()


def _keep_todays_backup(chosen):
    """Closing the app replaces today's backup, so keep today's under its own name unless it is the one restored."""
    today = config.BACKUP_DIR / f"warehouse_{datetime.now():%Y%m%d}.db"
    if today.is_file() and (chosen is None or Path(chosen).resolve() != today.resolve()):
        shutil.copy2(today, config.BACKUP_DIR / f"before_recover_{datetime.now():%Y%m%d_%H%M%S_%f}.db")


def _replace(chosen, work):
    global _reason
    with _lock:
        if not _reason:
            raise ValueError("The database is already open")
        _keep_todays_backup(chosen)
        aside = _set_aside()
        database.block(False)
        try:
            work()
            open_data()
        except BaseException:
            database.block(True)
            for ext in ("",) + _SIDE_FILES:                  # the copy that did not work; its source is untouched
                Path(str(config.DB_PATH) + ext).unlink(missing_ok=True)
            if aside:
                _put_back(aside)
            raise
        _reason = ""
        return aside


def restore(path, password=None):
    """Open the copy at ``path`` as the warehouse. Returns (items, folder of the damaged file or None).

    The copy is checked first; when it cannot be used nothing is moved and PackageError is raised.
    """
    path = Path(path)
    if path.suffix == ".db":
        if not database.verify_db(path):
            raise PackageError("damaged")
        aside = _replace(path, lambda: transfer.restore_db_file(path))
    else:
        transfer.inspect_package(path, password)
        aside = _replace(path, lambda: transfer.restore_package(path, password))
    with database.db() as con:
        return con.execute("SELECT COUNT(*) FROM items").fetchone()[0], aside


def start_empty():
    """Begin with an empty warehouse. Returns the folder of the damaged file, or None."""
    return _replace(None, lambda: None)
