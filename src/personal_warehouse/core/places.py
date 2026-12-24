"""The map of the warehouse: sections, each with its own list of parts. The user can change it.

``config.LAYOUT`` / ``SECTIONS`` / ``PARTS`` always describe the database that is open. They are changed in place, because
pages and the exporter import them by name.
"""
import re

from personal_warehouse import config
from personal_warehouse.core import options

MAX_SECTIONS, MAX_PARTS, SECTION_LEN, PART_LEN = 40, 200, 20, 12


def default():
    return [["ABC"[i], [str(p) for p in range(1, 9)]] for i in range(3)]


def activate(layout):
    config.LAYOUT.clear()
    config.LAYOUT.update((s, list(parts)) for s, parts in layout)
    config.SECTIONS[:] = list(config.LAYOUT)
    config.PARTS[:] = list(dict.fromkeys(p for parts in config.LAYOUT.values() for p in parts))


def load(con):
    try:
        activate(check(options.get(con, "layout") or default()))
    except (TypeError, ValueError):                          # a damaged entry must not keep the app from starting
        activate(default())


def make_location(section, part):
    """'A' + '1' -> 'A1'; longer names need a mark between them: 'Kệ sắt' + '2' -> 'Kệ sắt-2'."""
    section, part = str(section), str(part)
    joined = len(section) == 1 and section.isalpha() and part[:1].isdigit()
    return section + part if joined else f"{section}-{part}"


def parse_location(code):
    """The opposite of ``make_location``. A part never contains '-', so every code has one reading."""
    head, dash, tail = code.rpartition("-")
    return (head, tail) if dash else (code[:1], code[1:])


def exists(section, part):
    return part in config.LAYOUT.get(section, ())


def codes():
    return [make_location(s, p) for s, parts in config.LAYOUT.items() for p in parts]


def _plain(text):
    return re.sub(r"[\s\-_/.]+", "", str(text)).casefold()


def find(text):
    """(section, part) for a place typed by a person or found in a file ('a1', 'A-1', 'kệ sắt 2'), or None."""
    text = str(text or "").strip()
    pairs = [(s, p) for s, parts in config.LAYOUT.items() for p in parts]
    exact = [x for x in pairs if make_location(*x).casefold() == text.casefold()]
    found = exact or [x for x in pairs if _plain("".join(x)) == _plain(text)]
    return found[0] if len(found) == 1 else None


def find_pair(section, part):
    hits = [(s, p) for s, parts in config.LAYOUT.items() for p in parts
            if s.casefold() == str(section).strip().casefold() and p.casefold() == str(part).strip().casefold()]
    return hits[0] if hits else None


def check(layout):
    """A cleaned copy of ``[[section, [part, ...]], ...]``. Raises ValueError(key, name) for what the user must fix."""
    out, seen = [], set()
    for section, parts in layout:
        section = " ".join(str(section).split())
        if not section or len(section) > SECTION_LEN or not section.isprintable():
            raise ValueError("pl_err_section", section)
        if section.casefold() in seen:
            raise ValueError("pl_err_twice", section)
        seen.add(section.casefold())
        clean, used = [], set()
        for part in parts:
            part = " ".join(str(part).split())
            if not part or len(part) > PART_LEN or re.search("[-,;]", part) or not part.isprintable():
                raise ValueError("pl_err_part", f"{section}: {part}")
            if part.casefold() in used:
                raise ValueError("pl_err_twice", f"{section}: {part}")
            used.add(part.casefold())
            clean.append(part)
        if not clean:
            raise ValueError("pl_err_empty", section)
        if len(clean) > MAX_PARTS:
            raise ValueError("pl_err_many", section)
        out.append([section, clean])
    if not out:
        raise ValueError("pl_err_empty", "")
    if len(out) > MAX_SECTIONS:
        raise ValueError("pl_err_many", "")
    return out


_RANGE = re.compile(r"(.*?)(\d+)\s*-\s*(.*?)(\d+)")


