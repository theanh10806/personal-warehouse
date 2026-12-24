"""Choices that belong to the warehouse itself (currency, map of places).

They live in the ``meta`` table of the database, not in settings.json, so every kind of copy (restore point, .pwbak
package, cloud copy) carries them with the items they describe.
"""
import json

from personal_warehouse import config

# code: (sign, sign goes after the amount, decimals, thousands mark, decimal mark)
CURRENCIES = {
    "VND": ("₫", True, 0, ".", ","), "USD": ("$", False, 2, ",", "."), "EUR": ("€", True, 2, ".", ","),
    "GBP": ("£", False, 2, ",", "."), "JPY": ("¥", False, 0, ",", "."), "CNY": ("CN¥", False, 2, ",", "."),
    "KRW": ("₩", False, 0, ",", "."), "THB": ("฿", False, 2, ",", "."), "SGD": ("S$", False, 2, ",", "."),
    "SAR": ("SAR", True, 2, ",", "."), "AED": ("AED", True, 2, ",", "."), "EGP": ("EGP", True, 2, ",", ".")}


def get(con, key, default=None):
    r = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    try:
        return json.loads(r[0]) if r else default
    except ValueError:
        return default


def put(con, key, value):
    con.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)))


def load(con, old_version):
    """Read the choices of the database that was just opened. Called by ``init_db``, so also after every restore.

    A warehouse made before currencies existed showed ``$``: it stays in USD until the user changes it. A new, empty
    warehouse follows the language (VND for Vietnamese, else USD) until its first item fixes the choice.
    """
    code = get(con, "currency")
    if code not in CURRENCIES and (0 < old_version < 5 or con.execute("SELECT 1 FROM items LIMIT 1").fetchone()):
        code = "USD"
        put(con, "currency", code)
    config.CURRENCY = code if code in CURRENCIES else ""


def currency():
    if config.CURRENCY in CURRENCIES:
        return config.CURRENCY
    from personal_warehouse.i18n.core import current
    return "VND" if current() == "vi" else "USD"


def fix_currency(con):
    """The first item is being saved: from now on the language no longer changes the currency."""
    if not config.CURRENCY:
        code = currency()
        put(con, "currency", code)
        config.CURRENCY = code


def set_currency(code):
    """Change the sign and the decimals that amounts are shown with. No stored number is touched."""
    from personal_warehouse.core.database import db
    if code not in CURRENCIES:
        raise ValueError(code)
    with db() as con:
        put(con, "currency", code)
    config.CURRENCY = code


def half_up(value, places):
    """12.5 -> 13 when there are no decimals (Python's own round would give 12)."""
    return float(int(value + 0.5 + 1e-9)) if places == 0 and value >= 0 else round(value, places)


def decimals():
    return CURRENCIES[currency()][2]


def price_round(value, old=None):
    """A typed price as it is stored: whole numbers for currencies without decimals, else two decimals.

    ``old`` is the price already stored; saving a form without touching the price must not change it.
    """
    if old is not None and abs(value - old) < 1e-9:
        return old
    return half_up(value, decimals())


def excel_format():
    sign, after, places, _, _ = CURRENCIES[currency()]
    number = "#,##0" + ("." + "0" * places if places else "")
    return f'{number} "{sign}"' if after else f'"{sign}"{number}'
