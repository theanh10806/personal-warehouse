"""Bring items in from an Excel or CSV file.

``read_table`` opens the file, ``analyse`` decides for every row whether it is new, a duplicate or wrong, and ``apply``
writes the new ones in one step. Nothing is written before ``apply``, and the whole import is one entry in the change
history that can be undone.
"""
import csv
from datetime import datetime
import io
import math
import re
import unicodedata
import zipfile

from personal_warehouse import config
from personal_warehouse.config import CONDITIONS, UNITS
from personal_warehouse.core import history, options, places
from personal_warehouse.core.database import db, record_movement, verified_backup
from personal_warehouse.core.formatting import form_number, num
from personal_warehouse.i18n import TR, tr

MAX_BYTES, MAX_ROWS, MAX_COLS, MAX_UNPACKED = 25_000_000, 20_000, 100, 400_000_000

# field: the text that names it in the app (all three languages are accepted as a title)
FIELDS = {"name": "f_name", "code": "h_code", "barcode": "f_barcode", "name_ar": "f_name_ar", "category": "f_category",
          "description": "f_description", "engine_application": "f_engine", "location": "h_location", "section": "f_section",
          "part": "f_part", "condition": "f_condition", "quantity": "f_qty", "unit": "f_unit", "min_stock": "f_min",
          "purchase_price": "f_buy", "selling_price": "f_sell", "supplier": "f_supplier", "notes": "f_notes", "status": "x_status"}
_OWN_COLUMNS = ("h_code", "f_name", "f_name_ar", "f_category", "f_description", "f_engine", "f_barcode", "h_location", "f_condition",
                "f_qty", "f_unit", "f_min", "f_buy", "f_sell", "x_profit", "x_stockval", "f_supplier", "f_notes", "x_photo",
                "sc_added", "x_status")
_UNITS = {"pcs": "cai|chiec|con|qua|vien|cay|tam|to|cuon|pc|piece|pieces|ea|each", "sets": "bo|set", "boxes": "hop|thung|box|carton|ctn",
          "kg": "kilogam|ky|kilo|kgs", "L": "lit|liter|litre|liters|litres", "m": "met|mets|meter|metre|meters|metres",
          "pairs": "doi|cap|pair", "other": "khac"}
_CONDITIONS = {"New": "moi|hang moi", "Used": "da dung|cu|hang cu|da qua su dung|second hand", "Damaged": "hong|hu|bi hong|broken",
               "Refurbished": "tan trang|da tan trang"}


class ImportProblem(Exception):
    """The file as a whole cannot be used. The text is for the user."""


def fold(text):
    """Lower case, no accents, single spaces."""
    text = unicodedata.normalize("NFD", str(text).lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^\w]+", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def _title(text):
    return fold(str(text).split(" (")[0])


# Other titles people use, without accents.
_ALIASES = {
    "name": "ten|ten san pham|ten sp|ten hang hoa|ten vat tu|ten mat hang|san pham|mat hang|hang hoa|name|product|product name|item|item name|title",
    "code": "ma|ma hang|ma san pham|ma sp|ma vat tu|ma hang hoa|code|item code|product code|item id|id",
    "barcode": "ma vach|barcode|bar code|ean|upc|gtin|sku|ma sku",
    "category": "nhom|nhom hang|loai|loai hang|phan loai|danh muc|group|type|category",
    "description": "mo ta|dien giai|quy cach|description|details|specification",
    "engine_application": "dong co|ung dung|engine|application",
    "location": "vi tri|vi tri kho|vi tri de|noi de|ke|ke hang|location|place|bin|shelf|storage location",
    "section": "khu|khu vuc|day|section|zone|area|aisle", "part": "ngan|o|tang|part|slot",
    "condition": "tinh trang|chat luong|condition|state",
    "quantity": "so luong|sl|ton|ton kho|so luong ton|sl ton|ton dau|so luong dau|quantity|qty|stock|on hand|in stock|opening stock",
    "unit": "don vi|dvt|don vi tinh|unit|units|uom",
    "min_stock": "ton toi thieu|toi thieu|dinh muc|muc toi thieu|min|min stock|minimum|minimum stock|reorder level",
    "purchase_price": "gia nhap|gia von|gia mua|don gia nhap|cost|cost price|buy|buy price|purchase price|unit cost",
    "selling_price": "gia ban|gia ban le|don gia ban|gia le|gia|don gia|price|sell|sell price|selling price|retail price|unit price|sale price",
    "supplier": "nha cung cap|ncc|nha phan phoi|supplier|vendor", "notes": "ghi chu|note|notes|remark|remarks|comment",
}


# ------------------------------------------------------------------ reading the file
def _decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    if data[:200].count(0) > len(data[:200]) // 4:                 # UTF-16 without its mark
        return data.decode("utf-16-le" if data[1:2] == b"\0" else "utf-16-be")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1258", errors="replace")              # "CSV" saved by a Vietnamese Excel


