"""What a Windows notification should say, and when. No GUI or Windows code here (that is ``win_notify.py``).

Two callers, each with its own memory in settings.json, so neither hides anything from the other:

* the open app (``open_look``) tells an item once, when it becomes low or runs out, and again only after it recovered;
* the short check that runs while the app is closed (``closed_look``) sends one summary, at most once a day, and stays
  quiet for ``REMIND_DAYS`` days while nothing on the list got worse.

Texts carry names and counts only, no prices: Windows may show them on the lock screen.
"""
from datetime import date
from pathlib import Path
import sqlite3

from personal_warehouse import config
from personal_warehouse.core.formatting import item_name
from personal_warehouse.i18n import tr

REMIND_DAYS = 3
SHOWN = 3                                                    # names per group, the rest is a count
TITLE_MAX, BODY_MAX, NAME_MAX = 60, 240, 40                  # Windows cuts at 63 and 255 characters
_WORSE = {None: 0, "low": 1, "out": 2}


# ------------------------------------------------------------------ reading
def low_items(con):
    """({item id: "out" | "low"}, {item id: name}, highest item id): active items at or under their minimum."""
    rows = con.execute("""SELECT id, name, name_ar, quantity FROM items WHERE is_active=1
        AND (quantity<=0 OR (min_stock>0 AND quantity<=min_stock)) ORDER BY name COLLATE NOCASE, id""").fetchall()
    top = con.execute("SELECT COALESCE(MAX(id),0) FROM items").fetchone()[0]
    return {str(r["id"]): "out" if r["quantity"] <= 0 else "low" for r in rows}, {str(r["id"]): item_name(r) for r in rows}, top


def read_closed():
    """``low_items`` for the closed app: read-only, and None when the file is not one this version can simply read."""
    path = Path(config.DB_PATH)
    if not path.is_file():
        return None
    try:
        con = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            con.row_factory = sqlite3.Row
            if con.execute("PRAGMA user_version").fetchone()[0] != config.SCHEMA_VERSION:
                return None
            return low_items(con)
        finally:
            con.close()
    except sqlite3.Error:                                    # locked, damaged, no permission: the app tells when it opens
        return None


def backup_problems(settings, local=None):
    """{"local": code, "cloud": code} for the backups whose last try failed."""
    out = {}
    local = local or settings.get("backup_problem")
    if isinstance(local, dict):
        out["local"] = str(local.get("code") or "other")
    cloud = settings.get("sync_problem")
    if settings.get("sync_dir") and isinstance(cloud, dict):
        code = str(cloud.get("code") or "unfinished")
        out["cloud"] = f"drop {cloud.get('at')}" if code == "drop" else code      # each big drop is its own event
    return out


# ------------------------------------------------------------------ wording
def _cut(text, size):
    text = " ".join(str(text).split())                       # a name may hold line breaks
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def _names(ids, names):
    shown = ", ".join(_cut(names[i], NAME_MAX) for i in ids[:SHOWN])
    return tr("nt_more", shown, len(ids) - SHOWN) if len(ids) > SHOWN else shown


def stock_notice(items, names):
    out, low = ([i for i in items if items[i] == s] for s in ("out", "low"))
    lines = [tr(key, _names(ids, names)) for key, ids in (("nt_out", out), ("nt_low", low)) if ids]
    title = tr("nt_title_one") if len(items) == 1 else tr("nt_title", len(items))
    return {"title": _cut(title, TITLE_MAX), "body": "\n".join(_cut(x, BODY_MAX // len(lines) - 1) for x in lines),
            "page": "low", "warn": False}


def backup_notice(problems):
    which = "both" if len(problems) > 1 else next(iter(problems))
    if which == "cloud" and problems["cloud"].startswith("drop"):
        which = "drop"
    return {"title": _cut(tr("nt_backup_title"), TITLE_MAX), "body": _cut(tr("nt_backup_" + which), BODY_MAX),
            "page": "", "warn": True}


def sample_notice(closed=False):
    return {"title": _cut(tr("nt_try_title"), TITLE_MAX), "body": _cut(tr("nt_try_closed" if closed else "nt_try_open"), BODY_MAX),
            "page": "low", "warn": False}


# ------------------------------------------------------------------ deciding
def _memory(settings, key):
    m = settings.get(key)
    return m if isinstance(m, dict) and isinstance(m.get("items"), dict) else None


def _news(items, told):
    return {i: s for i, s in items.items() if _WORSE[s] > _WORSE.get(told.get(i), 0)}


def baseline(found, problems):
    """The memory that treats everything as already told."""
    return {"items": found[0], "top": found[2], "problems": problems}


def open_look(memory, found, problems):
    """(list of (notice, memory once it was shown), memory when nothing is left to show) while the app is open.

    The first look ever sends one summary. An item created low or empty is not news to the person who just typed it.
    """
    items, names, top = found
    memory = memory or {"items": {}, "top": None, "problems": {}}
    told, seen, before = memory["items"], memory.get("top"), memory.get("problems") or {}
    fresh = {i: s for i, s in _news(items, told).items() if seen is None or int(i) <= seen}
    failed = {k: v for k, v in problems.items() if before.get(k) != v}
    end = baseline(found, problems)
    out = []
    if fresh:
        out.append((stock_notice(fresh, names), {**end, "problems": before if failed else problems}))
    if failed:
        out.append((backup_notice(failed), end))
    return out, end


def closed_look(memory, found, problems, today=None):
    """(one notice or None, new memory) for the check that runs while the app is closed."""
    today = today or date.today()
    items, names, _ = found
    memory = memory or {"items": {}, "problems": {}, "day": ""}
    try:
        days = (today - date.fromisoformat(memory.get("day") or "")).days
    except ValueError:
        days = None                                          # never reminded yet
    if days == 0:
        return None, memory
    before = memory.get("problems") or {}
    worse = _news(items, memory["items"]) or any(before.get(k) != v for k, v in problems.items())
    due = days is None or days < 0 or days >= REMIND_DAYS    # < 0: the clock was set back
    if not (items or problems) or not (worse or due):
        # nothing is worse than before; what recovered is forgotten here, so it counts as news when it runs low again
        return None, {"items": items, "problems": problems, "day": memory.get("day") or ""}
    notice = stock_notice(items, names) if items else backup_notice(problems)
    if items and problems:
        notice["body"] = _cut(notice["body"].replace("\n", " "), BODY_MAX - 80) + "\n" + _cut(tr("nt_backup_short"), 78)
        notice["warn"] = True
    return notice, {"items": items, "problems": problems, "day": today.isoformat()}


def settle():
    """After a restore or when the switch goes on: what is low now is known, tell only what happens next."""
    from personal_warehouse.core.database import backup_problem, db
    from personal_warehouse.settings import load_settings, save_settings
    with db() as con:
        found = low_items(con)
    save_settings(notify_told=baseline(found, backup_problems(load_settings(), backup_problem())))
