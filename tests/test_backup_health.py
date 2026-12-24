"""A failing local backup is told, and a good cloud copy is never lost to an empty or much smaller warehouse."""
import errno
import json

import pytest

from personal_warehouse import config
from personal_warehouse.core import closing, database, transfer
from personal_warehouse.i18n import set_language
from personal_warehouse.settings import load_settings, save_settings
from personal_warehouse.webui.api import Api


@pytest.fixture(autouse=True)
def fresh(data_dir, monkeypatch):
    set_language("en")
    monkeypatch.setattr(database, "_last_problem", None)


def add(n):
    with database.db() as con:
        con.executemany("INSERT INTO items(item_code,name,section,part) VALUES(?,?,'A','1')",
                        [(f"X-{i}", f"Item {i}") for i in range(n)])


def leave(n):
    with database.db() as con:
        con.execute("DELETE FROM items WHERE id NOT IN (SELECT id FROM items ORDER BY id LIMIT ?)", (n,))


# ------------------------------------------------------------------ local backup
@pytest.mark.parametrize("error, text", [
    (OSError(errno.ENOSPC, "No space left on device"), "disk is full"),
    (PermissionError(errno.EACCES, "Permission denied"), "may not write"), (RuntimeError("odd"), "odd"), (None, "read back")])
def test_failure_is_shown_with_the_last_good_date_until_a_backup_works(monkeypatch, error, text):
    assert database.auto_backup(True) and Api().dashboard()["backup_problem"] == ""
    good = next(config.BACKUP_DIR.glob("warehouse_*.db")).read_bytes()
    real = database.verified_backup

    def bad(path):
        path.write_bytes(b"half")
        if error:
            raise error
        return False
    monkeypatch.setattr(database, "verified_backup", bad)
    assert not database.auto_backup(True)
    shown = Api().dashboard()["backup_problem"]
    assert text in shown and "Last good backup: 20" in shown
    assert [f.read_bytes() for f in config.BACKUP_DIR.iterdir()] == [good]           # the good one stays, no left-overs
    assert not Api().backup_retry()["ok"]
    monkeypatch.setattr(database, "_last_problem", None)                             # the next start
    assert text in Api().dashboard()["backup_problem"]
    monkeypatch.setattr(database, "verified_backup", real)
    assert database.auto_backup(False)                                               # tried again although today's exists
    assert Api().dashboard()["backup_problem"] == "" and Api().backup_retry()["ok"]


def test_told_even_when_settings_cannot_be_written_and_no_backup_exists(monkeypatch):
    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(database, "verified_backup", full)
    monkeypatch.setattr("personal_warehouse.settings.atomic_write", full)
    database.auto_backup(True)
    assert "no backup on this computer yet" in Api().dashboard()["backup_problem"]


def test_trouble_with_old_copies_is_not_a_failed_backup(monkeypatch):
    monkeypatch.setattr(database, "prune_backups", lambda: 1 / 0)
    assert database.auto_backup(True) and closing.backup_text() == ""


def test_classic_window_tells_too(fake_tk, monkeypatch):
    monkeypatch.setattr(database, "verified_backup", lambda p: False)
    database.auto_backup(True)
    from personal_warehouse.ui.app import WarehouseApp
    from personal_warehouse.ui.pages import dashboard
    shown = []
    monkeypatch.setattr(dashboard, "chip", lambda *a, **k: shown.append(1) or __import__("unittest.mock").mock.MagicMock())
    win = WarehouseApp()
    win.status = lambda text, ms=0: shown.append(text)
    win.scheduled[-2]()
    assert any("read back" in str(x) for x in shown)


# ------------------------------------------------------------------ cloud copies
@pytest.fixture()
def cloud(tmp_path):
    folder = tmp_path / "Drive"
    folder.mkdir()
    save_settings(sync_dir=str(folder))
    return folder


def items(folder):
    return {f.name: transfer.inspect_package(f)["items"] for f in folder.iterdir()}


