"""Import from Excel / CSV: nothing is written before the user agrees, and all of it can be taken back."""
import base64
import io

import pytest

from personal_warehouse import config
from personal_warehouse.core import database, importer, options, transfer
from personal_warehouse.i18n import set_language
from personal_warehouse.webui.api import Api

HEAD = "Tên hàng;Mã vạch;Vị trí;Số lượng;ĐVT;Giá nhập;Giá bán;Ghi chú\n"


@pytest.fixture(autouse=True)
def vi(data_dir):
    set_language("vi")
    options.set_currency("VND")
    yield data_dir
    set_language("vi")


def upload(api, text, name="a.csv", encoding="utf-8"):
    data = text if isinstance(text, bytes) else text.encode(encoding)
    return api.import_open(name, base64.b64encode(data).decode())


def count():
    with database.db() as con:
        return con.execute("SELECT (SELECT COUNT(*) FROM items),(SELECT COUNT(*) FROM movements),(SELECT COUNT(*) FROM history)").fetchone()[:]


def items():
    with database.db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM items ORDER BY id")]


GOOD = HEAD + "Đèn pha;893001;A2;10;cái;15.000;20.000 ₫;x\nDây điện;;b-3;1,5;mét;1.500.000;0;\n"


def test_preview_writes_nothing_and_import_can_be_undone_and_redone():
    api = Api()
    r = upload(api, GOOD)
    assert r["ok"] and r["counts"] == {"new": 2, "duplicate": 0, "error": 0} and count() == (0, 0, 0)
    done = api.import_apply(r["token"])
    assert done["ok"] and done["count"] == 2 and count() == (2, 2, 1)
    a, b = items()
    assert (a["name"], a["barcode"], a["section"], a["part"], a["quantity"], a["unit"], a["purchase_price"], a["selling_price"]) == \
        ("Đèn pha", "893001", "A", "2", 10, "pcs", 15000, 20000)
    assert (b["section"], b["part"], b["quantity"], b["unit"], b["purchase_price"], b["item_code"]) == ("B", "3", 1.5, "m", 1500000, "WH-00002")
    assert not api.import_apply(r["token"])["ok"]                       # a second click cannot import twice
    assert [p["kind"] for p in transfer.restore_points()] == ["import"]
    entry = api.history_list()["rows"][0]
    assert entry["action"] == "import" and "2" in entry["detail"]
    assert api.history_undo(entry["id"], True)["ok"] and count()[:2] == (0, 0)
    back = api.history_list()["rows"][0]
    assert api.history_undo(back["id"], True)["ok"] and count()[:2] == (2, 2)
    assert items() == [a, b]
    assert api.history_undo(api.history_list()["rows"][0]["id"], True)["ok"] and count()[:2] == (0, 0)


def test_undo_is_refused_after_an_imported_item_was_used():
    api = Api()
    api.import_apply(upload(api, GOOD)["token"])
    first = api.history_list()["rows"][0]["id"]
    assert api.save_movement({"item_id": 1, "type": "Stock Out", "qty": "1"})["ok"]
    r = api.history_undo(first, True)
    assert not r["ok"] and "WH-00001" in r["error"] and count()[0] == 2


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le"])
@pytest.mark.parametrize("sep", [";", ",", "\t"])
def test_encodings_and_separators(encoding, sep):
    text = "Tên hàng;Số lượng;Giá bán\nĐèn, loại to;2;5\nỐc vít;3;6\n"
    rows = [line.split(";") for line in text.splitlines()]
    text = "\r\n".join(sep.join(f'"{v}"' if sep in v else v for v in r) for r in rows)
    r = upload(Api(), text, encoding=encoding)
    assert [x["name"] for x in r["rows"]] == ["Đèn, loại to", "Ốc vít"] and r["counts"]["new"] == 2


