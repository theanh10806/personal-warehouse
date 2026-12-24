"""Windows notifications: what is said and when, the check for a closed app, and its entries in Windows (all with fakes)."""
from datetime import date
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import types
import xml.etree.ElementTree as ET

import pytest

from personal_warehouse import closed_check, config, main as main_module, win_notify
from personal_warehouse.core import notices
from personal_warehouse.core.database import db
from personal_warehouse.i18n import LANGS, TR, set_language
from personal_warehouse.settings import load_settings, save_settings
from personal_warehouse.webui.api import Api
from personal_warehouse.webui.notifier import Notifier

ROOT = Path(__file__).parents[1]


@pytest.fixture(autouse=True)
def _vi():
    set_language("vi")
    yield
    set_language("vi")


def add(name, qty, low=0, price=0):
    r = Api().save_item({"name": name, "quantity": str(qty), "min_stock": str(low), "unit": "pcs", "section": "A",
                         "part": "1", "condition": "New", "purchase_price": str(price)})
    assert r["ok"], r
    with db() as con:
        return con.execute("SELECT MAX(id) FROM items").fetchone()[0]


def put(iid, qty):
    with db() as con:
        con.execute("UPDATE items SET quantity=? WHERE id=?", (qty, iid))


@pytest.fixture()
def app(data_dir):
    """An app whose notifications land in ``app.sent``. ``app.look()`` is what its thread does after a change."""
    sent = []
    n = Notifier(sent.append, 0, 0, 0)
    api = Api()
    api._notifier = n
    return types.SimpleNamespace(api=api, n=n, sent=sent, look=n.look)


# ------------------------------------------------------------------ while the app is open
def test_an_item_is_told_once_when_it_runs_low_and_again_when_it_is_out(app):
    lamp = add("Đèn pha", 10, 3)
    app.look()
    assert app.sent == []
    put(lamp, 3)
    app.look()
    app.look()
    assert [x["title"] for x in app.sent] == ["1 món cần nhập thêm"]
    assert app.sent[0]["body"] == "Sắp hết: Đèn pha" and app.sent[0]["page"] == "low"
    put(lamp, 2)                                             # lower, but still only low
    app.look()
    assert len(app.sent) == 1
    put(lamp, 0)
    app.look()
    assert app.sent[1]["body"] == "Đã hết: Đèn pha"
    put(lamp, 2)                                             # a partial refill is not news
    app.look()
    assert len(app.sent) == 2


def test_told_again_after_it_recovered(app):
    lamp = add("Đèn", 10, 3)
    app.look()
    for qty in (2, 9, 2):
        put(lamp, qty)
        app.look()
    assert len(app.sent) == 2


def test_the_first_look_sends_one_summary_and_a_restart_repeats_nothing(app):
    for i in range(6):
        add(f"Món {i}", 0)
    app.look()
    assert len(app.sent) == 1 and app.sent[0]["title"] == "6 món cần nhập thêm"
    assert app.sent[0]["body"] == "Đã hết: Món 0, Món 1, Món 2 và 3 món khác"
    again = []
    Notifier(again.append, 0, 0, 0).look()
    assert again == []


def test_items_created_empty_are_not_news_but_later_changes_are(app):
    add("Có sẵn", 5)
    app.look()
    new = add("Mới tạo", 0, 2)
    app.look()
    assert app.sent == []
    put(new, 8)
    app.look()
    put(new, 1)
    app.look()
    assert len(app.sent) == 1


def test_many_changes_make_one_notification(app):
    ids = [add(f"Món {i}", 10, 2) for i in range(5)]
    app.look()
    for i in ids[:2]:
        put(i, 0)
    for i in ids[2:]:
        put(i, 1)
    app.look()
    assert len(app.sent) == 1
    assert app.sent[0]["body"].split("\n") == ["Đã hết: Món 0, Món 1", "Sắp hết: Món 2, Món 3, Món 4"]


def test_real_stock_out_undo_and_archive(app):
    lamp = add("Đèn", 10, 3)
    app.look()
    r = app.api.save_movement({"item_id": lamp, "type": "Stock Out", "qty": "8", "date": date.today().isoformat()})
    assert r["ok"], r
    app.look()
    assert len(app.sent) == 1
    entry = app.api.history_list(lamp)["rows"][0]["id"]
    assert app.api.history_undo(entry, True)["ok"]
    app.look()
    assert len(app.sent) == 1 and load_settings()["notify_told"]["items"] == {}
    put(lamp, 1)
    app.api.toggle_archive(lamp, True)
    app.look()
    assert len(app.sent) == 1                                # an archived item is nobody's concern


