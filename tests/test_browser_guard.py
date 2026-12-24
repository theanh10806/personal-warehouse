"""--browser mode: only our own page may talk to the server, not other web sites open in the same browser."""
import http.client
import json
import re
import threading

import pytest

from personal_warehouse.i18n import set_language
from personal_warehouse.webui.api import Api
from personal_warehouse.webui.server import make_server


@pytest.fixture()
def web(data_dir):
    set_language("en")
    api = Api()
    api.save_item(dict(name="Oil filter", section="A", part="1", condition="New", unit="pcs", quantity="1"))
    srv = make_server(0, api)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body=None, method=None, **headers):
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        con.request(method or ("GET" if body is None else "POST"), path, body,
                    {k.replace("_", "-"): v for k, v in headers.items() if v is not None})
        r = con.getresponse()
        data = r.read().decode("utf-8", "replace")
        con.close()
        return r, data
    call.port = port
    call.token = re.search(r'data-token="([^"]+)"', call("/")[1])[1]
    call.good = {"Content_Type": "application/json", "X_Warehouse_Token": call.token, "Origin": f"http://127.0.0.1:{port}"}
    yield call
    srv.shutdown()
    srv.server_close()


def count(web):
    return len(json.loads(web("/api/inventory", "[{}]", **web.good)[1])["rows"])


DELETE = ("/api/delete_items", "[[1],true]")


def test_our_own_page_works(web):
    assert count(web) == 1
    local = dict(web.good, Host=f"localhost:{web.port}", Origin=f"http://localhost:{web.port}")
    assert web("/api/bootstrap", "[]", **local)[0].status == 200
    assert web(*DELETE, **web.good)[0].status == 200 and count(web) == 0


@pytest.mark.parametrize("change", [
    {"X_Warehouse_Token": None}, {"X_Warehouse_Token": "wrong"}, {"X_Warehouse_Token": "é"},
    {"Origin": "http://evil.example"}, {"Origin": "null"}, {"Origin": "http://localhost:1"},
    {"Host": "evil.example"}, {"Content_Type": "text/plain"}, {"Content_Type": None}])
def test_requests_from_elsewhere_change_nothing(web, change):
    r, body = web(*DELETE, **dict(web.good, **change))
    assert r.status == 403 and json.loads(body)["ok"] is False
    assert count(web) == 1


def test_a_foreign_name_for_this_computer_gets_neither_page_nor_token(web):
    r, body = web("/", Host=f"evil.example:{web.port}")
    assert r.status == 403 and web.token not in body


def test_page_cannot_be_framed_or_read_across_origins(web):
    r, _ = web("/")
    assert r.headers["X-Frame-Options"] == "DENY" and "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Access-Control-Allow-Origin"] is None
    assert web("/api/bootstrap", method="OPTIONS", Origin="http://evil.example")[0].status == 501      # no preflight


def test_token_is_new_on_every_start_and_an_old_page_is_told_to_reload(web):
    other = make_server(0, Api())
    assert other.RequestHandlerClass.func.token != web.token
    other.server_close()
    assert "reload" in json.loads(web("/api/bootstrap", "[]", **dict(web.good, X_Warehouse_Token="old"))[1])["error"]