def yesterday(folder):
    old = folder / "MyWarehouse_20200101.pwbak"
    transfer.latest_in_folder(folder).rename(old)
    return old


@pytest.mark.parametrize("before, now, asks", [(20, 0, True), (3, 0, True), (20, 10, True), (20, 11, False), (6, 2, False),
                                               (0, 0, False), (5, 9, False)])
def test_what_counts_as_a_big_drop(before, now, asks):
    assert transfer.big_drop(before, now) is asks


@pytest.mark.parametrize("left", [0, 4])
@pytest.mark.parametrize("same_day", [True, False])
def test_back_up_now_asks_and_keeps_the_old_copy(cloud, left, same_day):
    add(20)
    assert Api().sync_now()["ok"]
    if not same_day:
        yesterday(cloud)
    before = items(cloud)
    leave(left)
    asked = Api().sync_now()
    assert asked["needs_confirm"] and "20" in asked["message"] and ("new computer" in asked["message"]) == (left == 0)
    assert items(cloud) == before                                                     # nothing changes before the yes
    done = Api().sync_now(True)
    kept = [n for n in items(cloud) if n.startswith("MyWarehouse-kept_")]
    assert done["ok"] and len(kept) == 1 and kept[0] in done["message"] and items(cloud)[kept[0]] == 20
    assert transfer.inspect_package(transfer.latest_in_folder(cloud))["items"] == left
    assert Api().sync_now()["ok"] and len(items(cloud)) == 2                          # asked once, not every time


def test_kept_copy_outlives_the_seven_day_rotation(cloud):
    add(20)
    Api().sync_now()
    leave(4)
    Api().sync_now(True)
    package = transfer.latest_in_folder(cloud).read_bytes()
    for day in range(10, 25):
        (cloud / f"MyWarehouse_202001{day}.pwbak").write_bytes(package)
    transfer.sync_to_folder(cloud)
    names = list(items(cloud).values())
    assert names.count(20) == 1 and len(names) == transfer.KEEP_SYNC_COPIES + 1


def test_closing_with_an_empty_warehouse_leaves_older_days_alone(cloud):
    add(20)
    Api().sync_now()
    old = yesterday(cloud)
    leave(0)
    closing.Closer().run()
    assert items(cloud) == {old.name: 20} and "empty" in Api().bootstrap()["sync_problem"]


def test_closing_with_far_fewer_items_saves_both_and_tells(cloud):
    add(20)
    Api().sync_now()
    leave(4)
    closing.Closer().run()
    assert sorted(items(cloud).values()) == [4, 20]
    told = Api().bootstrap()["sync_problem"]
    assert "only 4" in told and "had 20" in told and "MyWarehouse-kept_" in told
    assert Api().sync_now()["bootstrap"]["sync_problem"] == ""


def test_new_computer_choosing_a_folder_with_copies_is_asked_first(cloud, monkeypatch):
    add(20)
    Api().sync_now()
    leave(0)
    api = Api()
    monkeypatch.setattr(api, "_window", object())
    monkeypatch.setattr(api, "_dialog", lambda *a, **k: str(cloud))
    asked = api.sync_choose_folder()
    assert asked["needs_confirm"] and list(items(cloud).values()) == [20]
    assert asked["bootstrap"]["sync_dir"] == str(cloud)


def test_failed_write_puts_the_old_copy_back(cloud, monkeypatch):
    add(20)
    Api().sync_now()
    leave(0)
    before = items(cloud)

    def fail(*a):
        raise OSError("gone")
    monkeypatch.setattr(transfer, "create_package", fail)
    assert "gone" in Api().sync_now(True)["error"]
    assert items(cloud) == before


def test_copy_of_today_that_cannot_be_read_is_not_written_over(cloud):
    add(2)
    today = transfer.copy_of_today(cloud)
    today.write_bytes(b"not downloaded yet")
    assert Api().sync_now()["ok"]
    assert sorted(f.read_bytes() == b"not downloaded yet" for f in cloud.iterdir()) == [False, True]
    assert load_settings()["last_sync"] and json.dumps(load_settings())
