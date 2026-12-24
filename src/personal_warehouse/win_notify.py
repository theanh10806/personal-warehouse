"""Show one notification on Windows, through the .NET Windows Forms library that pywebview already uses there.

Windows 10 and 11 draw a tray "balloon" as an ordinary notification, under the name registered for our app id. It needs
an icon in the tray for as long as it can be clicked, so one is there for up to ``KEEP`` seconds and then goes away.
Texts are plain properties, never XML or a command. Everything here is Windows-only and imported late.
"""
import os
from pathlib import Path
import sys
import threading

APP_ID = "PersonalWarehouse.App"
KEEP = 300                                                   # seconds the notification stays reachable
ICON = Path(__file__).parent / "webui" / "static" / "icon.ico"


def identity():
    """Own name and icon for the taskbar and notifications. A Store package already has both from Windows."""
    from personal_warehouse.updater import is_store_package
    if sys.platform != "win32" or is_store_package():
        return
    try:
        import ctypes
        import winreg
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}") as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "Personal Warehouse")
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(ICON.with_suffix(".png")))
    except Exception:                                        # noqa: BLE001 - the notification still works, with a plainer name
        pass


def _forms():
    import clr
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    import System.Drawing as Drawing
    import System.Windows.Forms as Forms
    return Forms, Drawing


def available():
    try:
        _forms()
        return True
    except Exception:                                        # noqa: BLE001 - no pythonnet / no .NET
        return False


class Balloon:
    """The tray icon and its notification. Every method must run on the thread that owns the message loop."""

    def __init__(self, on_click, on_gone=lambda: None):
        self._Forms, drawing = _forms()
        self._on_click, self._on_gone = on_click, on_gone
        icon = self._icon = self._Forms.NotifyIcon()
        try:
            icon.Icon = drawing.Icon(str(ICON), self._Forms.SystemInformation.SmallIconSize)
        except Exception:                                    # noqa: BLE001 - without any icon Windows shows nothing
            icon.Icon = drawing.SystemIcons.Application
        icon.Text = "Personal Warehouse"
        icon.BalloonTipClicked += self._clicked
        icon.MouseClick += self._clicked
        timer = self._timer = self._Forms.Timer()
        timer.Interval = KEEP * 1000
        timer.Tick += self._timeout
        self._page = ""

    def show(self, notice):
        self._page = notice["page"]
        self._timer.Stop()
        self._icon.Visible = True
        kind = self._Forms.ToolTipIcon.Warning if notice["warn"] else getattr(self._Forms.ToolTipIcon, "None")
        self._icon.ShowBalloonTip(10000, notice["title"], notice["body"], kind)
        self._timer.Start()

    def hide(self):
        self._timer.Stop()
        self._icon.Visible = False

    def _clicked(self, *_):
        self.hide()
        try:
            self._on_click(self._page)
        finally:
            self._on_gone()

    def _timeout(self, *_):
        self.hide()
        self._on_gone()


class WindowNotifier:
    """Notifications of the open app, on the thread of its own window (pywebview's form)."""

    def __init__(self, form, on_click):
        self._form, self._on_click, self._balloon = form, on_click, None

    def send(self, notice):
        """Show it; raises when Windows refuses. Called from worker threads, never from the window's own thread."""
        from System import Action
        failed = []

        def work():
            try:
                if self._balloon is None:
                    self._balloon = Balloon(self._clicked)
                self._balloon.show(notice)
            except Exception as e:                           # noqa: BLE001 - raised again below, on the caller's thread
                failed.append(e)
        self._form.Invoke(Action(work))
        if failed:
            raise RuntimeError(str(failed[0]))

    def _clicked(self, page):
        try:
            import ctypes
            form, user32 = self._form, ctypes.windll.user32
            if form.WindowState == _forms()[0].FormWindowState.Minimized:
                user32.ShowWindow(ctypes.c_void_p(form.Handle.ToInt64()), 9)          # SW_RESTORE keeps "maximized"
            form.Activate()
        except Exception:                                    # noqa: BLE001 - opening the page still helps
            pass
        # the page must be told from another thread: evaluate_js waits for the window's own thread, which is this one
        threading.Thread(target=self._on_click, args=(page,), daemon=True).start()

    def close(self):
        """The window is going: no icon may stay behind. Runs on the window's own thread."""
        if self._balloon is not None:
            self._balloon.hide()


def show_and_wait(notice, on_click):
    """For the check without a window: show it, then stay until it is clicked or its time is over."""
    from System.Threading import ApartmentState, Thread, ThreadStart
    failed = []

    def work():
        try:
            forms, _ = _forms()
            balloon = Balloon(on_click, forms.Application.ExitThread)
            balloon.show(notice)
            forms.Application.Run()
        except Exception as e:                               # noqa: BLE001 - raised again below
            failed.append(e)
    # whatever happens to the message loop, this process never stays behind
    limit = threading.Timer(KEEP + 30, os._exit, (0,))
    limit.daemon = True
    limit.start()
    thread = Thread(ThreadStart(work))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    thread.Join()
    limit.cancel()
    if failed:
        raise RuntimeError(str(failed[0]))