def test_failed_backups_are_told_once_until_they_work_again(app):
    app.look()
    save_settings(backup_problem={"at": "1", "code": "full", "detail": r"C:\secret\path"})
    app.look()
    save_settings(backup_problem={"at": "2", "code": "full", "detail": "again"})
    app.look()
    assert len(app.sent) == 1 and app.sent[0]["warn"] and "secret" not in str(app.sent)
    save_settings(backup_problem=None)
    app.look()
    save_settings(backup_problem={"at": "3", "code": "full"})
    app.look()
    assert len(app.sent) == 2


def test_cloud_problem_needs_a_cloud_folder_and_a_new_drop_is_new(app):
    app.look()
    save_settings(sync_problem={"at": "1", "code": "missing"})
    app.look()
    assert app.sent == []
    save_settings(sync_dir="/x")
    app.look()
    for at in ("5", "5", "6"):
        save_settings(sync_problem={"at": at, "code": "drop"})
        app.look()
    assert len(app.sent) == 3 and "giữ cả hai bản" in app.sent[-1]["body"]


def test_stock_and_backup_news_are_two_notifications(app):
    lamp = add("Đèn", 10, 3)
    app.look()
    put(lamp, 0)
    save_settings(backup_problem={"at": "1", "code": "full"})
    app.look()
    assert [x["warn"] for x in app.sent] == [False, True]
    app.look()
    assert len(app.sent) == 2


def test_a_failed_send_is_tried_again_and_never_reaches_a_stock_action(app):
    lamp = add("Đèn", 10, 3)
    app.look()

    def broken(_):
        raise RuntimeError("no")
    good, app.n.send = app.n.send, broken
    assert app.api.save_movement({"item_id": lamp, "type": "Stock Out", "qty": "8", "date": date.today().isoformat()})["ok"]
    with pytest.raises(RuntimeError):
        app.look()
    app.n.send = good
    app.look()
    assert len(app.sent) == 1


def test_the_thread_looks_by_itself_after_a_call(data_dir):
    import threading
    got = threading.Event()
    api = Api()
    api._notifier = Notifier(lambda n: got.set(), 0, 0.05, 0)
    lamp = add("Đèn", 10, 3)
    api._notifier.look()
    api._notifier.start()
    api.save_movement({"item_id": lamp, "type": "Stock Out", "qty": "10", "date": date.today().isoformat()})
    assert got.wait(5)
    api._notifier.pause()


def test_switch_off_is_silent_and_switching_on_does_not_flood(app):
    lamp = add("Đèn", 10, 3)
    app.look()
    app.api.set_notify(False)
    put(lamp, 0)
    app.look()
    assert app.sent == []
    app.api.set_notify(True)
    app.look()
    assert app.sent == []
    put(lamp, 9)
    app.look()
    put(lamp, 0)
    app.look()
    assert len(app.sent) == 1


def test_a_restored_warehouse_is_not_news(app):
    from personal_warehouse.core.database import backup_db_to
    lamp = add("Đèn", 0, 3)
    old = config.BACKUP_DIR / "warehouse_20260101.db"
    backup_db_to(old)
    put(lamp, 10)
    app.look()
    assert app.api.restore_point_apply(old.name, True)["ok"]
    app.look()
    assert app.sent == []


def test_nothing_is_sent_while_closing_or_recovering(app, monkeypatch):
    add("Đèn", 0)
    app.n.pause()
    app.look()
    app.n.pause(False)
    monkeypatch.setattr("personal_warehouse.webui.notifier.recovery.active", lambda: "damaged")
    app.look()
    assert app.sent == []


def test_text_is_short_plain_and_without_prices(app):
    add("Rất dài " * 30, 0, price=987654)
    add("<toast>&\"'\n$(calc)", 0, price=987654)
    app.look()
    n = app.sent[0]
    assert len(n["title"]) <= 63 and len(n["body"]) <= 255 and "987" not in n["body"].replace(".", "").replace(",", "")
    assert n["body"].count("\n") == 0 and "<toast>&\"' $(calc)" in n["body"]
    for lang in LANGS:
        set_language(lang)
        problems = [{"local": "full"}, {"cloud": "missing"}, {"cloud": "drop 1"}, {"local": "full", "cloud": "fail"}]
        for x in [notices.sample_notice(), notices.sample_notice(True), *map(notices.backup_notice, problems)]:
            assert len(x["title"]) <= 63 and len(x["body"]) <= 255 and not x["body"].endswith("…")


