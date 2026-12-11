"""Part 6B: the Library tab - which folders IR Lab searches, sync status, files that need attention.
Logic lives in libsvc.py / library.py; this file is only the screen.  Visible to people with the 'Open folders / sync library' permission."""
import os, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import theme as T
from i18n import tr
from admin_ui import when

C, SP, TY, F = T.C, T.SP, T.TYPE, T.FONT
VIEWS = tuple(tr(x) for x in ("Needs attention", "Duplicates", "Recent events"))      # shown in the drop-down; compared only through VIEWS[i]


def problem_label(f):
    """Plain-English reason for a file the admin should look at."""
    if f["status"] == "error": return "Could not read"
    if f["status"] == "skipped": return "Skipped"
    if f["method"] == "name-only": return "Found by name only"
    return "Warning"


def problem_detail(f):
    return (f["error"] or "; ".join(f["warnings"]) or "").replace("\n", " ")


class LibraryTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent); self.app = app; self.sel_sid = None; self._rows = {}; self._sources = []
        self.view = tk.StringVar(value=VIEWS[0]); self.watch = tk.BooleanVar(value=True); self._busy = False
        self.build()

    @property
    def svc(self): return self.app.lib

    # ------------------------------------------------------------------ layout
    def build(self):
        top = ttk.Frame(self); top.pack(fill="x", padx=SP["xl"], pady=(SP["l"] + 4, SP["s"]))
        ttl = ttk.Frame(top); ttl.pack(side="left")
        ttk.Label(ttl, text="Document library", style="Title.TLabel").pack(anchor="w")
        ttk.Label(ttl, text="The folders IR Lab searches. Your files are only read, never changed or moved.", style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
        self.watch_cb = ttk.Checkbutton(top, text="Watch the folders and update by itself", variable=self.watch, command=self.toggle_watch); self.watch_cb.pack(side="right", anchor="s")
        body = ttk.Frame(self); body.pack(fill="both", expand=True, padx=SP["xl"], pady=(SP["s"], SP["l"]))
        tiles = ttk.Frame(body); tiles.pack(fill="x", pady=(0, SP["m"])); self.tile = {}
        for i, (k, label, col, ic) in enumerate((("documents", "Documents", "accent", "file"), ("files", "Files read", "teal", "database"), ("attention", "Need attention", "orange", "alert"), ("last", "Last update", "violet", "history"))):
            self.tile[k] = T.tile(tiles, label, col, ic, first=i == 0, big=k != "last")[1]
        g = ttk.Frame(body); g.pack(fill="both", expand=True); g.columnconfigure(0, weight=3); g.columnconfigure(1, weight=2); g.rowconfigure(0, weight=1)
        left, right = ttk.Frame(g), ttk.Frame(g); left.grid(row=0, column=0, sticky="nsew", padx=(0, SP["m"])); right.grid(row=0, column=1, sticky="nsew")
        # ---- sources
        bar = ttk.Frame(left); bar.pack(fill="x", pady=(0, SP["s"]))
        self.b_add = T.button(bar, "Add folder…", self.add_folder, "plus", "Accent.TButton", "white"); self.b_add.pack(side="left")
        self.b_sync = T.button(bar, "Sync now", self.sync_now, "refresh"); self.b_sync.pack(side="left", padx=(SP["s"], 0))
        self.b_reread = T.button(bar, "Re-read", self.reread, "history"); self.b_reread.pack(side="left", padx=(SP["xs"], 0))
        self.b_remove = T.button(bar, "Remove", self.remove, "trash", "Danger.TButton", "bad"); self.b_remove.pack(side="right")
        lf = T.card(left); lf.pack(fill="both", expand=True)
        cols = (("folder", "Folder", 260), ("state", "Status", 80), ("files", "Files", 60), ("bad", "Problems", 70), ("last", "Last read", 110))
        self.stree = ttk.Treeview(lf, columns=[c for c, _, _ in cols], show="headings", selectmode="browse")
        for c, t, w in cols: self.stree.heading(c, text=t, anchor="w"); self.stree.column(c, width=w, anchor="w", stretch=c == "folder")
        self.stree.tag_configure("off", background=C["warnbg"], foreground=C["warn"]); self.stree.tag_configure("bad", foreground=C["bad"])
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.stree.yview); self.stree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); self.stree.pack(side="left", fill="both", expand=True)
        self.stree.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.prow = ttk.Frame(left)                                  # progress strip (packed only while a job runs)
        self.plabel = ttk.Label(self.prow, style="Sub.TLabel"); self.plabel.pack(side="left")
        self.b_cancel = T.button(self.prow, "Cancel", self.cancel, "x", "Ghost.TButton"); self.b_cancel.pack(side="right")
        self.pbar = ttk.Progressbar(self.prow, mode="determinate", maximum=100, value=0, length=160); self.pbar.pack(side="right", padx=(0, SP["s"]))
        self.note = tk.Label(left, text="", bg=C["bg"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=520); self.note.pack(fill="x", pady=(SP["s"], 0))
        # ---- right side: needs attention / duplicates / events
        rb = ttk.Frame(right); rb.pack(fill="x", pady=(0, SP["s"]))
        self.cb_view = ttk.Combobox(rb, textvariable=self.view, values=VIEWS, state="readonly", width=18, font=(F, TY["body"])); self.cb_view.pack(side="left")
        self.cb_view.bind("<<ComboboxSelected>>", lambda e: self.fill_right())
        self.b_retry = T.button(rb, "Retry failed", self.retry_failed, "refresh"); self.b_retry.pack(side="right")
        rf = T.card(right); rf.pack(fill="both", expand=True)
        self.rtree = ttk.Treeview(rf, columns=("c0", "c1", "c2", "c3"), show="headings", selectmode="browse")
        sb2 = ttk.Scrollbar(rf, orient="vertical", command=self.rtree.yview); self.rtree.configure(yscrollcommand=sb2.set); sb2.pack(side="right", fill="y"); self.rtree.pack(side="left", fill="both", expand=True)
        self.rtree.tag_configure("bad", foreground=C["bad"]); self.rtree.tag_configure("warn", foreground=C["warn"])
        self.rtree.bind("<Double-1>", lambda e: self.detail())
        self.rinfo = tk.Label(right, text="", bg=C["bg"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=360); self.rinfo.pack(fill="x", pady=(SP["s"], 0))

    # ------------------------------------------------------------------ data
    def refresh(self):
        """Redraw numbers, the source list and the right-hand list from the database (cheap; called when the tab opens and after every job)."""
        lib = self.svc.lib; st = lib.stats(); self._sources = lib.sources()
        self.tile["documents"].config(text=f"{st['documents']:,}"); self.tile["files"].config(text=f"{st['files']:,}")
        self.tile["attention"].config(text=str(len(lib.problems()))); self.tile["last"].config(text=when(st["last_sync"]) if st["last_sync"] else "never")
        for i in self.stree.get_children(): self.stree.delete(i)
        for s in self._sources:
            state = "Online" if s["online"] else "Offline"
            self.stree.insert("", "end", iid=str(s["id"]), values=(f"{s['label']}   {s['path']}", state, s["files"], s["errors"] or "", when(s["last_sync"]) if s["last_sync"] else "never"),
                              tags=(("off",) if not s["online"] else ("bad",) if s["errors"] else ()))
        if self.sel_sid not in {s["id"] for s in self._sources}: self.sel_sid = None
        if self.sel_sid is not None: self.stree.selection_set(str(self.sel_sid))
        self.watch.set(self.svc.watch_wanted()); self.fill_right(); self.set_busy(self.svc.busy)
        off = [s for s in self._sources if not s["online"]]
        self.note.config(text=("Offline folders keep their documents (an unplugged drive never empties the library); they update again when the drive is back: " + ", ".join(s["label"] for s in off)) if off
                         else ("The library is empty. Add a folder to start searching your own documents." if not self._sources else ""), fg=C["warn"] if off else C["sub"])

    def fill_right(self):
        lib, v = self.svc.lib, self.view.get(); t = self.rtree; self._rows = {}
        for i in t.get_children(): t.delete(i)
        heads = {VIEWS[0]: (("File", 220), ("Problem", 120), ("Tries", 40), ("Details", 200)), VIEWS[1]: (("File", 220), ("Same content as", 200), ("Size", 70), ("", 10)),
                 VIEWS[2]: (("Time", 110), ("Level", 60), ("Event", 330), ("", 10))}[v]
        for (c, (h, w)) in zip(("c0", "c1", "c2", "c3"), heads): t.heading(c, text=h, anchor="w"); t.column(c, width=w, anchor="w", stretch=c in ("c0", "c3") or v == VIEWS[2] and c == "c2")
        n = 0
        if v == VIEWS[0]:
            for f in lib.problems():
                iid = f"f{f['id']}"; self._rows[iid] = f; n += 1
                t.insert("", "end", iid=iid, values=(f["rel"], problem_label(f), f["attempts"] or "", problem_detail(f)[:120]), tags=(("bad",) if f["status"] == "error" else ("warn",)))
            self.rinfo.config(text="Nothing needs attention." if not n else "Double-click a row for details. Files that could not be read are retried automatically up to 3 times, or press Retry failed.")
        elif v == VIEWS[1]:
            for gi, grp in enumerate(lib.duplicates()):
                for m in grp[1:]:
                    iid = f"d{gi}-{n}"; n += 1; self._rows[iid] = m
                    t.insert("", "end", iid=iid, values=(m["rel"], grp[0]["rel"], f"{m['size']:,} B", ""))
            self.rinfo.config(text="No duplicate files." if not n else "Identical files appear once per copy in search results. Delete the extra copies on disk if you do not need them.")
        else:
            for e in lib.events(60):
                iid = f"e{e['id']}"; self._rows[iid] = e; n += 1
                t.insert("", "end", iid=iid, values=(when(e["ts"]), e["level"], e["message"][:160], ""), tags=(("bad",) if e["level"] == "error" else ("warn",) if e["level"] == "warn" else ()))
            self.rinfo.config(text="" if n else "No events yet.")
        self.b_retry.config(state="normal" if v == VIEWS[0] and not self._busy and any(f["status"] == "error" for f in lib.problems()) else "disabled")

    def _pick(self):
        s = self.stree.selection(); self.sel_sid = int(s[0]) if s else None; self.set_busy(self._busy)

    def set_busy(self, busy):
        """While a job runs: progress strip visible, buttons that change documents are greyed out."""
        self._busy = busy; has = self.sel_sid is not None
        for b, ok in ((self.b_add, True), (self.b_sync, bool(self._sources)), (self.b_reread, has), (self.b_remove, has)): b.config(state="normal" if ok and not busy else "disabled")
        self.watch_cb.config(state="normal")
        if busy: self.prow.pack(fill="x", pady=(SP["s"], 0), before=self.note)
        else: self.prow.pack_forget()

    def tick(self):
        """Called a few times a second while a job runs: progress text + bar."""
        p = self.svc.prog
        if p is None: return
        done, total, rel = p
        self.pbar.config(value=(100 * done / total) if total else 0)
        self.plabel.config(text=f"Reading {done} of {total}  ·  {os.path.basename(rel)[:40]}" if total else "Looking for changes…")

    def after_job(self, rep, error=None):
        """A job finished: redraw and tell the person what happened."""
        self.refresh()
        if error: self.app.toast.show("The library job failed: " + error[:80], "alert", 4000)
        elif rep is not None: self.app.toast.show("Library: " + rep.text()[:90], "check" if not rep.failed and not rep.offline else "alert", 3500)

    # ------------------------------------------------------------------ actions
    def add_folder(self):
        if not self.app.guard("manage_docs"): return
        p = filedialog.askdirectory(title="Folder with documents (any file type: txt, pdf, docx, xlsx, zip ...)")
        if p: self.add_path(p)

    def add_path(self, p):
        if not self.app.guard("manage_docs"): return False
        try: sid = self.svc.lib.add_source(p)
        except ValueError as e: messagebox.showwarning("Library", str(e), parent=self); return False
        self.sel_sid = sid; self.app.record("library.add_source", os.path.basename(p) or p, p)
        if not self.svc.start("sync", {sid}): self.app._sync_when_free = True; self.app.toast.show("Folder added. It is read as soon as the current sync ends.", "folder", 3500)
        else: self.app.toast.show("Folder added. Reading its files…", "folder")
        self.refresh(); return True

    def sync_now(self):
        if not self.app.guard("manage_docs"): return
        if not self.svc.start("sync"): return self.app.toast.show("A sync is already running", "refresh")
        self.app.record("library.sync", "", "manual"); self.set_busy(True)

    def retry_failed(self):
        if not self.app.guard("manage_docs"): return
        if not self.svc.start("retry"): return self.app.toast.show("A sync is already running", "refresh")
        self.app.record("library.retry", "", "failed files"); self.set_busy(True)

    def reread(self):
        if not self.app.guard("manage_docs") or self.sel_sid is None: return
        s = next((x for x in self._sources if x["id"] == self.sel_sid), None)
        if not s or not messagebox.askyesno("Re-read", f"Read every file of '{s['label']}' again?\n\nThis can take a while for a big folder. Search keeps working meanwhile.", parent=self): return
        if not self.svc.start("rebuild", {s["id"]}): return self.app.toast.show("A sync is already running", "refresh")
        self.app.record("library.rebuild", s["label"], s["path"]); self.set_busy(True)

    def remove(self):
        if not self.app.guard("manage_docs") or self.sel_sid is None: return
        s = next((x for x in self._sources if x["id"] == self.sel_sid), None)
        if not s or self.svc.busy: return
        if not messagebox.askyesno("Remove folder", f"Remove '{s['label']}' from the library?\n\nIts {s['files']} files stop appearing in search results. The files on disk are not touched, and you can add the folder again later.", parent=self): return
        self.svc.lib.remove_source(s["id"]); self.sel_sid = None; self.app.record("library.remove_source", s["label"], s["path"])
        self.svc.start("sync", why="remove"); self.refresh(); self.app.toast.show(f"Removed {s['label']}", "trash")

    def cancel(self): self.svc.cancel.set(); self.plabel.config(text="Stopping…")

    def toggle_watch(self):
        if not self.app.guard("manage_docs"): self.watch.set(self.svc.watch_wanted()); return
        self.svc.set_watch(self.watch.get()); self.app.record("library.watch", "on" if self.watch.get() else "off")
        self.app.toast.show("Folders are watched" if self.watch.get() else "Automatic updates are off", "check")

    def detail(self):
        sel = self.rtree.selection(); r = self._rows.get(sel[0]) if sel else None
        if not r or self.view.get() != VIEWS[0]: return
        lines = [f"{r['rel']}", f"Folder: {r['root']}", f"Type: {r['kind']}   ·   read with: {r['method'] or '-'}   ·   tries: {r['attempts']}", ""]
        lines += [("Problem: " + problem_label(r) + (" - " + r["error"] if r["error"] else ""))] + [f"Warning: {w}" for w in r["warnings"]]
        messagebox.showinfo("File details", "\n".join(lines), parent=self)
