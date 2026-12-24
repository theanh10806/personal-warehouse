"""Sections and parts chosen by the user: items follow a new name, and nothing is lost when a place goes away."""
import pytest

from personal_warehouse import config
from personal_warehouse.core import places
from personal_warehouse.core.database import db, init_db
from test_dates_and_slips import api, item, last  # noqa: F401


@pytest.fixture(autouse=True)
def usual_map():
    places.activate(places.default())
    yield
    places.activate(places.default())


def where(iid):
    with db() as con:
        r = con.execute("SELECT section,part FROM items WHERE id=?", (iid,)).fetchone()
    return tuple(r)


def rows(*r):
    return [{"old": o, "name": n, "parts": p} for o, n, p in r]


SAME = (("A", "A", "1-8"), ("B", "B", "1-8"), ("C", "C", "1-8"))


@pytest.mark.parametrize("text,parts", [
    ("1-4", ["1", "2", "3", "4"]), ("01-03", ["01", "02", "03"]), ("T1-T3, Trên", ["T1", "T2", "T3", "Trên"]), (" 1 ; 2,,3 ", ["1", "2", "3"]),
    ("9-11", ["9", "10", "11"]), ("", [])])
def test_typing_parts(text, parts):
    assert places.parse_parts(text) == parts and places.parse_parts(places.parts_text(parts)) == parts


def test_parts_are_shown_short():
    assert places.parts_text(["1", "2", "3", "5", "6", "Trên"]) == "1-3, 5, 6, Trên"


@pytest.mark.parametrize("bad", [
    rows(("A", "", "1")), rows(("A", "x" * 21, "1")), rows(("A", "A", "")), rows(("A", "A", "1,1")), rows(("A", "A", "1"), ("", "a", "1")),
    rows(("A", "A", "x-y")), rows(("A", "A", "5-1")), rows(("A", "A", "1-9999999")), rows(("A", "A", "x" * 13)), []])
def test_maps_that_are_refused(api, bad):
    r = api.layout_save(bad, True)
    assert not r["ok"] and r["error"] and "pl_" not in r["error"] and list(config.LAYOUT) == ["A", "B", "C"]


def test_every_code_reads_back():
    for s, p in (("A", "1"), ("Kệ sắt", "2"), ("A-B", "1"), ("A", "Trên"), ("1", "2"), ("AB", "1"), ("Đ", "12")):
        assert places.parse_location(places.make_location(s, p)) == (s, p)


def test_renaming_takes_the_items_along_and_can_be_undone(api):
    a, b, c = item(api, "A1"), item(api, "B3", section="B", part="3"), item(api, "C1", section="C")
    new = rows(("B", "Kệ sắt", "1, 2, Trên, 4-8"), ("A", "A", "1-12"), ("C", "C", "1-8"))
    r = api.layout_save(new)
    assert r["needs_confirm"] and "B becomes Kệ sắt" in r["message"] and "B3 becomes Kệ sắt-Trên" in r["message"] and "1 items follow" in r["message"]
    assert where(b) == ("B", "3")
    r = api.layout_save(new, True)
    assert r["ok"] and r["bootstrap"]["sections"] == ["Kệ sắt", "A", "C"] and r["bootstrap"]["layout"]["A"][-1] == "12"
    assert [where(i) for i in (a, b, c)] == [("A", "1"), ("Kệ sắt", "Trên"), ("C", "1")]
    inv = api.inventory({"location": "loc:Kệ sắt-Trên"})
    assert [x["name"] for x in inv["rows"]] == ["B3"] and inv["rows"][0]["location"] == "Kệ sắt-Trên"
    assert [x["label"].split("[")[1] for x in api.movement_items("ke sat")["items"]] == ["Kệ sắt-Trên]"]
    init_db()                                                                        # as after a restart
    assert config.SECTIONS == ["Kệ sắt", "A", "C"]
    r = api.history_undo(last(api)["id"], True)
    assert r["ok"] and r["bootstrap"]["sections"] == ["A", "B", "C"] and where(b) == ("B", "3")
    assert api.history_undo(last(api)["id"], True)["ok"] and where(b) == ("Kệ sắt", "Trên")


def test_a_part_renamed_while_the_section_grows(api):
    a = item(api, "a", part="3")
    r = api.layout_save(rows(("A", "A", "1, 2, Trên, 4-20"), *SAME[1:]), True)
    assert r["ok"] and where(a) == ("A", "Trên") and "A-Trên" in [c["code"] for c in api.locations()["sections"][0]["cells"]]


