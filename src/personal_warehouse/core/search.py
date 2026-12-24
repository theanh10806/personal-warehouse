"""Finding items by typed words, the way Vietnamese is typed.

* Capital and small letters are the same, with or without accents: ``đèn`` and ``ĐÈN`` find "Đèn pha".
* A letter typed without its mark matches every form: ``den`` finds "Đèn". A mark that *is* typed must be there, so
  ``đèn`` does not bring up "đến". When no item has the typed marks, the marks are ignored, so nothing is hidden just
  because it was saved without accents.
* ``%`` and ``_`` are ordinary characters. Every word must appear somewhere in the item, in any order.
"""
from functools import lru_cache
import re
import unicodedata

_STROKE = "\u0335"                                           # đ does not decompose in Unicode: treat it as d + stroke
_OLD_TONE = {a + b: c + d for a, bs, c, ds in (("o", "àáảãạ", "òóỏõọ", "a"), ("o", "èéẻẽẹ", "òóỏõọ", "e"),
                                                ("u", "ỳýỷỹỵ", "ùúủũụ", "y")) for b, c, d in zip(bs, c, ds * 5)}
_TONE_PLACE = re.compile("(" + "|".join(_OLD_TONE) + r")(?!\w)")      # hoà / hòa, thuỷ / thủy: one spelling for both


@lru_cache(maxsize=4096)
def _split(char):
    """One character as (base letter, its marks); ('', '') for a loose mark."""
    if char == "đ":
        return "d", _STROKE
    parts = unicodedata.normalize("NFD", char)
    base = "".join(c for c in parts if not unicodedata.combining(c))
    return (base, "".join(c for c in parts if unicodedata.combining(c))) if len(base) < 2 else (char, "")


def _fold(text):
    """(text without marks, marks of each character): both have the same length."""
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFC", str(text)).lower())
    if text.isascii():
        return text, None
    text = _TONE_PLACE.sub(lambda m: _OLD_TONE[m.group()], text)
    pairs = [p for p in map(_split, text) if p[0]]
    return "".join(p[0] for p in pairs), [p[1] for p in pairs]


def _match(word, text):
    """0 = not found, 1 = found when marks are ignored, 2 = found with every typed mark."""
    (w, w_marks), (t, t_marks) = word, text
    at = t.find(w)
    if at < 0:
        return 0
    if not w_marks or not any(w_marks):
        return 2
    while at >= 0 and t_marks:
        if all(set(m) <= set(t_marks[at + i]) for i, m in enumerate(w_marks)):
            return 2
        at = t.find(w, at + 1)
    return 1


def search(rows, query, values):
    """The rows that hold every word of ``query``, in their order. ``values(row)`` gives the texts to look in."""
    words = [w for w in (_fold(w) for w in str(query or "").split()) if w[0]]
    if not words:
        return list(rows)
    exact, loose = [], []
    for row in rows:
        texts = [_fold(v) for v in values(row) if v not in (None, "")]
        score = 2
        for word in words:
            best = 0
            for text in texts:
                best = max(best, _match(word, text))
                if best == 2:
                    break
            score = min(score, best)
            if not score:
                break
        if score:
            loose.append(row)
            if score == 2:
                exact.append(row)
    return exact or loose


def item_texts(row):
    """Everything about an item that the search box looks in."""
    from personal_warehouse.config import SEARCH_COLS
    from personal_warehouse.core.places import make_location
    return [row[c] for c in SEARCH_COLS] + [f'{row["section"]}{row["part"]}', make_location(row["section"], row["part"])]
