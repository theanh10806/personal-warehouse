"""Closing the app: the cloud copy is made on every way out, once, and never blocks closing."""
import sys
import threading
import time
import types

import pytest

from personal_warehouse import config
from personal_warehouse.core import closing, transfer
from personal_warehouse.i18n import set_language
from personal_warehouse.settings import load_settings, save_settings
from personal_warehouse.webui import desktop
from personal_warehouse.webui.api import Api


def add(name="Oil filter"):
    r = Api().save_item(dict(name=name, section="A", part="1", condition="New", unit="pcs", quantity="1",
                             confirmed=["duplicate"]))
    assert r["ok"]


@pytest.fixture()
def cloud(data_dir, tmp_path):
    set_language("en")
    folder = tmp_path / "OneDrive"
    folder.mkdir()
    add()
    save_settings(sync_dir=str(folder))
    return folder


@pytest.fixture()
def calls(monkeypatch):
    done, real = [], transfer.sync_to_folder
    monkeypatch.setattr(transfer, "sync_to_folder", lambda f: (done.append(f), real(f))[1])
    return done


class Event(list):
    def __iadd__(self, fn):
        self.append(fn)
        return self


def open_and_close(monkeypatch, how="x"):
    """Run desktop.run() with a stand-in pywebview. Like the real one, `closed` handlers run in their own thread."""
    window = types.SimpleNamespace(events=types.SimpleNamespace(closed=Event(), shown=Event()), api=None)
    threads = []

    def closed():
        for fn in window.events.closed:
            threads.append(threading.Thread(target=fn))
            threads[-1].start()
    window.destroy = closed
    fake = types.ModuleType("webview")

    def create_window(*a, js_api=None, **k):
        window.api = js_api
        return window
    fake.create_window = create_window
    fake.start = lambda **k: window.api.quit() if how == "quit" else closed()
    monkeypatch.setitem(sys.modules, "webview", fake)
    desktop.run()
    for t in threads:
        t.join(10)
    return window.api


@pytest.mark.parametrize("how", ["x", "quit"])
def test_window_close_and_quit_make_one_cloud_copy(cloud, calls, monkeypatch, how):
    open_and_close(monkeypatch, how)
    assert len(calls) == 1
    assert transfer.inspect_package(transfer.latest_in_folder(cloud))["items"] == 1
    assert list(config.BACKUP_DIR.glob("warehouse_*.db"))
    assert load_settings()["last_sync"] and Api().bootstrap()["sync_problem"] == ""


def test_the_copy_is_ready_before_the_app_lock_is_released(cloud, monkeypatch):
    real = transfer.sync_to_folder
    monkeypatch.setattr(transfer, "sync_to_folder", lambda f: (time.sleep(0.3), real(f))[1])
    window = types.SimpleNamespace(events=types.SimpleNamespace(closed=Event(), shown=Event()))
    fake = types.ModuleType("webview")
    fake.create_window = lambda *a, **k: window
    fake.start = lambda **k: threading.Thread(target=window.events.closed[0]).start()
    monkeypatch.setitem(sys.modules, "webview", fake)
    desktop.run()
    assert transfer.latest_in_folder(cloud)                  # run() itself waited for the other thread


def test_no_cloud_folder_means_local_backup_only(cloud, calls):
    save_settings(sync_dir="")
    closing.Closer().run()
    assert calls == [] and list(config.BACKUP_DIR.glob("warehouse_*.db")) and not load_settings().get("sync_problem")


def test_missing_folder_does_not_block_and_is_told_at_next_start(cloud):
    save_settings(sync_dir=str(cloud / "gone"))
    closing.Closer().run()
    assert "not found" in Api().bootstrap()["sync_problem"]
    save_settings(sync_dir=str(cloud))                       # the drive is back: the next copy clears the message
    assert Api().sync_now()["bootstrap"]["sync_problem"] == ""


def test_slow_folder_is_given_up_and_told_and_a_late_finish_clears_it(cloud, monkeypatch):
    gate, real = threading.Event(), transfer.sync_to_folder
    monkeypatch.setattr(transfer, "sync_to_folder", lambda f: (gate.wait(10), real(f))[1])
    start = time.monotonic()
    closing.Closer(wait=0.2).run()
    assert time.monotonic() - start < 3
    assert "too slow" in Api().bootstrap()["sync_problem"]
    gate.set()
    for _ in range(100):
        if not load_settings().get("sync_problem"):
            break
        time.sleep(0.05)
    assert Api().bootstrap()["sync_problem"] == ""


def test_write_error_is_told(cloud, monkeypatch):
    def full(folder):
        raise OSError("No space left")
    monkeypatch.setattr(transfer, "sync_to_folder", full)
    closing.Closer().run()
    assert "No space left" in Api().bootstrap()["sync_problem"]


def test_empty_warehouse_does_not_replace_todays_good_copy(cloud):
    assert Api().sync_now()["ok"]
    assert Api().delete_items([1], True)["ok"]
    closing.Closer().run()
    assert transfer.inspect_package(transfer.latest_in_folder(cloud))["items"] == 1
    assert "empty" in Api().bootstrap()["sync_problem"]


def test_after_moving_the_data_folder_the_result_is_in_the_new_settings(cloud, tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(config, "LOCATION_FILE", tmp_path / "state" / "location.txt")
    monkeypatch.setattr(config, "SUBFOLDERS", ("Database", "Photos", "Backup", "Trash", "Export", "Labels"))
    save_settings(sync_dir=str(cloud / "gone"))
    api, new = Api(), tmp_path.parent / (tmp_path.name + "_new")
    r = api.data_move(str(new))
    assert r["ok"], r
    api.quit()
    assert json.loads((new / "settings.json").read_text())["sync_problem"]["code"] == "missing"


def test_failed_installer_start_keeps_the_closing_work_for_later(cloud, calls, monkeypatch):
    from personal_warehouse import updater
    api = Api()
    api._window = types.SimpleNamespace(destroy=lambda: None)
    api._dl = {"finished": True, "error": "", "path": "x.exe"}
    monkeypatch.setattr(api, "_can_install", lambda: True)

    def broken(path):
        raise ValueError("no installer")
    monkeypatch.setattr(updater, "launch_installer", broken)
    assert api.update_install()["ok"] is False and len(calls) == 1
    api._window = None
    api.quit()
    assert len(calls) == 2


def test_stale_half_written_files_are_cleaned(cloud):
    import os
    old, fresh = cloud / "MyWarehouse_20200101.pwbak.part", cloud / "MyWarehouse_20200102.pwbak.part"
    for p in (old, fresh):
        p.write_bytes(b"x")
    os.utime(old, (1, 1))
    assert Api().sync_now()["ok"]
    assert not old.exists() and fresh.exists()               # a fresh one may belong to another computer
