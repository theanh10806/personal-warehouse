"""Tells the open app's stock and backup news through Windows. Works on its own thread, so no stock action waits for it."""
import threading
import time

from personal_warehouse.core import notices, recovery
from personal_warehouse.core.database import backup_problem, db
from personal_warehouse.settings import load_settings, save_settings

START_WAIT = 5                                               # the window is drawn first
GROUP_WAIT = 2                                               # several quick changes become one notification
BETWEEN = 12                                                 # Windows replaces a notification that follows at once


class Notifier:
    def __init__(self, send, start_wait=START_WAIT, group_wait=GROUP_WAIT, between=BETWEEN):
        self.send = send
        self._waits = start_wait, group_wait, between
        self._changed = threading.Event()
        self._paused = False
        self._lock = threading.Lock()                        # looking and settling must not mix

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="notifier").start()
        self.poke()

    def poke(self):
        """Something may have changed. Returns at once."""
        self._changed.set()

    def pause(self, flag=True):
        """While the app closes."""
        self._paused = flag

    def settle(self):
        with self._lock:
            notices.settle()

    def _loop(self):
        time.sleep(self._waits[0])
        while True:
            self._changed.wait()
            time.sleep(self._waits[1])
            self._changed.clear()
            try:
                self.look()
            except Exception:                                # noqa: BLE001 - tried again after the next change
                pass

    def look(self):
        with self._lock:
            st = load_settings()
            if self._paused or recovery.active() or not st.get("notify", True):
                return
            with db() as con:
                found = notices.low_items(con)
            old = notices._memory(st, "notify_told")
            todo, end = notices.open_look(old, found, notices.backup_problems(st, backup_problem()))
            for n, (notice, told) in enumerate(todo):
                if n:
                    time.sleep(self._waits[2])
                if self._paused:
                    return
                self.send(notice)                            # when this fails nothing is marked as told
                save_settings(notify_told=told)
            if not todo and end != old:
                save_settings(notify_told=end)