def test_a_file_saved_with_the_old_vietnamese_code_page():
    import unicodedata
    text = "Tên hàng;Số lượng\nĐèn pha;2\n"
    cp = b"".join(c.encode("cp1258", "ignore") if len(c.encode("cp1258", "ignore")) else
                  b"".join(p.encode("cp1258") for p in ({"ề": "ê\u0300", "ố": "ô\u0301", "ợ": "ơ\u0323"}.get(c) or unicodedata.normalize("NFD", c)))
                  for c in text)
    r = upload(Api(), cp)
    assert r["rows"][0]["name"] == "Đèn pha" and r["counts"]["new"] == 1


def test_the_hint_line_of_excel_and_a_title_above_the_table():
    r = upload(Api(), "sep=;\nBÁO CÁO KHO;;\n;;\nTên hàng;SL;Giá bán\nA;2;5\n")
    assert r["counts"]["new"] == 1 and r["rows"][0]["line"] >= 4


def test_errors_and_duplicates_are_listed_with_their_row():
    api = Api()
    assert api.import_apply(upload(api, "Tên hàng;Mã vạch;Vị trí\nCó rồi;111;A1\n")["token"])["ok"]
    text = HEAD + ("Khác;111;A2;1;;;;\n"            # 2 code in the warehouse
                   "có rồi;;A1;1;;;;\n"             # 3 same name and place
                   ";;A1;1;;;;\n"                   # 4 no name
                   "Âm;;A1;-1;;;;\n"                # 5 negative
                   "Chữ;;A1;hai;;;;\n"              # 6 not a number
                   "Mơ hồ;;A1;1.500;;;;\n"          # 7 1500 or 1.5
                   "Lạ;;Z9;1;;;;\n"                 # 8 unknown place
                   "Mới;222;A1;1;xô;;;\n"        # 9 unknown unit
                   "Mới 2;222;A1;1;;;;\n"           # 10 code used in row 9
                   "MỚI;;A1;1;;;;\n")               # 11 same as row 9
    r = upload(api, text)
    got = {x["line"]: x["status"] for x in r["rows"]}
    assert got == {2: "duplicate", 3: "duplicate", 4: "error", 5: "error", 6: "error", 7: "error", 8: "error", 9: "new",
                   10: "duplicate", 11: "duplicate"}
    assert r["unclear"] == 1 and all(x["message"] for x in r["rows"])
    r = api.import_preview(r["token"], None, {"quantity_style": "group", "strange_place": "default", "place": "C8", "duplicates": "create"})
    got = {x["line"]: x["status"] for x in r["rows"]}
    assert [k for k, v in sorted(got.items()) if v == "new"] == [3, 7, 8, 9, 11] and got[2] == got[10] == "duplicate"
    assert api.import_apply(r["token"], None, {"quantity_style": "group", "strange_place": "default", "place": "C8"})["count"] == 3
    rows = {i["name"]: i for i in items()}
    assert rows["Mơ hồ"]["quantity"] == 1500
    assert (rows["Lạ"]["section"], rows["Lạ"]["part"]) == ("C", "8") and "Z9" in rows["Lạ"]["notes"]
    assert rows["Mới"]["unit"] == "other" and "xô" in rows["Mới"]["notes"]


def test_columns_can_be_matched_by_hand():
    api = Api()
    r = upload(api, "xx;yy;zz\nĐèn;5;7\n")
    assert r["need_name"] and r["rows"] == [] and not api.import_apply(r["token"])["ok"]
    r = api.import_preview(r["token"], {"name": 0, "quantity": 1})
    assert r["counts"]["new"] == 1 and r["rows"][0]["qty"].startswith("5")


def test_the_shops_own_codes_are_kept_for_scanning():
    api = Api()
    api.import_apply(upload(api, "Mã hàng;Tên hàng\nSP01;Đèn\n")["token"])
    assert items()[0]["barcode"] == "SP01" and items()[0]["item_code"] == "WH-00001"
    assert upload(api, "Mã hàng;Tên hàng\nsp01;Tên khác\n")["counts"]["duplicate"] == 1


