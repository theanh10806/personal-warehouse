"""Storage map page (sections and parts as chosen in the main window)."""

import tkinter as tk

from personal_warehouse.config import LAYOUT
from personal_warehouse.core.database import db
from personal_warehouse.core.formatting import make_location, parse_location, qty_fmt
from personal_warehouse.i18n import tr
from personal_warehouse.ui.theme import C, TS, fnt, px, sp
from personal_warehouse.ui.widgets import Flow, card, lbl


class LocationsPage:
    def _build_locations(self):
        f = self.locations_tab
        self._page_head(f, tr("map_title"), f'{tr("map_sub")} {tr("pl_tk")}')
        # 4 x 2 on wide windows, 2 x 4 on medium ones, one column when narrow (A at the start side, also in RTL)
        flow = Flow(f, self.rtl, [(px(1100), 4), (px(640), 2)], gap=10)
        flow.frame.pack(fill="both", expand=True)
        self.location_buttons = {}
        for s, parts in LAYOUT.items():
            c = card(flow.frame, padx=sp("md"), pady=sp("sm"))
            lbl(c, tr("section_big", s), TS["section"], True, C["title"], C["card"],
                anchor=self.a1, justify=self.just).pack(fill="x", pady=(0, sp("xs")))
            row = tk.Frame(c, bg=C["card"])
            row.pack(fill="both", expand=True)
            for p in parts:
                code = make_location(s, p)
                # theme-aware cell: resting bg/fg follow the palette so occupied / empty read
                # correctly in dark mode; hover uses the accent tint.
                b = tk.Button(row, text=code, relief="flat", bd=0, cursor="hand2", font=fnt(TS["body"]),
                              pady=sp("sm"), fg=C["ink"], bg=C["empty"], wraplength=px(110),
                              activebackground=C["sel"], activeforeground=C["title"],
                              command=lambda c=code: self.open_location(c))
                # hover only; refresh_locations() owns the resting bg (occupied/empty)
                b._rest_bg = b["bg"]
                b.bind("<Enter>", lambda _e, w=b: w.configure(bg=C["sel"]))
                b.bind("<Leave>", lambda _e, w=b: w.configure(bg=w._rest_bg))
                b.pack(side=self.s1, fill="both", expand=True, padx=3)
                self.location_buttons[code] = b
            flow.add(c)

    def open_location(self, code):
        self.loc_filter.set(code)
        self.search_var.set("")
        self.cond_filter.set(tr("all_conditions"))
        self.low_only.set(False)
        self.refresh_inventory()
        self.pages.select(self.inventory_tab)

    def refresh_locations(self):
        if not hasattr(self, "location_buttons"):
            return
        with db() as con:
            stats = {(r["section"], r["part"]): r for r in con.execute(
                "SELECT section,part,COUNT(*) n,SUM(quantity) u FROM items "
                "WHERE is_active=1 GROUP BY section,part")}
        for code, b in self.location_buttons.items():
            s, p = parse_location(code)
            r = stats.get((s, p))
            n, u = (r["n"], r["u"] or 0) if r else (0, 0)
            bg = C["occupied"] if n else C["empty"]
            b._rest_bg = bg
            b.configure(text=tr("loc_cell", code, n, qty_fmt(u)), bg=bg)
