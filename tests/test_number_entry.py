"""Typed numbers: 15.000 must never become 15 without a word (web form, stock movements, scanning)."""
import pytest

from personal_warehouse.core.database import db
from personal_warehouse.core.formatting import form_number, num, read_back
from personal_warehouse.i18n import set_language
from personal_warehouse.webui.api import Api


@pytest.fixture()
def api(data_dir):
    set_language("vi")
    return Api()


def item(api, **kw):
    v = dict(name="Lọc dầu", section="A", part="1", condition="New", unit="pcs", quantity="10", min_stock="3",
             purchase_price="5", selling_price="9", confirmed=["duplicate", "price_below"])
    v.update(kw)
    return api.save_item(v)


def row(iid):
    with db() as con:
        return con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()


@pytest.mark.parametrize("text, value", [
    ("15.000", 15000), ("15,000", 15000), ("1.500.000", 1500000), ("1,500,000", 1500000), ("12.500,50", 12500.5),
    ("12,500.50", 12500.5), ("1.500,000", 1500), ("15000.00", 15000), ("15,5", 15.5), ("15.5", 15.5), ("0.500", 0.5),
    ("15 000", 15000), ("15\u00a0000", 15000), (" 15000 ", 15000), ("", 0), (None, 0), (".5", 0.5), ("5.", 5),
    ("١٥٫٥", 15.5), ("١٥٬٠٠٠", 15000)])
def test_prices(text, value):
    assert num(text, "x", price=True) == value


@pytest.mark.parametrize("text, value", [
    ("1500", 1500), ("1,5", 1.5), ("1.5", 1.5), ("1.500.000", 1500000), ("1.500,5", 1500.5), ("1,500.5", 1500.5),
    ("0.125", 0.125), ("1.2340", 1.234), ("1234.567", 1234.567)])
def test_quantities(text, value):
    assert num(text, "x") == value


@pytest.mark.parametrize("text", ["1.500", "1,500", "12.000", "999,000"])
def test_a_quantity_with_two_meanings_is_asked_about(text):
    set_language("vi")
    with pytest.raises(ValueError) as e:
        num(text, "Số lượng")
    whole, part = text.replace(",", ".").split(".")
    assert form_number(float(whole + part)) in str(e.value) and form_number(float(f"{whole}.{part}")) in str(e.value)


def test_a_price_with_a_missing_group_mark_is_asked_about():
    with pytest.raises(ValueError):
        num("1500.000", "x", price=True)


@pytest.mark.parametrize("text", ["abc", "15.00.000", "1,50,000", "0.500.000", "1.5,", "1,5.5", "1e5", "nan", "inf", "1_000",
                                  ".", "-", "-5", "1.500đ", "0.500,5", "9" * 400])
@pytest.mark.parametrize("price", [True, False])
def test_anything_unclear_is_refused(text, price):
    with pytest.raises(ValueError):
        num(text, "x", price=price)


@pytest.mark.parametrize("value", [0, 5, 15, 999, 1000, 1500, 15000, 1234567, 99999999.99, 0.5, 0.125, 1.5, 1.234, 12.5, 999.999,
                                   1234.567, 0.0005])
def test_what_the_app_puts_in_a_box_reads_back_the_same(value):
    assert num(form_number(value), "x") == value
    if round(value, 2) == value:
        assert num(form_number(value), "x", price=True) == value
        assert num(f"{value:.2f}", "x", price=True) == value             # the stock page fills prices like this


def test_understood_value_has_no_mark_that_can_be_misread():
    assert read_back(15000) == "15\u00a0000" and read_back(1234567.5) == "1\u00a0234\u00a0567.5"


def test_saving_and_opening_and_saving_again_keeps_every_number(api):
    for buy, sell, low, qty in (("15.000", "1.500.000", "1500", "2500"), ("1.234.567", "12.500,50", "1,25", "1.2340")):
        iid = item(api, purchase_price=buy, selling_price=sell, min_stock=low, quantity=qty)["id"]
        before = dict(row(iid))
        for _ in range(2):
            form = api.get_item(iid)["item"]
            assert api.save_item(dict(form, quantity="0", confirmed=["price_below"]))["ok"]
        after = dict(row(iid))
        for k in ("purchase_price", "selling_price", "min_stock", "quantity"):
            assert before[k] == after[k], k
    assert before["purchase_price"] == 1234567 and before["selling_price"] == 12500.5


def test_an_unclear_quantity_saves_nothing_and_names_the_box(api):
    r = item(api, quantity="1.500")
    assert r["ok"] is False and r["field"] == "quantity"
    assert api.inventory({})["rows"] == []
    assert item(api, purchase_price="abc")["field"] == "purchase_price"


def test_stock_page_and_scanner_use_the_same_rule(api):
    iid = item(api)["id"]
    assert api.save_movement({"item_id": iid, "type": "Stock In", "qty": "1.500", "price": ""})["ok"] is False
    assert row(iid)["quantity"] == 10
    assert api.save_movement({"item_id": iid, "type": "Stock In", "qty": "1500", "price": "15.000"})["ok"]
    with db() as con:
        m = con.execute("SELECT * FROM movements ORDER BY id DESC").fetchone()
    assert (m["quantity"], m["unit_price"]) == (1500, 15000)
    r = api.scan(row(iid)["item_code"], "Stock Out", "1.500")
    assert r["flash_ok"] is False and row(iid)["quantity"] == 1510
    assert api.scan(row(iid)["item_code"], "Stock Out", "1,5")["flash_ok"] and row(iid)["quantity"] == 1508.5
    info = api.item_info(iid, "Stock In")                                # the price the page fills in by itself
    assert num(info["price"], "x", price=True) == row(iid)["purchase_price"]


def test_hint_beside_the_box_is_the_value_that_will_be_saved(api):
    assert api.read_number("15.000", "f_buy", True)["text"] == "Sẽ lưu là 15\u00a0000"
    assert api.read_number("15,009", "f_buy", True)["text"] == "Sẽ lưu là 15\u00a0009"
    assert api.read_number("1,555555", "f_buy", True)["text"] == "Sẽ lưu là 1.56"     # prices keep two decimals
    assert api.read_number("1.500", "f_qty")["ok"] is False
