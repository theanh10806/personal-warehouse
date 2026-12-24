"""Bridge between the web interface and the application core.

``Api`` is handed to pywebview as ``js_api`` (every public method becomes ``window.pywebview.api.<name>``),
and to the development server in ``server.py`` (same methods over HTTP).  All the rules (stock changes,
validation, exports, labels ...) live in ``personal_warehouse.core``; this module only translates between
JSON and those functions, so the UI contains no business logic.

Every method returns plain JSON-able data.  Failures are returned as ``{"ok": False, "error": "..."}`` rather
than raised, so the page can show them in its own dialog.
"""
import base64
from datetime import date, datetime, timedelta
import functools
import io
import mimetypes
from pathlib import Path
import re
import shutil
import sys
import threading
import time
import webbrowser

from personal_warehouse import __version__, closed_check, config, updater
from personal_warehouse.config import (CONDITIONS, LABEL_KINDS, LABEL_SIZES, LAYOUT, LAYOUTS, MOVE_TYPES, SECTIONS,
                                       SORT_SQL, UNITS)
from personal_warehouse.core import closing
from personal_warehouse.core.barcode import code128_svg
from personal_warehouse.core.closing import Closer
from personal_warehouse.core.database import auto_backup, backup_db_to, db, record_movement
from personal_warehouse.core.exporter import ExcelUnavailable, export_inventory, export_report
from personal_warehouse.core.formatting import (form_number, item_name, make_location, money, num, parse_location, price_text,
                                                photo_file, qty_fmt, read_back)
from personal_warehouse.core.labels import build_label_html
from personal_warehouse.core.scanning import decode_codes
from personal_warehouse.core.search import item_texts, search
from personal_warehouse.core.stock import apply_movement, apply_slip, find_item
from personal_warehouse import about
from personal_warehouse.core import history, importer, ledger, notices, options, places, recovery, reports, stocktake, transfer
from personal_warehouse.core.translator import translate_online
from personal_warehouse.i18n import LANGS, TR, cond_t, current_lang, from_label, mv_t, tr, unit_t
from personal_warehouse.i18n import set_language as set_ui_language
from personal_warehouse.i18n.core import with_currency
from personal_warehouse.settings import load_settings, save_settings

THEMES = ("light", "dark")