def _csv_rows(data):
    try:
        text = unicodedata.normalize("NFC", _decode(data)).replace("\0", "")
    except UnicodeDecodeError:
        raise ImportProblem(tr("im_err_read")) from None
    first = text.split("\n", 1)[0].strip().lower()
    seps = ";,\t|"
    if first.startswith("sep=") and first[4:5]:                       # Excel's own hint line
        seps, text = first[4], text.partition("\n")[2]
    limit = csv.field_size_limit(1_000_000)
    try:                                                             # the mark that makes the best table of the first rows
        def score(sep):
            head = [r for r, _ in zip(csv.reader(io.StringIO(text, newline=""), delimiter=sep), range(15))]
            return max((len(guess(r)) for r in head), default=0), max((len(r) for r in head), default=0)
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=max(seps, key=score)))
    except csv.Error:
        raise ImportProblem(tr("im_err_read")) from None
    finally:
        csv.field_size_limit(limit)


def _xlsx_rows(data):
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ImportProblem(tr("im_err_openpyxl")) from None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise ImportProblem(tr("im_err_big", MAX_ROWS))
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            for sheet in book.worksheets:                            # the first sheet that holds anything
                rows = []
                for row in sheet.iter_rows(max_col=MAX_COLS, values_only=True):
                    rows.append(list(row))
                    if len(rows) > MAX_ROWS + 50:
                        raise ImportProblem(tr("im_err_big", MAX_ROWS))
                if any(_cell(v) for r in rows for v in r):
                    return rows
            return []
        finally:
            book.close()
    except ImportProblem:
        raise
    except Exception:                                                # noqa: BLE001 - damaged or not an Excel file
        raise ImportProblem(tr("im_err_read")) from None


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))                                           # 8931234567890.0 in a barcode column
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    return "".join(c if c.isprintable() or c in "\n\t" else " " for c in unicodedata.normalize("NFC", str(v))).strip()


def guess(row):
    """{field: column} for a row of titles."""
    known = {a: f for f, names in _ALIASES.items() for a in names.split("|")}
    known.update((_title(v), f) for f, key in reversed(FIELDS.items()) for v in TR[key].values())   # first field wins
    out = {}
    for i, v in enumerate(row):
        field = known.get(_title(_cell(v)))
        if field and field not in out:
            out[field] = i
    return out


def read_table(name, data):
    """{"titles", "rows": [(line number, cells)], "mapping", "own"}; raises ImportProblem."""
    if len(data) > MAX_BYTES:
        raise ImportProblem(tr("im_err_big", MAX_ROWS))
    ext = str(name).lower().rpartition(".")[2]
    if data[:4] == b"PK\x03\x04":
        rows = _xlsx_rows(data)
    elif data[:4] == b"\xd0\xcf\x11\xe0" or ext == "xls":
        raise ImportProblem(tr("im_err_xls"))
    elif ext in ("csv", "txt", "tsv"):
        rows = _csv_rows(data)
    else:
        raise ImportProblem(tr("im_err_type"))
    best, mapping = 0, {}
    for i, row in enumerate(rows[:15]):                              # a title or a date may stand above the table
        m = guess(row)
        if len(m) > len(mapping):
            best, mapping = i, m
    if not rows:
        raise ImportProblem(tr("im_err_empty"))
    titles = [_cell(v) for v in rows[best][:MAX_COLS]]
    while titles and not titles[-1]:
        titles.pop()
    body = [(best + 2 + n, row[:MAX_COLS]) for n, row in enumerate(rows[best + 1:]) if any(_cell(v) for v in row)]
    if not body:
        raise ImportProblem(tr("im_err_empty"))
    if len(body) > MAX_ROWS:
        raise ImportProblem(tr("im_err_big", MAX_ROWS))
    own = _is_own(titles)
    if own:                                                          # in Arabic two of its columns have the same title
        mapping = {f: _OWN_COLUMNS.index(k) for f, k in FIELDS.items() if k in _OWN_COLUMNS}
    return {"name": str(name), "titles": titles, "rows": body, "mapping": mapping, "own": own}


def _is_own(titles):
    """True for a file this app exported: its CSV writes numbers with a dot, so 1.125 there is never 1125."""
    seen = [_title(v) for v in titles]
    return any(seen == [_title(TR[k][lang]) for k in _OWN_COLUMNS] for lang in ("vi", "en", "ar"))


# ------------------------------------------------------------------ checking the rows
def _choice(text, table, keys, prefix):
    """The stored value for a unit / condition written in any language, or None."""
    want = fold(text) or str(text).strip()
    for key in keys:
        if want in {fold(v) or v for v in TR[prefix + key].values()} | {fold(key)} | set(table[key].split("|")):
            return key
    return None