def parse_parts(text):
    """'1-4, Trên' -> ['1', '2', '3', '4', 'Trên']. A range counts up between two numbers: '01-12', 'T1-T5'."""
    out = []
    for piece in re.split(r"[,;\n]", str(text or "")):
        piece = " ".join(piece.split())
        m = _RANGE.fullmatch(piece)
        if m and m[3] in ("", m[1]) and int(m[2]) <= int(m[4]) and len(m[4]) < 9:
            if int(m[4]) - int(m[2]) >= MAX_PARTS:
                raise ValueError("pl_err_many", piece)
            width = len(m[2]) if m[2][0] == "0" else 0
            out += [m[1] + str(n).zfill(width) for n in range(int(m[2]), int(m[4]) + 1)]
        elif piece:
            out.append(piece)
    return out


def parts_text(parts):
    """The opposite of ``parse_parts``: three or more numbers in a row become a range."""
    out, i = [], 0
    while i < len(parts):
        k = i
        while k + 1 < len(parts) and re.fullmatch("0|[1-9][0-9]{0,7}", parts[k]) and parts[k + 1] == str(int(parts[k]) + 1):
            k += 1
        if k - i >= 2:
            out.append(f"{parts[i]}-{parts[k]}")
        else:
            out += parts[i:k + 1]
        i = k + 1
    return ", ".join(out)


def plan(con, rows):
    """What a new map would do. ``rows`` holds ``{"old": name now or "", "name", "parts": text}`` in the new order.

    Items follow a section that got another name, and a part that was renamed in its own position. Nothing is deleted:
    items on a place that is gone keep it and are listed as outside the map (``stray``).
    """
    old = {s: list(p) for s, p in config.LAYOUT.items()}
    layout = check([[r.get("name", ""), parse_parts(r.get("parts"))] for r in rows])
    sections, parts, used = {}, {}, set()
    for r, (name, new) in zip(rows, layout):
        was = r.get("old") or ""
        if was not in old or was in used:
            continue
        used.add(was)
        if was != name:
            sections[was] = name
        parts.update({(was, a): b for a, b in zip(old[was], new) if a not in new and b not in old[was]})
    lookup = dict((s, set(p)) for s, p in layout)
    moved, stray = [], {}
    for it in con.execute("SELECT id,section,part FROM items ORDER BY section,LENGTH(part),part").fetchall():
        a = (it["section"], it["part"])
        b = (sections.get(a[0], a[0]), parts.get(a, a[1]))
        if a[0] in sections.values() and a[0] not in sections and a[0] not in used:
            raise ValueError("pl_err_taken", a[0])           # its items would mix with those of a renamed section
        if a != b:
            moved.append([it["id"], *a, *b])
        if a[1] in old.get(a[0], ()) and b[1] not in lookup.get(b[0], ()):
            stray[make_location(*b)] = stray.get(make_location(*b), 0) + 1
    return {"old": [[s, p] for s, p in old.items()], "layout": layout, "moved": moved, "scopes": sections, "stray": stray,
            "renamed": {**{(s,): (n,) for s, n in sections.items()}, **{k: (sections.get(k[0], k[0]), n) for k, n in parts.items()}}}


def apply(con, layout, moved, scopes):
    """Write a map and take the items along. Items that were put elsewhere in the meantime stay there."""
    options.put(con, "layout", layout)
    con.executemany("UPDATE items SET section=?,part=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND section=? AND part=?",
                    [(s2, p2, iid, s, p) for iid, s, p, s2, p2 in moved])
    for cid, scope in con.execute("SELECT id,scope FROM counts WHERE scope<>''").fetchall():
        if scope in scopes:
            con.execute("UPDATE counts SET scope=? WHERE id=?", (scopes[scope], cid))


def is_current(layout):
    return [[s, list(p)] for s, p in config.LAYOUT.items()] == [[s, list(p)] for s, p in layout]