# ------------------------------------------------------------------ while the app is closed
D = date.fromisoformat


def found(**items):
    return items_of(items), {k: k for k in items}, 99


def items_of(items):
    return dict(items)


def test_closed_at_most_one_a_day_and_an_unchanged_list_waits_three_days():
    a = found(x="low")
    n, m = notices.closed_look(None, a, {}, D("2026-03-01"))
    assert n and m["day"] == "2026-03-01"
    assert notices.closed_look(m, found(x="out", y="out"), {}, D("2026-03-01"))[0] is None
    for day in ("2026-03-02", "2026-03-03"):
        n, m = notices.closed_look(m, a, {}, D(day))
        assert n is None
    n, m = notices.closed_look(m, a, {}, D("2026-03-04"))
    assert n and m["day"] == "2026-03-04"


def test_closed_tells_the_next_day_when_something_got_worse():
    m = notices.closed_look(None, found(x="low"), {}, D("2026-03-01"))[1]
    assert notices.closed_look(m, found(x="out"), {}, D("2026-03-02"))[0]
    assert notices.closed_look(m, found(x="low", y="low"), {}, D("2026-03-02"))[0]["title"].startswith("2 ")
    assert notices.closed_look(m, found(x="low"), {"cloud": "missing"}, D("2026-03-02"))[0]["warn"]
    assert notices.closed_look(m, found(), {}, D("2026-03-02")) == (None, {"items": {}, "problems": {}, "day": "2026-03-01"})


def test_closed_counts_a_recovered_item_as_news_and_survives_a_clock_set_back():
    m = notices.closed_look(None, found(x="low", y="low"), {}, D("2026-03-01"))[1]
    m = notices.closed_look(m, found(y="low"), {}, D("2026-03-02"))[1]
    assert notices.closed_look(m, found(x="low", y="low"), {}, D("2026-03-03"))[0]
    assert notices.closed_look(m, found(y="low"), {}, D("2025-01-01"))[0]


def test_closed_backup_alone_and_nothing_at_all():
    assert notices.closed_look(None, found(), {"local": "full"})[0]["title"] == "Sao lưu chưa thành công"
    assert notices.closed_look(None, found(), {})[0] is None
    big = {str(i): "low" for i in range(9)} | {"o" + str(i): "out" for i in range(9)}
    n = notices.closed_look(None, (big, {k: "Tên rất dài " * 9 for k in big}, 9), {"local": "full"})[0]
    assert len(n["body"]) <= 255 and n["body"].endswith("mở app để xem.")