def _number(raw, label, price, dots, style):
    """One number cell. Real numbers of an Excel cell are taken as they are; text follows the same rules as the forms."""
    if raw is None or raw == "":
        return 0.0
    if isinstance(raw, bool) or isinstance(raw, datetime):
        raise ValueError(tr("num_must", label))
    if isinstance(raw, (int, float)):
        if not math.isfinite(raw):
            raise ValueError(tr("num_must", label))
        if raw < 0:
            raise ValueError(tr("num_nonneg", label))
        return float(raw)
    text = _cell(raw)
    if price:                                                        # 15.000đ, $12.50, 15,000 VND
        text = re.sub(r"(?i)vnđ|vnd|usd|eur|đồng|[₫đ$€£¥฿₩]", "", text)
    if dots and re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    if not price and style and re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", text):
        return float(re.sub(r"[.,]", "" if style == "group" else ".", text))
    return num(text, label, price=price)


def analyse(table, mapping=None, choices=None):
    """Decide what would happen to every row. Reads the database, changes nothing.

    choices: ``place`` (code used when a row has none), ``strange_place`` ("error" / "default"), ``duplicates``
    ("skip" / "create"), ``quantity_style`` ("" / "group" / "decimal").
    """
    mapping = {f: int(c) for f, c in (table["mapping"] if mapping is None else mapping).items()
               if f in FIELDS and str(c).isdigit() and int(c) < MAX_COLS}
    choices = choices or {}
    home = places.find(choices.get("place") or "") or places.find(places.codes()[0])
    style = choices.get("quantity_style") if choices.get("quantity_style") in ("group", "decimal") else ""
    label = {f: tr(k).split(" (")[0].rstrip(" *") for f, k in FIELDS.items()}
    with db() as con:
        have = con.execute("SELECT item_code,barcode,name,section,part,is_active FROM items").fetchall()
    codes = {}
    for r in have:
        for v in (r["item_code"], r["barcode"]):
            if v:
                codes[v.casefold()] = r["item_code"]
    names = {(r["name"].casefold(), r["section"], r["part"]): r["item_code"] for r in have if r["is_active"]}
    file_codes, file_names, out, unclear = {}, {}, [], 0
    if "name" not in mapping:
        return {"rows": [], "counts": {"new": 0, "duplicate": 0, "error": 0}, "need_name": True, "unclear": 0, "mapping": mapping}
    for line, cells in table["rows"]:
        get = lambda f: cells[mapping[f]] if f in mapping and mapping[f] < len(cells) else None      # noqa: B023
        text = lambda f: _cell(get(f))                                                              # noqa: B023
        errors, notes, item = [], [], {}
        name = " ".join(text("name").split())
        if not name:
            errors.append(tr("im_row_name"))
        for f in ("quantity", "min_stock", "purchase_price", "selling_price"):
            price = f.endswith("_price")
            try:
                v = _number(get(f), label[f], price, table["own"], style)
                item[f] = options.price_round(v) if price and not table["own"] else v
            except ValueError as e:
                item[f] = 0.0
                errors.append(str(e))
                if not price and re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", text(f)):
                    unclear += 1
        where, typed = home, ""
        if text("location"):
            typed = text("location")
            where = places.find(typed)
        elif text("section") or text("part"):
            typed = f'{text("section")} {text("part")}'.strip()
            where = places.find_pair(text("section"), text("part")) or places.find(typed)
        if where is None:
            if choices.get("strange_place") == "default":
                where = home
                notes.append(tr("im_row_place_moved", typed, places.make_location(*home)))
            else:
                errors.append(tr("im_row_place", typed))
                where = home
                typed = ""
        else:
            typed = ""
        unit, condition = "pcs", "New"
        if text("unit"):
            unit = _choice(text("unit"), _UNITS, UNITS, "unit_")
            if not unit:
                unit = "other"
                notes.append(tr("im_row_unit", text("unit")))
        if text("condition"):
            condition = _choice(text("condition"), _CONDITIONS, CONDITIONS, "cond_")
            if not condition:
                condition = "New"
                notes.append(tr("im_row_condition", text("condition")))
        code, barcode = text("code"), text("barcode")
        ours = bool(re.fullmatch(r"(?i)WH-\d{5,}", code))
        if code and not ours and not barcode:                        # the shop's own code: keep it so scanning finds the item
            barcode, code = code, ""
        extra = [text("notes")]
        if typed:
            extra.append(tr("im_note_place", typed))
        if unit == "other" and text("unit") and fold(text("unit")) not in ("khac", "other", fold(TR["unit_other"]["ar"])):
            extra.append(tr("im_note_unit", text("unit")))
        item.update(name=name, name_ar=text("name_ar") or None, category=text("category"), description=text("description"),
                    engine_application=text("engine_application"), barcode=barcode or None, section=where[0], part=where[1],
                    condition=condition, unit=unit, supplier=text("supplier"), notes="\n".join(x for x in extra if x),
                    is_active=0 if text("status") and fold(text("status")) in {fold(v) for v in TR["x_archived"].values()} else 1)
        status, twin = "new", ""
        keys = [v.casefold() for v in (code if ours else "", barcode) if v]
        place_key = (name.casefold(), *where)
        if errors:
            status = "error"
        elif any(k in codes for k in keys):
            status, twin = "duplicate", tr("im_row_dup_code", next(codes[k] for k in keys if k in codes))
        elif any(k in file_codes for k in keys):
            status, twin = "duplicate", tr("im_row_dup_line", next(file_codes[k] for k in keys if k in file_codes))
        elif choices.get("duplicates") != "create" and place_key in names:
            status, twin = "duplicate", tr("im_row_dup_name", names[place_key])
        elif choices.get("duplicates") != "create" and place_key in file_names:
            status, twin = "duplicate", tr("im_row_dup_line", file_names[place_key])
        if status == "new":
            file_codes.update((k, line) for k in keys)
            file_names[place_key] = line
            if item["selling_price"] and item["selling_price"] < item["purchase_price"]:
                notes.append(tr("im_row_below"))
        out.append({"line": line, "status": status, "item": item, "messages": errors + ([twin] if twin else []) + notes})
    counts = {k: sum(r["status"] == k for r in out) for k in ("new", "duplicate", "error")}
    return {"rows": out, "counts": counts, "need_name": False, "unclear": unclear, "mapping": mapping}


