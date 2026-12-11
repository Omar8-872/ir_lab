"""Part 6C: the Health screen (Admin > Health) and the logic of the header status chip.

All checks and repairs live in diagnostics.py; this file is only the screen.  Everything slow (the checks, the repairs, the backup,
the support bundle) runs in a worker thread and the window only takes finished results from a queue, so it never freezes.
Needs the *Manage users* permission (an administrator).  Everything done here is written to the activity log as `health.*`.
"""
import os, glob, time, threading, queue, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import theme as T
from diagnostics import OK, INFO, WARN, FAIL, GROUPS, RANK, Diagnostics

C, SP, TY, F = T.C, T.SP, T.TYPE, T.FONT
STATUS = {FAIL: ("Problem", "alert", "bad"), WARN: ("Warning", "alert", "warn"), INFO: ("Note", "dot", "accent"), OK: ("OK", "check", "ok")}
PILL = {FAIL: (C["bad"], "white"), WARN: (C["warn"], "white"), INFO: (C["soft2"], C["accent2"]), OK: (C["okbg"], C["ok"])}
# fix id -> (what the button says, what it does, ask first?)
FIX_INFO = {
    "clean_tmp": ("Delete leftover temporary files", "Deletes the unfinished .tmp files in the data folder.", False),
    "clean_corrupt": ("Delete old damaged copies", "Deletes damaged database copies that are older than 30 days.", False),
    "write_mirror": ("Rewrite the folder-list safety copy", "Writes sources.json again from the database.", False),
    "reset_history": ("Reset the query history", "Sets the damaged history.json aside and starts a new one.", False),
    "sync": ("Read new and changed files", "Looks at your folders and reads what is new or changed.", False),
    "retry_failed": ("Retry the files that failed", "Reads the failed files again.", False),
    "repair_rows": ("Drop inconsistent rows and re-read", "Removes database rows that belong to nothing, then re-reads your folders. A backup is saved first.", True),
    "compact": ("Compact the database", "Shrinks library.db. A backup is saved first.", True),
    "recover_library": ("Rebuild the library from the saved folder list", "Sets the damaged library.db aside, starts a new one from the saved list of folders and reads everything again.", True),
}


def chip_of(report, repairs=()):
    """(kind, text) for the header chip: kind is 'ok' | 'warn' | 'bad' | 'none'.  Problems that a successful repair already solved are not counted."""
    if report is None: return "none", "Health"
    done = {r.fix for r in (repairs or ()) if r.ok}
    probs = [f for f in report.problems() if not (f.fix and f.fix in done)]
    bad = sum(f.status == FAIL for f in probs); warn = len(probs) - bad
    if bad: return "bad", f"{bad} problem{'s' * (bad != 1)}"
    if warn: return "warn", f"{warn} warning{'s' * (warn != 1)}"
    return "ok", "Healthy"


def headline(report):
    """(title, colour key) for the big line on top of the screen."""
    c = report.counts()
    if c[FAIL]: return f"{c[FAIL]} problem{'s' * (c[FAIL] != 1)} need{'s' * (c[FAIL] == 1)} attention", "bad"
    if c[WARN]: return f"{c[WARN]} warning{'s' * (c[WARN] != 1)} to look at", "warn"
    return "Everything looks healthy", "ok"


def todo_of(report):
    """Fix ids that 'Fix what can be fixed' will run (same selection as Diagnostics.repair)."""
    return sorted({f.fix for f in report.findings if f.fix and f.status in (WARN, FAIL, INFO)})


def backups_info(ws):
    """(how many, newest time or None, folder)"""
    d = os.path.join(ws, "backups"); files = sorted(glob.glob(os.path.join(d, "*.db")), key=os.path.getmtime) if os.path.isdir(d) else []
    return len(files), (os.path.getmtime(files[-1]) if files else None), d


def when(ts):
    from admin_ui import when as w
    return w(ts)


