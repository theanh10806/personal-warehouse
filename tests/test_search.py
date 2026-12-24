"""Typing Vietnamese in the search boxes: capitals, accents, and characters that mean something to SQL."""
import pytest

from personal_warehouse.core.search import search
from personal_warehouse.webui.api import Api

NAMES = ["Đèn pha", "ĐÈN hậu", "Gương đến 50%", "Dầu nhớt a_b", "Ấm trà", "Vòi hoà khí", "Bộ hòa hơi", "Thủy kế"]


def find(query, names=NAMES):
    return search(names, query, lambda n: [n])


@pytest.mark.parametrize("query", ["đèn", "ĐÈN", "Đèn", "đe\u0300n"])            # the last one: mark typed separately
def test_accented_word_in_any_case(query):
    assert find(query) == ["Đèn pha", "ĐÈN hậu"]


@pytest.mark.parametrize("query, found", [
    ("den", ["Đèn pha", "ĐÈN hậu", "Gương đến 50%"]),       # no marks typed: every form
    ("đen", ["Đèn pha", "ĐÈN hậu", "Gương đến 50%"]),
    ("đến", ["Gương đến 50%"]),
    ("pha den", ["Đèn pha"]), ("đèn xe", []),
    ("%", ["Gương đến 50%"]), ("_", ["Dầu nhớt a_b"]), ("50%", ["Gương đến 50%"]), ("a_b", ["Dầu nhớt a_b"]),
    ("â", ["Dầu nhớt a_b", "Ấm trà", "ĐÈN hậu"]),           # half-typed ấ / ầ / ậ
    ("hòa", ["Vòi hoà khí", "Bộ hòa hơi"]), ("hoà", ["Vòi hoà khí", "Bộ hòa hơi"]), ("thuỷ", ["Thủy kế"]),
    ("", NAMES), ("   ", NAMES)])
def test_words(query, found):
    assert sorted(find(query)) == sorted(found)


def test_items_saved_without_accents_are_still_found():
    assert find("đèn", ["Den pha", "Lop xe"]) == ["Den pha"]
    assert find("đèn", ["Den pha", "Đèn hậu"]) == ["Đèn hậu"]


def test_arabic_and_order():
    assert find("مصباح", ["مِصْبَاح أمامي", "x"]) == ["مِصْبَاح أمامي"]
    assert find("a", ["b a", "A", "c"]) == ["b a", "A"]


def test_every_search_box(data_dir, fake_tk):
    api = Api()
    for i, name in enumerate(NAMES):
        assert api.save_item(dict(name=name, section="A", part=str(i % 3 + 1), condition="New", unit="pcs", quantity="1",
                                  supplier="Cửa hàng Ánh" if i == 0 else "", confirmed=["duplicate"]))["ok"]
    for q, n in (("ĐÈN", 2), ("den", 3), ("%", 1), ("_", 1), ("wh-00001", 1), ("a2", 3), ("", 8)):
        assert len(api.inventory({"search": q})["rows"]) == n, q
        assert len(api.movement_items(q)["items"]) == n, q
    assert len(api.inventory({"search": "ánh"})["rows"]) == 1
    assert len(api.inventory({"search": "den", "location": "loc:A1"})["rows"]) == 1
    assert len(api.movement_items("", 3)["items"]) == 3

    from personal_warehouse.ui.app import WarehouseApp
    win = WarehouseApp()
    seen = []
    win.inv_tree.insert = lambda *a, **k: seen.append(k["values"][1])
    win.inv_tree.get_children = lambda *a: ()
    win.search_var.set("ĐÈN")
    win.refresh_inventory()
    assert sorted(seen) == ["ĐÈN hậu", "Đèn pha"]
