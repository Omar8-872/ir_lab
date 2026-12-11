"""Part 5B: sign-in screen, password dialogs and the Admin tab (users, permissions, activity log, settings).
All rules (roles, lockout, last-admin protection, hash chain ...) live in accounts.py; this file is only the screens."""
import os, time, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import theme as T
from i18n import tr
from accounts import AuthError, PERMS, ROLES, SETTINGS, generate_password

C, SP, TY, F = T.C, T.SP, T.TYPE, T.FONT
ROLE_LABEL = {"viewer": tr("Viewer"), "editor": tr("Editor"), "admin": tr("Administrator")}      # shown names (Arabic when the UI is Arabic); ROLE_OF maps them back
ROLE_OF = {v: k for k, v in ROLE_LABEL.items()}
ROLE_TIP = {"viewer": "Can search and read documents.", "editor": "Viewer + export results, run the benchmark, open folders.", "admin": "Everything, including users and the activity log."}
ACTION_LABEL = {"login": "Sign in", "logout": "Sign out", "session_expired": "Session expired", "setup": "First setup", "search": "Search", "export": "Export",
                "export_log": "Export search log", "save_report": "Save report", "open_folder": "Open folder", "benchmark": "Benchmark", "denied": "Refused",
                "setting": "Setting changed", "export_activity": "Export activity", "purge_activity": "Log cleanup", "password.change": "Password changed",
                "user.create": "User created", "user.role": "Role changed", "user.permissions": "Permissions changed", "user.enable": "User enabled",
                "user.disable": "User disabled", "user.rename": "Name changed", "user.unlock": "User unlocked", "user.reset_password": "Password reset",
                "user.delete": "User deleted", "user.kick": "Signed out remotely", "system": "System",
                "health.check": "Health check", "health.repair": "Repair", "health.backup": "Backup", "health.bundle": "Support bundle"}
ACTION_FILTER_EN = (("All actions", None), ("Sign-ins", "login"), ("Searches", "search"), ("Exports", ["export", "export_log", "save_report", "export_activity"]),
                 ("User changes", ["user", "password.change"]), ("Refused actions", "denied"), ("Documents & benchmark", ["open_folder", "benchmark"]),
                 ("Settings & system", ["setting", "purge_activity", "system", "setup", "health"]))
ACTION_FILTER = tuple((tr(a), b) for a, b in ACTION_FILTER_EN)
_PERIODS_EN = ("Today", "Last 7 days", "Last 30 days", "All time")
PERIODS = tuple(tr(x) for x in _PERIODS_EN); _PERIOD_EN = {tr(x): x for x in _PERIODS_EN}
PAGE = 200


def when(ts, now=None):
    """Short local time: '14:03' today, 'Mon 14:03' this week, '2026-11-02 14:03' otherwise."""
    if not ts: return "never"
    lt, now = time.localtime(ts), time.localtime(now or time.time())
    if lt[:3] == now[:3]: return time.strftime("%H:%M:%S", lt)
    if 0 <= (time.mktime(now) - ts) < 6 * 86400: return time.strftime("%a %H:%M", lt)
    return time.strftime("%Y-%m-%d %H:%M", lt)


def since_of(period, now=None):
    period = _PERIOD_EN.get(period, period); now = now or time.time()
    if period == "Today": lt = time.localtime(now); return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    return {"Last 7 days": now - 7 * 86400, "Last 30 days": now - 30 * 86400}.get(period)


def password_rules(pw, username, repeat=None):
    """[(ok, text)] for the live checklist under a new-password field (same rules as accounts._password_ok)."""
    pw, username = pw or "", username or ""
    out = [(len(pw) >= 8, "8 or more characters"), (bool(pw) and pw.strip().casefold() != username.strip().casefold(), "not your username")]
    if repeat is not None: out.append((bool(pw) and pw == repeat, "both passwords match"))
    return out


def field(parent, label, var, secret=False, bg=None, width=30):
    """Caption + borderless entry in a 1 px box (indigo on focus). Secret fields get an eye button. -> entry"""
    bg = bg or C["card"]
    tk.Label(parent, text=label, bg=bg, fg=C["sub"], font=(F, TY["small"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], SP["xs"]))
    box = tk.Frame(parent, bg="white", highlightbackground=C["line"], highlightcolor=C["accent"], highlightthickness=1); box.pack(fill="x")
    e = tk.Entry(box, textvariable=var, relief="flat", bd=0, bg="white", fg=C["ink"], insertbackground=C["ink"], font=(F, TY["lead"]), highlightthickness=0,
                 show="•" if secret else "", width=width)
    e.pack(side="left", fill="x", expand=True, padx=(10, 4), ipady=7)
    e.bind("<FocusIn>", lambda ev: box.config(highlightbackground=C["accent"]), add="+"); e.bind("<FocusOut>", lambda ev: box.config(highlightbackground=C["line"]), add="+")
    if secret:
        eye = tk.Label(box, image=T.icon("eye", "mute"), bg="white", cursor="hand2"); eye.pack(side="right", padx=(0, 8))
        def flip(ev=None):
            hidden = e.cget("show") != ""
            e.config(show="" if hidden else "•"); eye.config(image=T.icon("eye", "sub" if hidden else "mute"))
        eye.bind("<Button-1>", flip); T.Tip(eye, "Show / hide the password"); e.eye = eye
    return e