def test_two_sections_swap_names(api):
    a, b = item(api, "a"), item(api, "b", section="B")
    assert api.layout_save(rows(("A", "B", "1-8"), ("B", "A", "1-8"), SAME[2]), True)["ok"]
    assert where(a) == ("B", "1") and where(b) == ("A", "1")


def test_a_place_with_items_goes_away(api):
    a = item(api, "Old", section="C", part="8")
    r = api.layout_save(rows(SAME[0], SAME[1], ("C", "C", "1-7")))
    assert r["danger"] and "1 items are on places that go away (C8)" in r["message"]
    assert api.layout_save(rows(SAME[0], SAME[1], ("C", "C", "1-7")), True)["ok"]
    assert where(a) == ("C", "8") and [c["code"] for c in api.locations()["legacy"]] == ["C8"]
    v = api.get_item(a)["item"]
    assert api.save_item({**v, "id": a, "name": "Still fine"})["ok"]                 # stays editable where it is
    assert "not on the storage map" in api.save_item({**v, "id": None, "part": "8"})["error"]
    assert api.dashboard()["ok"] and api.inventory({"location": "loc:C8"})["rows"]


def test_a_removed_section_does_not_mix_with_a_renamed_one(api):
    item(api, "a")
    item(api, "b", section="B")
    r = api.layout_save(rows(("A", "B", "1-8"), SAME[2]), True)
    assert not r["ok"] and "Items are still on the old section" in r["error"]


def test_sections_of_different_size(api):
    assert api.layout_save(rows(("A", "A", "1-10"), ("B", "B", "Trên, Dưới")), True)["ok"]
    loc = api.locations()
    assert loc["total"]["slots"] == 12 and [len(x["cells"]) for x in loc["sections"]] == [10, 2]
    values = {x["value"] for x in api.bootstrap()["locations"]}
    assert "loc:B-Dưới" in values and "loc:B1" not in values and "loc:A10" in values
    for p in ("10", "2", "1"):
        item(api, "P" + p, part=p)
    assert [x["location"] for x in api.inventory({"sort": "location"})["rows"]] == ["A1", "A2", "A10"]
    assert [x["location"] for x in api.inventory({"sort": "location", "desc": True})["rows"]] == ["A10", "A2", "A1"]
    assert "not on the storage map" in item_error(api, section="B", part="1")


def item_error(api, **over):
    v = {"name": "x", "section": "A", "part": "1", "condition": "New", "quantity": "0", "unit": "pcs", "purchase_price": "0", "selling_price": "0",
         "min_stock": "0", **over}
    return api.save_item(v)["error"]


def test_an_older_change_waits_for_the_newer_one(api):
    api.layout_save(rows(*SAME, ("", "D", "1")), True)
    first = last(api)["id"]
    api.layout_save(rows(*SAME, ("D", "E", "1")), True)
    assert "changed again" in api.history_undo(first, True)["error"]


def test_an_open_stocktake_follows_its_section(api):
    item(api, "a")
    api.count_start("A")
    api.layout_save(rows(("A", "Kho lạnh", "1-8"), *SAME[1:]), True)
    s = api.count_state()["open"]
    assert "Kho lạnh" in s["scope"] and s["total"] == 1


def test_saving_the_same_map_does_nothing(api):
    item(api, "a")
    before = last(api)
    r = api.layout_save(api.layout_rows()["rows"], True)
    assert r["same"] and last(api) == before


def test_a_restored_package_brings_its_own_map(api, data_dir):
    from personal_warehouse.core import transfer
    item(api, "a")
    api.layout_save(rows(("A", "Kệ", "1-3")), True)
    pack = data_dir / "mine.pwbak"
    transfer.create_package(pack)
    api.layout_save(rows(("Kệ", "Z", "1")), True)
    transfer.restore_package(pack)
    assert config.LAYOUT == {"Kệ": ["1", "2", "3"]}


def test_names_are_escaped_on_labels(api):
    from personal_warehouse.core.labels import build_label_html
    api.layout_save(rows(("A", "<b>x</b>", "1-8")), True)
    a = item(api, "a", section="<b>x</b>")
    with db() as con:
        r = con.execute("SELECT * FROM items WHERE id=?", (a,)).fetchall()
    assert "<b>x</b>" not in "".join(str(x) for x in [build_label_html(r, {"kind": "both", "size": list(config.LABEL_SIZES)[0], "layout": "printer", "copies": 1, "full": False, "prices": False})])
