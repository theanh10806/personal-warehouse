"""Small formatting / parsing helpers shared by the whole app."""

import re

from personal_warehouse import config
from personal_warehouse.core import options
from personal_warehouse.core.places import make_location, parse_location  # noqa: F401  (used by every page)
from personal_warehouse.i18n import current_lang, tr


def money(v):
    """An amount in the currency of this warehouse: ``1.500.000 ₫``, ``$1,234.50``."""
    sign, after, places, group, point = options.CURRENCIES[options.currency()]
    try:
        v = float(v)
        v = options.half_up(v, places) if v >= 0 else -options.half_up(-v, places)
    except (TypeError, ValueError):
        v = 0.0
    text = f"{abs(v):,.{places}f}".replace(",", "\0").replace(".", point).replace("\0", group)
    return ("-" if v < 0 else "") + (f"{text}\u00a0{sign}" if after else sign + ("\u00a0" if sign.isalpha() else "") + text)


def qty_fmt(v):
    """A quantity, with the marks of the currency, so that 1.500 pieces and 15.000 ₫ on one screen read the same way."""
    group, point = options.CURRENCIES[options.currency()][3:]
    return f"{float(v or 0):,.3f}".rstrip("0").rstrip(".").replace(",", "\0").replace(".", point).replace("\0", group)


_DIGITS = {ord(c): str(i % 10) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")}      # Arabic and Persian digits
_DIGITS.update({ord("٫"): ".", ord("٬"): ","})
_GROUPED = re.compile(r"\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*")                    # 15.000   1,500,000


def num(text, field, price=False):
    """Read a number typed by a person. Dot and comma are both accepted, as Vietnamese and English use them.

    * Two different marks: the last one is the decimal mark (``12.500,50`` and ``12,500.50`` are 12500.5).
    * The same mark twice or more groups thousands (``1.500.000``).
    * One mark that is not followed by exactly three digits is a decimal mark (``1,5`` and ``1.5``).
    * One mark followed by exactly three digits (``15.000``) can be read two ways. Prices have at most two decimals,
      so there it always groups thousands. A quantity can be 1500 pieces or 1.5 kg, so the user is asked to retype it.

    Anything else raises ``ValueError`` with a text for the user; a value is never guessed.
    """
    s = "".join(str(text or "").split()).translate(_DIGITS)
    if not s:
        return 0.0
    if s.startswith("-"):
        raise ValueError(tr("num_nonneg", field))
    bad = ValueError(tr("num_must", field))
    if not re.fullmatch(r"[0-9.,]*[0-9][0-9.,]*", s):
        raise bad
    marks = re.findall(r"[.,]", s)
    if len(set(marks)) == 2:                                 # 12.500,50: groups first, then one decimal mark
        head, _, tail = s.rpartition(marks[-1])
        if not _GROUPED.fullmatch(head) or head.startswith("0") or not tail:
            raise bad
        s = re.sub(r"[.,]", "", head) + "." + tail
    elif len(marks) > 1:                                     # 1.500.000
        if not _GROUPED.fullmatch(s) or s.startswith("0"):
            raise bad
        s = re.sub(r"[.,]", "", s)
    elif marks:
        head, tail = re.split(r"[.,]", s)
        whole = head.lstrip("0")
        if len(tail) == 3 and whole and (price or len(head) <= 3):
            if not price or len(head) > 3:                   # 1.500 pieces? 1.5 kg?  1500.000: one group too many?
                big, small = float(head + tail), float(f"{head}.{tail}")
                raise ValueError(tr("num_ambiguous", field, s, read_back(big), read_back(small),
                                    form_number(big), form_number(small)))
            s = head + tail
        else:
            s = f"{head or 0}.{tail or 0}"
    v = float(s)
    if v == float("inf"):
        raise bad
    return v


def form_number(v):
    """Text for an edit box. ``num`` always reads it back as the same value (``1500``, ``1.5``, ``1.2340``)."""
    s = f"{float(v or 0):.6f}".rstrip("0").rstrip(".")
    head, _, tail = s.partition(".")
    return s + "0" if len(tail) == 3 and len(head) <= 3 and head != "0" else s


def price_text(v):
    """A stored price as text for a price box."""
    return f"{v:.2f}" if options.decimals() else form_number(v)


def read_back(v):
    """How a typed number was understood. Spaces group the thousands, so no mark in it can be read two ways."""
    head, dot, tail = form_number(v).partition(".")
    return f"{int(head):,}".replace(",", "\u00a0") + dot + tail


def photo_file(stored):
    return (config.PHOTO_DIR / stored) if stored else None


def item_name(r):
    """Name shown in lists: the Arabic name when the UI is Arabic and one exists."""
    try:
        if current_lang() == "ar" and r["name_ar"]:
            return r["name_ar"]
    except (IndexError, KeyError):
        pass
    return r["name"]
