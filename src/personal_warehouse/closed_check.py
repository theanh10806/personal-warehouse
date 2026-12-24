"""The short stock check that runs while the app is closed: at sign-in and once a day, only when the user turned it on.

``--check`` reads the warehouse read-only, shows at most one notification and ends. It never migrates, backs up, cleans
up, looks for updates or opens a window. Windows starts it through two entries of the current user, both without admin
rights: a ``Run`` value (sign-in) and a scheduled task (daily). The uninstaller removes both (packaging/installer.iss).
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape

from personal_warehouse.core import notices
from personal_warehouse.i18n import LANGS, set_language, tr
from personal_warehouse.settings import load_settings, save_settings

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "PersonalWarehouseCheck"
DAILY_AT = "09:00"
SIGN_IN_WAIT = 40                                            # seconds, so the notification is not lost in a busy desktop


# ------------------------------------------------------------------ the entries in Windows
def support():
    """'' when Windows can start the check for this copy of the app, else why not: other / store / source."""
    if sys.platform != "win32":
        return "other"
    from personal_warehouse.updater import is_store_package
    if is_store_package():
        return "store"                                       # its files cannot be started by a scheduled task
    return "" if getattr(sys, "frozen", False) or _installed_source() else "source"


def _installed_source():
    """Run from source, ``-m personal_warehouse`` only works outside our folder when the package was installed."""
    from importlib import metadata
    try:
        metadata.distribution("personal-warehouse")
        return _pythonw().is_file()
    except metadata.PackageNotFoundError:
        return False


def _pythonw():
    return Path(sys.executable).with_name("pythonw.exe")     # no console window


def program():
    """How to start this copy of the app, as a list."""
    if getattr(sys, "frozen", False):
        return [str(sys.executable)]
    return [str(_pythonw()), "-m", "personal_warehouse"]


def run_line():
    return subprocess.list2cmdline(program() + ["--check", "--sign-in"])


def task_name():
    return "PersonalWarehouseCheck-" + os.environ.get("USERNAME", "user")     # installer.iss: {username}


def task_xml():
    first, *rest = program()
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Personal Warehouse: daily low stock check</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>2026-01-01T{DAILY_AT}:00</StartBoundary><Enabled>true</Enabled>
    <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable><ExecutionTimeLimit>PT15M</ExecutionTimeLimit><Enabled>true</Enabled></Settings>
  <Actions Context="Author"><Exec><Command>{escape(first)}</Command><Arguments>{escape(subprocess.list2cmdline(rest + ["--check"]))}</Arguments></Exec></Actions>
</Task>
"""


def _schtasks(*args):
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "schtasks.exe")
    done = subprocess.run([exe, *args], capture_output=True, timeout=30, check=False,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.returncode == 0


def _set_run(line):
    """Write the sign-in entry, or remove it when ``line`` is None."""
    import winreg
    if line is not None:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, line)
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_NAME)
    except FileNotFoundError:
        pass


def _get_run():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_NAME)[0]
    except OSError:
        return None


def _create_task():
    folder = tempfile.mkdtemp(prefix="pw-task-")
    path = Path(folder) / "task.xml"
    try:
        path.write_bytes(task_xml().encode("utf-16"))
        return _schtasks("/Create", "/F", "/TN", task_name(), "/XML", str(path))
    finally:
        path.unlink(missing_ok=True)
        Path(folder).rmdir()


def turn_on():
    """Register both entries. Returns the ones that Windows refused, out of {"sign_in", "daily"}."""
    refused = set()
    for name, work in (("sign_in", lambda: _set_run(run_line()) or True), ("daily", _create_task)):
        try:
            if not work():
                refused.add(name)
        except (OSError, subprocess.SubprocessError):
            refused.add(name)
    return refused


def turn_off():
    """Remove both entries. True when neither is left."""
    gone = True
    try:
        _set_run(None)
    except OSError:
        gone = False
    try:
        if not _schtasks("/Delete", "/F", "/TN", task_name()) and _schtasks("/Query", "/TN", task_name()):
            gone = False
    except (OSError, subprocess.SubprocessError):
        gone = False
    return gone


def repair():
    """At every start of the app: a copy that was moved or reinstalled registers its new place."""
    st = load_settings()
    if not support() and st.get("notify_closed") and (_get_run() != run_line() or st.get("check_line") != run_line()):
        refused = turn_on()
        if len(refused) < 2:
            save_settings(check_line=None if refused else run_line())       # None: try the refused one again next time


# ------------------------------------------------------------------ the check itself
def _decide():
    """The notice to show, or None. Holds the app lock while it looks, so it never works beside the open app."""
    from personal_warehouse import version_guard, win_notify
    from personal_warehouse.core.database import backup_problem
    from personal_warehouse.instance import single_instance
    if version_guard.check()["status"] == "older" or not win_notify.available():
        return None
    with single_instance() as alone:
        if not alone:                                        # the app is open and tells by itself
            return None
        found = notices.read_closed()
        if found is None:
            return None
        st = load_settings()
        old = notices._memory(st, "notify_closed_told")
        notice, new = notices.closed_look(old, found, notices.backup_problems(st, backup_problem()))
        if new != old:
            save_settings(notify_closed_told=new)            # before it shows: a failure must not repeat every time
        return notice


def _open_app(page):
    subprocess.Popen(program() + (["--show-low"] if page == "low" else []), close_fds=True)


def run(argv, wait=time.sleep):
    """``--check``. Never raises and never shows an error: nobody asked for anything on screen."""
    try:
        from personal_warehouse import win_notify
        st = load_settings()
        set_language(st.get("lang") if st.get("lang") in LANGS else "vi")
        trial = "--try" in argv
        if not trial and not st.get("notify_closed"):
            if st.get("notify_closed") is False and not support():
                turn_off()                                   # switched off, but Windows kept an entry
            return
        if "--sign-in" in argv:
            wait(SIGN_IN_WAIT)
        notice = notices.sample_notice(closed=True) if trial else _decide()
        if notice:
            win_notify.identity()
            win_notify.show_and_wait(notice, _open_app)
    except Exception:                                        # noqa: BLE001 - see above
        pass


def start_trial():
    subprocess.Popen(program() + ["--check", "--try"], close_fds=True)


def why_not():
    code = support()
    return tr("nt_no_" + code) if code else ""
