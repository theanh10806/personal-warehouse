"""The currency belongs to the warehouse, changes only how amounts look, and old warehouses keep their dollars."""
import pytest

from personal_warehouse import config
from personal_warehouse.core import database, options, transfer
from personal_warehouse.core.formatting import money
from personal_warehouse.i18n import set_language, tr
from personal_warehouse.webui.api import Api
import v4_database as v4

ITEM = {"name": "Đèn", "section": "A", "part": "1", "condition": "New", "unit": "pcs", "quantity": "2",
        "purchase_price": "15.000", "selling_price": "20.000", "min_stock": "0"}


@pytest.fixture()
def vi(data_dir):
    set_language("vi")
    yield data_dir
    set_language("vi")


def fresh(folder):
    config.DB_PATH.unlink()
    database.init_db()


def reload():
    """What the next start of the app does."""
    config.CURRENCY = ""
    database.init_db()


@pytest.mark.parametrize("code,value,text", [
    ("VND", 1500000, "1.500.000\u00a0₫"), ("VND", 12.5, "13\u00a0₫"), ("VND", None, "0\u00a0₫"), ("USD", 1234.5, "$1,234.50"),
    ("USD", "x", "$0.00"), ("USD", -5, "-$5.00"), ("EUR", 1234.5, "1.234,50\u00a0€"), ("AED", 7, "7.00\u00a0AED"), ("JPY", 1500, "¥1,500")])
def test_amounts(vi, code, value, text):
    options.set_currency(code)
    assert money(value) == text


def test_an_old_warehouse_keeps_dollars_and_is_backed_up_first(vi):
    config.DB_PATH.unlink()
    v4.make(config.DB_PATH)
    database.pre_migration_backup()
    database.init_db()
    assert options.currency() == "USD" and money(12.5) == "$12.50"
    assert len(list(config.BACKUP_DIR.glob("before_v5_*.db"))) == 1
    with database.db() as con:
        assert [tuple(r) for r in con.execute("SELECT quantity,purchase_price,selling_price FROM items")] == [(9, 12.5, 20)]


def test_a_new_warehouse_follows_the_language_until_its_first_item(vi):
    fresh(vi)
    assert options.currency() == "VND"
    set_language("en")
    assert options.currency() == "USD"
    set_language("vi")
    api = Api()
    assert api.save_item(dict(ITEM))["ok"]
    set_language("en")
    assert options.currency() == "VND"
    reload()
    assert options.currency() == "VND"


def test_changing_asks_first_and_touches_no_number(vi):
    api = Api()
    iid = api.save_item(dict(ITEM, purchase_price="12.5", selling_price="20"))["id"]
    asked = api.set_currency("VND")
    assert asked["needs_confirm"] and "1" in asked["message"] and tr("cur_ask_cents", 1) in asked["message"]
    assert options.currency() == "USD"
    b = api.set_currency("VND", True)
    assert b["currency"] == "VND" and "VND" in b["strings"]["f_buy"] and "¤" not in str(b["strings"])
    item = api.get_item(iid)["item"]
    assert item["purchase_price"] == "12.5"
    assert api.save_item(dict(ITEM, id=iid, purchase_price=item["purchase_price"], selling_price="20", name="Khác"))["ok"]
    assert api.get_item(iid)["item"]["purchase_price"] == "12.5"           # an untouched price is never rounded
    reload()
    assert options.currency() == "VND"


def test_new_prices_have_no_decimals_in_vnd(vi):
    options.set_currency("VND")
    api = Api()
    assert "15" in api.read_number("15,4", "f_buy", True)["text"] and "," not in api.read_number("15,4", "f_buy", True)["text"]
    iid = api.save_item(dict(ITEM))["id"]
    assert api.item_info(iid, "Stock In")["price"] == "15000"
    assert "15.000\u00a0₫" in api.item_info(iid, "Stock In")["info"]
    assert not api.set_currency("XXX")["ok"]


def test_the_currency_travels_with_every_kind_of_copy(vi):
    api = Api()
    options.set_currency("VND")
    assert api.save_item(dict(ITEM))["ok"]
    package, point = vi / "x.pwbak", config.BACKUP_DIR / "warehouse_20260101.db"
    transfer.create_package(package)
    assert database.verified_backup(point)
    for restore in (lambda: api.restore_apply(str(package)), lambda: api.restore_point_apply(point.name, True)):
        options.set_currency("EUR")
        done = restore()
        assert done["ok"], done
        assert options.currency() == "VND" and done["bootstrap"]["currency"] == "VND"


def test_a_package_from_the_old_version_can_still_be_restored(vi):
    config.DB_PATH.unlink()
    v4.make(config.DB_PATH)
    package = vi / "old.pwbak"
    transfer.create_package(package)
    fresh(vi)
    options.set_currency("VND")
    assert Api().restore_apply(str(package))["ok"]
    assert options.currency() == "USD"


def test_excel_uses_the_same_sign(vi):
    openpyxl = pytest.importorskip("openpyxl")
    from personal_warehouse.core.exporter import export_inventory
    options.set_currency("VND")
    assert Api().save_item(dict(ITEM))["ok"]
    export_inventory(vi / "a.xlsx")
    cell = openpyxl.load_workbook(vi / "a.xlsx").worksheets[0]["M2"]
    assert cell.value == 15000 and cell.number_format == '#,##0 "₫"'


def test_quantities_use_the_marks_of_the_currency(data_dir):
    from personal_warehouse.core import options
    from personal_warehouse.core.formatting import qty_fmt
    assert qty_fmt(1500) == "1,500" and qty_fmt(1234.5) == "1,234.5"
    options.set_currency("VND")
    assert qty_fmt(1500) == "1.500" and qty_fmt(1234.5) == "1.234,5" and qty_fmt(0) == "0" and qty_fmt(2000000) == "2.000.000"
