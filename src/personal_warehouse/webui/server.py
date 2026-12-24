"""Run the web interface in an ordinary browser (``python -m personal_warehouse --browser``).

The same ``Api`` object the desktop window uses is exposed over HTTP on 127.0.0.1, with the same method names,
so the page behaves identically.  Handy for trying the UI without pywebview and for automated screenshots.
Only the local machine can connect. Other web pages open in that browser could still send requests here, so every
call must carry a random token that only our own page receives, and the ``Host`` and ``Origin`` must be ours.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
from pathlib import Path
import secrets
import threading
import webbrowser

from personal_warehouse.i18n import tr
from personal_warehouse.webui.api import Api

STATIC = Path(__file__).with_name("static")


class Handler(SimpleHTTPRequestHandler):
    api = None
    token = ""

    def log_message(self, *args):                       # keep the console quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")                    # no other page may show ours in a frame
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _own_host(self):
        """The address must be ours by name: a foreign name pointing at 127.0.0.1 (DNS rebinding) is refused."""
        port = self.server.server_address[1]
        return self.headers.get("Host", "").lower() in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _refusal(self):
        """Why this API call may not run, or ''."""
        origin = self.headers.get("Origin")
        if not self._own_host() or (origin is not None and origin.lower() != "http://" + self.headers["Host"].lower()):
            return "Forbidden"
        if self.headers.get_content_type() != "application/json":
            return "Forbidden"
        sent = self.headers.get("X-Warehouse-Token", "")
        return "" if hmac.compare_digest(sent.encode("utf-8"), self.token.encode("utf-8")) else tr("http_old_page")

    def _reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._own_host():
            self.send_error(403)
            return
        if self.path.split("?")[0] in ("/", "/index.html"):           # tell the page to talk HTTP instead of pywebview
            body = (STATIC / "index.html").read_text(encoding="utf-8").replace(
                "<html ", f'<html data-http="1" data-token="{self.token}" ', 1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):
        refusal = self._refusal()
        if refusal:
            self.close_connection = True                     # the body was not read
            self._reply(403, {"ok": False, "error": refusal})
            return
        name = self.path.rsplit("/", 1)[-1]
        fn = getattr(self.api, name, None) if self.path.startswith("/api/") and not name.startswith("_") else None
        if not callable(fn):
            self.send_error(404)
            return
        try:
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
            code, data = 200, fn(*args)
        except Exception as e:                               # noqa: BLE001 - reported to the page
            code, data = 500, {"ok": False, "error": str(e)}
        self._reply(code, data)


def make_server(port=0, api=None):
    """The token is new on every start and is only ever written into our own page."""
    handler = type("SessionHandler", (Handler,), {"api": api or Api(), "token": secrets.token_urlsafe(32)})
    return ThreadingHTTPServer(("127.0.0.1", port), partial(handler, directory=str(STATIC)))


def serve(port=8765, open_browser=True):
    api = Api()
    srv = make_server(port, api)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Personal Warehouse running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        api._finish()                                        # same closing work as the desktop window
