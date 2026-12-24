"""Starting with a database that cannot be opened: nothing is destroyed and the user picks a copy to go back to."""
import sqlite3
import types

import pytest

from personal_warehouse import config
from personal_warehouse import main as app_main
from personal_warehouse.core import closing, database, recovery, transfer
from personal_warehouse.i18n import set_language
from personal_warehouse.settings import save_settings
from personal_warehouse.webui import server
from personal_warehouse.webui.api import Api


@pytest.fixture(autouse=True)
def fresh(data_dir, monkeypatch):
    set_language("en")
    save_settings(lang="en")
    monkeypatch.setattr(database, "_last_problem", None)
    monkeypatch.setattr(config, "ensure_dirs", lambda: None)
    yield
    database.block(False)
    recovery._reason = ""


def add(n):
    with database.db() as con:
        con.executemany("INSERT INTO items(item_code,name,section,part) VALUES(?,?,'A','1')",
                        [(f"X-{i}-{n}", f"Item {i}") for i in range(n)])


def backup(name, monkeypatch=None):
    assert database.verified_backup(config.BACKUP_DIR / name)


GARBAGE = {"text": b"this is not a database " * 400, "zeros": b"\0" * 8192}


def damage(how):
    data = config.DB_PATH.read_bytes()
    if how == "middle":                                      # opens, but pages in the middle are gone
        page = int.from_bytes(data[16:18], "big")
        bad = data[:page] + b"\xff" * (len(data) - page)
    elif how == "cut":
        bad = data[:len(data) // 2 + 100]
    else:
        bad = GARBAGE[how]
    config.DB_PATH.write_bytes(bad)
    return bad


def start(monkeypatch):
    """main._run in browser mode, returning the Api the page would talk to."""
    got = []
    monkeypatch.setattr(server, "serve", lambda *a, **k: got.append(Api()))
    app_main._run(["--browser"])
    return got[0]


@pytest.mark.parametrize("how", ["text", "zeros", "middle", "cut"])
@pytest.mark.parametrize("kind", ["db", "pwbak"])
def test_damaged_file_is_kept_and_the_chosen_copy_opens(monkeypatch, how, kind):
    add(3)
    name = "warehouse_20200101.db" if kind == "db" else "before_restore_20200101.pwbak"
    backup(name) if kind == "db" else transfer.create_package(config.BACKUP_DIR / name)
    add(2)
    bad = damage(how)
    api = start(monkeypatch)
    assert api.bootstrap()["recovery"] == "damaged"
    assert not api.dashboard()["ok"] and config.DB_PATH.read_bytes() == bad            # nothing touches it meanwhile
    row = api.recovery_points()["rows"][0]
    assert (row["name"], row["items"]) == (name, 3)
    side = {ext: b"side" + ext.encode() for ext in ("-journal", "-wal", "-shm")}
    for ext, data in side.items():
        (config.DB_DIR / ("warehouse.db" + ext)).write_bytes(data)
    asked = api.recovery_restore(row["id"])
    assert asked["needs_confirm"] and "3 item" in asked["message"] and config.DB_PATH.read_bytes() == bad
    done = api.recovery_restore(row["id"], True)
    assert done["ok"] and done["bootstrap"]["recovery"] == "" and "damaged_" in done["message"]
    kept = next(config.DB_DIR.glob("damaged_*"))
    assert (kept / "warehouse.db").read_bytes() == bad
    assert {ext: (kept / ("warehouse.db" + ext)).read_bytes() for ext in side} == side
    assert api.dashboard()["kpis"]["items"]["value"] == "3" and database.verify_db(config.DB_PATH)
    assert start(monkeypatch).bootstrap()["recovery"] == ""                            # and the next start is normal


def test_missing_or_empty_file_with_backups_is_not_replaced_by_an_empty_warehouse(monkeypatch):
    add(3)
    backup("warehouse_20200101.db")
    config.DB_PATH.unlink()
    api = start(monkeypatch)
    assert api.bootstrap()["recovery"] == "missing"
    api.dashboard(), api.inventory(), api.sync_now()
    assert not config.DB_PATH.exists()
    config.DB_PATH.write_bytes(b"")
    assert recovery.check() == "missing"
    assert api.recovery_restore("backup:warehouse_20200101.db", True)["ok"]
    assert api.dashboard()["kpis"]["items"]["value"] == "3"


def test_first_start_and_healthy_start_are_untouched(monkeypatch):
    config.DB_PATH.unlink()
    assert start(monkeypatch).bootstrap()["recovery"] == "" and config.DB_PATH.exists()
    add(1)
    assert start(monkeypatch).dashboard()["ok"]


def test_locked_file_is_not_called_damaged(monkeypatch):
    con = sqlite3.connect(config.DB_PATH)
    con.execute("BEGIN EXCLUSIVE")
    real = sqlite3.connect
    monkeypatch.setattr(recovery.sqlite3, "connect", lambda p, timeout=0: real(p, timeout=0.05))
    with pytest.raises(sqlite3.OperationalError):
        recovery.check()
    con.close()


def test_failed_restore_puts_everything_back(monkeypatch):
    add(3)
    backup("warehouse_20200101.db")
    bad = damage("text")
    (config.DB_DIR / "warehouse.db-journal").write_bytes(b"j")
    recovery.begin("damaged")
    monkeypatch.setattr(database, "pre_migration_backup", lambda: 1 / 0)
    assert not Api().recovery_restore("backup:warehouse_20200101.db", True)["ok"]
    assert config.DB_PATH.read_bytes() == bad and (config.DB_DIR / "warehouse.db-journal").read_bytes() == b"j"
    assert not list(config.DB_DIR.glob("damaged_*")) and recovery.active() == "damaged"
    monkeypatch.undo()


def test_bad_copies_are_not_offered_and_not_used():
    add(3)
    backup("warehouse_20200101.db")
    (config.BACKUP_DIR / "warehouse_20200102.db").write_bytes(b"x" * 5000)
    (config.BACKUP_DIR / "before_restore_1.pwbak").write_bytes(b"x" * 5000)
    bad = damage("text")
    recovery.begin("damaged")
    api = Api()
    assert [r["name"] for r in api.recovery_points()["rows"]] == ["warehouse_20200101.db"]
    assert not api.recovery_restore("backup:warehouse_20200102.db", True)["ok"]
    assert not api.recovery_restore("backup:../Database/warehouse.db", True)["ok"]
    assert config.DB_PATH.read_bytes() == bad and recovery.active()


def test_cloud_copies_are_offered_even_the_kept_ones(tmp_path):
    folder = tmp_path / "Drive"
    folder.mkdir()
    save_settings(sync_dir=str(folder))
    add(8)
    Api().sync_now()
    with database.db() as con:
        con.execute("DELETE FROM items WHERE id>1")
    Api().sync_now(True)
    damage("text")
    recovery.begin("damaged")
    rows = Api().recovery_points()["rows"]
    assert sorted(r["items"] for r in rows) == [1, 8] and {r["kind"] for r in rows} == {"cloud"}
    assert Api().recovery_restore(next(r["id"] for r in rows if r["items"] == 8), True)["ok"]


def test_todays_backup_survives_choosing_an_older_one(monkeypatch):
    add(3)
    backup("warehouse_20200101.db")
    add(2)
    database.auto_backup(True)
    damage("text")
    recovery.begin("damaged")
    assert Api().recovery_restore("backup:warehouse_20200101.db", True)["ok"]
    closing.Closer().run()                                                             # writes today's backup again
    assert [transfer._counts(f)[0] for f in config.BACKUP_DIR.glob("before_recover_*.db")] == [5]


def test_start_empty_needs_a_yes_and_keeps_the_file():
    add(3)
    bad = damage("text")
    recovery.begin("damaged")
    assert Api().recovery_points()["rows"] == []
    assert Api().recovery_empty()["needs_confirm"] and recovery.active()
    assert Api().recovery_empty(True)["ok"] and Api().dashboard()["kpis"]["items"]["value"] == "0"
    assert next(config.DB_DIR.glob("damaged_*/warehouse.db")).read_bytes() == bad


def test_package_from_a_file_with_password(tmp_path):
    pytest.importorskip("cryptography")
    add(3)
    path = tmp_path / "usb.pwbak"
    transfer.create_package(path, "secret")
    bad = damage("text")
    recovery.begin("damaged")
    assert Api().restore_inspect(str(path))["needs_password"]
    assert not Api().restore_apply(str(path), "wrong")["ok"] and config.DB_PATH.read_bytes() == bad
    assert Api().restore_apply(str(path), "secret")["bootstrap"]["recovery"] == ""


def test_closing_on_the_recovery_screen_changes_nothing(tmp_path):
    folder = tmp_path / "Drive"
    folder.mkdir()
    save_settings(sync_dir=str(folder))
    add(3)
    backup("warehouse_20200101.db")
    bad = damage("text")
    recovery.begin("damaged")
    Api()._finish()
    assert config.DB_PATH.read_bytes() == bad and not list(folder.iterdir())
    assert [f.name for f in config.BACKUP_DIR.iterdir()] == ["warehouse_20200101.db"]


@pytest.mark.parametrize("restore", [True, False])
def test_classic_window(fake_tk, monkeypatch, restore):
    add(3)
    backup("warehouse_20200101.db")
    damage("text")
    fake_tk.tk.Listbox = lambda *a, **k: types.SimpleNamespace(
        insert=lambda *a: None, selection_set=lambda *a: None, pack=lambda **k: None, curselection=lambda: (0,))
    opened = []
    from personal_warehouse.ui import app, recovery as window
    monkeypatch.setattr(window.RecoveryWindow, "mainloop", lambda self: self.restore_selected() if restore else None, raising=False)
    monkeypatch.setattr(app.WarehouseApp, "mainloop", lambda self: opened.append(1), raising=False)
    app_main._run(["--tk"])
    assert opened == ([1] if restore else []) and bool(recovery.active()) is not restore
    assert not fake_tk.messagebox.showerror.called
