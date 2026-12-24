"""What happens when the app closes: a local backup, then a fresh copy in the synced (cloud) folder.

The window's X button, ``Api.quit``, the in-app update, the browser mode and the Tk window all use ``Closer``, so the
copy is made on every exit and only once. The cloud part runs in its own thread with a time limit: a missing or slow
folder never blocks closing. The outcome is written to the settings, and the next start tells the user about a copy
that was not made.
"""
from datetime import datetime
from pathlib import Path
import threading

from personal_warehouse.core import recovery, transfer
from personal_warehouse.core.database import auto_backup, backup_problem
from personal_warehouse.i18n import tr
from personal_warehouse.settings import load_settings, save_settings

SYNC_WAIT = 20                                               # seconds the closing app waits for the cloud folder


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _problem(code, detail="", **more):
    save_settings(sync_problem={"at": _now(), "code": code, "detail": str(detail)[:300], **more})


def sync_done():
    save_settings(last_sync=_now(), sync_problem=None)


def problem_text(settings):
    """One line about the last closing whose cloud copy was not made, or '' when all is well."""
    p = settings.get("sync_problem")
    if not settings.get("sync_dir") or not isinstance(p, dict):
        return ""
    if p.get("code") == "drop":
        return tr("sync_dropped", p.get("at") or "?", p.get("now"), p.get("before"), p.get("detail") or "")
    code = p.get("code") if p.get("code") in ("missing", "empty", "fail") else "unfinished"
    return tr("sync_problem", p.get("at") or "?", tr("sync_why_" + code, p.get("detail") or ""))


def backup_text():
    """One line about the automatic backup on this computer when the last try failed, or ''."""
    p = backup_problem()
    if not p:
        return ""
    code = p.get("code") if p.get("code") in ("full", "denied", "check") else "other"
    last = transfer.backup_status({})["local"]
    return (tr("backup_problem", p.get("at") or "?", tr("backup_why_" + code, p.get("detail") or "")) + " "
            + (tr("backup_last_good", last) if last else tr("backup_none_good")))


def _sync(folder):
    """Nobody can be asked while the app closes, so the safe choice is made here and told at the next start."""
    try:
        if folder.is_dir() and not transfer.item_count() and transfer.previous_copy(folder)[1]:
            _problem("empty")                                # an empty warehouse must not become the newest copy
            return
        _, m = transfer.sync_to_folder(folder)
        sync_done()
        if m.get("kept"):
            _problem("drop", m["kept"], before=m["kept_items"], now=m["items"])
    except transfer.PackageError:
        _problem("missing")
    except Exception as e:                                   # noqa: BLE001 - told at the next start
        _problem("fail", e)


class Closer:
    """Runs the closing work once. A second caller waits for the first one, then returns."""

    def __init__(self, wait=None):
        self._wait = wait
        self._lock = threading.Lock()
        self._done = False

    def run(self):
        with self._lock:
            if self._done:
                return
            self._done = True
            if recovery.active():                            # closed on the recovery screen: there is nothing to copy
                return
            auto_backup(overwrite=True)
            folder = load_settings().get("sync_dir")
            if not folder:
                return
            try:
                _problem("unfinished")                       # stays if the time runs out or the computer goes off
                worker = threading.Thread(target=_sync, args=(Path(folder),), daemon=True)
                worker.start()
                worker.join(SYNC_WAIT if self._wait is None else self._wait)
            except Exception:                                # noqa: BLE001 - never block closing
                pass