def safe(fn):
    """Turn exceptions into ``{"ok": False, "error": ...}`` so one bad call never breaks the page."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:                                   # noqa: BLE001 - reported to the user
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            notifier = getattr(args[0], "_notifier", None) if args else None
            if notifier is not None:                             # it looks a moment later, on its own thread
                notifier.poke()
    return wrapper


def _stock_state(r):
    if not r["is_active"]:
        return "gone"
    if r["quantity"] <= 0:
        return "out"
    if r["min_stock"] > 0 and r["quantity"] <= r["min_stock"]:
        return "low"
    return ""


def _replenishment(row):
    state = _stock_state(row)
    if state not in ("out", "low"):
        return None
    shortfall = max(0, row["min_stock"] - row["quantity"])
    return {"state": state, "supplier": (row["supplier"] or "").strip(),
            "message": tr("restock_out" if state == "out" else "restock_low"),
            "suggestion": tr("restock_quantity", qty_fmt(shortfall), unit_t(row["unit"]), qty_fmt(row["min_stock"]))
            if shortfall > 0 else tr("restock_review")}


def _label_options():
    return [{"value": k, "label": tr("kind_" + k)} for k in LABEL_KINDS]


class Api:
    def __init__(self):
        self._window = None
        self._bt = None
        self._release = None                                     # latest release found by check_updates
        self._closer = Closer()                                  # local backup + cloud copy, once per session
        self._moved_to = None                                    # new data folder chosen in this session
        self._import = None                                      # (token, table) of the file being looked at
        self._notifier = None                                    # Windows notifications, set by the desktop window
        self._start = ""                                         # page to open first
        self._dl = None                                          # state of the running / finished update download

    # ------------------------------------------------------------------ plumbing
    def _attach(self, window):
        """Called by the desktop launcher once the pywebview window exists (private: not exposed to JS)."""
        self._window = window

    def _push(self, fn, payload):
        """Call a global JS function from Python (used by the camera loop)."""
        if self._window is None:
            return
        import json
        try:
            self._window.evaluate_js(f"window.{fn}({json.dumps(payload)})")
        except Exception:                                        # noqa: BLE001 - window may be closing
            pass

    def _dialog(self, kind, **kw):
        """Native file dialog (desktop window only). Returns a path string or None."""
        if self._window is None:
            return None
        import webview
        dlg = getattr(webview, "FileDialog", None)
        mode = {"open": getattr(dlg, "OPEN", None) or webview.OPEN_DIALOG,
                "save": getattr(dlg, "SAVE", None) or webview.SAVE_DIALOG,
                "folder": getattr(dlg, "FOLDER", None) or webview.FOLDER_DIALOG}[kind]
        if kind in ("save", "open", "folder") and "directory" not in kw:
            config.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            kw["directory"] = str(config.EXPORT_DIR)               # always start in the same, known place
        res = self._window.create_file_dialog(mode, **kw)
        if not res:
            return None
        return res if isinstance(res, str) else res[0]

    # ------------------------------------------------------------------ start-up / settings
    def bootstrap(self):
        """Everything the page needs to render: language, theme, texts, option lists."""
        lang = current_lang()
        st = load_settings()
        return {
            "ok": True, "lang": lang, "rtl": lang == "ar", "langs": LANGS,
            "theme": st.get("theme", "light") if st.get("theme") in THEMES else "light",
            "strings": {k: with_currency(v.get(lang) or v.get("en") or k) for k, v in TR.items()},
            "currency": options.currency(), "point": options.CURRENCIES[options.currency()][4],
            "currencies": [{"value": c, "label": tr("cur_" + c)} for c in options.CURRENCIES],
            "sections": SECTIONS, "layout": {s: list(p) for s, p in LAYOUT.items()},
            "conditions": [{"value": c, "label": cond_t(c)} for c in CONDITIONS],
            "units": [{"value": u, "label": unit_t(u)} for u in UNITS],
            "move_types": [{"value": m, "label": mv_t(m)} for m in MOVE_TYPES],
            "locations": ([{"value": "", "label": tr("all_locations")}]
                          + [{"value": f"sec:{s}", "label": tr("section_n", s)} for s in SECTIONS]
                          + [{"value": f"loc:{make_location(s, p)}", "label": make_location(s, p)}
                             for s, parts in LAYOUT.items() for p in parts]),
            "label_sizes": list(LABEL_SIZES), "label_kinds": _label_options(),
            "layouts": [{"value": k, "label": tr("layout_" + k)} for k in LAYOUTS],
            "version": __version__, "data_dir": str(config.DATA_DIR), "backup_name": config.BACKUP_DIR.name,
            "keep_backups": config.KEEP_AUTO_BACKUPS, "auto_update": bool(st.get("auto_update", True)),
            "sync_dir": st.get("sync_dir") or "", "last_sync": st.get("last_sync") or "",
            "sync_problem": closing.problem_text(st), "recovery": recovery.active(),
            "desktop": self._window is not None, "start": self._start,
            "notify": {"on": bool(st.get("notify", True)), "can": self._notifier is not None,
                       "closed": bool(st.get("notify_closed")), "closed_why": closed_check.why_not()},
        }

    @safe
    def set_language(self, code):
        if code in LANGS:
            set_ui_language(code)
            save_settings(lang=code)
        return self.bootstrap()

    @safe
    def set_theme(self, name):
        if name in THEMES:
            save_settings(theme=name)
        return {"ok": True}

    @safe
    def set_currency(self, code, confirmed=False):
        """Change how amounts are shown. Stored numbers stay as they are; the page asks first when there are prices."""
        if code not in options.CURRENCIES:
            return {"ok": False, "error": tr("cur_title")}
        if code != options.currency() and not confirmed:
            with db() as con:
                priced, cents = con.execute("""SELECT COUNT(*), COALESCE(SUM(purchase_price<>ROUND(purchase_price)
                    OR selling_price<>ROUND(selling_price)),0) FROM items WHERE purchase_price>0 OR selling_price>0""").fetchone()
            if priced:
                whole = options.CURRENCIES[code][2] == 0
                return {"ok": False, "needs_confirm": "currency", "title": tr("cur_title"),
                        "message": tr("cur_ask", options.currency(), code, priced)
                        + (" " + tr("cur_ask_cents", cents) if whole and cents else "")}
        options.set_currency(code)
        return self.bootstrap()

    @safe
    def set_auto_update(self, flag):
        save_settings(auto_update=bool(flag))
        return {"ok": True}

    @safe
    def set_notify(self, flag):
        """Notifications while the app is open. Switching on does not report what is already low."""
        if flag and not load_settings().get("notify", True):
            notices.settle()
        save_settings(notify=bool(flag))
        return {"ok": True}

    @safe
    def notify_test(self):
        if self._notifier is None:
            return {"ok": False, "error": tr("nt_no_here")}
        try:
            self._notifier.send(notices.sample_notice())
        except Exception as e:                                   # noqa: BLE001 - shown to the user
            return {"ok": False, "error": tr("nt_fail", e)}
        return {"ok": True, "message": tr("nt_sent")}

    @safe
    def set_notify_closed(self, flag):
        """The check while the app is closed: registered in Windows when switched on, removed when switched off."""
        why = closed_check.why_not()
        if why:
            return {"ok": False, "error": why}
        if not flag:
            save_settings(notify_closed=False, check_line=None)  # even an entry that stays does nothing from here on
            return {"ok": True, "message": "" if closed_check.turn_off() else tr("nt_closed_left")}
        refused = closed_check.turn_on()
        if len(refused) == 2:
            closed_check.turn_off()
            return {"ok": False, "error": tr("nt_closed_fail")}
        save_settings(notify_closed=True, check_line=None if refused else closed_check.run_line())
        return {"ok": True, "message": tr("nt_closed_only_" + ("daily" if "sign_in" in refused else "sign_in"))
                if refused else tr("nt_closed_on")}

    @safe
    def notify_closed_test(self):
        why = closed_check.why_not()
        if why:
            return {"ok": False, "error": why}
        closed_check.start_trial()
        return {"ok": True, "message": tr("nt_sent")}

    # ------------------------------------------------------------------ dashboard
    @safe
    def dashboard(self):
        today = date.today()
        since14 = (today - timedelta(days=13)).isoformat()
        since7 = (today - timedelta(days=6)).isoformat()
        since30 = (today - timedelta(days=30)).isoformat()
        since60 = (today - timedelta(days=60)).isoformat()
        with db() as con:
            r = con.execute("""SELECT COUNT(*) n, COALESCE(SUM(quantity),0) units,
                COALESCE(SUM(quantity*purchase_price),0) value,
                COALESCE(SUM(quantity*(selling_price-purchase_price)),0) profit
                FROM items WHERE is_active=1""").fetchone()
            alerts = con.execute("""SELECT id,name,name_ar,section,part,quantity,min_stock,supplier,unit,is_active
                FROM items WHERE is_active=1
                AND (quantity<=0 OR (min_stock>0 AND quantity<=min_stock))
                ORDER BY quantity,name LIMIT 100""").fetchall()
            sect = {x["section"]: (x["n"], x["u"]) for x in con.execute(
                "SELECT section,COUNT(*) n,COALESCE(SUM(quantity),0) u "
                "FROM items WHERE is_active=1 GROUP BY section")}
            recent = con.execute("""SELECT m.movement_date,m.movement_type,m.quantity,i.name,i.name_ar
                FROM movements m JOIN items i ON i.id=m.item_id ORDER BY m.movement_date DESC,m.id DESC LIMIT 30""").fetchall()
            trend = con.execute("""SELECT substr(movement_date,1,10) d, movement_type t, SUM(quantity) q
                FROM movements WHERE movement_type IN ('Stock In','Stock Out') AND substr(movement_date,1,10)>=?
                GROUP BY d,t""", (since14,)).fetchall()
            top = con.execute("""SELECT i.name,i.name_ar,SUM(m.quantity) q FROM movements m
                JOIN items i ON i.id=m.item_id WHERE m.movement_type='Stock Out' AND substr(m.movement_date,1,10)>=?
                GROUP BY m.item_id ORDER BY q DESC LIMIT 1""", (since30,)).fetchone()
            idle = con.execute("""SELECT COUNT(*) FROM items i WHERE i.is_active=1 AND i.quantity>0 AND NOT EXISTS
                (SELECT 1 FROM movements m WHERE m.item_id=i.id AND substr(m.movement_date,1,10)>=?)""",
                               (since60,)).fetchone()[0]
        out_n = sum(1 for a in alerts if a["quantity"] <= 0)
        low_n = len(alerts) - out_n
        by_day, net7 = {}, 0.0
        for t in trend:
            ins, outs = by_day.get(t["d"], (0, 0))
            by_day[t["d"]] = (ins + t["q"], outs) if t["t"] == "Stock In" else (ins, outs + t["q"])
            if t["d"] >= since7:
                net7 += t["q"] if t["t"] == "Stock In" else -t["q"]
        days = [today - timedelta(days=13 - i) for i in range(14)]
        trend_rows = [{"label": d.strftime("%d/%m"), "in": max(0, by_day.get(d.isoformat(), (0, 0))[0]),   # an undone movement counts back
                       "out": max(0, by_day.get(d.isoformat(), (0, 0))[1])} for d in days]

        names = lambda rs, n=3: ", ".join(item_name(a) for a in rs[:n]) + (" …" if len(rs) > n else "")
        outs = [a for a in alerts if a["quantity"] <= 0]
        lows = [a for a in alerts if a["quantity"] > 0]
        insights = []
        if outs:
            insights.append({"kind": "out", "text": tr("ins_out", out_n, names(outs))})
        if lows:
            insights.append({"kind": "low", "text": tr("ins_low", low_n, names(lows))})
        if top and top["q"]:
            insights.append({"kind": "top", "text": tr("ins_top", item_name(top), qty_fmt(top["q"]))})
        if idle:
            insights.append({"kind": "idle", "text": tr("ins_idle", idle)})
        if not insights:
            insights.append({"kind": "ok", "text": tr("ins_ok")})

        legacy = sorted(s for s in sect if s not in SECTIONS)
        total = r["n"]
        pct_out = round(100 * out_n / total) if total else 0
        pct_low = round(100 * low_n / total) if total else 0
        pct_ok = max(0, 100 - pct_out - pct_low) if total else 0
        net_text = ("▲ " if net7 > 0 else "▼ " if net7 < 0 else "") + qty_fmt(abs(net7))
        return {
            "ok": True,
            "kpis": {
                "items": {"value": str(r["n"]),
                          "sub": tr("kpi_sections", sum(1 for s in SECTIONS if sect.get(s, (0, 0))[0]), len(SECTIONS))},
                "units": {"value": qty_fmt(r["units"]), "sub": tr("kpi_units_sub"),
                          "badge": {"text": tr("kpi_net7", net_text), "kind": "ok" if net7 > 0 else "bad" if net7 < 0 else "flat"}},
                "value": {"value": money(r["value"]), "sub": tr("kpi_value_sub", money(r["profit"]))},
                "alerts": {"value": str(len(alerts)), "sub": tr("kpi_alert_sub", out_n, low_n),
                           "badge": {"text": tr("kpi_attention"), "kind": "bad"} if out_n else None},
            },
            "health": {"ok": pct_ok, "low": pct_low, "out": pct_out, "total": total},
            "trend": trend_rows,
            "sections": [{"s": s, "n": sect.get(s, (0, 0))[0], "u": sect.get(s, (0, 0))[1],
                          "u_text": qty_fmt(sect.get(s, (0, 0))[1])} for s in SECTIONS + legacy],
            "insights": insights, "backup_problem": closing.backup_text(),
            "alerts": [{"id": a["id"], "name": item_name(a), "loc": make_location(a["section"], a["part"]),
                        "qty": qty_fmt(a["quantity"]), "min": qty_fmt(a["min_stock"]),
                        "unit": unit_t(a["unit"]), "replenishment": _replenishment(a),
                        "state": "out" if a["quantity"] <= 0 else "low"} for a in alerts],
            "recent": [{"time": m["movement_date"][5:10 if m["movement_date"].endswith(ledger.DAY_END) else 16], "name": item_name(m), "type": mv_t(m["movement_type"]),
                        "kind": {"Stock In": "in", "Stock Out": "out"}.get(m["movement_type"], ""),
                        "qty": qty_fmt(m["quantity"])} for m in recent],
            "remind": {"count": len(alerts), "names": names(alerts, 2), "first_id": alerts[0]["id"]} if alerts else None,
        }

    # ------------------------------------------------------------------ inventory
    @safe
    def inventory(self, f=None):
        f = f or {}
        sql, args = ["SELECT * FROM items WHERE 1=1"], []
        if not f.get("archived"):
            sql.append("AND is_active=1")
        loc = str(f.get("location") or "")
        if loc.startswith("sec:") and loc[4:] in SECTIONS:
            sql.append("AND section=?")
            args.append(loc[4:])
        elif loc.startswith("loc:") and len(loc) > 5:
            s, p = parse_location(loc[4:])
            sql.append("AND section=? AND part=?")
            args += [s, p]
        if f.get("condition") in CONDITIONS:
            sql.append("AND condition=?")
            args.append(f["condition"])
        if f.get("low_only"):
            sql.append("AND (quantity<=0 OR (min_stock>0 AND quantity<=min_stock))")
        col = f.get("sort") if f.get("sort") in SORT_SQL else "location"
        sql.append(f"ORDER BY {config.order_by(col, f.get('desc'))}")
        with db() as con:
            rows = search(con.execute(" ".join(sql), args).fetchall(), f.get("search"), item_texts)
        units = value = 0.0
        out = []
        for r in rows:
            if r["is_active"]:
                units += r["quantity"]
                value += r["quantity"] * r["purchase_price"]
            out.append({"id": r["id"], "code": r["item_code"], "name": item_name(r), "category": r["category"] or "",
                        "replenishment": _replenishment(r),
                        "engine": r["engine_application"] or "", "location": make_location(r["section"], r["part"]),
                        "condition": cond_t(r["condition"]), "qty": f'{qty_fmt(r["quantity"])} {unit_t(r["unit"])}',
                        "buy": money(r["purchase_price"]), "sell": money(r["selling_price"]),
                        "state": _stock_state(r)})
        return {"ok": True, "rows": out, "summary": tr("inv_summary", len(rows), qty_fmt(units), money(value))}

    @safe
    def toggle_archive(self, iid, confirmed=False):
        with db() as con:
            r = con.execute("SELECT name,is_active FROM items WHERE id=?", (iid,)).fetchone()
            if not r:
                return {"ok": False, "error": tr("sel_msg")}
            if r["is_active"] and not confirmed:
                return {"ok": False, "needs_confirm": True, "title": tr("archive_title"),
                        "message": tr("archive_confirm", r["name"])}
            old = history.snapshot(con, iid)
            con.execute("UPDATE items SET is_active=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (0 if r["is_active"] else 1, iid))
            history.log(con, "update", iid, history._label(old), old, history.snapshot(con, iid))
        return {"ok": True, "message": f"{tr('archived') if r['is_active'] else tr('restored')}: {r['name']}"}

    @safe
    def delete_items(self, ids, confirmed=False):
        """Permanently remove items together with their movement history (a full backup is made first)."""
        ids = sorted({int(i) for i in ids or []})
        if not ids:
            return {"ok": False, "error": tr("del_pick")}
        marks = ",".join("?" * len(ids))
        with db() as con:
            found = [r["id"] for r in con.execute(f"SELECT id FROM items WHERE id IN ({marks})", ids)]
            moves = con.execute(f"SELECT COUNT(*) FROM movements WHERE item_id IN ({marks})", ids).fetchone()[0]
        if not found:
            return {"ok": False, "error": tr("sel_msg")}
        if not confirmed:
            return {"ok": False, "needs_confirm": True, "title": tr("del_title"), "message": tr("del_confirm", len(found), moves)}
        safety = config.BACKUP_DIR / f"before_delete_{datetime.now():%Y%m%d_%H%M%S}.db"
        backup_db_to(safety)
        with db() as con:
            photos, entries = history.delete_items_logged(con, found)   # journaled: can be undone from History
        for ph in photos:                                            # photos go to Trash/, not the void
            with db() as con:
                used = con.execute("SELECT 1 FROM items WHERE photo_path=?", (ph,)).fetchone()
            if not used:
                history.trash_photo(ph)
        return {"ok": True, "count": len(found), "undo_ids": entries, "message": tr("del_done", len(found))}

    # ------------------------------------------------------------------ item form
    def _photo_uri(self, stored_or_path, box=(560, 460)):
        """Image as a data: URI (resized when Pillow is available), or '' when there is none."""
        if not stored_or_path:
            return ""
        p = Path(stored_or_path)
        if not p.is_absolute():
            p = photo_file(stored_or_path)
        if not p or not p.exists():
            return ""
        try:
            from PIL import Image
            im = Image.open(p)
            im.thumbnail(box)
            buf = io.BytesIO()
            has_alpha = im.mode in ("RGBA", "LA", "P")
            im.convert("RGBA" if has_alpha else "RGB").save(buf, format="PNG" if has_alpha else "JPEG", quality=86)
            mime = "image/png" if has_alpha else "image/jpeg"
            return f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode()}"
        except ImportError:
            if p.stat().st_size > 4_000_000:
                return ""
            mime = mimetypes.guess_type(p.name)[0] or "image/png"
            return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"
        except Exception:                                        # noqa: BLE001 - unreadable image: show none
            return ""

    @safe
    def get_item(self, iid):
        with db() as con:
            r = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
        if not r:
            return {"ok": False, "error": tr("sel_msg")}
        item = {k: r[k] for k in ("id", "item_code", "name", "name_ar", "category", "description",
                                  "engine_application", "barcode", "section", "part", "condition", "unit",
                                  "supplier", "notes", "photo_path")}
        item.update({k: form_number(r[k]) for k in ("quantity", "min_stock", "purchase_price", "selling_price")})
        return {"ok": True, "item": item, "photo": self._photo_uri(r["photo_path"]),
                "barcode_svg": code128_svg(r["item_code"]) if r["item_code"] else ""}

    @safe
    def choose_photo(self):
        path = self._dialog("open", file_types=(f'{tr("image_files")} (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)',
                                                f'{tr("all_files")} (*.*)'))
        if not path:
            return {"ok": True, "path": None}
        return {"ok": True, "path": path, "photo": self._photo_uri(path)}

    @safe
    def translate_name(self, name):
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": tr("tr_need_name")}
        try:
            return {"ok": True, "text": translate_online(name, "ar")}
        except Exception as e:                                   # noqa: BLE001
            return {"ok": False, "error": tr("tr_fail", e)}

    @safe
    def save_item(self, v):
        """Create or update an item. Questions the user must answer (price below cost, duplicate) come back as
        ``needs_confirm``; the page asks and resends with the answer's key in ``v['confirmed']``."""
        iid = v.get("id") or None
        confirmed = set(v.get("confirmed") or [])
        text = lambda k: str(v.get(k) or "").strip()
        if not text("name"):
            return {"ok": False, "error": tr("err_name"), "field": "name"}
        old = {}
        if iid:                                                  # an item may keep a location that left the map
            with db() as con:
                row = con.execute("SELECT section,part,condition,unit,purchase_price,selling_price FROM items WHERE id=?", (iid,)).fetchone()
            old = dict(row) if row else {}
        place = (text("section"), text("part"))
        if not places.exists(*place) and place != (old.get("section"), old.get("part")):
            return {"ok": False, "error": tr("pl_err_place", make_location(*place)), "field": "part" if place[0] in LAYOUT else "section"}
        for key, allowed in (("condition", CONDITIONS), ("unit", UNITS)):
            if text(key) not in allowed and text(key) != old.get(key):
                return {"ok": False, "error": f"{key}?", "field": key}
        numbers = {}
        for key, label in (("purchase_price", "f_buy"), ("selling_price", "f_sell"), ("min_stock", "f_min"), ("quantity", "f_qty")):
            if key == "quantity" and iid:                        # stock of an existing item only changes by a movement
                continue
            try:
                numbers[key] = num(text(key), tr(label), price=key.endswith("_price"))
            except ValueError as e:
                return {"ok": False, "error": str(e), "title": tr("err_number_title"), "field": key}
        buy = options.price_round(numbers["purchase_price"], old.get("purchase_price"))
        sell = options.price_round(numbers["selling_price"], old.get("selling_price"))
        minq, qty = numbers["min_stock"], numbers.get("quantity")
        if sell and buy and sell < buy and "price_below" not in confirmed:
            return {"ok": False, "needs_confirm": "price_below", "title": tr("price_below_title"),
                    "message": tr("price_below")}
        barcode = text("barcode") or None
        if barcode:
            with db() as con:
                clash = con.execute("SELECT item_code FROM items WHERE (barcode=? OR item_code=? COLLATE NOCASE) "
                                    "AND id<>?", (barcode, barcode, iid or 0)).fetchone()
            if clash:
                return {"ok": False, "error": tr("barcode_dup", barcode, clash["item_code"]), "field": "barcode"}
        if not iid and "duplicate" not in confirmed:
            with db() as con:
                dup = con.execute("SELECT item_code FROM items WHERE is_active=1 AND name=? COLLATE NOCASE "
                                  "AND section=? AND part=?", (text("name"), text("section"), text("part"))).fetchone()
            if dup:
                return {"ok": False, "needs_confirm": "duplicate", "title": tr("dup_title"),
                        "message": tr("dup_msg", dup["item_code"])}

        new_name = None
        if v.get("photo_path"):
            src = Path(v["photo_path"])
            safe_name = re.sub(r"[^\w.\-]", "_", src.name)
            new_name = f"{datetime.now():%Y%m%d%H%M%S%f}_{safe_name}"
            try:
                shutil.copy2(src, config.PHOTO_DIR / new_name)
            except Exception as e:                               # noqa: BLE001
                return {"ok": False, "error": str(e), "title": tr("photo_err")}
        current_photo = text("current_photo") or None
        photo = new_name or (None if v.get("photo_remove") else current_photo)
        common = (text("name"), text("name_ar") or None, text("category"), text("description"),
                  text("engine_application"), barcode, text("section"), text("part"), text("condition"),
                  text("unit"), buy, sell, minq, photo, text("supplier"), text("notes"))
        try:
            with db() as con:
                if iid:
                    old_snap = history.snapshot(con, iid)
                    con.execute("""UPDATE items SET name=?,name_ar=?,category=?,description=?,engine_application=?,
                        barcode=?,section=?,part=?,condition=?,unit=?,purchase_price=?,selling_price=?,min_stock=?,
                        photo_path=?,supplier=?,notes=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""", common + (iid,))
                    new_snap = history.snapshot(con, iid)
                    if history._state(old_snap) != history._state(new_snap):
                        history.log(con, "update", iid, history._label(new_snap), old_snap, new_snap)
                else:
                    cur = con.execute("""INSERT INTO items(name,name_ar,category,description,engine_application,
                        barcode,section,part,condition,unit,purchase_price,selling_price,min_stock,photo_path,
                        supplier,notes,quantity,date_added) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                      common + (qty, datetime.now().strftime("%Y-%m-%d")))
                    iid = cur.lastrowid
                    con.execute("UPDATE items SET item_code=? WHERE id=?", (f"WH-{iid:05d}", iid))
                    if qty > 0:
                        record_movement(con, iid, "Opening stock", qty, "Initial quantity", buy, 0, qty)
                    snap = history.snapshot(con, iid)
                    history.log(con, "create", iid, history._label(snap), None, snap)
        except Exception as e:                                   # noqa: BLE001
            if new_name:
                (config.PHOTO_DIR / new_name).unlink(missing_ok=True)
            return {"ok": False, "error": str(e), "title": tr("save_failed")}
        if current_photo and current_photo != photo:
            with db() as con:
                still_used = con.execute("SELECT COUNT(*) FROM items WHERE photo_path=?", (current_photo,)).fetchone()[0]
            if not still_used:
                try:
                    history.trash_photo(current_photo)
                except OSError:
                    pass
        return {"ok": True, "id": iid, "message": tr("saved", text("name"))}

    @safe
    def read_number(self, text, field, price=False):
        """How a typed number will be saved, shown beside the box while the user types."""
        value = num(text, tr(field) if field in TR else "", price=bool(price))
        return {"ok": True, "text": tr("num_read_as", read_back(options.price_round(value) if price else value))}

    # ------------------------------------------------------------------ stock movements
    @staticmethod
    def _choice_label(r):
        return f'{r["item_code"]} — {item_name(r)} [{make_location(r["section"], r["part"])}]'

    @safe
    def movement_items(self, query="", limit=60):
        """Items matching ``query`` (all words must appear in code / name / location)."""
        with db() as con:
            rows = con.execute("SELECT id,item_code,name,name_ar,section,part,barcode FROM items WHERE is_active=1 "
                               "ORDER BY name COLLATE NOCASE").fetchall()
        rows = search(rows, query, lambda r: (r["item_code"], r["name"], r["name_ar"], r["barcode"],
                                              make_location(r["section"], r["part"])))[:max(0, int(limit))]
        return {"ok": True, "items": [{"id": r["id"], "label": self._choice_label(r)} for r in rows]}

    @safe
    def item_info(self, iid, move_type="Stock In"):
        with db() as con:
            r = con.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
        if not r:
            return {"ok": False, "error": tr("mv_pick2")}
        low = tr("mv_low", qty_fmt(r["min_stock"])) if r["min_stock"] > 0 and r["quantity"] <= r["min_stock"] else ""
        price = price_text(r["purchase_price"]) if move_type == "Stock In" else \
            price_text(r["selling_price"]) if move_type == "Stock Out" else ""
        return {"ok": True, "label": self._choice_label(r), "price": price, "state": _stock_state(r),
                "replenishment": _replenishment(r),
                "info": tr("mv_info", qty_fmt(r["quantity"]), unit_t(r["unit"]), make_location(r["section"], r["part"]),
                           money(r["purchase_price"]), money(r["selling_price"]), low)}

    @safe
    def save_movement(self, v):
        iid = v.get("item_id")
        if not iid:
            return {"ok": False, "error": tr("err_pick_item")}
        typ = v.get("type")
        if typ not in MOVE_TYPES:
            return {"ok": False, "error": tr("mv_type")}
        try:
            q = num(v.get("qty"), tr("mv_qty"))
            price = options.price_round(num(v.get("price"), tr("mv_price"), price=True)) if str(v.get("price") or "").strip() else None
        except ValueError as e:
            return {"ok": False, "error": str(e), "title": tr("err_number_title")}
        if typ != "Adjustment" and q <= 0:
            return {"ok": False, "error": tr("err_qty")}
        try:
            r, before, after = apply_movement(iid, typ, q, price, str(v.get("reason") or "").strip(), v.get("date"))
        except ValueError as e:
            return {"ok": False, "error": str(e), "title": tr("info_title")}
        warn = tr("restock_out") if after <= 0 else tr("restock_low") if r["min_stock"] > 0 and after <= r["min_stock"] else ""
        return {"ok": True, "warn": bool(warn),
                "message": tr("mv_done", mv_t(typ), item_name(r), qty_fmt(before), qty_fmt(after), unit_t(r["unit"]), warn)}

    @safe
    def slip_line(self, v):
        """Check one line of a slip as it is added. Nothing is written yet."""
        if not v.get("item_id"):
            return {"ok": False, "error": tr("err_pick_item")}
        try:
            q, price = self._slip_numbers(v)
        except ValueError as e:
            return {"ok": False, "error": str(e), "title": tr("err_number_title")}
        with db() as con:
            r = con.execute("SELECT * FROM items WHERE id=?", (v["item_id"],)).fetchone()
        if not r:
            return {"ok": False, "error": tr("mv_pick2")}
        return {"ok": True, "line": {
            "item_id": r["id"], "code": r["item_code"], "name": item_name(r), "unit": unit_t(r["unit"]),
            "place": make_location(r["section"], r["part"]), "qty": form_number(q), "qty_text": qty_fmt(q),
            "price": "" if price is None else price_text(price), "price_text": "" if price is None else money(price),
            "sum": q * (price or 0), "sum_text": "" if price is None else money(q * price), "stock": r["quantity"], "stock_text": qty_fmt(r["quantity"])}}

    @staticmethod
    def _slip_numbers(v):
        q = num(v.get("qty"), tr("mv_qty"))
        if q <= 0:
            raise ValueError(tr("err_qty"))
        text = str(v.get("price") or "").strip()
        return q, options.price_round(num(text, tr("mv_price"), price=True)) if text else None

    @safe
    def money_text(self, value):
        return {"ok": True, "text": money(value)}

    @safe
    def save_slip(self, v):
        """Write a stock-in or stock-out slip with several items, all of it or nothing."""
        lines = []
        try:
            for n, ln in enumerate(v.get("lines") or [], 1):
                try:
                    lines.append((int(ln["item_id"]), *self._slip_numbers(ln)))
                except ValueError as e:
                    raise ValueError(tr("sl_err_line", n, e)) from None
            slip, done = apply_slip(v.get("type"), lines, v.get("date"), v.get("partner"), v.get("note"))
        except ValueError as e:
            return {"ok": False, "error": str(e), "title": tr("info_title")}
        short = [item_name(r) for r, _, after in done if after <= 0 or (r["min_stock"] > 0 and after <= r["min_stock"])]
        return {"ok": True, "slip_id": slip, "warn": bool(short),
                "message": tr("sl_done", mv_t(v["type"]), slip, len(done))
                + (" " + tr("sl_low", ", ".join(dict.fromkeys(short[:3]))) if short else "")}

    @safe
    def slip_info(self, slip_id):
        """A saved slip with its lines, for reading."""
        with db() as con:
            s = con.execute("SELECT * FROM slips WHERE id=?", (int(slip_id),)).fetchone()
            rows = con.execute("""SELECT m.*,i.item_code,i.name,i.name_ar,i.unit FROM movements m JOIN items i ON i.id=m.item_id
                                  WHERE m.slip_id=? ORDER BY m.id""", (int(slip_id),)).fetchall()
        if not s:
            return {"ok": False, "error": tr("sl_err_gone")}
        return {"ok": True, "title": tr("sl_title_n", mv_t(s["slip_type"]), s["id"]), "date": ledger.day_text(s["slip_date"]),
                "partner": s["partner"] or "", "note": s["note"] or "", "undone": abs(sum(r["quantity"] for r in rows)) < 1e-9,
                "total": money(sum(r["quantity"] * (r["unit_price"] or 0) for r in rows)),
                "lines": [{"code": r["item_code"], "name": item_name(r), "qty": qty_fmt(r["quantity"]), "unit": unit_t(r["unit"]),
                           "price": money(r["unit_price"]) if r["unit_price"] is not None else "",
                           "sum": money(r["quantity"] * r["unit_price"]) if r["unit_price"] is not None else ""} for r in rows]}

    @safe
    def movements(self, item_id=None):
        sql, args = "SELECT m.*,i.item_code,i.name,i.name_ar FROM movements m JOIN items i ON i.id=m.item_id", []
        if item_id:
            sql += " WHERE m.item_id=?"
            args.append(item_id)
        arrow = "←" if current_lang() == "ar" else "→"
        with db() as con:
            rows = con.execute(sql + " ORDER BY m.movement_date DESC,m.id DESC LIMIT 500", args).fetchall()
        return {"ok": True, "rows": [{
            "date": ledger.shown(r), "slip": r["slip_id"], "code": r["item_code"], "name": item_name(r),
            "type": mv_t(r["movement_type"]), "kind": {"Stock In": "in", "Stock Out": "out"}.get(r["movement_type"], ""),
            "qty": qty_fmt(r["quantity"]),
            "change": f"{qty_fmt(r['qty_before'])} {arrow} {qty_fmt(r['qty_after'])}" if r["qty_after"] is not None else "",
            "price": money(r["unit_price"]) if r["unit_price"] is not None else "", "reason": r["reason"] or ""}
            for r in rows]}

    # ------------------------------------------------------------------ scanning
    def _scan_result(self, text, mode="lookup", qty="1"):
        """Look a scanned value up (and move stock in Stock In / Stock Out mode). Mirrors the old desktop page."""
        text = (text or "").strip()
        if mode.startswith("count"):
            return self._count_scan(text, mode)
        r, code = find_item(text)
        res = {"ok": True, "found": False, "item_id": None, "flash": "", "flash_ok": True, "rows": [],
               "photo": "", "can_move": False, "banner": "NOT FOUND", "changed": False}
        if not r:
            res["head"] = tr("scan_notfound", code) if code else tr("scan_not_wh")
            res["rows"] = [[tr("scan_content"), text[:600]]]
            return res
        flash, flash_ok, banner = "", True, f"OK {r['item_code']}"
        if mode in ("Stock In", "Stock Out"):
            if not r["is_active"]:
                flash, flash_ok = tr("scan_archived_no"), False
            else:
                try:
                    q = num(qty, tr("scan_qtyper"))
                    if q <= 0:
                        raise ValueError(tr("err_qty"))
                    price = r["purchase_price"] if mode == "Stock In" else r["selling_price"]
                    _, _before, after = apply_movement(r["id"], mode, q, price, "Scan")
                    flash = tr("scan_flash_in" if mode == "Stock In" else "scan_flash_out",
                               qty_fmt(q), qty_fmt(after), unit_t(r["unit"]))
                    banner = f"{r['item_code']} {'+' if mode == 'Stock In' else '-'}{qty_fmt(q)} = {qty_fmt(after)}"
                    res["changed"] = True
                except ValueError as e:
                    flash, flash_ok, banner = tr("scan_flash_err", e), False, "ERROR"
            with db() as con:
                r = con.execute("SELECT * FROM items WHERE id=?", (r["id"],)).fetchone()
        state = _stock_state(r)
        warn = {"gone": tr("st_archived"), "out": tr("st_out"), "low": tr("st_low")}.get(state, "")
        dash = "—"
        res.update(
            found=True, item_id=r["id"], flash=flash, flash_ok=flash_ok, banner=banner, state=state,
            head=f"{r['item_code']} — {item_name(r)}" + (f"   {warn}" if warn else ""),
            can_move=bool(r["is_active"]), photo=self._photo_uri(r["photo_path"]),
            rows=[[tr("f_category"), r["category"] or dash], [tr("f_description"), r["description"] or dash],
                  [tr("f_engine"), r["engine_application"] or dash],
                  [tr("f_barcode").split(" (")[0], r["barcode"] or dash],
                  [tr("h_location"), make_location(r["section"], r["part"])],
                  [tr("f_condition"), cond_t(r["condition"])],
                  [tr("sc_stock"), f"{qty_fmt(r['quantity'])} {unit_t(r['unit'])}"],
                  [tr("f_min"), qty_fmt(r["min_stock"])], [tr("f_buy"), money(r["purchase_price"])],
                  [tr("f_sell"), money(r["selling_price"])], [tr("f_supplier"), r["supplier"] or dash],
                  [tr("f_notes"), r["notes"] or dash], [tr("sc_added"), r["date_added"] or dash]])
        res["message"] = tr("scan_scanned", r["item_code"])
        return res

    @safe
    def scan(self, text, mode="lookup", qty="1"):
        return self._scan_result(text, mode, qty)

    @safe
    def scan_image(self, mode="lookup", qty="1"):
        path = self._dialog("open", file_types=(f'{tr("image_files")} (*.png;*.jpg;*.jpeg;*.bmp;*.webp)',
                                                f'{tr("all_files")} (*.*)'))
        if not path:
            return {"ok": True, "cancelled": True}
        return self.scan_image_path(path, mode, qty)

    @safe
    def scan_image_path(self, path, mode="lookup", qty="1"):
        try:
            import cv2
            import numpy as np
        except ImportError:
            return {"ok": False, "error": tr("cam_unavail"), "title": tr("cam_unavail_title")}
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return {"ok": False, "error": tr("img_read_err"), "title": tr("scan_image")}
        text = decode_codes(img)
        if not text:
            big = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            text = decode_codes(big)
        if not text:
            return {"ok": False, "error": tr("no_qr_msg"), "title": tr("no_qr")}
        return self._scan_result(text, mode, qty)

    @safe
    def camera_scan(self, mode="lookup", qty="1"):
        """Open the camera in its own window and push every result to the page (``window.onCameraScan``)."""
        try:
            import cv2
        except ImportError:
            return {"ok": False, "error": tr("cam_unavail"), "title": tr("cam_unavail_title")}
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(0)
        if not cap.isOpened():
            return {"ok": False, "error": tr("cam_open_err"), "title": tr("scan_camera")}
        win = "Scan - press Q or ESC to close"
        continuous = mode in ("Stock In", "Stock Out", "count:add")
        last, last_t, banner, banner_t = "", 0.0, "", 0.0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                text = decode_codes(frame)
                now = time.time()
                if text and (text != last or now - last_t > 2.5):
                    last, last_t = text, now
                    res = self._scan_result(text, mode, qty)
                    banner, banner_t = res["banner"], now
                    self._push("onCameraScan", res)
                    if res["found"] and not continuous:
                        break
                if banner and now - banner_t < 2.0:
                    cv2.putText(frame, banner, (10, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 0), 2)
                cv2.imshow(win, frame)
                if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                    break
                if cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()
        return {"ok": True}

    # ------------------------------------------------------------------ stocktake
    @staticmethod
    def _count_label(scope):
        return tr("section_n", scope) if scope else tr("ct_all")

    def _count_line(self, r, count):
        diff = None if r["counted"] is None else r["counted"] - r["expected"]
        outside = count["scope"] and r["section"] != count["scope"]
        place = make_location(r["section"], r["part"])
        return {"id": r["id"], "code": r["item_code"], "name": item_name(r), "unit": unit_t(r["unit"]), "place": place,
                "expected": qty_fmt(r["quantity"] if diff is None else r["expected"]),
                "counted": "" if diff is None else form_number(r["counted"]), "done": diff is not None,
                "diff": "" if diff is None else "0" if abs(diff) < 1e-9 else ("+" if diff > 0 else "") + qty_fmt(diff),
                "sign": 0 if diff is None or abs(diff) < 1e-9 else 1 if diff > 0 else -1,
                "note": tr("ct_moved") if diff is not None and abs(r["quantity"] - r["expected"]) > 1e-9
                else tr("ct_elsewhere", place) if outside else ""}

    @staticmethod
    def _count_totals(rows):
        diffs = [(r["counted"] - r["expected"], r["purchase_price"]) for r in rows if r["counted"] is not None]
        off = [d for d in diffs if abs(d[0]) > 1e-9]
        done = len(diffs)
        return {"total": len(rows), "done": done, "todo": len(rows) - done, "diff": len(off),
                "progress": tr("ct_progress", done, len(rows), len(off)),
                "finish": tr("ct_finish_body", done, len(off), qty_fmt(sum(d for d, _ in off if d > 0)), qty_fmt(-sum(d for d, _ in off if d < 0)),
                             money(sum(d * p for d, p in off)))}

    @safe
    def count_state(self):
        """The open stocktake, or the areas for a new one and the earlier stocktakes."""
        with db() as con:
            c = stocktake.current(con)
            if c:
                return {"ok": True, "open": {"id": c["id"], "title": tr("ct_n", c["id"]), "scope": self._count_label(c["scope"]),
                                             "note": c["note"] or "", "started": tr("ct_started", c["started_at"][:16]),
                                             **self._count_totals(stocktake.rows(con, c))}}
            past = con.execute("""SELECT c.*,COUNT(l.item_id) n,SUM(CASE WHEN ABS(l.counted-l.expected)>1e-9 THEN 1 ELSE 0 END) d
                                  FROM counts c LEFT JOIN count_lines l ON l.count_id=c.id GROUP BY c.id ORDER BY c.id DESC LIMIT 50""").fetchall()
        return {"ok": True, "open": None,
                "scopes": [{"value": "", "label": tr("ct_all")}] + [{"value": s, "label": tr("section_n", s)} for s in SECTIONS],
                "past": [{"id": p["id"], "title": tr("ct_n", p["id"]), "date": (p["finished_at"] or p["started_at"])[:16], "scope": self._count_label(p["scope"]),
                          "note": p["note"] or "", "status": tr("ct_st_" + p["status"]), "kind": {"done": "ok"}.get(p["status"], "flat"),
                          "n": p["n"], "diff": p["d"] or 0} for p in past]}

    @safe
    def count_start(self, scope="", note=""):
        return {"ok": True, "id": stocktake.start(scope, note)}

    @safe
    def count_rows(self, which="todo", query="", limit=200):
        with db() as con:
            c = stocktake.current(con)
            if not c:
                return {"ok": False, "error": tr("ct_err_none")}
            rows = stocktake.rows(con, c)
        totals = self._count_totals(rows)
        keep = {"todo": lambda r: r["counted"] is None, "done": lambda r: r["counted"] is not None,
                "diff": lambda r: r["counted"] is not None and abs(r["counted"] - r["expected"]) > 1e-9}.get(which)
        rows = [r for r in rows if keep is None or keep(r)]
        if str(query or "").strip():
            rows = search(rows, query, lambda r: (r["item_code"], r["name"], r["name_ar"], r["barcode"], make_location(r["section"], r["part"])))
        return {"ok": True, **totals, "count": len(rows), "rows": [self._count_line(r, c) for r in rows[:max(0, int(limit))]]}

    def _count_one(self, iid):
        with db() as con:
            c = stocktake.current(con)
            if not c:
                raise ValueError(tr("ct_err_none"))
            r = con.execute("SELECT i.*,l.expected,l.counted FROM items i LEFT JOIN count_lines l ON l.item_id=i.id AND l.count_id=? WHERE i.id=?",
                            (c["id"], iid)).fetchone()
        line = self._count_line(r, c)
        line["was"] = tr("ct_was", qty_fmt(r["counted"])) if line["done"] else ""
        return line, r

    def _count_scan(self, text, mode):
        """One scan of the open stocktake: ``count:add`` adds 1, ``count:type`` only finds the item."""
        r, code = find_item(text)
        res = {"ok": True, "count": True, "found": False, "banner": "NOT FOUND", "changed": False,
               "head": tr("scan_notfound", code) if code else tr("scan_not_wh")}
        if not r:
            return res
        if not r["is_active"]:
            return {**res, "head": tr("ct_archived"), "banner": "ERROR"}
        if mode == "count:add":
            stocktake.record(r["id"], 1.0, add=True)
            res["changed"] = True
        line, row = self._count_one(r["id"])
        return {**res, "found": True, "line": line, "head": line["name"], "message": self._count_message(row) if res["changed"] else "",
                "banner": f'{r["item_code"]}' + (f' = {qty_fmt(row["counted"])}' if res["changed"] else "")}

    @staticmethod
    def _count_message(r):
        return tr("ct_saved", item_name(r), qty_fmt(r["counted"]), unit_t(r["unit"]), qty_fmt(r["expected"]))

    @safe
    def count_set(self, iid, qty):
        """Save the number typed for an item; an empty box takes it back."""
        text = str(qty or "").strip()
        try:
            value = num(text, tr("ct_counted")) if text else None
        except ValueError as e:
            return {"ok": False, "error": str(e), "title": tr("err_number_title")}
        stocktake.record(int(iid), value)
        line, r = self._count_one(int(iid))
        return {"ok": True, "line": line, "message": tr("ct_cleared", item_name(r)) if value is None else self._count_message(r)}

    @safe
    def count_finish(self, zero_missing=False):
        n = stocktake.finish(bool(zero_missing))
        return {"ok": True, "id": n[0], "message": tr("ct_done", *n)}

    @safe
    def count_cancel(self):
        stocktake.cancel()
        return {"ok": True}

    @safe
    def count_info(self, count_id):
        """An earlier stocktake with the items that differed."""
        with db() as con:
            c = con.execute("SELECT * FROM counts WHERE id=?", (int(count_id),)).fetchone()
            rows = con.execute("""SELECT i.*,l.expected,l.counted FROM count_lines l JOIN items i ON i.id=l.item_id WHERE l.count_id=?
                                  ORDER BY i.section COLLATE NOCASE,LENGTH(i.part),i.part,i.name COLLATE NOCASE""", (int(count_id),)).fetchall()
        if not c:
            return {"ok": False, "error": tr("ct_err_none")}
        lines = [{**self._count_line(r, c), "counted": qty_fmt(r["counted"]), "note": ""} for r in rows]
        return {"ok": True, "title": tr("ct_n", c["id"]), "status": tr("ct_st_" + c["status"]) if c["status"] != "open" else "",
                "info": " · ".join(filter(None, (self._count_label(c["scope"]), (c["finished_at"] or c["started_at"])[:16], c["note"]))),
                "n": len(lines), "lines": [x for x in lines if x["sign"]]}

    # ------------------------------------------------------------------ storage map
    @safe
    def locations(self):
        """Storage map: every section with its parts, per-cell counts, low-stock flags and a few item names."""
        with db() as con:
            stats = {(r["section"], r["part"]): r for r in con.execute(
                "SELECT section,part,COUNT(*) n,SUM(quantity) u,"
                "SUM(CASE WHEN quantity<=0 OR (min_stock>0 AND quantity<=min_stock) THEN 1 ELSE 0 END) low, "
                "SUM(CASE WHEN quantity<=0 THEN 1 ELSE 0 END) out "
                "FROM items WHERE is_active=1 GROUP BY section,part")}
            names = {}
            for r in con.execute("SELECT section,part,name,name_ar FROM items WHERE is_active=1 "
                                 "ORDER BY name COLLATE NOCASE"):
                names.setdefault((r["section"], r["part"]), []).append(item_name(r))

        def cell(s, p):
            r = stats.get((s, p))
            n, u, low = (r["n"], r["u"] or 0, r["low"] or 0) if r else (0, 0, 0)
            depleted = r["out"] or 0 if r else 0
            return {"code": make_location(s, p), "section": s, "part": p, "n": n, "units": qty_fmt(u), "low": low,
                    "out": depleted, "warning": low - depleted,
                    "names": names.get((s, p), [])[:3]}

        legacy = [cell(s, p) for (s, p) in sorted(stats, key=lambda x: (x[0], len(x[1]), x[1])) if not places.exists(s, p)]
        out = []
        for s, parts in LAYOUT.items():
            cells = [cell(s, p) for p in parts]
            out.append({"section": s, "cells": cells, "n": sum(c["n"] for c in cells),
                        "used": sum(1 for c in cells if c["n"]), "low": sum(c["low"] for c in cells),
                        "units": qty_fmt(sum(float((stats.get((s, p)) or {"u": 0})["u"] or 0) for p in parts))})
        total_n = sum(x["n"] for x in out)
        return {"ok": True, "sections": out, "legacy": legacy,
                "total": {"slots": sum(len(x["cells"]) for x in out), "used": sum(x["used"] for x in out),
                          "items": total_n, "low": sum(x["low"] for x in out),
                          "max_n": max([c["n"] for x in out for c in x["cells"]] or [0])}}

    @safe
    def layout_rows(self):
        """The map as rows to edit."""
        with db() as con:
            n = dict(con.execute("SELECT section,COUNT(*) FROM items GROUP BY section").fetchall())
        return {"ok": True, "rows": [{"old": s, "name": s, "parts": places.parts_text(p), "n": n.get(s, 0), "items": tr("pl_items", n.get(s, 0))}
                                     for s, p in LAYOUT.items()]}

    @safe
    def layout_save(self, rows, confirmed=False):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                p = places.plan(con, rows or [])
            except ValueError as e:
                key, name = e.args if len(e.args) == 2 else ("pl_err_none", "")
                return {"ok": False, "error": tr("pl_err_none" if key == "pl_err_empty" and not name else key, name)}
            size = len(p["layout"]), sum(len(parts) for _, parts in p["layout"])
            if p["layout"] == p["old"]:
                return {"ok": False, "same": True, "error": tr("pl_same")}
            if not confirmed:
                lines = [tr("pl_ask", *size)]
                names = [(a[0] if len(a) == 1 else make_location(*a), b[0] if len(b) == 1 else make_location(*b)) for a, b in p["renamed"].items()]
                lines += [tr("pl_ask_rename", *x) for x in names[:8]] + (["…"] if len(names) > 8 else [])
                if p["moved"]:
                    lines.append(tr("pl_ask_moved", len(p["moved"])))
                if p["stray"]:
                    lines.append(tr("pl_ask_stray", sum(p["stray"].values()), ", ".join(list(p["stray"])[:8]) + ("…" if len(p["stray"]) > 8 else "")))
                return {"ok": False, "needs_confirm": True, "title": tr("pl_ask_title"), "message": "\n\n".join(lines), "danger": bool(p["stray"])}
            places.apply(con, p["layout"], p["moved"], p["scopes"])
            history.log(con, "layout", None, ", ".join(s for s, _ in p["layout"])[:120], {"layout": p["old"]},
                        {"layout": p["layout"], "moved": p["moved"], "scopes": p["scopes"]})
        places.activate(p["layout"])
        return {"ok": True, "message": tr("pl_saved", *size), "bootstrap": self.bootstrap()}

    # ------------------------------------------------------------------ labels, export, backup
    @safe
    def print_labels(self, ids, o):
        ids = [int(i) for i in ids or []]
        if not ids:
            return {"ok": False, "error": tr("lbl_nothing"), "title": tr("lbl_nothing_t")}
        o = {"layout": o.get("layout") if o.get("layout") in LAYOUTS else "a4",
             "size": o.get("size") if o.get("size") in LABEL_SIZES else "Medium 70×40 mm",
             "kind": o.get("kind") if o.get("kind") in LABEL_KINDS else "qr",
             "copies": max(1, min(50, int(o.get("copies") or 1))),
             "full": bool(o.get("full")), "prices": bool(o.get("prices"))}
        if o["kind"] in ("qr", "both"):
            try:
                import qrcode  # noqa: F401
            except ImportError:
                return {"ok": False, "error": tr("qr_unavail"), "title": tr("qr_unavail_title")}
        rows = {}
        with db() as con:
            for i in range(0, len(ids), 500):
                chunk = ids[i:i + 500]
                for r in con.execute(f"SELECT * FROM items WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                    rows[r["id"]] = r
        items = [rows[i] for i in ids if i in rows]
        count = len(items) * o["copies"]
        if count > 400 and not o.get("confirmed"):
            return {"ok": False, "needs_confirm": True, "title": tr("lbl_title_msg"), "message": tr("lbl_many", count)}
        path = config.LABEL_DIR / f"labels_{datetime.now():%Y%m%d_%H%M%S}.html"
        path.write_text(build_label_html(items, o), encoding="utf-8")
        for old in sorted(config.LABEL_DIR.glob("labels_*.html"))[:-20]:
            old.unlink(missing_ok=True)
        webbrowser.open(path.as_uri())
        return {"ok": True, "message": tr("lbl_opened", count, config.LABEL_DIR.name)}

    @safe
    def import_open(self, name=None, data=None):
        """Read an Excel / CSV file (picked in a native dialog, or sent by the page as base64) and show what is in it."""
        if data is None:
            if self._window is None:
                return {"ok": True, "pick": True}                    # the page shows its own file picker
            path = self._dialog("open", file_types=(f'{tr("im_files")} (*.xlsx;*.xlsm;*.csv;*.txt;*.tsv)', f'{tr("all_files")} (*.*)'))
            if not path:
                return {"ok": True, "cancelled": True}
            if Path(path).stat().st_size > importer.MAX_BYTES:
                return {"ok": False, "title": tr("im_title"), "error": tr("im_err_big", importer.MAX_ROWS)}
            name, raw = Path(path).name, Path(path).read_bytes()
        else:
            raw = base64.b64decode(data, validate=True)
        try:
            table = importer.read_table(name, raw)
        except importer.ImportProblem as e:
            return {"ok": False, "title": tr("im_title"), "error": str(e)}
        self._import = (f"{time.time_ns()}", table)
        return self.import_preview(self._import[0])

    def _import_table(self, token):
        if not self._import or self._import[0] != token:
            raise ValueError(tr("im_err_gone"))
        return self._import[1]

    @safe
    def import_preview(self, token, mapping=None, choices=None):
        """What would happen to each row with these choices. Nothing is written."""
        table = self._import_table(token)
        r = importer.analyse(table, mapping, choices)
        rows = sorted(r["rows"], key=lambda x: {"error": 0, "duplicate": 1}.get(x["status"], 2 if x["messages"] else 3))[:300]
        return {"ok": True, "token": token, "name": table["name"], "titles": table["titles"], "mapping": r["mapping"],
                "fields": [{"value": f, "label": tr(k).split(" (")[0].rstrip(" *")} for f, k in importer.FIELDS.items()],
                "counts": r["counts"], "total": len(table["rows"]), "need_name": r["need_name"], "unclear": r["unclear"],
                "places": places.codes(), "messages": sum(bool(x["messages"]) and x["status"] == "new" for x in r["rows"]),
                "rows": [{"line": x["line"], "status": x["status"], "message": "; ".join(x["messages"]), "name": x["item"]["name"],
                          "code": x["item"]["barcode"] or "", "place": make_location(x["item"]["section"], x["item"]["part"]),
                          "qty": f'{qty_fmt(x["item"]["quantity"])} {unit_t(x["item"]["unit"])}', "buy": money(x["item"]["purchase_price"]),
                          "sell": money(x["item"]["selling_price"])} for x in rows]}

    @safe
    def import_apply(self, token, mapping=None, choices=None):
        """The user has seen the preview and pressed Import."""
        table = self._import_table(token)
        try:
            n = importer.apply(table, mapping, choices)
        except importer.ImportProblem as e:
            return {"ok": False, "title": tr("im_title"), "error": str(e)}
        self._import = None
        return {"ok": True, "count": n, "message": tr("im_done", n)}

    @safe
    def import_sample(self):
        """Save a small file with the right titles for the user to fill in."""
        name = tr("im_sample_file") + (".xlsx" if importer.has_excel() else ".csv")
        if self._window is None:
            config.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            path = str(config.EXPORT_DIR / name)
        else:
            path = self._dialog("save", save_filename=name)
        if not path:
            return {"ok": True, "cancelled": True}
        importer.write_sample(path)
        return {"ok": True, "message": tr("exp_done", path)}

    @safe
    def export_excel(self):
        return self._save_table(f"Warehouse_{datetime.now():%Y%m%d}.xlsx", lambda path, rtl: export_inventory(path, rtl))

    def _save_table(self, name, write):
        if self._window is None:                                 # dev server: no native dialog, use the data folder
            folder = config.EXPORT_DIR
            folder.mkdir(parents=True, exist_ok=True)
            path = str(folder / name)
        else:
            path = self._dialog("save", save_filename=name, file_types=(
                f'{tr("excel_files")} (*.xlsx)', f'{tr("csv_files")} (*.csv)'))
        if not path:
            return {"ok": True, "cancelled": True}
        try:
            write(path, current_lang() == "ar")
        except ExcelUnavailable:
            return {"ok": False, "error": tr("exp_unavail_msg"), "title": tr("exp_unavail")}
        return {"ok": True, "message": tr("exp_done", path)}

    # ------------------------------------------------------------------ report between two days
    @staticmethod
    def _report(first, last):
        rep = reports.build(first, last)
        notes = [tr("rep_note_profit")]
        if rep["old_cost_lines"]:
            notes.append(tr("rep_note_old", rep["old_cost_lines"]))
        if rep["free_lines"]:
            notes.append(tr("rep_note_free", rep["free_lines"], money(rep["total"]["free_cost"])))
        rep["notes"] = notes + [tr("rep_note_value"), tr("rep_note_deleted")]
        return rep

    @safe
    def report(self, first, last, everything=False, limit=500):
        rep = self._report(first, last)
        t = rep["total"]
        rows = [r for r in rep["rows"] if everything or r["moved"]]
        q, m = ("open_qty", "in_qty", "out_qty", "other_qty", "close_qty"), ("in_value", "revenue", "cost", "profit", "close_value")
        text = lambda r: {**{k: qty_fmt(r[k]) if r[k] else "" for k in q}, **{k: money(r[k]) if r[k] else "" for k in m}}
        return {"ok": True, "count": len(rows), "notes": rep["notes"],
                "kpis": [{"label": tr("rep_in_value"), "value": money(t["in_value"]), "sub": tr("rep_n_in", qty_fmt(t["in_qty"]))},
                         {"label": tr("rep_revenue"), "value": money(t["revenue"]), "sub": tr("rep_n_out", qty_fmt(t["out_qty"]))},
                         {"label": tr("rep_profit"), "value": money(t["profit"]), "bad": t["profit"] < 0,
                          "sub": tr("rep_margin", qty_fmt(round(100 * t["profit"] / t["revenue"], 1))) if t["revenue"] > 0 else ""},
                         {"label": tr("rep_close_value"), "value": money(t["close_value"]),
                          "sub": tr("rep_n_stock", qty_fmt(t["close_qty"]), ledger.day_text(rep["to"]))}],
                "rows": [{"id": r["id"], "code": r["code"], "name": r["name"], "unit": unit_t(r["unit"]), "loss": r["profit"] < 0, **text(r)}
                         for r in rows[:int(limit)]], "total": text(t)}

    @safe
    def report_export(self, first, last):
        rep = self._report(first, last)
        return self._save_table(f'Report_{rep["from"]}_{rep["to"]}.xlsx', lambda path, rtl: export_report(path, rep, rtl))

    @safe
    def backup_all(self):
        dest = str(config.EXPORT_DIR) if self._window is None else self._dialog("folder")
        if not dest:
            return {"ok": True, "cancelled": True}
        target = Path(dest) / f"MyWarehouse_Backup_{datetime.now():%Y%m%d_%H%M%S}"
        try:
            (target / "Database").mkdir(parents=True)
            backup_db_to(target / "Database" / "warehouse.db")
            shutil.copytree(config.PHOTO_DIR, target / "Photos")
        except Exception as e:                                   # noqa: BLE001
            return {"ok": False, "error": str(e), "title": tr("backup_fail")}
        return {"ok": True, "message": tr("backup_status", target), "title": tr("backup_done"),
                "detail": tr("backup_done_msg", target)}

    # ------------------------------------------------------------------ move to another computer / online copy
    @staticmethod
    def _pkg_error(e):
        return {"ok": False, "title": tr("tx_title"), "error": tr("tx_err_" + str(e)) if ("tx_err_" + str(e)) in TR else str(e)}

    @safe
    def transfer_export(self, password=None):
        """Save everything as one .pwbak file (database + photos) to carry to another computer."""
        name = f"MyWarehouse_{datetime.now():%Y%m%d_%H%M}{transfer.EXT}"
        if self._window is None:
            folder = config.EXPORT_DIR
            folder.mkdir(parents=True, exist_ok=True)
            path = str(folder / name)
        else:
            path = self._dialog("save", save_filename=name, file_types=(f"{tr('tx_files')} (*{transfer.EXT})",))
        if not path:
            return {"ok": True, "cancelled": True}
        if not path.lower().endswith(transfer.EXT):
            path += transfer.EXT
        try:
            m = transfer.create_package(path, password or None)
        except transfer.PackageError as e:
            return self._pkg_error(e)
        save_settings(last_export=datetime.now().strftime("%Y-%m-%d %H:%M"))
        lock = tr("tx_locked") if password else ""
        return {"ok": True, "title": tr("tx_title"), "message": tr("tx_exported", path, m["items"], m["photos"]) + lock}

    @safe
    def restore_inspect(self, path=None, password=None):
        """Pick a .pwbak (or use ``path``) and report what it contains. Nothing is changed yet."""
        if not path:
            if self._window is None:
                latest = transfer.latest_in_folder(load_settings().get("sync_dir") or config.EXPORT_DIR)
                path = str(latest) if latest else None
            else:
                path = self._dialog("open", file_types=(f"{tr('tx_files')} (*{transfer.EXT})",))
        if not path:
            return {"ok": True, "cancelled": True}
        if transfer.is_encrypted(path) and not password:
            return {"ok": True, "needs_password": True, "path": str(path), "title": tr("tx_restore_title"),
                    "message": tr("tx_pw_ask")}
        try:
            m = transfer.inspect_package(path, password)
        except transfer.PackageError as e:
            return self._pkg_error(e)
        warn = tr("tx_replace_warn") if transfer.has_data() else ""
        return {"ok": True, "path": str(path), "title": tr("tx_restore_title"),
                "message": tr("tx_restore_msg", m.get("created", "?"), m.get("items", 0), m.get("movements", 0),
                              m.get("photos", 0), warn)}

    def _settle(self):
        """Another warehouse was put in place: what is low in it is not news."""
        if self._notifier is not None:
            try:
                self._notifier.settle()
            except Exception:                                    # noqa: BLE001 - at worst one notification too many
                pass

    @safe
    def restore_apply(self, path, password=None):
        if recovery.active():
            return self._recover(lambda: recovery.restore(path, password))
        try:
            m, safety = transfer.restore_package(path, password)
        except transfer.PackageError as e:
            return self._pkg_error(e)
        self._settle()
        st = load_settings()
        if st.get("lang") in LANGS:
            set_ui_language(st["lang"])
        extra = tr("tx_restored_safety", safety.name) if safety else ""
        return {"ok": True, "title": tr("tx_restore_title"), "message": tr("tx_restored", m.get("items", 0), extra),
                "bootstrap": self.bootstrap()}

    @safe
    def sync_choose_folder(self):
        """Choose a folder that OneDrive / Google Drive / Dropbox keeps online. Backups are written there."""
        if self._window is None:
            return {"ok": False, "error": tr("tx_choose_desktop"), "title": tr("tx_sync_title")}
        else:
            path = self._dialog("folder")
        if not path:
            return {"ok": True, "cancelled": True}
        save_settings(sync_dir=path)
        return self.sync_now()

    @safe
    def sync_off(self):
        save_settings(sync_dir="", last_sync="", sync_problem=None)
        return {"ok": True, "bootstrap": self.bootstrap()}

    @safe
    def sync_now(self, confirmed=False):
        folder = load_settings().get("sync_dir")
        if not folder:
            return {"ok": False, "error": tr("tx_err_sync_missing"), "title": tr("tx_title")}
        if not confirmed and Path(folder).is_dir():
            before, now = transfer.previous_copy(folder)[1], transfer.item_count()
            if transfer.big_drop(before, now):
                return {"ok": False, "needs_confirm": True, "title": tr("tx_sync_title"), "bootstrap": self.bootstrap(),
                        "message": tr("sync_drop_ask", before, now) + ("" if now else "\n\n" + tr("sync_drop_new_pc"))}
        try:
            target, m = transfer.sync_to_folder(folder)
        except transfer.PackageError as e:
            return self._pkg_error(e)
        except OSError as e:
            return {"ok": False, "title": tr("tx_title"), "error": tr("tx_err_sync_fail", e)}
        closing.sync_done()
        return {"ok": True, "title": tr("tx_title"), "message": tr("tx_synced", target.name, folder)
                + ("\n" + tr("sync_kept", m["kept"]) if m.get("kept") else ""),
                "bootstrap": self.bootstrap()}

    # ------------------------------------------------------------------ history / undo, restore points, backup health
    @safe
    def history_list(self, item_id=None):
        return {"ok": True, "rows": history.recent(300, item_id)}

    @safe
    def history_undo(self, entry_id, confirmed=False):
        import json
        with db() as con:
            entry = con.execute("SELECT * FROM history WHERE id=?", (int(entry_id),)).fetchone()
        if not entry:
            raise ValueError(tr("hx_err_gone"))
        if entry["undone"]:
            raise ValueError(tr("hx_err_done"))
        metadata = json.loads(entry["after"] or entry["before"] or "{}")
        depth = metadata.get("_undo_depth", 1 if (entry["label"] or "").startswith(history.UNDO_MARK) else 0)
        caption = tr("hx_redo") if depth % 2 else tr("hx_btn")
        if not confirmed:
            return {"ok": False, "needs_confirm": True, "title": caption,
                    "message": f'#{int(entry_id)} · {entry["label"]}\n{tr("hx_act_" + entry["action"])}\n\n{tr("hx_confirm_reverse", caption)}'}
        label = history.undo(int(entry_id))
        extra = {}
        if entry["action"] == "layout":
            with db() as con:
                places.load(con)
            extra = {"bootstrap": self.bootstrap()}
        return {"ok": True, **extra, "message": tr("hx_reversed_done", caption, label.removeprefix(history.UNDO_MARK))}

    @safe
    def restore_points(self):
        return {"ok": True, "rows": [dict(r, kind_label=tr("rp_" + r["kind"])) for r in transfer.restore_points()],
                "status": transfer.backup_status(load_settings())}

    @safe
    def restore_point_apply(self, name, confirmed=False):
        path = config.BACKUP_DIR / Path(name).name               # a file name only, never a path
        if not path.is_file():
            return {"ok": False, "error": tr("hx_err_gone")}
        if transfer.is_encrypted(path):
            return {"ok": False, "error": tr("tx_err_need_password")}
        if not confirmed:
            return {"ok": False, "needs_confirm": True, "title": tr("tx_restore_title"),
                    "message": tr("rp_confirm", path.name)}
        try:
            safety = (transfer.restore_db_file(path) if path.suffix == ".db" else transfer.restore_package(path)[1])
        except transfer.PackageError as e:
            return self._pkg_error(e)
        self._settle()
        extra = tr("tx_restored_safety", safety.name) if safety else ""
        return {"ok": True, "title": tr("tx_restore_title"), "message": tr("rp_done", path.name, extra),
                "bootstrap": self.bootstrap()}

    @safe
    def backup_retry(self):
        """The button beside the "automatic backup failed" warning."""
        if not auto_backup(overwrite=True):
            return {"ok": False, "title": tr("backup_problem_title"), "error": closing.backup_text()}
        return {"ok": True, "message": tr("backup_retry_ok")}

    # ------------------------------------------------------------------ damaged database (see core/recovery.py)
    def _recover(self, work):
        try:
            items, aside = work()
        except transfer.PackageError as e:
            return self._pkg_error(e)
        self._settle()
        lang = load_settings().get("lang")
        if lang in LANGS:
            set_ui_language(lang)
        kept = "\n" + tr("rec_kept", f"{config.DB_DIR.name}/{aside.name}") if aside else ""
        return {"ok": True, "title": tr("rec_done_title"), "message": tr("rec_done", items) + kept,
                "bootstrap": self.bootstrap()}

    @safe
    def recovery_points(self):
        return {"ok": True, "rows": [dict(r, kind_label=tr("rp_" + r["kind"])) for r in recovery.points()]}

    @safe
    def recovery_restore(self, point_id, confirmed=False):
        path = recovery.point_path(point_id)
        if path is None:
            return {"ok": False, "error": tr("hx_err_gone")}
        if not confirmed:
            point = next((r for r in recovery.points() if r["id"] == point_id), None)
            if point is None:
                return self._pkg_error("damaged")
            return {"ok": False, "needs_confirm": True, "title": tr("tx_restore_title"),
                    "message": tr("rec_confirm", point["when"], point["items"])}
        return self._recover(lambda: recovery.restore(path))

    @safe
    def recovery_empty(self, confirmed=False):
        if not confirmed:
            return {"ok": False, "needs_confirm": True, "title": tr("rec_empty"), "message": tr("rec_empty_confirm")}
        return self._recover(lambda: (0, recovery.start_empty()))

    # ------------------------------------------------------------------ where the data lives
    @staticmethod
    def _folders():
        f = [("root", config.DATA_DIR, "loc_root"), ("db", config.DB_DIR, "loc_db"), ("photos", config.PHOTO_DIR, "loc_photos"),
             ("backup", config.BACKUP_DIR, "loc_backup"), ("trash", config.TRASH_DIR, "loc_trash"),
             ("export", config.EXPORT_DIR, "loc_export"), ("labels", config.LABEL_DIR, "loc_labels")]
        sync = load_settings().get("sync_dir")
        if sync:
            f.append(("sync", Path(sync), "loc_sync"))
        return f

    @safe
    def data_locations(self):
        rows, cloud = [], False
        for key, path, label in self._folders():
            files = [p for p in path.rglob("*") if p.is_file()] if path.is_dir() and key != "root" else []
            rows.append({"key": key, "path": str(path), "label": tr(label), "hint": tr(label + "_hint"),
                         "exists": path.is_dir(), "files": len(files),
                         "size": round(sum(p.stat().st_size for p in files) / 1048576, 1)})
        if any(w in str(config.DATA_DIR).lower() for w in ("onedrive", "dropbox", "google drive", "googledrive", "icloud")):
            cloud = True
        return {"ok": True, "rows": rows, "cloud_warning": tr("loc_cloud_warn") if cloud else "",
                "custom": config.LOCATION_FILE.exists() and not __import__("os").environ.get("PW_DATA_DIR")}

    @safe
    def open_folder(self, key):
        import os
        import subprocess
        path = {k: p for k, p, _ in self._folders()}.get(key)
        if path is None:
            return {"ok": False, "error": tr("hx_err_gone")}
        path.mkdir(parents=True, exist_ok=True)
        if self._window is None:                                 # dev browser mode: just say where it is
            return {"ok": True, "message": str(path)}
        if sys.platform == "win32":
            os.startfile(str(path))                              # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return {"ok": True}

    @safe
    def data_move(self, target=None):
        """Copy everything to a folder the user picks and remember it. The old folder is left untouched."""
        from personal_warehouse.core.database import verify_db
        if not target:
            if self._window is None:
                return {"ok": False, "error": tr("loc_desktop_only")}
            target = self._dialog("folder", directory=str(config.DATA_DIR.parent))
        if not target:
            return {"ok": True, "cancelled": True}
        new = Path(target)
        old = config.DATA_DIR.resolve()
        if new.resolve() == old or old in new.resolve().parents:
            return {"ok": False, "error": tr("loc_same"), "title": tr("loc_move_title")}
        if new.is_dir() and any(new.iterdir()) and not (new / "Database" / "warehouse.db").exists():
            new = new / "MyWarehouse"                            # never scatter our folders among someone's files
        if (new / "Database" / "warehouse.db").exists():
            return {"ok": False, "error": tr("loc_exists", new), "title": tr("loc_move_title")}
        try:
            for sub in config.SUBFOLDERS:
                (new / sub).mkdir(parents=True, exist_ok=True)
            backup_db_to(new / "Database" / "warehouse.db")
            if not verify_db(new / "Database" / "warehouse.db"):
                raise OSError(tr("tx_err_damaged"))
            for sub in ("Photos", "Trash", "Backup", "Export"):
                src = config.DATA_DIR / sub
                if src.is_dir():
                    shutil.copytree(src, new / sub, dirs_exist_ok=True)
            if config.SETTINGS_PATH.exists():
                shutil.copy2(config.SETTINGS_PATH, new / "settings.json")
            config.LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
            config.LOCATION_FILE.write_text(str(new), encoding="utf-8")
        except OSError as e:
            return {"ok": False, "title": tr("loc_move_title"), "error": tr("loc_move_fail", e)}
        self._moved_to = new
        return {"ok": True, "title": tr("loc_move_title"), "message": tr("loc_moved", new, old), "restart": True}

    @safe
    def suggestions(self):
        """Values already used in the warehouse, most common first - feeds the type-ahead lists of the item form."""
        out = {}
        with db() as con:
            for col in ("name", "category", "engine_application", "supplier"):
                out[col] = [r[0] for r in con.execute(
                    f"SELECT {col} FROM items WHERE {col} IS NOT NULL AND TRIM({col})<>'' "
                    f"GROUP BY {col} COLLATE NOCASE ORDER BY COUNT(*) DESC, {col} LIMIT 300")]
        return {"ok": True, "lists": out}

    # ------------------------------------------------------------------ about, feedback, support
    @safe
    def about_info(self):
        return {"ok": True, "version": __version__, "author": about.AUTHOR_NAME, "email": about.CONTACT_EMAIL,
                "github": about.GITHUB_URL, "donate": about.DONATE,
                "kinds": [{"value": k, "label": tr("fb_kind_" + k)} for k in ("idea", "bug", "thanks", "other")]}

    @safe
    def open_link(self, key):
        url = about.LINKS.get(key)
        if not url:
            return {"ok": False, "error": tr("hx_err_gone")}
        if self._window is None:
            return {"ok": True, "url": url, "open_in_js": True}
        webbrowser.open(url)
        return {"ok": True}

    @safe
    def feedback_send(self, kind, message, contact="", include_info=True, via="mail"):
        """Open the user's mail program (or Gmail on the web) with the message ready to send to the author.

        The app has no mail server and stores no password: the message goes out from the user's own mail account."""
        message = (message or "").strip()
        if len(message) < 5:
            return {"ok": False, "error": tr("fb_empty"), "title": tr("fb_title")}
        subject, body = about.compose(tr("fb_kind_" + kind) if ("fb_kind_" + kind) in TR else kind, message, contact,
                                      bool(include_info), current_lang())
        url = about.gmail_url(subject, body) if via == "gmail" else about.mailto_url(subject, body)
        if len(url) > (about.GMAIL_LIMIT if via == "gmail" else about.MAILTO_LIMIT):
            return {"ok": False, "title": tr("fb_title"), "error": tr("fb_too_long"), "copy": f"{subject}\n\n{body}"}
        if self._window is None:
            return {"ok": True, "url": url, "open_in_js": True, "copy": f"{subject}\n\n{body}"}
        webbrowser.open(url)
        return {"ok": True, "message": tr("fb_opened", about.CONTACT_EMAIL), "copy": f"{subject}\n\n{body}"}

    # ------------------------------------------------------------------ bulk translation
    @safe
    def bulk_translate_prepare(self):
        with db() as con:
            n = con.execute("SELECT COUNT(*) FROM items WHERE is_active=1 AND (name_ar IS NULL OR name_ar='')").fetchone()[0]
        if not n:
            return {"ok": True, "count": 0, "message": tr("bt_nothing")}
        return {"ok": True, "count": n, "title": tr("tr_title"), "message": tr("bt_confirm", n)}

    @safe
    def bulk_translate_start(self):
        if self._bt and not self._bt.get("finished"):
            return {"ok": True}
        with db() as con:
            rows = con.execute("SELECT id,name FROM items WHERE is_active=1 AND (name_ar IS NULL OR name_ar='')").fetchall()
        self._bt = {"rows": [(r["id"], r["name"]) for r in rows], "out": [], "fail": 0, "streak": 0, "done": 0,
                    "finished": False}
        threading.Thread(target=self._bt_worker, args=(self._bt,), daemon=True).start()
        return {"ok": True}

    @staticmethod
    def _bt_worker(st):
        for iid, name in st["rows"]:
            try:
                st["out"].append((iid, translate_online(name, "ar")))
                st["streak"] = 0
            except Exception:                                    # noqa: BLE001
                st["fail"] += 1
                st["streak"] += 1
                if st["streak"] >= 3:                            # probably offline
                    break
            st["done"] += 1
            time.sleep(0.15)
        st["finished"] = True

    @safe
    def bulk_translate_status(self):
        st = self._bt
        if not st:
            return {"ok": True, "idle": True}
        if not st["finished"]:
            return {"ok": True, "finished": False, "message": tr("bt_progress", st["done"], len(st["rows"]))}
        if st.get("saved") is None:
            if st["out"]:
                with db() as con:
                    for i, t in st["out"]:
                        if not t:
                            continue
                        old = history.snapshot(con, i)
                        con.execute("UPDATE items SET name_ar=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (t, i))
                        history.log(con, "update", i, history._label(old), old, history.snapshot(con, i))
            st["saved"] = True
        if st["streak"] >= 3 and not st["out"]:
            return {"ok": True, "finished": True, "error": tr("bt_offline"), "title": tr("tr_title")}
        return {"ok": True, "finished": True, "title": tr("tr_title"),
                "message": tr("bt_done", len(st["out"]), st["fail"])}

    # ------------------------------------------------------------------ updates
    def _can_install(self):
        """In-app install: only in the installed desktop app (not --browser, not from source, not a Store package)."""
        return self._window is not None and updater.can_self_update()

    @safe
    def check_updates(self, manual=False):
        title = tr("upd_title")
        if updater.is_store_package():                           # the Microsoft Store updates this install
            return {"ok": True, "status": "store", "title": title, "message": tr("upd_store")} if manual \
                else {"ok": True, "status": "skip"}
        if not manual and not load_settings().get("auto_update", True):
            return {"ok": True, "status": "skip"}
        res = updater.check()
        if res["status"] == "new":
            rel = res["release"]
            self._release = rel
            can = self._can_install() and bool(rel["download"])
            return {"ok": True, "status": "new", "title": title, "url": rel["download"] or rel["page"],
                    "can_install": can, "version": rel["version"],
                    "message": tr("upd_new_body", rel["version"], __version__, rel["notes"] or ""),
                    "toast": tr("upd_status", rel["version"])}
        if not manual:
            return {"ok": True, "status": "skip"}
        if res["status"] == "current":
            return {"ok": True, "status": "current", "title": title, "message": tr("upd_none", __version__)}
        if res["status"] == "disabled":
            return {"ok": True, "status": "disabled", "title": title, "message": tr("upd_disabled")}
        return {"ok": False, "error": tr("upd_fail", res["error"]), "title": title}

    @safe
    def update_start(self):
        """Begin downloading the installer found by the last check (runs in the background)."""
        rel = self._release
        if not rel or not rel.get("download") or not self._can_install():
            return {"ok": False, "error": tr("upd_dl_fail", "no installer available")}
        if self._dl and not self._dl["finished"]:
            return {"ok": True}
        updater.clean_update_dir()
        self._dl = {"done": 0, "total": rel.get("size") or 0, "finished": False, "error": "", "cancel": False,
                    "path": "", "version": rel["version"]}
        threading.Thread(target=self._dl_worker, args=(self._dl, rel), daemon=True).start()
        return {"ok": True}

    @staticmethod
    def _dl_worker(st, rel):
        dest = updater.update_dir() / f"PersonalWarehouse-Setup-{rel['version']}.exe"

        def progress(done, total):
            st["done"], st["total"] = done, total
        try:
            updater.download(rel["download"], dest, rel.get("sha256", ""), rel.get("size", 0),
                             progress=progress, cancelled=lambda: st["cancel"])
            st["path"] = str(dest)
        except InterruptedError:
            st["error"] = "cancelled"
        except Exception as e:                                   # noqa: BLE001 - shown to the user
            st["error"] = str(e) or type(e).__name__
        st["finished"] = True

    @safe
    def update_status(self):
        st = self._dl
        if not st:
            return {"ok": True, "idle": True}
        mb = 1024 * 1024
        pct = int(st["done"] * 100 / st["total"]) if st["total"] else 0
        msg = (tr("upd_dl_progress", f"{st['done'] / mb:.1f}", f"{st['total'] / mb:.1f}") if st["total"]
               else tr("upd_dl_progress_unknown", f"{st['done'] / mb:.1f}"))
        err = "" if st["error"] == "cancelled" else st["error"]
        return {"ok": True, "percent": min(pct, 100), "message": msg, "finished": st["finished"],
                "error": tr("upd_dl_fail", err) if err else "", "cancelled": st["error"] == "cancelled"}

    @safe
    def update_cancel(self):
        if self._dl and not self._dl["finished"]:
            self._dl["cancel"] = True
        return {"ok": True}

    @safe
    def update_install(self):
        """Run the verified installer silently and close the app so it can replace the files."""
        st = self._dl
        if not (st and st["finished"] and not st["error"] and st["path"]) or not self._can_install():
            return {"ok": False, "error": tr("upd_dl_fail", "installer not ready")}
        self._finish()                                           # data is backed up before anything is replaced
        try:
            updater.launch_installer(st["path"])
        except Exception:
            self._closer = Closer()                              # the app stays open: closing later must save again
            if self._notifier is not None:
                self._notifier.pause(False)
            raise
        threading.Timer(0.8, self._window.destroy).start()       # let this reply reach the page first
        return {"ok": True, "message": tr("upd_installing")}

    @safe
    def open_url(self, url):
        if isinstance(url, str) and url.startswith("https://"):
            webbrowser.open(url)
        return {"ok": True}

    def _finish(self):
        """Local backup and cloud copy. Every way out comes through here; only the first call does the work."""
        if self._notifier is not None:
            self._notifier.pause()
        self._closer.run()
        if self._moved_to:                                       # settings.json was copied before this result existed
            try:
                shutil.copy2(config.SETTINGS_PATH, self._moved_to / "settings.json")
            except OSError:
                pass
            self._moved_to = None

    @safe
    def quit(self):
        self._finish()
        if self._window is not None:
            self._window.destroy()
        return {"ok": True}