@pytest.fixture()
def closed(data_dir, monkeypatch, tmp_path):
    """``closed(args)`` runs the real ``main(["--check", ...])``; what would be shown is collected."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    (tmp_path / "home").mkdir()
    shown, removed = [], []
    monkeypatch.setattr(win_notify, "available", lambda: True)
    monkeypatch.setattr(win_notify, "identity", lambda: None)
    monkeypatch.setattr(win_notify, "show_and_wait", lambda n, click: shown.append((n, click)))
    monkeypatch.setattr(closed_check, "turn_off", lambda: removed.append(1))
    monkeypatch.setattr(closed_check, "SIGN_IN_WAIT", 0)

    def run(*args):
        shown.clear()
        main_module.main(["--check", *args])
        return [n for n, _ in shown]
    run.shown, run.removed = shown, removed
    return run


def test_check_shows_once_and_changes_nothing_in_the_data_folder(closed):
    add("Đèn", 0)
    save_settings(notify_closed=True)
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in config.DATA_DIR.rglob("*") if p.is_file() and p.name != "settings.json"}
    assert closed("--sign-in")[0]["body"] == "Đã hết: Đèn"
    assert closed() == []
    after = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in config.DATA_DIR.rglob("*") if p.is_file() and p.name != "settings.json"}
    assert {k: v for k, v in after.items() if "home" not in k.parts} == {k: v for k, v in before.items() if "home" not in k.parts}


def test_check_does_nothing_unless_switched_on(closed, monkeypatch):
    add("Đèn", 0)
    assert closed() == [] and closed.removed == []           # no setting at all (a missing folder): keep the entries
    monkeypatch.setattr(closed_check, "support", lambda: "")
    save_settings(notify_closed=False)
    assert closed() == [] and closed.removed == [1]


def test_check_stays_away_from_an_open_app(closed):
    from personal_warehouse.instance import single_instance
    add("Đèn", 0)
    save_settings(notify_closed=True)
    with single_instance() as mine:
        assert mine
        assert closed() == []
    assert "notify_closed_told" not in load_settings()
    assert len(closed()) == 1


def test_check_releases_the_app_lock_before_it_shows(closed, monkeypatch):
    from personal_warehouse.instance import single_instance
    add("Đèn", 0)
    save_settings(notify_closed=True)
    free = []

    def show(n, click):
        with single_instance() as mine:
            free.append(mine)
    monkeypatch.setattr(win_notify, "show_and_wait", show)
    closed()
    assert free == [True]


@pytest.mark.parametrize("how", ["missing", "damaged", "version", "locked", "older"])
def test_check_leaves_quietly(closed, how, monkeypatch, capsys):
    add("Đèn", 0)
    save_settings(notify_closed=True)
    con = None
    if how == "missing":
        config.DB_PATH.unlink()
    elif how == "damaged":
        config.DB_PATH.write_bytes(b"not a database" * 500)
    elif how == "version":
        c = sqlite3.connect(config.DB_PATH)
        c.execute("PRAGMA user_version=99")
        c.close()
    elif how == "locked":
        con = sqlite3.connect(config.DB_PATH)
        con.execute("BEGIN EXCLUSIVE")
    else:
        monkeypatch.setattr("personal_warehouse.version_guard.check", lambda: {"status": "older", "installed": "9"})
    assert closed() == [] and capsys.readouterr() == ("", "")
    assert config.DB_PATH.exists() == (how != "missing")
    if con:
        con.close()


def test_trial_ignores_the_switch_and_the_lock(closed):
    from personal_warehouse.instance import single_instance
    with single_instance():
        assert closed("--try")[0]["title"] == "Thông báo thử"


def test_clicking_starts_the_app_on_the_list(closed, monkeypatch):
    started = []
    monkeypatch.setattr(closed_check.subprocess, "Popen", lambda cmd, **k: started.append(cmd))
    monkeypatch.setattr(closed_check, "program", lambda: ["app"])
    add("Đèn", 0)
    save_settings(notify_closed=True)
    closed()
    closed.shown[0][1]("low")
    closed.shown[0][1]("")
    assert started == [["app", "--show-low"], ["app"]]


# ------------------------------------------------------------------ the entries in Windows
PLACE = r"C:\Users\Võ Thế Anh\Kho & hàng\PersonalWarehouse.exe"


@pytest.fixture()
def windows(data_dir, monkeypatch):
    """A pretend Windows: one registry key and a schtasks that keeps the tasks it is given."""
    w = types.SimpleNamespace(run={}, tasks={}, calls=[], refuse=set())

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    def guard():
        if "registry" in w.refuse:
            raise PermissionError("no")
        return Key()

    def delete(_, name):
        if name not in w.run:
            raise FileNotFoundError(name)
        del w.run[name]
    reg = types.SimpleNamespace(HKEY_CURRENT_USER="HKCU", KEY_SET_VALUE=2, REG_SZ=1, CreateKeyEx=lambda *a: guard(), OpenKey=lambda *a: guard(),
                                SetValueEx=lambda k, n, r, t, v: w.run.__setitem__(n, v), DeleteValue=delete,
                                QueryValueEx=lambda k, n: (w.run[n], 1) if n in w.run else (_ for _ in ()).throw(FileNotFoundError(n)))
    monkeypatch.setitem(sys.modules, "winreg", reg)
    monkeypatch.setenv("USERNAME", "Võ Thế Anh")
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    monkeypatch.setattr(closed_check, "support", lambda: "")
    monkeypatch.setattr(closed_check, "program", lambda: [w.place])
    w.place = PLACE

    def run(cmd, **kw):
        assert isinstance(cmd, list) and not kw.get("shell") and "schtasks.exe" in cmd[0]
        w.calls.append(cmd)
        name = cmd[cmd.index("/TN") + 1]
        ok = "schtasks" not in w.refuse
        if ok and "/Create" in cmd:
            w.tasks[name] = Path(cmd[cmd.index("/XML") + 1]).read_bytes()
        elif ok:
            ok = name in w.tasks
            if ok and "/Delete" in cmd:
                del w.tasks[name]
        return subprocess.CompletedProcess(cmd, 0 if ok else 1)
    monkeypatch.setattr(closed_check.subprocess, "run", run)
    return w


def test_switch_registers_both_entries_and_removes_them(windows):
    api = Api()
    assert api.set_notify_closed(True)["ok"] and load_settings()["notify_closed"] is True
    assert windows.run == {"PersonalWarehouseCheck": f'"{PLACE}" --check --sign-in'}
    (name, raw), = windows.tasks.items()
    assert name == "PersonalWarehouseCheck-Võ Thế Anh"
    root = ET.fromstring(raw.decode("utf-16"))
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.findtext(".//t:Command", namespaces=ns) == PLACE and root.findtext(".//t:Arguments", namespaces=ns) == "--check"
    assert root.findtext(".//t:RunLevel", namespaces=ns) == "LeastPrivilege"
    assert api.set_notify_closed(False)["ok"] and load_settings()["notify_closed"] is False
    assert windows.run == {} and windows.tasks == {}
    assert api.set_notify_closed(False) == {"ok": True, "message": ""}


def test_partly_or_wholly_refused(windows):
    api = Api()
    windows.refuse = {"schtasks"}
    assert "hằng ngày" in api.set_notify_closed(True)["message"] and load_settings()["notify_closed"]
    windows.refuse = {"registry"}
    assert "lúc đăng nhập" in api.set_notify_closed(True)["message"]
    api.set_notify_closed(False)
    windows.refuse = {"registry", "schtasks"}
    r = api.set_notify_closed(True)
    assert not r["ok"] and load_settings()["notify_closed"] is False


def test_a_moved_app_registers_its_new_place(windows):
    Api().set_notify_closed(True)
    calls = len(windows.calls)
    closed_check.repair()
    assert len(windows.calls) == calls                       # nothing to do
    windows.place = r"D:\App mới\PersonalWarehouse.exe"
    closed_check.repair()
    assert windows.run["PersonalWarehouseCheck"].startswith('"D:\\App mới')
    assert "D:\\App mới" in next(iter(windows.tasks.values())).decode("utf-16")
    Api().set_notify_closed(False)
    closed_check.repair()
    assert windows.run == {} and windows.tasks == {}


def test_source_command_and_unsupported_copies(data_dir, monkeypatch):
    monkeypatch.setattr(sys, "executable", str(Path("/opt/py thon/python.exe")))
    assert closed_check.program()[1:] == ["-m", "personal_warehouse"] and closed_check.program()[0].endswith("pythonw.exe")
    monkeypatch.setattr(sys, "platform", "linux")
    assert closed_check.support() == "other"
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("personal_warehouse.updater.is_store_package", lambda: True)
    b = Api().bootstrap()["notify"]
    assert "Microsoft Store" in b["closed_why"] and not b["closed"]
    assert not Api().set_notify_closed(True)["ok"] and not Api().notify_closed_test()["ok"]
    monkeypatch.setattr("personal_warehouse.updater.is_store_package", lambda: False)
    assert closed_check.support() == "source"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert closed_check.support() == "" and closed_check.program() == [sys.executable]


def test_uninstaller_removes_what_the_app_registers():
    text = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    assert re.search(r'ValueName: "%s"; \\\s+Flags: uninsdeletevalue' % closed_check.RUN_NAME, text)
    assert '/Delete /F /TN ""PersonalWarehouseCheck-{username}""' in text and win_notify.APP_ID in text


def test_settings_page_texts_and_test_button(app):
    assert app.api.notify_test()["ok"] and app.sent[0]["title"] == "Thông báo thử"
    assert not Api().notify_test()["ok"]
    js = (ROOT / "src/personal_warehouse/webui/static/app.js").read_text(encoding="utf-8")
    for key in set(re.findall(r"t\('(nt_\w+)'", js)):
        assert key in TR
    for code in ("other", "store", "source"):
        assert "nt_no_" + code in TR
    assert str(notices.REMIND_DAYS) in TR["nt_closed_hint"]["vi"]
    assert int(closed_check.DAILY_AT[:2]) == 9