def checklist(parent, bg=None):
    lb = tk.Label(parent, bg=bg or C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left"); lb.pack(fill="x", pady=(SP["xs"], 0))
    def update(rules): lb.config(text="   ".join(("✓ " if ok else "• ") + t for ok, t in rules), fg=C["ok"] if rules and all(ok for ok, _ in rules) else C["sub"])
    lb.update_rules = update; return lb


def note_box(parent, text, kind="info", bg=None):
    """Soft coloured strip with an icon (info = indigo, warn = amber, bad = red)."""
    col = {"info": (C["soft"], C["accent2"], ("shield", "accent")), "warn": (C["warnbg"], C["warn"], ("alert", "warn")), "bad": (C["badbg"], C["bad"], ("alert", "bad"))}[kind]
    f = tk.Frame(parent, bg=col[0]); f.pack(fill="x", pady=(SP["m"], 0))
    tk.Label(f, image=T.icon(*col[2]), bg=col[0]).pack(side="left", padx=(10, 6), pady=8, anchor="n")
    tk.Label(f, text=text, bg=col[0], fg=col[1], font=(F, TY["body"]), justify="left", anchor="w", wraplength=330).pack(side="left", fill="x", expand=True, pady=8, padx=(0, 10))
    return f


# ====================================================================== sign-in screen
class Gate(tk.Frame):
    """Fills the window until someone is signed in. Modes: 'setup' (first run), 'login', 'change' (password must be changed)."""
    def __init__(self, parent, acc, on_done):
        super().__init__(parent, bg=C["bg"]); self.acc, self.on_done = acc, on_done; self.card = None; self.mode = None; self._old = None; self.handle = None

    def show(self, mode=None, username="", note="", handle=None, note_kind="info"):
        self.mode = mode or ("setup" if self.acc.needs_setup() else "login"); self.handle = handle
        if self.card is not None: self.card.destroy()
        if self.acc.recovered and self.mode == "setup" and not note:
            note, note_kind = "The accounts file was damaged and has been set aside. Create a new administrator to continue.", "warn"
        self.card = T.card(self); self.card.place(relx=0.5, rely=0.46, anchor="center", width=430)
        box = tk.Frame(self.card, bg=C["card"]); box.pack(fill="both", expand=True, padx=SP["xl"], pady=SP["xl"])
        hd = tk.Frame(box, bg=C["card"]); hd.pack(fill="x")
        T.logo(hd, 56, bg=C["card"]).pack(side="left", padx=(0, SP["m"]))
        title, sub = {"setup": ("Welcome to IR Lab", "Create the administrator account. You will use it to add other users."),
                      "login": ("Sign in", "Use the account your administrator gave you."),
                      "change": ("Choose a new password", "Your password was set by an administrator. Pick your own before you continue.")}[self.mode]
        tt = tk.Frame(hd, bg=C["card"]); tt.pack(side="left", fill="x", expand=True)
        tk.Label(tt, text=title, bg=C["card"], fg=C["navy"], font=(F, 17, "bold"), anchor="w").pack(fill="x")
        tk.Label(tt, text=sub, bg=C["card"], fg=C["sub"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=300).pack(fill="x")
        if note: note_box(box, note, note_kind)
        self.uv, self.dv, self.pv, self.rv = tk.StringVar(value=username), tk.StringVar(), tk.StringVar(), tk.StringVar(); self.fields = []
        if self.mode == "setup":
            self.fields = [field(box, "USERNAME", self.uv), field(box, "YOUR NAME  (optional)", self.dv), field(box, "PASSWORD", self.pv, True), field(box, "REPEAT PASSWORD", self.rv, True)]
            self.rules = checklist(box)
        elif self.mode == "login":
            self.fields = [field(box, "USERNAME", self.uv), field(box, "PASSWORD", self.pv, True)]
        else:
            tk.Label(box, text=f"Signed in as {handle.username}", bg=C["card"], fg=C["ink"], font=(F, TY["body"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], 0))
            self.fields = [field(box, "NEW PASSWORD", self.pv, True), field(box, "REPEAT NEW PASSWORD", self.rv, True)]; self.rules = checklist(box)
        if self.mode != "login":
            upd = lambda *a: self.rules.update_rules(password_rules(self.pv.get(), self.uv.get() if self.mode == "setup" else handle.username, self.rv.get()))
            for v in (self.pv, self.rv, self.uv): v.trace_add("write", upd)
            upd()
        self.caps = tk.Label(box, text="", bg=C["card"], fg=C["warn"], font=(F, TY["small"], "bold"), anchor="w"); self.caps.pack(fill="x", pady=(SP["xs"], 0))
        self.err = tk.Label(box, text="", bg=C["card"], fg=C["bad"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=360); self.err.pack(fill="x")
        label = {"setup": "Create account and start", "login": "Sign in", "change": "Save new password"}[self.mode]
        self.go = T.button(box, label, self.submit, "arrow_right" if self.mode == "login" else "check", "Accent.TButton", "white", side="right"); self.go.pack(fill="x", pady=(SP["s"], 0))
        foot = {"setup": "Passwords are stored as salted PBKDF2 hashes, never in clear text.",
                "login": "Forgot your password? Ask an administrator to reset it.\nLocked out of the only admin account?  python accounts.py reset-admin <data folder> <username>",
                "change": "Other open sessions of this account will be signed out."}[self.mode]
        tk.Label(box, text=foot, bg=C["card"], fg=C["mute"], font=(F, TY["cap"]), justify="left", anchor="w", wraplength=370).pack(fill="x", pady=(SP["m"], 0))
        for e in self.fields:
            e.bind("<Return>", lambda ev: self.submit()); e.bind("<KeyPress>", self._caps, add="+")
        (self.fields[1] if self.mode == "login" and username else self.fields[0]).focus_set()

    def _caps(self, ev):
        on = bool(getattr(ev, "state", 0) & 0x2)          # Lock modifier bit
        self.caps.config(text="Caps Lock is on" if on else "")

    def error(self, text): self.err.config(text=text); self.pv.set(""); self.rv.set("")

    def submit(self):
        u, p, r = self.uv.get().strip(), self.pv.get(), self.rv.get(); self.err.config(text="")
        try:
            if self.mode == "login":
                if not u or not p: return self.err.config(text="Enter your username and password.")
                h = self.acc.login(u, p)
                if h.must_change: self._old = p; self.pv.set(""); return self.show("change", handle=h)
            elif self.mode == "setup":
                if p != r: return self.error("The two passwords are different.")
                h = self.acc.create_first_admin(u, p, self.dv.get())
            else:
                if p != r: return self.error("The two passwords are different.")
                self.acc.change_password(self.handle, self._old, p); h = self.handle
        except AuthError as e:
            if e.code == "expired": return self.show("login", username=self.handle.username if self.handle else u, note="That took too long. Please sign in again.", note_kind="warn")
            if e.code == "bad_credentials" and self.mode == "login":
                return self.error(f"{e}. After {self.acc.setting('max_attempts')} wrong tries the account is locked for {self.acc.setting('lock_minutes')} minutes.")
            return self.error(str(e))
        self._old = None; self.pv.set(""); self.rv.set(""); self.on_done(h)


# ====================================================================== small dialogs
class Dialog(tk.Toplevel):
    """Modal white sheet with a title, a body frame and a button row."""
    def __init__(self, parent, title, subtitle=""):
        super().__init__(parent); self.title(title); self.configure(bg=C["card"]); self.resizable(False, False)
        try: self.transient(parent.winfo_toplevel()); self.grab_set()
        except Exception: pass
        self.body = tk.Frame(self, bg=C["card"]); self.body.pack(fill="both", expand=True, padx=SP["xl"], pady=(SP["l"] + 4, 0))
        tk.Label(self.body, text=title, bg=C["card"], fg=C["navy"], font=(F, TY["h2"], "bold"), anchor="w").pack(fill="x")
        if subtitle: tk.Label(self.body, text=subtitle, bg=C["card"], fg=C["sub"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=380).pack(fill="x")
        self.err = None
        self.bar = tk.Frame(self, bg=C["card"]); self.bar.pack(side="bottom", fill="x", padx=SP["xl"], pady=SP["l"])
        self.bind("<Escape>", lambda e: self.destroy())

    def errline(self):
        self.err = tk.Label(self.body, text="", bg=C["card"], fg=C["bad"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=380); self.err.pack(fill="x", pady=(SP["s"], 0))

    def buttons(self, ok_text, ok, icon_name="check"):
        self.ok = T.button(self.bar, ok_text, ok, icon_name, "Accent.TButton", "white"); self.ok.pack(side="right")
        T.button(self.bar, "Cancel", self.destroy, None, "Ghost.TButton").pack(side="right", padx=(0, SP["s"]))
        self.bind("<Return>", lambda e: ok())


class ChangePassword(Dialog):
    """Voluntary password change from the user menu."""
    def __init__(self, app):
        super().__init__(app, "Change password", "Other open sessions of your account will be signed out."); self.app = app
        self.ov, self.nv, self.rv = tk.StringVar(), tk.StringVar(), tk.StringVar()
        first = field(self.body, "CURRENT PASSWORD", self.ov, True); field(self.body, "NEW PASSWORD", self.nv, True); field(self.body, "REPEAT NEW PASSWORD", self.rv, True)
        self.rules = checklist(self.body); upd = lambda *a: self.rules.update_rules(password_rules(self.nv.get(), app.handle.username, self.rv.get()))
        for v in (self.nv, self.rv): v.trace_add("write", upd)
        upd(); self.errline(); self.buttons("Save new password", self.save); first.focus_set()

    def save(self):
        if self.nv.get() != self.rv.get(): return self.err.config(text="The two new passwords are different.")
        try: self.app.acc.change_password(self.app.handle, self.ov.get(), self.nv.get())
        except AuthError as e:
            if e.code in ("expired", "disabled"): self.destroy(); return self.app.lock(str(e))
            return self.err.config(text=str(e))
        self.destroy(); self.app.toast.show("Password changed", "check")


class ShowSecret(Dialog):
    """Shows a temporary password once, with a Copy button."""
    def __init__(self, app, title, who, pw):
        super().__init__(app, title, f"Give this temporary password to {who}. They must choose their own at the next sign-in. It is not shown again.")
        f = tk.Frame(self.body, bg=C["soft"]); f.pack(fill="x", pady=(SP["l"], 0))
        tk.Label(f, image=T.icon("key", "accent"), bg=C["soft"]).pack(side="left", padx=(12, 8), pady=12)
        self.pw = tk.Label(f, text=pw, bg=C["soft"], fg=C["navy"], font=("Consolas", 16, "bold")); self.pw.pack(side="left")
        def copy(): app.clipboard_clear(); app.clipboard_append(pw); app.toast.show("Password copied", "copy")
        T.button(self.bar, "Copy", copy, "copy").pack(side="left")
        T.button(self.bar, "Done", self.destroy, "check", "Accent.TButton", "white").pack(side="right")


class NewUser(Dialog):
    def __init__(self, app, on_created):
        super().__init__(app, "New user", "The user signs in with this temporary password and then picks their own."); self.app, self.on_created = app, on_created
        self.uv, self.dv, self.pv, self.role, self.must = tk.StringVar(), tk.StringVar(), tk.StringVar(value=generate_password()), tk.StringVar(value=ROLE_LABEL["viewer"]), tk.BooleanVar(value=True)
        first = field(self.body, "USERNAME", self.uv); field(self.body, "FULL NAME  (optional)", self.dv)
        tk.Label(self.body, text="ROLE", bg=C["card"], fg=C["sub"], font=(F, TY["small"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], SP["xs"]))
        rr = tk.Frame(self.body, bg=C["card"]); rr.pack(fill="x")
        cb = ttk.Combobox(rr, textvariable=self.role, values=[ROLE_LABEL[r] for r in ROLES], state="readonly", width=16, font=(F, TY["body"])); cb.pack(side="left")
        self.rtip = tk.Label(rr, bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=230); self.rtip.pack(side="left", padx=(SP["s"], 0), fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self._tip()); self._tip()
        field(self.body, "TEMPORARY PASSWORD", self.pv)
        pr = tk.Frame(self.body, bg=C["card"]); pr.pack(fill="x", pady=(SP["xs"], 0))
        T.button(pr, "New password", lambda: self.pv.set(generate_password()), "refresh", "Ghost.TButton").pack(side="left")
        T.button(pr, "Copy", lambda: (app.clipboard_clear(), app.clipboard_append(self.pv.get()), app.toast.show("Password copied", "copy")), "copy", "Ghost.TButton").pack(side="left")
        ttk.Checkbutton(self.body, text="Must choose a new password at first sign-in", variable=self.must, style="Card.TCheckbutton").pack(anchor="w", pady=(SP["s"], 0))
        self.errline(); self.buttons("Create user", self.create, "plus"); first.focus_set()

    def _tip(self): self.rtip.config(text=ROLE_TIP[ROLE_OF.get(self.role.get(), "viewer")])

    def create(self):
        try: uid = self.app.acc.create_user(self.app.handle, self.uv.get(), self.pv.get(), ROLE_OF[self.role.get()], self.dv.get(), self.must.get())
        except AuthError as e:
            if e.code in ("expired", "disabled"): self.destroy(); return self.app.lock(str(e))
            return self.err.config(text=str(e))
        name = self.uv.get().strip(); self.destroy(); self.app.toast.show(f"User {name} created", "user"); self.on_created(uid)


# ====================================================================== Admin tab
class AdminTab(ttk.Frame):
    """Users / Activity / Settings. Sections appear according to the signed-in user's permissions."""
    def __init__(self, parent, app):
        super().__init__(parent); self.app = app; self.sel_uid = None; self.page = 0; self._tjob = None; self.section = None; self.users = []

    @property
    def acc(self): return self.app.acc

    def call(self, fn, *a, quiet=False, **k):
        """Run an accounts call; expired/disabled -> back to sign-in, other errors -> a message box. -> (ok, result)"""
        try: return True, fn(self.app.handle, *a, **k)
        except AuthError as e:
            if e.code in ("expired", "disabled"): self.app.lock(str(e))
            elif e.code == "denied": self.app.toast.show("You don't have permission for that", "lock"); self.app.apply_perms()
            elif not quiet: messagebox.showerror("Admin", str(e), parent=self)
            return False, e

    def build(self):
        """(Re)build for the current user."""
        for w in self.winfo_children(): w.destroy()
        a = self.app; self.can_users, self.can_log = a.can("manage_users"), a.can("view_activity")
        top = ttk.Frame(self); top.pack(fill="x", padx=SP["xl"], pady=(SP["l"] + 4, SP["s"]))
        ttl = ttk.Frame(top); ttl.pack(side="left")
        ttk.Label(ttl, text="Administration", style="Title.TLabel").pack(anchor="w")
        ttk.Label(ttl, text="Who can use IR Lab, what each person may do, and everything that happened.", style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
        self.seg = ttk.Frame(top); self.seg.pack(side="right", anchor="s"); self.segb = {}
        secs = [s for s, ok in (("Users", self.can_users), ("Activity", self.can_log), ("Health", self.can_users), ("Settings", self.can_users)) if ok]
        for s, ic in (("Users", "users"), ("Activity", "history"), ("Health", "pulse"), ("Settings", "gear")):
            if s in secs: self.segb[s] = T.button(self.seg, s, lambda s=s: self.show(s), ic, "Seg.TButton"); self.segb[s].pack(side="left", padx=(SP["xs"], 0))
        self.body = ttk.Frame(self); self.body.pack(fill="both", expand=True, padx=SP["xl"], pady=(SP["s"], SP["l"]))
        self.panes = {}
        if secs: self.show(self.section if self.section in secs else secs[0])

    def show(self, sec):
        self.section = sec
        for s, b in self.segb.items(): b.config(style="SegOn.TButton" if s == sec else "Seg.TButton", image=T.icon({"Users": "users", "Activity": "history", "Health": "pulse", "Settings": "gear"}[s], "accent" if s == sec else "sub"))
        for p in self.panes.values(): p.pack_forget()
        if sec not in self.panes: self.panes[sec] = getattr(self, "_build_" + sec.lower())()
        self.panes[sec].pack(fill="both", expand=True); self.refresh()

    def refresh(self):
        if self.section == "Users": self.load_users()
        elif self.section == "Activity": self.load_log()
        elif self.section == "Health": self.panes["Health"].activate()
        elif self.section == "Settings": self.load_settings()

    def _build_health(self):
        import health_ui as H                                # imported here: health_ui itself uses this module
        return H.HealthPanel(self.body, self.app)

    # ------------------------------------------------------------------ users
    def _build_users(self):
        p = ttk.Frame(self.body); bar = ttk.Frame(p); bar.pack(fill="x", pady=(0, SP["s"]))
        self.ucount = ttk.Label(bar, style="Sub.TLabel"); self.ucount.pack(side="left")
        T.button(bar, "New user…", lambda: NewUser(self.app, self._created), "plus", "Accent.TButton", "white").pack(side="right")
        T.button(bar, "Refresh", self.load_users, "refresh", "Ghost.TButton").pack(side="right", padx=(0, SP["s"]))
        g = ttk.Frame(p); g.pack(fill="both", expand=True); g.columnconfigure(0, weight=3); g.columnconfigure(1, weight=2, minsize=360); g.rowconfigure(0, weight=1)
        lf = T.card(g); lf.grid(row=0, column=0, sticky="nsew", padx=(0, SP["m"]))
        cols = (("user", "Username", 130), ("name", "Name", 140), ("role", "Role", 100), ("status", "Status", 110), ("last", "Last sign-in", 120))
        self.utree = ttk.Treeview(lf, columns=[c for c, _, _ in cols], show="headings", selectmode="browse")
        for c, t, w in cols: self.utree.heading(c, text=t, anchor="w"); self.utree.column(c, width=w, anchor="w", stretch=c in ("name", "last"))
        self.utree.tag_configure("off", foreground=C["mute"]); self.utree.tag_configure("locked", background=C["warnbg"]); self.utree.tag_configure("me", font=(F, TY["body"], "bold"))
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.utree.yview); self.utree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); self.utree.pack(side="left", fill="both", expand=True)
        self.utree.bind("<<TreeviewSelect>>", lambda e: self._pick())
        self.detail = T.card(g); self.detail.grid(row=0, column=1, sticky="nsew")
        return p

    def _created(self, uid): self.sel_uid = uid; self.load_users()

    def load_users(self):
        ok, users = self.call(self.acc.list_users)
        if not ok: return
        self.users = users; t = self.utree; t.delete(*t.get_children()); me = self.app.handle.user_id if self.app.handle else None
        for u in users:
            status = "Disabled" if not u["active"] else "Locked" if u["locked"] else "Must change pw" if u["must_change"] else ("Online" if u["sessions"] else "Active")
            tags = tuple(x for x, on in (("off", not u["active"]), ("locked", u["locked"]), ("me", u["id"] == me)) if on)
            t.insert("", "end", iid=str(u["id"]), values=(u["username"] + ("  (you)" if u["id"] == me else ""), u["display"] if u["display"] != u["username"] else "", ROLE_LABEL[u["role"]], status, when(u["last_login"])), tags=tags)
        n_admin = sum(1 for u in users if u["role"] == "admin" and u["active"])
        self.ucount.config(text=f"{len(users)} user{'s' * (len(users) != 1)}   ·   {n_admin} active administrator{'s' * (n_admin != 1)}")
        if self.sel_uid is None or str(self.sel_uid) not in t.get_children(): self.sel_uid = me if me is not None and str(me) in t.get_children() else (users[0]["id"] if users else None)
        if self.sel_uid is not None: t.selection_set(str(self.sel_uid))
        self._detail()

    def _pick(self):
        s = self.utree.selection()
        if s and int(s[0]) != self.sel_uid: self.sel_uid = int(s[0]); self._detail()

    def _user(self): return next((u for u in self.users if u["id"] == self.sel_uid), None)

    def _detail(self):
        d = self.detail
        for w in d.winfo_children(): w.destroy()
        u = self._user()
        if not u: tk.Label(d, text="Select a user", bg=C["card"], fg=C["sub"], font=(F, TY["lead"])).pack(pady=SP["xl"]); return
        me = u["id"] == self.app.handle.user_id; box = tk.Frame(d, bg=C["card"]); box.pack(fill="both", expand=True, padx=SP["l"], pady=SP["l"])
        hd = tk.Frame(box, bg=C["card"]); hd.pack(fill="x")
        tk.Label(hd, image=T.icon("user", "accent", big=True), bg=C["soft"], padx=8, pady=8).pack(side="left", padx=(0, SP["m"]))
        nm = tk.Frame(hd, bg=C["card"]); nm.pack(side="left", fill="x", expand=True)
        tk.Label(nm, text=u["username"] + ("  (you)" if me else ""), bg=C["card"], fg=C["navy"], font=(F, TY["h2"], "bold"), anchor="w").pack(fill="x")
        bits = [f"created {when(u['created'])}", f"last sign-in {when(u['last_login'])}"] + ([f"{u['sessions']} open session{'s' * (u['sessions'] != 1)}"] if u["sessions"] else [])
        tk.Label(nm, text="  ·  ".join(bits), bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w").pack(fill="x")
        flags = [("This account is disabled. The user cannot sign in.", "bad")] * (not u["active"]) + [("Locked after too many wrong passwords.", "warn")] * u["locked"] + [("Must choose a new password at the next sign-in.", "info")] * u["must_change"]
        for text, kind in flags: note_box(box, text, kind)
        self.dname = tk.StringVar(value=u["display"] if u["display"] != u["username"] else "")
        field(box, "FULL NAME", self.dname)
        tk.Label(box, text="ROLE", bg=C["card"], fg=C["sub"], font=(F, TY["small"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], SP["xs"]))
        rr = tk.Frame(box, bg=C["card"]); rr.pack(fill="x"); self.drole = tk.StringVar(value=ROLE_LABEL[u["role"]])
        cb = ttk.Combobox(rr, textvariable=self.drole, values=[ROLE_LABEL[r] for r in ROLES], state="readonly", width=16, font=(F, TY["body"])); cb.pack(side="left")
        self.drtip = tk.Label(rr, bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=200); self.drtip.pack(side="left", padx=(SP["s"], 0), fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self._role_changed())
        tk.Label(box, text="PERMISSIONS", bg=C["card"], fg=C["sub"], font=(F, TY["small"], "bold"), anchor="w").pack(fill="x", pady=(SP["m"], SP["xs"]))
        self.pbox = tk.Frame(box, bg=C["card"]); self.pbox.pack(fill="x"); self.pvars, self.pchk, self.pmark = {}, {}, {}
        have = set(u["perms"])
        for p, (en, _ar) in PERMS.items():
            row = tk.Frame(self.pbox, bg=C["card"]); row.pack(fill="x")
            v = self.pvars[p] = tk.BooleanVar(value=p in have)
            self.pchk[p] = ttk.Checkbutton(row, text=en, variable=v, style="Card.TCheckbutton", command=self._marks); self.pchk[p].pack(side="left")
            self.pmark[p] = tk.Label(row, bg=C["card"], font=(F, TY["cap"], "bold"), anchor="w"); self.pmark[p].pack(side="left", padx=(SP["xs"], 0))
        self.ptip = tk.Label(box, bg=C["card"], fg=C["sub"], font=(F, TY["small"]), anchor="w", justify="left", wraplength=320); self.ptip.pack(fill="x", pady=(SP["xs"], 0))
        self._role_changed(initial=True)
        T.button(box, "Save changes", self.save_user, "check", "Accent.TButton", "white").pack(fill="x", pady=(SP["m"], 0))
        acts = tk.Frame(box, bg=C["card"]); acts.pack(fill="x", pady=(SP["s"], 0))
        r1, r2 = tk.Frame(acts, bg=C["card"]), tk.Frame(acts, bg=C["card"]); r1.pack(fill="x"); r2.pack(fill="x", pady=(SP["xs"], 0))
        T.button(r1, "Reset password…", self.reset_pw, "key").pack(side="left", padx=(0, SP["xs"]))
        if u["locked"]: T.button(r1, "Unlock", lambda: self._do(self.acc.unlock, "Unlocked"), "lock").pack(side="left", padx=(0, SP["xs"]))
        if u["sessions"] and not me: T.button(r1, "Sign out now", lambda: self._do(self.acc.kick, "Signed out"), "logout").pack(side="left")
        if not me:
            T.button(r2, "Enable" if not u["active"] else "Disable", self.toggle_active, "lock").pack(side="left", padx=(0, SP["xs"]))
            T.button(r2, "Delete…", self.delete_user, "trash", "Danger.TButton", "bad").pack(side="right")

    def _role_changed(self, initial=False):
        role = ROLE_OF[self.drole.get()]; u = self._user(); self.drtip.config(text=ROLE_TIP[role])
        if not initial:                                      # a new role starts from its defaults (custom grants / denies are cleared)
            for p, v in self.pvars.items(): v.set(p in ROLES[role])
        for p, c in self.pchk.items(): c.config(state="disabled" if role == "admin" else "normal")
        self.ptip.config(text="Administrators always have every permission." if role == "admin" else
                         "Ticked = allowed. Tick or untick to give this person more or less than the role." + ("" if initial or role == u["role"] else "  Role changed: permissions reset to the role's defaults."))
        self._marks()

    def _marks(self):
        role = ROLE_OF[self.drole.get()]; base = ROLES[role]
        for p, v in self.pvars.items():
            extra = role != "admin" and v.get() != (p in base)
            self.pmark[p].config(text=("ADDED" if v.get() else "REMOVED") if extra else "", fg=C["ok"] if v.get() else C["bad"])

    def save_user(self):
        u = self._user(); role = ROLE_OF[self.drole.get()]
        if not u: return
        checked = {p for p, v in self.pvars.items() if v.get()}; base = ROLES[role]
        grants, denies = (set(), set()) if role == "admin" else (checked - base, base - checked)
        if u["id"] == self.app.handle.user_id and u["role"] == "admin" and role != "admin" and \
                not messagebox.askyesno("Change your own role", "You are removing your own administrator role. You will lose access to this tab at once.\n\nContinue?", parent=self): return
        steps = []
        if (self.dname.get().strip() or u["username"]) != u["display"]: steps.append((self.acc.set_display, (u["id"], self.dname.get())))
        perm_step = (self.acc.set_permissions, (u["id"], grants, denies)); changed_perm = (sorted(grants), sorted(denies)) != (u["grants"], u["denies"])
        if role != u["role"]:          # to admin: clear extras first (admins cannot carry grants / denies); away from admin: role first
            steps += ([perm_step] if role == "admin" and changed_perm else []) + [(self.acc.set_role, (u["id"], role))] + ([perm_step] if role != "admin" and changed_perm else [])
        elif changed_perm: steps.append(perm_step)
        if not steps: return self.app.toast.show("Nothing to save", "check")
        for fn, args in steps:
            ok, _ = self.call(fn, *args)
            if not ok: break
        else: self.app.toast.show(f"Saved {u['username']}", "check")
        self.after_change()

    def after_change(self):
        """A change may affect the signed-in user (own role / name): refresh rights, header and this tab."""
        if self.app.handle is None: return
        self.app.perms_changed()
        if self.app.handle is not None and self.can_users and self.app.can("manage_users"): self.load_users()

    def _do(self, fn, msg):
        u = self._user(); ok, _ = self.call(fn, u["id"])
        if ok: self.app.toast.show(f"{msg}: {u['username']}", "check")
        self.after_change()

    def toggle_active(self):
        u = self._user()
        if u["active"] and not messagebox.askyesno("Disable user", f"Disable {u['username']}?\n\nThey are signed out at once and cannot sign in until you enable the account again.", parent=self): return
        self._do(lambda h, uid: self.acc.set_active(h, uid, not u["active"]), "Enabled" if not u["active"] else "Disabled")

    def reset_pw(self):
        u = self._user()
        if not messagebox.askyesno("Reset password", f"Give {u['username']} a new temporary password?\n\nThey are signed out and must choose their own password at the next sign-in.", parent=self): return
        pw = generate_password(); ok, _ = self.call(self.acc.reset_password, u["id"], pw)
        if ok: ShowSecret(self.app, "Temporary password", u["username"], pw)
        self.after_change()

    def delete_user(self):
        u = self._user()
        if not messagebox.askyesno("Delete user", f"Delete {u['username']} for good?\n\nTheir past activity stays in the log. To keep the account but block it, use Disable instead.", icon="warning", parent=self): return
        ok, _ = self.call(self.acc.delete_user, u["id"])
        if ok: self.sel_uid = None; self.app.toast.show(f"Deleted {u['username']}", "trash")
        self.after_change()

    # ------------------------------------------------------------------ activity
    def _build_activity(self):
        p = ttk.Frame(self.body)
        self.tiles = ttk.Frame(p); self.tiles.pack(fill="x", pady=(0, SP["m"])); self.tile = {}
        for i, (k, label, col, ic) in enumerate((("events", "Events", "violet", "layers"), ("logins", "Sign-ins", "ok", "users"), ("failed_logins", "Failed sign-ins", "orange", "lock"), ("denied", "Refused actions", "bad", "alert"))):
            self.tile[k] = T.tile(self.tiles, label, col, ic, first=i == 0)[1]
        fr = ttk.Frame(p); fr.pack(fill="x", pady=(0, SP["s"]))
        self.ftext = tk.StringVar(); sbar = T.SearchBar(fr, self.ftext, font=(F, TY["body"])); sbar.pack(side="left", fill="x", expand=True); sbar.entry.config(width=18)
        self.fuser, self.fact, self.fper, self.fbad = tk.StringVar(value=tr("Everyone")), tk.StringVar(value=ACTION_FILTER[0][0]), tk.StringVar(value=tr("Last 7 days")), tk.BooleanVar(value=False)
        self.cb_user = ttk.Combobox(fr, textvariable=self.fuser, state="readonly", width=14, font=(F, TY["body"])); self.cb_user.pack(side="left", padx=(SP["s"], 0))
        cba = ttk.Combobox(fr, textvariable=self.fact, values=[x for x, _ in ACTION_FILTER], state="readonly", width=20, font=(F, TY["body"])); cba.pack(side="left", padx=(SP["s"], 0))
        cbp = ttk.Combobox(fr, textvariable=self.fper, values=PERIODS, state="readonly", width=12, font=(F, TY["body"])); cbp.pack(side="left", padx=(SP["s"], 0))
        ttk.Checkbutton(fr, text="Failures only", variable=self.fbad, command=self.reload_log).pack(side="left", padx=(SP["s"], 0))
        for cb in (self.cb_user, cba, cbp): cb.bind("<<ComboboxSelected>>", lambda e: self.reload_log())
        self.ftext.trace_add("write", lambda *a: self._text_later())
        lf = T.card(p); lf.pack(fill="both", expand=True)
        cols = (("time", "Time", 130), ("user", "User", 110), ("action", "Action", 140), ("target", "On", 180), ("detail", "Details", 300))
        self.ltree = ttk.Treeview(lf, columns=[c for c, _, _ in cols], show="headings", selectmode="browse")
        for c, t, w in cols: self.ltree.heading(c, text=t, anchor="w"); self.ltree.column(c, width=w, anchor="w", stretch=c in ("target", "detail"))
        self.ltree.tag_configure("bad", background=C["badbg"], foreground=C["bad"]); self.ltree.tag_configure("odd", background=C["stripe"])
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.ltree.yview); self.ltree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); self.ltree.pack(side="left", fill="both", expand=True)
        self.ltree.bind("<Double-1>", lambda e: self._row_detail())
        bot = ttk.Frame(p); bot.pack(fill="x", pady=(SP["s"], 0))
        self.b_new = T.button(bot, "Newer", lambda: self._page(-1), "arrow_left", "Ghost.TButton"); self.b_new.pack(side="left")
        self.pinfo = ttk.Label(bot, style="Sub.TLabel"); self.pinfo.pack(side="left", padx=SP["s"])
        self.b_old = T.button(bot, "Older", lambda: self._page(1), "arrow_right", "Ghost.TButton", side="right"); self.b_old.pack(side="left")
        T.button(bot, "Export CSV…", self.export_log, "download").pack(side="right")
        T.button(bot, "Check integrity", self.verify, "shield").pack(side="right", padx=(0, SP["s"]))
        if self.can_users:
            self.keep = tk.StringVar(value=tr("90 days"))
            T.button(bot, "Delete older", self.purge, "trash", "Danger.TButton", "bad").pack(side="right", padx=(0, SP["s"]))
            ttk.Combobox(bot, textvariable=self.keep, values=tuple(tr(x) for x in ("30 days", "90 days", "180 days", "365 days")), state="readonly", width=9, font=(F, TY["body"])).pack(side="right", padx=(0, SP["xs"]))
            ttk.Label(bot, text="Keep", style="Sub.TLabel").pack(side="right", padx=(0, SP["xs"]))
        return p

    def _text_later(self):
        if self._tjob: self.after_cancel(self._tjob)
        self._tjob = self.after(300, self.reload_log)

    def flt(self):
        f = dict(action=dict(ACTION_FILTER)[self.fact.get()], since=since_of(self.fper.get()), text=self.ftext.get().strip() or None)
        if self.fuser.get() != tr("Everyone"): f["user"] = self.fuser.get()
        if self.fbad.get(): f["ok"] = False
        return {k: v for k, v in f.items() if v is not None}

    def reload_log(self): self._tjob = None; self.page = 0; self.load_log()

    def _page(self, step): self.page = max(0, self.page + step); self.load_log()

    def load_log(self):
        ok, names = self.call(self.acc.usernames)
        if not ok: return
        self.cb_user.config(values=[tr("Everyone")] + names)
        f = self.flt(); ok, total = self.call(self.acc.activity_count, **f)
        if not ok: return
        self.page = min(self.page, max(0, (total - 1) // PAGE)); _, rows = self.call(self.acc.activity, limit=PAGE, offset=self.page * PAGE, **f)
        _, summ = self.call(self.acc.summary, since=f.get("since"))
        t = self.ltree; t.delete(*t.get_children()); self.rows = {}
        for i, r in enumerate(rows or []):
            iid = str(r["id"]); self.rows[iid] = r
            t.insert("", "end", iid=iid, values=(when(r["ts"]), r["username"], ACTION_LABEL.get(r["action"], r["action"]), r["target"], r["detail"]), tags=("bad",) if not r["ok"] else (("odd",) if i % 2 else ()))
        for k, lb in self.tile.items(): lb.config(text=f"{(summ or {}).get(k, 0):,}")
        a = self.page * PAGE
        self.pinfo.config(text=f"{a + 1:,}–{a + len(rows or []):,} of {total:,}" if total else "Nothing matches these filters")
        self.b_new.config(state="normal" if self.page > 0 else "disabled"); self.b_old.config(state="normal" if a + PAGE < total else "disabled")

    def _row_detail(self):
        s = self.ltree.selection()
        if not s or s[0] not in self.rows: return
        r = self.rows[s[0]]
        messagebox.showinfo("Activity entry", f"#{r['id']}   {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r['ts']))}\nUser: {r['username']}\nAction: {ACTION_LABEL.get(r['action'], r['action'])}  ({r['action']})\n"
                            f"Result: {'ok' if r['ok'] else 'FAILED / refused'}\nOn: {r['target'] or '-'}\n\n{r['detail'] or ''}", parent=self)

    def verify(self):
        if not self.app.guard("view_activity"): return
        good, bad, n = self.acc.verify_log()
        if good: messagebox.showinfo("Activity log", f"All {n:,} entries are intact. Nothing was edited or removed.", parent=self)
        else: messagebox.showerror("Activity log", f"Entry #{bad} was edited, removed or moved (checked {n:,} entries).\nEverything before it is intact. Keep a copy of accounts.db for investigation.", parent=self)

    def export_log(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile="activity.csv", filetypes=[("CSV", "*.csv")])
        if not p: return
        try: ok, n = self.call(self.acc.export_activity, p, **self.flt())
        except OSError as e: return messagebox.showerror("Export", f"Could not save the file:\n{e}", parent=self)
        if ok: self.app.toast.show(f"Saved {n:,} rows to {os.path.basename(p)}", "download"); self.load_log()

    def purge(self):
        days = int(self.keep.get().split()[0])
        if not messagebox.askyesno("Delete old activity", f"Delete every entry older than {days} days?\n\nThis cannot be undone. Export a CSV first if you need them. The integrity check keeps working.", icon="warning", parent=self): return
        ok, n = self.call(self.acc.purge_activity, days)
        if ok: self.app.toast.show(f"Deleted {n:,} old entries", "trash"); self.load_log()

    # ------------------------------------------------------------------ settings
    def _build_settings(self):
        p = ttk.Frame(self.body); g = ttk.Frame(p); g.pack(fill="x", anchor="n"); g.columnconfigure(0, weight=1, uniform="s"); g.columnconfigure(1, weight=1, uniform="s")
        a = T.card(g); a.grid(row=0, column=0, sticky="nsew", padx=(0, SP["m"])); b = T.card(g); b.grid(row=0, column=1, sticky="nsew")
        ba, bb = tk.Frame(a, bg=C["card"]), tk.Frame(b, bg=C["card"]); ba.pack(fill="both", expand=True, padx=SP["l"], pady=SP["l"]); bb.pack(fill="both", expand=True, padx=SP["l"], pady=SP["l"])
        tk.Label(ba, text="Sign-in and activity rules", bg=C["card"], fg=C["navy"], font=(F, TY["h3"], "bold"), anchor="w").pack(fill="x")
        self.s_log = tk.BooleanVar(); self.s_vals = {}
        ttk.Checkbutton(ba, text="Record every search in the activity log", variable=self.s_log, style="Card.TCheckbutton").pack(anchor="w", pady=(SP["m"], 0))
        for key, label, opts in (("idle_minutes", "Sign out after this many idle minutes", (5, 10, 15, 30, 60, 120, 240)),
                                 ("max_attempts", "Wrong passwords before an account is locked", (3, 5, 10)), ("lock_minutes", "Lock for (minutes)", (1, 5, 15, 30, 60))):
            row = tk.Frame(ba, bg=C["card"]); row.pack(fill="x", pady=(SP["s"], 0)); v = self.s_vals[key] = tk.StringVar()
            tk.Label(row, text=label, bg=C["card"], fg=C["ink"], font=(F, TY["body"]), anchor="w").pack(side="left")
            ttk.Combobox(row, textvariable=v, values=[str(x) for x in opts], width=6, font=(F, TY["body"])).pack(side="right")
        self.s_err = tk.Label(ba, text="", bg=C["card"], fg=C["bad"], font=(F, TY["body"]), anchor="w"); self.s_err.pack(fill="x", pady=(SP["s"], 0))
        T.button(ba, "Save settings", self.save_settings, "check", "Accent.TButton", "white").pack(anchor="w", pady=(SP["xs"], 0))
        tk.Label(bb, text="Data and recovery", bg=C["card"], fg=C["navy"], font=(F, TY["h3"], "bold"), anchor="w").pack(fill="x")
        tk.Label(bb, text="Users and the activity log are kept in this folder (separate from the document library):", bg=C["card"], fg=C["sub"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(SP["m"], SP["xs"]))
        tk.Label(bb, text=self.acc.dir, bg=C["stripe"], fg=C["ink"], font=("Consolas", TY["body"]), anchor="w", justify="left", wraplength=380, padx=8, pady=6).pack(fill="x")
        cmd = f'python accounts.py reset-admin "{self.acc.dir}" <username>'
        tk.Label(bb, text="If every administrator is locked out, someone with access to this computer can run:", bg=C["card"], fg=C["sub"], font=(F, TY["body"]), anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(SP["m"], SP["xs"]))
        tk.Label(bb, text=cmd, bg=C["stripe"], fg=C["ink"], font=("Consolas", TY["small"]), anchor="w", justify="left", wraplength=380, padx=8, pady=6).pack(fill="x")
        T.button(bb, "Copy command", lambda: (self.app.clipboard_clear(), self.app.clipboard_append(cmd), self.app.toast.show("Command copied", "copy")), "copy", "Ghost.TButton").pack(anchor="w", pady=(SP["xs"], 0))
        return p

    def load_settings(self):
        self.s_log.set(self.acc.setting("log_searches")); self.s_err.config(text="")
        for k, v in self.s_vals.items(): v.set(str(self.acc.setting(k)))

    def save_settings(self):
        vals = {}
        for k, v in self.s_vals.items():
            try: vals[k] = int(v.get().strip())
            except ValueError: return self.s_err.config(text="Please enter whole numbers (1 to 1440).")
        changed = [(k, x) for k, x in list(vals.items()) + [("log_searches", self.s_log.get())] if x != self.acc.setting(k)]
        for k, x in changed:
            ok, e = self.call(self.acc.set_setting, k, x, quiet=True)
            if not ok: return self.s_err.config(text=str(e))
        self.s_err.config(text=""); self.app.toast.show("Settings saved" if changed else "Nothing to save", "check")