class HealthPanel(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent); self.app = app; self.report = None; self.repairs = []; self.sel_id = None; self.rows = {}
        self.q = queue.Queue(); self.thread = None; self._pj = None; self._dead = False; self._btns = []
        self.only_bad = tk.BooleanVar(value=False)
        self.build()

    # ------------------------------------------------------------------ layout
    def build(self):
        top = T.card(self); top.pack(fill="x", pady=(0, SP["m"]))
        inner = tk.Frame(top, bg=C["card"]); inner.pack(fill="x", padx=SP["l"], pady=SP["m"])
        self.icon = tk.Label(inner, image=T.icon("shield", "accent", big=True), bg=C["card"]); self.icon.pack(side="left", padx=(0, SP["m"]))
        txt = tk.Frame(inner, bg=C["card"]); txt.pack(side="left", fill="x", expand=True)
        self.title = tk.Label(txt, text="Health", bg=C["card"], fg=C["navy"], font=(F, TY["h2"], "bold"), anchor="w"); self.title.pack(fill="x")
        self.sub = tk.Label(txt, text="", bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w"); self.sub.pack(fill="x")
        self.b_check = T.button(inner, "Check now", self.check, "refresh", "Accent.TButton", "white"); self.b_check.pack(side="right")
        self.b_fix = T.button(inner, "Fix what can be fixed", self.fix_all, "check"); self.b_fix.pack(side="right", padx=(0, SP["s"]))
        tiles = ttk.Frame(self); tiles.pack(fill="x", pady=(0, SP["m"])); self.tile = {}
        for i, (k, label, col, ic) in enumerate((("fail", "Problems", "bad", "alert"), ("warn", "Warnings", "orange", "alert"), ("info", "Notes", "sky", "info"), ("ok", "Passed", "ok", "check"))):
            self.tile[k] = T.tile(tiles, label, col, ic, first=i == 0)[1]; self.tile[k].config(text="\u2013")
        bar = ttk.Frame(self); bar.pack(fill="x", pady=(0, SP["s"]))
        ttk.Checkbutton(bar, text="Show problems only", variable=self.only_bad, command=self._fill).pack(side="left")
        self.status = ttk.Label(bar, style="Sub.TLabel"); self.status.pack(side="left", padx=SP["m"])
        self.b_how = T.button(bar, "How this works", lambda: self.app.help("health"), "help", "Ghost.TButton"); self.b_how.pack(side="right")
        self.b_copy = T.button(bar, "Copy report", self.copy_report, "copy", "Ghost.TButton"); self.b_copy.pack(side="right", padx=(0, SP["xs"]))
        self.b_bundle = T.button(bar, "Support bundle…", self.bundle, "download", "Ghost.TButton"); self.b_bundle.pack(side="right", padx=(0, SP["xs"]))
        self.b_backup = T.button(bar, "Back up now", self.backup, "folder", "Ghost.TButton"); self.b_backup.pack(side="right", padx=(0, SP["xs"]))
        self._btns = [self.b_check, self.b_fix, self.b_backup, self.b_bundle]
        g = ttk.Frame(self); g.pack(fill="both", expand=True); g.columnconfigure(0, weight=3); g.columnconfigure(1, weight=2, minsize=340); g.rowconfigure(0, weight=1)
        lf = T.card(g); lf.grid(row=0, column=0, sticky="nsew", padx=(0, SP["m"]))
        cols = (("status", "", 70), ("group", "Area", 110), ("title", "Check", 230), ("ar", "بالعربي", 170))
        self.tree = ttk.Treeview(lf, columns=[c for c, _, _ in cols], show="headings", selectmode="browse")
        for c, t, w in cols: self.tree.heading(c, text=t, anchor="w"); self.tree.column(c, width=w, anchor="w", stretch=c == "title")
        self.tree.tag_configure(FAIL, background=C["badbg"], foreground=C["bad"]); self.tree.tag_configure(WARN, background=C["warnbg"], foreground=C["warn"])
        self.tree.tag_configure(OK, foreground=C["mute"]); self.tree.tag_configure(INFO, foreground=C["sub"])
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.detail = T.card(g); self.detail.grid(row=0, column=1, sticky="nsew")
        self.foot = tk.Label(self, text="", bg=C["bg"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left"); self.foot.pack(fill="x", pady=(SP["s"], 0))
        self._render()

    def destroy(self):
        self._dead = True
        if self._pj:
            try: self.after_cancel(self._pj)
            except Exception: pass
            self._pj = None
        super().destroy()

    # ------------------------------------------------------------------ what is shown
    def _render(self):
        if self._dead: return
        r = self.report
        if r is None:
            self.title.config(text="Not checked yet", fg=C["navy"]); self.sub.config(text="Press Check now to look at the whole program."); self.icon.config(image=T.icon("shield", "accent", big=True))
            for lb in self.tile.values(): lb.config(text="–")
        else:
            text, col = headline(r); c = r.counts(); n = len(todo_of(r))
            self.title.config(text=text, fg=C[col]); self.icon.config(image=T.icon(*{"ok": ("check", "ok"), "warn": ("alert", "warn"), "bad": ("alert", "bad")}[col], big=True))
            self.sub.config(text=f"Checked {when(r.when)}  ·  {r.took:.1f} s  ·  " + (f"{n} thing{'s' * (n != 1)} can be fixed by the program" if n else "nothing for the program to fix"))
            for k, lb in self.tile.items(): lb.config(text=str(c[k]))
        self.b_fix.config(state="normal" if (r is not None and todo_of(r) and not self._working()) else "disabled")
        self.b_copy.config(state="normal" if r is not None else "disabled")
        n, last, d = backups_info(self.app.lib.ws)
        self.foot.config(text=(f"{n} backup{'s' * (n != 1)} of the library and accounts (newest {when(last)}, the last 5 of each are kept)" if n else "No backup yet") + f"   ·   {d}")
        self._fill()

    def _fill(self):
        if self._dead: return
        t = self.tree; t.delete(*t.get_children()); self.rows = {}; r = self.report
        if r is None: return self._detail()
        order = {g: i for i, g in enumerate(GROUPS)}
        fs = sorted(r.findings, key=lambda f: (RANK[f.status], order.get(f.group, 99), f.title))
        if self.only_bad.get(): fs = [f for f in fs if f.status in (WARN, FAIL)]
        for i, f in enumerate(fs):
            iid = str(i); self.rows[iid] = f; label, _, _ = STATUS[f.status]
            t.insert("", "end", iid=iid, values=(label, f.group, f.title, f.title_ar), tags=(f.status,))
        pick = next((i for i, f in self.rows.items() if f.id == self.sel_id), next(iter(self.rows), None))
        if pick is not None: t.selection_set(pick); self.sel_id = self.rows[pick].id
        self._detail()

    def _pick(self):
        s = self.tree.selection()
        if s and s[0] in self.rows and self.rows[s[0]].id != self.sel_id: self.sel_id = self.rows[s[0]].id; self._detail()

    def _detail(self):
        d = self.detail
        for w in d.winfo_children(): w.destroy()
        f = next((x for x in self.rows.values() if x.id == self.sel_id), None)
        if f is None:
            tk.Label(d, text="Select a line to read the details" if self.report else "Nothing checked yet", bg=C["card"], fg=C["sub"], font=(F, TY["lead"])).pack(pady=SP["xl"]); return
        box = tk.Frame(d, bg=C["card"]); box.pack(fill="both", expand=True, padx=SP["l"], pady=SP["l"])
        bg, fg = PILL[f.status]; label = STATUS[f.status][0]
        hd = tk.Frame(box, bg=C["card"]); hd.pack(fill="x")
        tk.Label(hd, text=" " + label.upper() + " ", bg=bg, fg=fg, font=(F, TY["cap"], "bold")).pack(side="left")
        tk.Label(hd, text=f.group, bg=C["card"], fg=C["sub"], font=(F, TY["small"])).pack(side="left", padx=SP["s"])
        tk.Label(box, text=f.title, bg=C["card"], fg=C["navy"], font=(F, TY["h3"], "bold"), anchor="w", justify="left", wraplength=320).pack(fill="x", pady=(SP["m"], 0))
        if f.title_ar: tk.Label(box, text=f.title_ar, bg=C["card"], fg=C["sub"], font=(F, TY["body"]), anchor="e", justify="right", wraplength=320).pack(fill="x")
        for cap, text in (("WHAT WE FOUND", f.detail), ("WHAT TO DO", f.advice)):
            if not text: continue
            tk.Label(box, text=cap, bg=C["card"], fg=C["sub"], font=(F, TY["cap"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], SP["xs"]))
            tk.Label(box, text=text, bg=C["card"], fg=C["ink"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=320).pack(fill="x")
        if f.fix and f.status in (WARN, FAIL, INFO):
            label, what, _ = FIX_INFO.get(f.fix, (f.fix, "", False))
            tk.Label(box, text=what, bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=320).pack(fill="x", pady=(SP["m"], 0))
            self.b_one = T.button(box, label, lambda fid=f.fix: self.fix_one(fid), "check", "Accent.TButton", "white"); self.b_one.pack(fill="x", pady=(SP["s"], 0))
            self.b_one.config(state="disabled" if self._working() else "normal")
        elif f.status in (WARN, FAIL):
            tk.Label(box, text="The program cannot fix this by itself (it never touches your documents, users or the activity log on its own).", bg=C["card"], fg=C["sub"],
                     font=(F, TY["small"]), anchor="w", justify="left", wraplength=320).pack(fill="x", pady=(SP["m"], 0))

    # ------------------------------------------------------------------ worker
    def _working(self): return bool(self.thread and self.thread.is_alive()) or not self.q.empty()

    def diag(self, sink):
        a = self.app
        return Diagnostics(a.lib.ws, library=a.lib.lib, accounts=a.acc, session=a.S, base_dir=a.out_dir, audit=lambda *x: sink.append(x))

    def _busy(self, on):
        if self._dead: return
        for b in self._btns: b.config(state="disabled" if on else "normal")
        if not on: self.b_fix.config(state="normal" if (self.report is not None and todo_of(self.report)) else "disabled")

    def _start(self, job, fn, label, ctx=None):
        """Run fn(diagnostics) in a worker thread.  -> False when another job is still running."""
        if self._working(): self.app.toast.show("Still working on the last request…", "refresh"); return False
        events = []; d = self.diag(events); self.status.config(text=label); self._busy(True)
        def run():
            try: res, err = fn(d), None
            except Exception as e: res, err = None, f"{type(e).__name__}: {e}"
            self.q.put({"job": job, "res": res, "err": err, "events": events, "ctx": ctx or {}})
        self.thread = threading.Thread(target=run, name="health-job", daemon=True); self.thread.start()
        if self._pj is None: self._pj = self.after(150, self._poll)
        return True

    def _poll(self):
        """GUI thread, every 150 ms while a job runs: take finished results."""
        self._pj = None
        try:
            while True:
                try: r = self.q.get_nowait()
                except queue.Empty: break
                self._done(r)
        finally:
            if not self._dead and self._working():
                try: self._pj = self.after(150, self._poll)
                except Exception: pass

    def _done(self, r):
        job, res, err, ctx = r["job"], r["res"], r["err"], r["ctx"]; app = self.app
        for action, target, detail, ok in r["events"]: app.record("health." + action, target, detail, ok)
        if not self._dead: self.status.config(text="")
        if err:
            app.record("health." + job, "", err[:200], False); self._busy(False)
            if not self._dead: messagebox.showerror("Health", f"That did not work:\n{err}", parent=self)
            return
        if job == "check":
            self.report, self.repairs = res, []; app.set_health(res, full=True)
            if not ctx.get("auto"):
                c = res.counts(); app.record("health.check", "", f"{c[FAIL]} problems, {c[WARN]} warnings, {c[INFO]} notes, {c[OK]} ok")
                app.toast.show(headline(res)[0], "check" if res.healthy else "alert")
        elif job == "fix":
            before, fixes, after = res; self.report, self.repairs = after, fixes; app.set_health(after, fixes, full=True)
            bad = [x for x in fixes if not x.ok]; app._sync_when_free = True            # the library may have changed: let the app re-read and rebuild the index
            if not self._dead: messagebox.showinfo("Health", self.summary(fixes, before, after), parent=self)
            app.toast.show(f"Fixed {len(fixes) - len(bad)} thing{'s' * (len(fixes) - len(bad) != 1)}" + (f", {len(bad)} failed" if bad else ""), "check" if not bad else "alert")
        elif job == "backup":
            app.record("health.backup", "", ", ".join(os.path.basename(p) for p in res)); app.toast.show(f"Backed up {len(res)} database{'s' * (len(res) != 1)}" if res else "Nothing to back up yet", "folder")
        elif job == "bundle":
            app.record("health.bundle", os.path.basename(ctx["path"])); app.toast.show(f"Saved {os.path.basename(ctx['path'])}", "download")
        self._busy(False); self._render()

    @staticmethod
    def summary(fixes, before, after):
        if not fixes: return "There was nothing the program could fix."
        lines = [("Done:  " if x.ok else "FAILED:  ") + FIX_INFO.get(x.fix, (x.fix,))[0] + "\n      " + x.message[:160] for x in fixes]
        b, a = len(before.problems()), len(after.problems())
        return "\n".join(lines) + f"\n\nProblems and warnings: {b} before, {a} after."

    # ------------------------------------------------------------------ actions
    def activate(self):
        """The Health section was opened: show the last full result, or run the checks the first time."""
        full = self.app.health_full
        if full is not None and full is not self.report and not self._working(): self.report, self.repairs = full, []; self._render()     # a newer result than this screen has
        if self.report is None and not self._working(): self.check(auto=True)

    def check(self, auto=False):
        if not self.app.guard("manage_users"): return False
        return self._start("check", lambda d: d.run(), "Checking everything…", {"auto": auto})

    def _free(self):
        if self.app.lib.busy: self.app.toast.show("The library is syncing. Try again in a moment.", "refresh"); return False
        return True

    def fix_all(self):
        if not self.app.guard("manage_users") or self.report is None: return False
        todo = todo_of(self.report)
        if not todo: self.app.toast.show("Nothing to fix", "check"); return False
        if not self._free(): return False
        lines = "\n".join("  •  " + FIX_INFO.get(x, (x,))[0] for x in todo)
        if not messagebox.askyesno("Fix what can be fixed", f"IR Lab will:\n{lines}\n\nYour documents and folders are never touched. Before it changes the library it saves a backup.\n\nContinue?", parent=self): return False
        return self._start("fix", lambda d: d.fix_and_verify(), "Repairing…")

    def fix_one(self, fid):
        if not self.app.guard("manage_users"): return False
        label, what, ask = FIX_INFO.get(fid, (fid, "", False))
        if not self._free(): return False
        if ask and not messagebox.askyesno(label, f"{what}\n\nYour documents and folders are never touched.\n\nContinue?", parent=self): return False
        return self._start("fix", lambda d: d.fix_and_verify(only={fid}), "Repairing…")

    def backup(self):
        if not self.app.guard("manage_users"): return False
        return self._start("backup", lambda d: [p for p in (d.backup("library"), d.backup("accounts")) if p], "Saving a backup…")

    def bundle(self):
        if not self.app.guard("manage_users"): return False
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".zip", initialfile=time.strftime("irlab-support-%Y%m%d.zip"), filetypes=[("Zip", "*.zip")])
        if not p: return False
        return self._start("bundle", lambda d: d.bundle(p), "Saving the support bundle…", {"path": p})

    def copy_report(self):
        if self.report is None: return self.app.toast.show("Run a check first", "alert")
        self.app.clipboard_clear(); self.app.clipboard_append(self.report.text(redact=True)); self.app.toast.show("Report copied (your user name is hidden)", "copy")
