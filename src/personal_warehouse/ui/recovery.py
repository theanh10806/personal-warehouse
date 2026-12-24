"""The window shown instead of the main one when the database cannot be opened (see core/recovery.py)."""
import tkinter as tk
from tkinter import filedialog, messagebox

from personal_warehouse import config
from personal_warehouse.core import recovery, transfer
from personal_warehouse.i18n import current_lang, tr
from personal_warehouse.ui.theme import C, fnt, pick_font, px, set_scale
from personal_warehouse.ui.widgets import btn, lbl


class RecoveryWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        pick_font()
        set_scale(self.winfo_fpixels("1i") / 96.0)
        self.title(tr("app_name"))
        self.configure(bg=C["bg"])
        self.geometry(f"{px(820)}x{px(600)}")
        rtl = current_lang() == "ar"
        start, anchor, just = ("right", "e", "right") if rtl else ("left", "w", "left")
        self.points = recovery.points()
        box = tk.Frame(self, bg=C["bg"], padx=px(26), pady=px(22))
        box.pack(fill="both", expand=True)

        def line(text, size=10, bold=False, color="ink", gap=4):
            lbl(box, text, size, bold, C[color], C["bg"], wraplength=px(760), justify=just).pack(anchor=anchor, pady=(0, px(gap)))
        line(tr("rec_title"), 17, True, "title")
        line(tr("rec_missing" if recovery.active() == "missing" else "rec_damaged"), 11, gap=10)
        line(tr("rec_calm") + " " + tr("rec_calm_sub"), 10, color="muted", gap=14)
        line(tr("rec_points"), 12, True)
        line(tr("rec_points_sub" if self.points else "rec_points_none"), 10, color="muted")
        self.list = tk.Listbox(box, bg=C["input"], fg=C["ink"], font=fnt(10), selectbackground=C["accent"],
                               selectforeground="#FFFFFF", activestyle="none", height=10, justify=just)
        for p in self.points:
            self.list.insert("end", f'  {p["when"]}   {tr("rp_" + p["kind"])}   {tr("rp_items", p["items"])}   {p["name"]}')
        if self.points:
            self.list.selection_set(0)
        buttons = tk.Frame(box, bg=C["bg"])
        buttons.pack(side="bottom", fill="x", pady=(px(14), 0))
        self.list.pack(fill="both", expand=True)
        for text, cmd, kind in ((tr("rp_btn"), self.restore_selected, "primary"), (tr("rec_file"), self.restore_file, "soft"),
                                (tr("rec_empty"), self.start_empty, "soft"), (tr("rec_quit"), self.destroy, "soft")):
            btn(buttons, text, cmd, kind).pack(side=start, padx=px(4))

    def _finish(self, work):
        try:
            items, aside = work()
        except transfer.PackageError as e:
            messagebox.showerror(tr("rec_title"), tr("tx_err_" + str(e)))
            return
        except Exception as e:                               # noqa: BLE001 - the damaged file is back in its place
            messagebox.showerror(tr("rec_title"), str(e))
            return
        kept = "\n" + tr("rec_kept", f"{config.DB_DIR.name}/{aside.name}") if aside else ""
        messagebox.showinfo(tr("rec_done_title"), tr("rec_done", items) + kept)
        self.destroy()                                       # main() now opens the normal window

    def restore_selected(self):
        chosen = self.list.curselection()
        if not chosen:
            return
        p = self.points[int(chosen[0])]
        path = recovery.point_path(p["id"])
        if path is None:
            messagebox.showerror(tr("rec_title"), tr("hx_err_gone"))
        elif messagebox.askyesno(tr("tx_restore_title"), tr("rec_confirm", p["when"], p["items"])):
            self._finish(lambda: recovery.restore(path))

    def restore_file(self):
        path = filedialog.askopenfilename(filetypes=[(tr("tx_files"), f"*{transfer.EXT}")])
        if not path:
            return
        password = None
        if transfer.is_encrypted(path):
            from tkinter import simpledialog
            password = simpledialog.askstring(tr("tx_restore_title"), tr("tx_pw_ask"), show="*", parent=self)
            if not password:
                return
        try:
            m = transfer.inspect_package(path, password)
        except transfer.PackageError as e:
            messagebox.showerror(tr("rec_title"), tr("tx_err_" + str(e)))
            return
        if messagebox.askyesno(tr("tx_restore_title"), tr("rec_confirm", m.get("created", "?"), m.get("items", 0))):
            self._finish(lambda: recovery.restore(path, password))

    def start_empty(self):
        if messagebox.askyesno(tr("rec_empty"), tr("rec_empty_confirm")):
            self._finish(lambda: (0, recovery.start_empty()))