# ------------------------------------------------------------------ writing
_COLUMNS = ("name", "name_ar", "category", "description", "engine_application", "barcode", "section", "part", "condition", "unit",
            "purchase_price", "selling_price", "min_stock", "supplier", "notes", "quantity", "is_active")


def apply(table, mapping=None, choices=None):
    """Write the new rows. All of them or none: a problem half-way leaves the warehouse as it was. Returns how many."""
    items = [r["item"] for r in analyse(table, mapping, choices)["rows"] if r["status"] == "new"]
    if not items:
        raise ImportProblem(tr("im_nothing"))
    if not verified_backup(config.BACKUP_DIR / f"before_import_{datetime.now():%Y%m%d_%H%M%S_%f}.db"):
        raise ImportProblem(tr("backup_fail"))
    today = datetime.now().strftime("%Y-%m-%d")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        ids = []
        for it in items:
            iid = con.execute(f"INSERT INTO items({','.join(_COLUMNS)},date_added) VALUES({','.join('?' * len(_COLUMNS))},?)",
                              [it[c] for c in _COLUMNS] + [today]).lastrowid
            con.execute("UPDATE items SET item_code=? WHERE id=?", (f"WH-{iid:05d}", iid))
            if it["quantity"] > 0:
                record_movement(con, iid, "Opening stock", it["quantity"], f'Import: {table["name"]}'[:200],
                                it["purchase_price"], 0, it["quantity"])
            ids.append(iid)
        options.fix_currency(con)
        history.log(con, "import", None, table["name"][:120], None, {"items": [history.snapshot(con, i) for i in ids]})
    return len(ids)


# ------------------------------------------------------------------ sample file
def sample_rows():
    """Titles and two example rows, in the language of the app."""
    fields = ("name", "barcode", "category", "description", "location", "condition", "quantity", "unit", "min_stock",
              "purchase_price", "selling_price", "supplier", "notes")
    places_ = places.codes()
    price = (15000, 20000, 250000, 320000) if options.decimals() == 0 else (15.5, 20, 250, 320.75)
    rows = [[tr("im_sample_1"), "8930000000017", "", "", places_[0], tr("cond_New"), 10, tr("unit_pcs"), 2, price[0], price[1], "", ""],
            [tr("im_sample_2"), "", "", "", places_[min(1, len(places_) - 1)], tr("cond_Used"), 1.5, tr("unit_kg"), 0, price[2], price[3], "", ""]]
    return [tr(FIELDS[f]).split(" (")[0].rstrip(" *") for f in fields], rows


def has_excel():
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        return False
    return True


def write_sample(path):
    titles, rows = sample_rows()
    if str(path).lower().endswith(".csv"):
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(titles)
            w.writerows([[form_number(v) if isinstance(v, float) else v for v in r] for r in rows])
        return
    from openpyxl import Workbook
    from openpyxl.styles import Font
    book = Workbook()
    sheet = book.active
    sheet.append(titles)
    for r in rows:
        sheet.append(r)
    for i, c in enumerate(sheet[1]):
        c.font = Font(bold=True)
        sheet.column_dimensions[c.column_letter].width = max(12, len(titles[i]) + 4)
    book.save(path)