def test_excel_numbers_dates_and_long_codes():
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    ws = book.active
    ws.append(["Tên hàng", "Mã vạch", "Số lượng", "Giá nhập", "Giá bán"])
    ws.append(["Đèn", 8930000000017.0, 1.125, 15000, "20.000"])
    ws.append(["Sai", "", True, 1, 1])
    out = io.BytesIO()
    book.save(out)
    api = Api()
    r = upload(api, out.getvalue(), "a.xlsx")
    assert r["counts"] == {"new": 1, "duplicate": 0, "error": 1}
    api.import_apply(r["token"])
    it = items()[0]
    assert it["barcode"] == "8930000000017" and it["quantity"] == 1.125 and it["selling_price"] == 20000


@pytest.mark.parametrize("lang", ["vi", "en", "ar"])
@pytest.mark.parametrize("ext", ["csv", "xlsx"])
def test_the_apps_own_export_comes_back_the_same(lang, ext, tmp_path):
    if ext == "xlsx":
        pytest.importorskip("openpyxl")
    from personal_warehouse.core.exporter import export_inventory
    options.set_currency("USD")
    api = Api()
    base = {"section": "C", "part": "8", "condition": "Used", "unit": "pairs", "min_stock": "2", "purchase_price": "12.55", "selling_price": "20"}
    assert api.save_item(dict(base, name="Đèn, to", quantity="1.1250", notes="dòng 1\ndòng 2", name_ar="مصباح"))["ok"]
    assert api.save_item(dict(base, name="Cũ", quantity="0"))["ok"]
    with database.db() as con:
        con.execute("UPDATE items SET is_active=0 WHERE id=2")
    set_language(lang)
    path = tmp_path / f"out.{ext}"
    export_inventory(path)
    before = items()
    assert upload(api, path.read_bytes(), path.name)["counts"] == {"new": 0, "duplicate": 2, "error": 0}
    config.DB_PATH.unlink()
    database.init_db()
    options.set_currency("USD")
    r = upload(api, path.read_bytes(), path.name)
    assert r["counts"]["new"] == 2, r
    assert api.import_apply(r["token"])["ok"]
    skip = {"id", "item_code", "created_at", "updated_at", "date_added", "name_ar", "category", "description", "engine_application", "supplier"}
    strip = lambda rows: sorted(({k: v or None for k, v in r.items() if k not in skip} for r in rows), key=lambda r: r["name"])
    assert strip(items()) == strip(before)


@pytest.mark.parametrize("name,data", [
    ("a.xls", b"\xd0\xcf\x11\xe0" + b"0" * 50), ("a.xlsx", b"PK\x03\x04broken"), ("a.pdf", b"%PDF"), ("a.csv", b""),
    ("a.csv", "Tên hàng;SL\n".encode()), ("a.xlsx", b"")])
def test_unusable_files_say_why(name, data):
    r = upload(Api(), data, name)
    assert not r["ok"] and r["error"] and count() == (0, 0, 0)


def test_a_problem_half_way_leaves_everything_as_it_was(monkeypatch):
    api = Api()
    r = upload(api, GOOD)
    real, calls = importer.record_movement, []

    def fail(*a):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disk full")
        real(*a)
    monkeypatch.setattr(importer, "record_movement", fail)
    assert not api.import_apply(r["token"])["ok"] and count() == (0, 0, 0)
    monkeypatch.setattr(importer, "record_movement", real)
    assert api.import_apply(r["token"])["ok"]                           # the same preview can be tried again


@pytest.mark.parametrize("lang", ["vi", "en", "ar"])
@pytest.mark.parametrize("ext", ["csv", "xlsx"])
def test_the_sample_file_can_be_imported(lang, ext, tmp_path):
    if ext == "xlsx":
        pytest.importorskip("openpyxl")
    set_language(lang)
    path = tmp_path / f"s.{ext}"
    importer.write_sample(path)
    r = upload(Api(), path.read_bytes(), path.name)
    assert r["counts"] == {"new": 2, "duplicate": 0, "error": 0} and not any(x["message"] for x in r["rows"]), r["rows"]


def test_five_thousand_rows_are_quick():
    import time
    api = Api()
    text = HEAD + "".join(f"Hàng {i};{i:08d};A1;{i};cái;1000;2000;\n" for i in range(1, 5001))
    t0 = time.time()
    r = upload(api, text)
    assert api.import_apply(r["token"])["count"] == 5000
    assert time.time() - t0 < 20
