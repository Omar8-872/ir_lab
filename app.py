"""IR Lab desktop app (Tkinter). Run: python app.py   (live search, 4 models side by side, highlighting)"""
import os, re, sys, csv, time, tempfile, threading, traceback, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import i18n; i18n.install()                                        # Arabic: translate + mirror the window (does nothing for English)
import engine as E, report
from session import Session, _OPS
import theme as T
from helptext import MODEL_TIP, OPTION_TIP
from accounts import Accounts, AuthError, PERMS
import admin_ui as A
import libsvc as LS, libui as LB, health_ui as H, howitworks as HW
from diagnostics import Diagnostics

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else BASE
SEED_DOCS, SEED_QRELS = os.path.join(BASE, "docs"), os.path.join(BASE, "qrels.json")    # bundled samples: copied into the workspace on the very first run only
LOG = os.path.join(OUT, "search_log.csv")
HIST = os.path.join(OUT, "history.json")
def load_history():
    try: return [x for x in E.json.load(open(HIST, encoding="utf-8")) if isinstance(x, str)][:15]
    except (OSError, ValueError): return []
def workspace_dir():
    """Where accounts.db lives: <program folder>/workspace, or %APPDATA%/IRLab (~/.irlab) when the program folder is read-only."""
    for d in (os.path.join(OUT, "workspace"), os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "IRLab" if os.environ.get("APPDATA") else ".irlab")):
        try:
            os.makedirs(d, exist_ok=True)
            with tempfile.TemporaryFile(dir=d): pass
            return d
        except OSError: continue
    return tempfile.mkdtemp(prefix="irlab-")
def heal_workspace(ws):
    """Start-up self-check (Part 6A): quick health check + housekeeping repairs. Never raises. -> (report or None, [repairs])"""
    try: return Diagnostics(ws, base_dir=OUT).self_heal()
    except Exception: return None, []

MODELS = (("boolean", "Boolean"), ("tfidf", "TF-IDF + cosine"), ("bm25", "BM25"), ("hybrid", "Hybrid · Boolean filter + BM25"))

class App(tk.Tk):
    def __init__(s, workspace=None):
        super().__init__(); ws = workspace or workspace_dir(); s.heal = heal_workspace(ws)          # 1. quick self-check + housekeeping
        s.lib = LS.LibraryService(ws, SEED_DOCS, SEED_QRELS, sessions=lambda: [s.S, s.S2]); s.docs, s.queries = s.lib.snapshot()   # 2. documents from the database (no file is read)
        s._sync_when_free, s._pollj = False, None
        s.title("IR Lab · Information Retrieval Studio"); T.setup(s); T.set_icon(s); s.hdr = T.header(s, len(s.docs), len(s.queries), on_help=lambda: s.help(), on_lang=s.switch_lang); s.minsize(900, 600)
        w, h = min(1280, s.winfo_screenwidth() - 40), min(840, s.winfo_screenheight() - 100)   # fit small laptop screens
        s.geometry(f"{w}x{h}+10+10")
        s.S = Session(s.docs, s.queries); s.S2 = Session(s.docs, s.queries); s.S2.k = 8; s.sv, s.sjob = tk.StringVar(value=""), None; s.history, s.job, s.out, s.last_text, s.sel, s.best_d = load_history(), None, None, None, None, None; s._help = None
        s.qv, s.live = tk.StringVar(), tk.BooleanVar(value=True)
        s.stem, s.stop = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        s.syn, s.title_w = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        s.k, s.k1, s.b = tk.DoubleVar(value=3), tk.DoubleVar(value=1.5), tk.DoubleVar(value=0.75)
        s.acc, s.handle, s.last_input, s._ping, s._perm_w, s._perm_m, s._tickjob = Accounts(ws), None, time.time(), 0.0, [], [], None
        s.health_full = None; s.user_chip(); s.health_chip()
        nb = s.nb = T.Nav(s); s.rep_done = False                      # packed after sign-in (the Gate fills the window until then)
        s.simple_tab, s.search_tab, s.bench_tab = ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb); s.admin_tab = A.AdminTab(nb, s); s.lib_tab = LB.LibraryTab(nb, s)
        s.tabs = ((s.simple_tab, "Simple", "bolt"), (s.search_tab, "Advanced", "sliders"), (s.bench_tab, "Benchmark", "chart"), (s.lib_tab, "Library", "folder"), (s.admin_tab, "Admin", "shield"))
        for tab, name, ic in s.tabs: nb.add(tab, text=f" {name} ", image=T.icon(ic), compound="left")
        nb.tab(s.admin_tab, state="hidden"); nb.tab(s.lib_tab, state="hidden")
        nb.bind("<<NotebookTabChanged>>", lambda e: s.tab_changed())
        s.toast = T.Toast(s)
        s.build_simple(); s.build_search(); s.build_bench(); s.q["values"] = s.vals()
        s.bind("<F1>", lambda e: s.help()); s.bind("<Control-e>", lambda e: s.export_results())
        s.bind("<Control-l>", lambda e: s.focus_query()); s.bind("<Control-o>", lambda e: s.open_folder())
        s.se.bind("<Return>", lambda e: s.simple_search(log=True)); s.se.bind("<Down>", lambda e: s.simple_move(1)); s.se.bind("<Up>", lambda e: s.simple_move(-1)); s.se.bind("<Escape>", lambda e: s.sv.set("")); s.sv.trace_add("write", lambda *x: s.simple_typed())
        s.q.bind("<Return>", lambda e: s.search(log=True)); s.q.bind("<Escape>", lambda e: s.qv.set(""))
        s.qv.trace_add("write", lambda *a: s.typed())
        s.qv.set("how does bm25 handle long documents"); s.simple_search(); s.tab_changed(); s.after(400, s._warm)
        for ev in ("<KeyPress>", "<ButtonPress>", "<MouseWheel>"): s.bind_all(ev, s._touch, add="+")
        s.protocol("WM_DELETE_WINDOW", s.on_close)
        s.lib.start("sync", why="startup")                                   # 3. in the background: look for changes + build the search index
        if s.lib.watch_wanted(): s.lib.set_watch(True)
        s._pollj = s.after(300, s._poll_lib)
        s.gate = A.Gate(s, s.acc, s.signed_in); s.gate.pack(fill="both", expand=True); s.gate.show()

    # ---------- accounts: sign-in, sign-out, permissions ----------
    def user_chip(s):
        """Header chip with the signed-in user; click = menu (change password, sign out)."""
        s.uchip = tk.Frame(s.hdr, bg=T.C["navy2"], cursor="hand2")
        s.uchip_i = tk.Label(s.uchip, image=T.icon("user", "white"), bg=T.C["navy2"], cursor="hand2"); s.uchip_i.pack(side="left", padx=(10, 4), pady=4)
        s.uchip_t = tk.Label(s.uchip, bg=T.C["navy2"], fg="white", font=(T.FONT, 9, "bold"), cursor="hand2"); s.uchip_t.pack(side="left", padx=(0, 10))
        s.umenu = tk.Menu(s, tearoff=0)
        for w in (s.uchip, s.uchip_i, s.uchip_t): w.bind("<Button-1>", s.user_menu)

    def paint_user(s, me):
        """Name + role in the header chip, coloured by role (administrator = gold, editor = teal, viewer = slate); the line under the header follows."""
        bg, fg, line = T.role_style(me["role"]); light = fg == "#ffffff"
        s.uchip.config(bg=bg); s.uchip_i.config(bg=bg, image=T.icon("user", "white" if light else "sub")); s.uchip_t.config(bg=bg, fg=fg, text=f"{me['display']}  \u00b7  {A.ROLE_LABEL[me['role']]}")
        s.hdr.line.config(bg=line)

    def switch_lang(s):
        """English <-> Arabic. Every widget has to be mirrored, so the program restarts itself (the choice is remembered)."""
        import subprocess
        if s.handle is not None and not messagebox.askokcancel("IR Lab", "IR Lab will restart to change the language. You will sign in again.\n\nContinue?"): return
        if not i18n.save(i18n.other()): return s.toast.show("Could not save the language choice", "alert")
        argv = [sys.executable] + ([] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])]) + sys.argv[1:]
        env = dict(os.environ); env.pop("IRLAB_LANG", None)
        try: subprocess.Popen(argv, env=env)
        except OSError as e: return messagebox.showerror("IR Lab", f"Could not restart the program:\n{e}")
        s.on_close()

    @property
    def out_dir(s):
        """Folder of history.json / search_log.csv (what the health checks look at)."""
        return os.path.dirname(HIST)

    def health_chip(s):
        """Header chip for administrators: Healthy / N warnings / N problems.  Click = Admin > Health."""
        s.hchip = tk.Frame(s.hdr, bg=T.C["navy2"], cursor="hand2")
        s.hchip_i = tk.Label(s.hchip, image=T.icon("shield", "sub"), bg=T.C["navy2"], cursor="hand2"); s.hchip_i.pack(side="left", padx=(10, 4), pady=4)
        s.hchip_t = tk.Label(s.hchip, text="Health", bg=T.C["navy2"], fg="white", font=(T.FONT, 9, "bold"), cursor="hand2"); s.hchip_t.pack(side="left", padx=(0, 10))
        for w in (s.hchip, s.hchip_i, s.hchip_t): w.bind("<Button-1>", lambda e: s.open_health())
        T.Tip(s.hchip_t, "Health of the program. Click for details.")
        s.set_health(*(s.heal or (None, [])))

    def set_health(s, report, repairs=(), full=False):
        """Update the chip from a report (start-up quick check, or a full check from the Health screen)."""
        if full: s.health_full = report
        kind, text = H.chip_of(report, repairs); bg = {"ok": T.C["ok"], "warn": T.C["warn"], "bad": T.C["bad"], "none": T.C["navy2"]}[kind]
        ic = ("check", "white") if kind == "ok" else ("alert", "white") if kind in ("warn", "bad") else ("shield", "sub")
        s.hchip.config(bg=bg); s.hchip_i.config(image=T.icon(*ic), bg=bg); s.hchip_t.config(text=text, bg=bg)

    def open_health(s):
        if s.handle is None or not s.can("manage_users"): return
        s.nb.select(s.admin_tab); s.admin_tab.show("Health")

    def user_menu(s, e=None):
        if s.handle is None: return
        try: me = s.acc.me(s.handle)
        except AuthError as err: return s.lock(str(err))
        m = s.umenu; m.delete(0, "end")
        m.add_command(label=f"{me['display']}  \u00b7  {A.ROLE_LABEL[me['role']]}", state="disabled"); m.add_separator()
        m.add_command(label="Change password\u2026", command=lambda: A.ChangePassword(s)); m.add_command(label="Sign out", command=lambda: s.lock(None, "Signed out."))
        try: m.tk_popup(s.uchip.winfo_rootx(), s.uchip.winfo_rooty() + s.uchip.winfo_height() + 4)
        finally: m.grab_release()

    def signed_in(s, h):
        """Called by the Gate: show the app for this user."""
        s.handle, s.last_input, s._ping = h, time.time(), time.time(); me = s.acc.me(h)
        s.paint_user(me); s.uchip.pack(side="right", padx=(0, 6), before=s.hdr.chips[0].master)
        s.gate.pack_forget(); s.nb.pack(fill="both", expand=True); s.nb.select(s.simple_tab)
        s.admin_tab.section = None; s.apply_perms(rebuild=True); s.simple_search(); s.search(); s.se.focus_set(); s.tab_changed()
        s.toast.show(f"Welcome, {me['display']}", "user"); s._tick()

    def lock(s, why=None, note=None):
        """Sign out (button, idle timeout, account disabled ...) and go back to the sign-in screen. Typed queries are cleared."""
        name = s.handle.username if s.handle else ""
        if s.handle is not None: s.acc.logout(s.handle)
        s.handle = None
        if s._tickjob: s.after_cancel(s._tickjob); s._tickjob = None
        if s._help is not None:
            try: s._help.destroy()
            except Exception: pass
            s._help = None
        s.sv.set(""); s.qv.set(""); s.hdr.line.config(bg=T.C["accent"]); s.uchip.pack_forget(); s.hchip.pack_forget(); s.nb.pack_forget(); s.nb.tab(s.admin_tab, state="hidden")
        s.gate.pack(fill="both", expand=True); s.gate.show("login", username=name, note=note or why or "", note_kind="info" if note else "warn")

    def _touch(s, e=None):
        """Any key / click counts as activity; once a minute it also keeps the server-side session alive."""
        s.last_input = time.time()
        if s.handle is not None and s.last_input - s._ping > 60:
            s._ping = s.last_input
            try: s.acc.me(s.handle)
            except AuthError as err: s.lock(str(err))

    def _tick(s):
        """Every 20 s: idle timeout, and sessions ended elsewhere (disabled account, password reset, 'sign out now')."""
        s._tickjob = None
        if s.handle is None: return
        idle_min = s.acc.setting("idle_minutes"); st = s.acc.session_state(s.handle)
        if time.time() - s.last_input > idle_min * 60:
            s.acc._log(s.handle, "session_expired", "", f"{idle_min} minutes without activity"); return s.lock(None, f"You were signed out after {idle_min} minutes without activity.")
        if st == "disabled": return s.lock("This account was disabled by an administrator.")
        if st == "expired": return s.lock("Your session was ended (password reset or signed out by an administrator). Please sign in again.")
        s._tickjob = s.after(20000, s._tick)

    def can(s, perm):
        """Quiet check (greys out buttons, never logs)."""
        return s.handle is not None and s.acc.can(s.handle, perm)

    def guard(s, perm):
        """Check before an action: refused -> toast + logged; expired session -> back to sign-in."""
        if s.handle is None: return False
        try: s.acc.require(s.handle, perm); return True
        except AuthError as e:
            if e.code == "denied": s.toast.show("\u0644\u064a\u0633 \u0644\u062f\u064a\u0643 \u0635\u0644\u0627\u062d\u064a\u0629: " + PERMS[perm][1] if i18n.rtl() else f"You don't have permission to {PERMS[perm][0].lower()}", "lock"); s.apply_perms()
            else: s.lock(str(e))
            return False

    def allowed(s, perm):
        """Like guard() but silent on 'denied' (used by live search / reading, which run on every keystroke)."""
        if s.handle is None: return False
        try: return perm in s.acc.me(s.handle)["perms"]
        except AuthError as e: s.after(0, lambda: s.lock(str(e))); return False

    def record(s, action, target="", detail="", ok=True):
        if s.handle is None: return
        try: s.acc.record(s.handle, action, target, detail, ok)
        except AuthError as e: s.lock(str(e))

    def gated(s, widget, perm):
        s._perm_w.append((widget, perm)); return widget

    def apply_perms(s, rebuild=False):
        """Grey out what the user may not do, hide Benchmark / Admin tabs without the permission."""
        if s.handle is None: return
        try: perms = set(s.acc.me(s.handle)["perms"])
        except AuthError as e: return s.lock(str(e))
        for w, p in s._perm_w: w.config(state="normal" if p in perms else "disabled")
        for m, i, p in s._perm_m: m.entryconfig(i, state="normal" if p in perms else "disabled")
        for e in (s.se, s.q): e.config(state="normal" if "search" in perms else "disabled")
        s.nb.tab(s.bench_tab, state="normal" if "benchmark" in perms else "hidden")
        adm = bool(perms & {"manage_users", "view_activity"}); was = getattr(s, "_adm_perms", None); s._adm_perms = perms & {"manage_users", "view_activity"}
        if "manage_users" in perms: s.hchip.pack(side="right", padx=(0, 6), before=s.hdr.chips[0].master)
        else: s.hchip.pack_forget()
        s.nb.tab(s.admin_tab, state="normal" if adm else "hidden"); s.nb.tab(s.lib_tab, state="normal" if "manage_docs" in perms else "hidden")
        if adm and (rebuild or was != s._adm_perms): s.admin_tab.build()
        cur = s.cur_tab()
        if (cur is s.bench_tab and "benchmark" not in perms) or (cur is s.admin_tab and not adm) or (cur is s.lib_tab and "manage_docs" not in perms): s.nb.select(s.simple_tab)
        if "search" not in perms: s.dym.show(None); s.put(s.sres, "Your account cannot search. Ask an administrator for the Search permission.")

    def perms_changed(s):
        """After an admin edits users: the signed-in user may have changed too (own role / name)."""
        if s.handle is None: return
        try: me = s.acc.me(s.handle)
        except AuthError as e: return s.lock(str(e))
        s.paint_user(me); s.apply_perms()

    def on_close(s):
        if s.handle is not None: s.acc.logout(s.handle)
        if s._pollj:
            try: s.after_cancel(s._pollj)
            except Exception: pass
            s._pollj = None
        try: s.lib.close()                                                    # stops the watcher, waits for a running job
        except Exception: pass
        s.acc.close(); s.destroy()

    def cur_tab(s):
        """The selected tab's frame (compared with `is`, so adding a tab never shifts the numbers)."""
        i = s.nb.index("current"); return s.tabs[i][0] if 0 <= i < len(s.tabs) else s.simple_tab

    def tab_changed(s):
        """Selected tab gets the indigo icon, the others the quiet grey one; Benchmark runs the first time it is opened."""
        cur = s.nb.index("current")
        for i, (tab, name, ic) in enumerate(s.tabs): s.nb.tab(tab, image=T.icon(ic, T.TAB_COLOR.get(name, "accent") if i == cur else "sub"))
        if s.handle is None: return
        tab = s.cur_tab()
        if tab is s.bench_tab and not s.rep_done: s.bench()
        if tab is s.admin_tab: s.admin_tab.refresh()
        if tab is s.lib_tab and s.can("manage_docs"): s.lib_tab.refresh()

    def _warm(s):
        """Build the spelling tables in the background so the first typo is answered instantly."""
        s._warm_thread = threading.Thread(target=lambda: [x.warm_spelling() for x in (s.S2, s.S)], daemon=True); s._warm_thread.start()

    def apply_suggestion(s, text):
        """Click on 'Did you mean ...': run the corrected query in the tab that is open."""
        if s.nb.index("current") == 1: s.qv.set(text); s.search(log=True)
        else: s.sv.set(text); s.simple_search(log=True)
        s.toast.show("Search corrected", "check")

    # ---------- simple view ----------
    def build_simple(s):
        t, card = s.simple_tab, T.C["card"]; s._stag = {}
        top = ttk.Frame(t); top.pack(fill="x", padx=28, pady=(20, 6))
        head = ttk.Frame(top); head.pack(fill="x")
        ttl = ttk.Frame(head); ttl.pack(side="left")
        ttk.Label(ttl, text="Find the right document, fast", style="Title.TLabel").pack(anchor="w")
        ttk.Label(ttl, style="Sub.TLabel", text="Type a question or a few words. IR Lab ranks the documents and shows the sentence that answers it.").pack(anchor="w", pady=(2, 0))
        T.button(head, "Advanced view", lambda: s.nb.select(s.search_tab), "arrow_right", "Ghost.TButton", side="right").pack(side="right", anchor="n")
        s.gated(T.button(head, "Open my folder\u2026", s.open_folder, "folder"), "manage_docs").pack(side="right", anchor="n", padx=(0, 6))
        row = ttk.Frame(top); row.pack(fill="x", pady=(14, 0))
        s.sbar = T.SearchBar(row, s.sv); s.sbar.pack(side="left", fill="x", expand=True); s.se = s.sbar.entry
        s.gated(T.button(row, "Search", lambda: s.simple_search(log=True), "search", "Accent.TButton", "white"), "search").pack(side="left", padx=(10, 0))
        s.dym = T.Banner(top, s.apply_suggestion); s.dym.pack(fill="x")
        s.chipbar = ttk.Frame(top); s.chipbar.pack(fill="x", pady=(10, 0)); s.simple_chips()
        s.sinfo = ttk.Label(t, style="Sub.TLabel"); s.sinfo.pack(anchor="w", padx=30, pady=(10, 4))
        body = ttk.Frame(t); body.pack(fill="both", expand=True, padx=28, pady=(0, 16))
        body.columnconfigure(0, weight=1, uniform="c"); body.columnconfigure(1, weight=1, uniform="c"); body.rowconfigure(1, weight=1)
        def pane(col, caption):
            gap = 0 if col == 0 else 12
            hd = ttk.Frame(body); hd.grid(row=0, column=col, sticky="ew", padx=(gap, 0), pady=(0, 4))
            ttk.Label(hd, text=caption, style="Cap.TLabel").pack(side="left")
            fr = T.card(body); fr.grid(row=1, column=col, sticky="nsew", padx=(gap, 0))
            tx = tk.Text(fr, wrap="word", state="disabled", relief="flat", bg=card, fg=T.C["ink"], font=(T.FONT, 11), padx=16, pady=10, highlightthickness=0, spacing3=2)
            sb = ttk.Scrollbar(fr, orient="vertical", command=tx.yview); tx.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); tx.pack(side="left", fill="both", expand=True)
            return tx, hd
        s.sres, _ = pane(0, "RESULTS"); s.sdoc, dh = pane(1, "DOCUMENT")
        s.scopy = T.button(dh, "Copy text", s.copy_doc, "copy", "Ghost.TButton"); s.scopy.pack(side="right")
        s.sres.tag_configure("title", font=(T.FONT, 12, "bold"), foreground=T.C["navy"], spacing1=10); s.sres.tag_configure("snip", foreground=T.C["ink"], lmargin1=24, lmargin2=24)
        s.sres.tag_configure("meta", foreground=T.C["sub"], font=(T.FONT, 9), spacing3=8, lmargin1=24, lmargin2=24)
        s.sres.tag_configure("meter", foreground=T.C["accent"], font=(T.FONT, 9), spacing3=8)
        s.sres.tag_configure("empty", foreground=T.C["sub"], font=(T.FONT, 11), spacing1=8)
        s.sdoc.tag_configure("title", font=(T.FONT, 14, "bold"), foreground=T.C["navy"], spacing3=6); s.sdoc.tag_configure("hit", background=T.C["hit"]); s.sdoc.tag_configure("rtl", justify="right")

    def copy_doc(s):
        txt = s.sdoc.get("1.0", "end-1c").strip()
        if not txt: return
        s.clipboard_clear(); s.clipboard_append(txt); s.scopy.config(text="Copied", image=T.icon("check", "ok")); s.toast.show("Document text copied")
        s.after(1500, lambda: s.scopy.config(text="Copy text", image=T.icon("copy")))

    def simple_chips(s):
        for w in s.chipbar.winfo_children(): w.destroy()
        qs = [x["text"] for x in s.queries[:3]]
        if qs: ttk.Label(s.chipbar, text=" Try", style="Sub.TLabel", image=T.icon("sparkle", "accent"), compound="left").pack(side="left", padx=(0, 8))
        for q in qs: ttk.Button(s.chipbar, text=q if len(q) <= 30 else q[:29] + "\u2026", style="Chip.TButton", command=lambda q=q: (s.sv.set(q), s.simple_search(log=True))).pack(side="left", padx=(0, 6))

    def simple_typed(s):
        if s.sjob: s.after_cancel(s.sjob)
        s.sjob = s.after(300, s.simple_search)

    def simple_search(s, log=False):
        if s.sjob: s.after_cancel(s.sjob); s.sjob = None
        if not s.allowed("search"):
            if s.handle is not None: s.put(s.sres, "Your account cannot search. Ask an administrator for the Search permission.")
            return
        text = s.sv.get().strip(); S = s.S2; o = S.search(text)
        r = o["res"]["bm25"]; tx = s.sres; s._stag = {}
        if log and text: s.record("search", text[:200], f"simple · {o['total']['bm25']} results")
        tx.config(state="normal"); tx.delete("1.0", "end"); s.dym.show(o["suggest"]); s._order = [d for d, _, _ in r]; s._seld = None
        if not s.docs: s.sinfo.config(text=""); tx.insert("end", "The library is empty.\n" + ("Open the Library tab and add a folder with your documents." if s.can("manage_docs") else "Ask an administrator to add a folder with documents."), "empty")
        elif not text: s.sinfo.config(text=""); tx.insert("end", "Your results will appear here.\nTry one of the examples above, or type your own question.", "empty")
        elif not r:
            msg = "No matching documents."; u = o["unknown"]
            msg += (f" '{u[0][0]}' is not in any document" + (f" - did you mean '{o['suggest'] or u[0][1]}'?" if u[0][1] else ".")) if u else " Try different or fewer words."
            s.sinfo.config(text=""); tx.insert("end", msg, "empty")
        else:
            s.sinfo.config(text=f"Best {len(r)} of {o['total']['bm25']} matching documents   ·   {o['ms']:.0f} ms   ·   click a result to read it")
            top = r[0][1] or 1
            for i, (d, sc, _) in enumerate(r, 1):
                tag = f"r{i}"; s._stag[d] = tag; n = max(1, min(5, round(5 * sc / top)))
                tx.insert("end", f"{i}.  {S.docs[d]['title']}\n", ("title", tag)); tx.insert("end", S.snippet(d, text) + "\n", ("snip", tag))
                tx.insert("end", "match  ", ("meta", tag)); tx.insert("end", "\u25cf" * n + "\u25cb" * (5 - n) + "\n", ("meter", tag))
                tx.tag_bind(tag, "<Button-1>", lambda e, d=d: s.simple_open(d)); tx.tag_bind(tag, "<Enter>", lambda e, d=d, tg=tag: s._hover(d, tg, True)); tx.tag_bind(tag, "<Leave>", lambda e, d=d, tg=tag: s._hover(d, tg, False))
        tx.config(state="disabled")
        if r: s.simple_open(r[0][0])
        else: s.sdoc.config(state="normal"); s.sdoc.delete("1.0", "end"); s.sdoc.config(state="disabled")

    def _hover(s, d, tag, on):
        s.sres.config(cursor="hand2" if on else "")
        if d != s._seld: s.sres.tag_configure(tag, background=T.C["hover"] if on else T.C["card"])

    def simple_move(s, step):
        """Up / Down in the search box walk through the results."""
        if not getattr(s, "_order", None): return "break"
        i = s._order.index(s._seld) + step if s._seld in s._order else 0
        s.simple_open(s._order[max(0, min(len(s._order) - 1, i))]); return "break"

    def simple_open(s, d):
        s._seld = d
        if not s.allowed("read_docs"):
            for dd, tg in s._stag.items(): s.sres.tag_configure(tg, background=T.C["sel"] if dd == d else T.C["card"])
            return s.put(s.sdoc, "Your account can see which documents match, but not open them.\nAsk an administrator for the 'Read documents' permission.")
        for dd, tg in s._stag.items(): s.sres.tag_configure(tg, background=T.C["sel"] if dd == d else T.C["card"])
        title, body, spans = s.S2.preview(d, s.sv.get().strip()); tx = s.sdoc
        tx.config(state="normal"); tx.delete("1.0", "end"); tx.insert("end", title + "\n", "title"); pos = 0
        for a0, b0 in spans: tx.insert("end", body[pos:a0]); tx.insert("end", body[a0:b0], "hit"); pos = b0
        tx.insert("end", body[pos:])
        if re.search(r"[\u0600-\u06FF]", body): tx.tag_add("rtl", "1.0", "end")
        tx.config(state="disabled")

    def focus_query(s):
        e = s.se if s.nb.index("current") == 0 else s.q
        e.focus_set(); e.select_range(0, "end")

    # ---------- layout ----------
    def build_search(s):
        t = s.search_tab; top = ttk.Frame(t); top.pack(fill="x", padx=16, pady=(14, 4))
        ttk.Label(top, text="QUERY", style="Cap.TLabel").pack(side="left")
        s.q = ttk.Combobox(top, textvariable=s.qv, values=[x["text"] for x in s.queries], font=(T.FONT, 12))
        s.q.pack(side="left", fill="x", expand=True, padx=10); s.q.bind("<<ComboboxSelected>>", lambda e: s.search(log=True))
        s.gated(T.button(top, "Search", lambda: s.search(log=True), "search", "Accent.TButton", "white"), "search").pack(side="left")
        T.button(top, "Clear", lambda: s.qv.set(""), "x", "Ghost.TButton").pack(side="left", padx=(4, 0))
        more = ttk.Menubutton(top, text="More", image=T.icon("chevron_down"), compound="right"); menu = tk.Menu(more, tearoff=0); more.config(menu=menu); more.pack(side="left", padx=(6, 0))
        for i, (label, fn, perm) in enumerate((("Open my folder\u2026   Ctrl+O", s.open_folder, "manage_docs"), ("Export results\u2026   Ctrl+E", s.export_results, "export"), ("Export search log\u2026", s.export, "export"), ("Help   F1", s.help, None))):
            menu.add_command(label=label, command=fn)
            if perm: s._perm_m.append((menu, i, perm))
        opt = ttk.Frame(t); opt.pack(fill="x", padx=16, pady=2)
        for text, var in (("live search", s.live), ("stemming", s.stem), ("stop words", s.stop), ("synonyms", s.syn), ("title x3", s.title_w)):
            cb = ttk.Checkbutton(opt, text=text, variable=var, command=s.options); cb.pack(side="left", padx=(0, 10)); T.Tip(cb, OPTION_TIP[text])
        T.button(opt, "Help  F1", s.help, "help", "Ghost.TButton").pack(side="right")
        T.button(opt, "Simple view", lambda: s.nb.select(s.simple_tab), "arrow_left", "Ghost.TButton").pack(side="right")
        opt2 = ttk.Frame(t); opt2.pack(fill="x", padx=16, pady=(0, 2))
        for name, var, lo, hi, step, nd in (("top-k", s.k, 1, 10, 1, 0), ("k1", s.k1, 0, 3, .1, 1), ("b", s.b, 0, 1, .05, 2)):
            sl = T.Slider(opt2, name, var, lo, hi, step, nd, s.options); sl.pack(side="left", padx=(0, 22)); sl.tip(OPTION_TIP[name])
        hr = ttk.Frame(t); hr.pack(fill="x", padx=16, pady=2)
        s.hint = ttk.Label(hr, style="Sub.TLabel", image=T.icon("bulb", "gold"), compound="left"); s.hint.pack(side="left", padx=(2, 0))
        s.dym2 = T.Banner(hr, s.apply_suggestion); s.dym2.pack(side="left", padx=(12, 0))
        s.best = tk.Frame(t, bg=T.C["top"], highlightbackground=T.C["line"], highlightthickness=1, cursor="hand2"); s.best.pack(fill="x", padx=16, pady=(2, 8))
        tk.Frame(s.best, bg=T.C["gold"], width=5).pack(side="left", fill="y")
        tk.Label(s.best, image=T.icon("star", "gold", big=True), bg=T.C["top"], cursor="hand2").pack(side="left", padx=(12, 0))
        bx = tk.Frame(s.best, bg=T.C["top"]); bx.pack(side="left", fill="x", expand=True, padx=12, pady=6); s._bw = 0
        s.best_t = tk.Label(bx, bg=T.C["top"], fg=T.C["navy"], font=(T.FONT, 12, "bold"), anchor="w", justify="left", cursor="hand2"); s.best_t.pack(fill="x")
        s.best_s = tk.Label(bx, bg=T.C["top"], fg=T.C["ink"], font=(T.FONT, 10), anchor="w", justify="left", cursor="hand2"); s.best_s.pack(fill="x")
        def fit(e):
            if abs(e.width - s._bw) > 4: s._bw = e.width; s.best_t.config(wraplength=max(300, e.width - 8)); s.best_s.config(wraplength=max(300, e.width - 8))
        bx.bind("<Configure>", fit)
        for w in (s.best, bx, s.best_t, s.best_s): w.bind("<Button-1>", lambda e: s.best_d and s.pick("bm25", s.best_d))
        sf = ttk.Frame(t); sf.pack(side="bottom", fill="x", padx=16, pady=(0, 8))
        s.status = ttk.Label(sf, style="Sub.TLabel"); s.status.pack(side="left")
        ttk.Label(sf, style="Sub.TLabel", text="Ctrl+L focus   ·   Esc clear   ·   Enter = search + log   ·   double-click = judge").pack(side="right")
        bot = ttk.Frame(t); bot.pack(side="bottom", fill="x", padx=14, pady=6); bot.columnconfigure(1, weight=1)
        s.pw = ttk.PanedWindow(t, orient="horizontal"); s.pw.pack(fill="both", expand=True, padx=14)
        s.trees, s.cnt, s.met = {}, {}, {}
        for key, title in (MODELS[::-1] if i18n.rtl() else MODELS):
            col, card = T.MODEL_COLOR[key], T.C["card"]
            f = tk.Frame(s.pw, bg=card, highlightbackground=T.C["line"], highlightthickness=1); s.pw.add(f, weight=1)
            tk.Frame(f, bg=col, height=4).pack(fill="x")
            tl = tk.Label(f, text=title, bg=card, fg=col, font=(T.FONT, 11, "bold"), anchor="w"); tl.pack(fill="x", padx=8, pady=(6, 0)); T.Tip(tl, MODEL_TIP[key])
            s.cnt[key] = tk.Label(f, bg=card, fg=T.C["sub"], font=(T.FONT, 9), anchor="w", justify="left", wraplength=250); s.cnt[key].pack(fill="x", padx=8)
            tw = tk.Frame(f, bg=card); tw.pack(fill="both", expand=True, padx=4, pady=4)
            tr = ttk.Treeview(tw, columns=("rel", "score"), height=3, selectmode="browse")
            tr.heading("#0", text="Document", anchor="w"); tr.heading("rel", text="Rel."); tr.heading("score", text="Score")
            tr.column("#0", width=140, stretch=True); tr.column("rel", width=44, anchor="center", stretch=False); tr.column("score", width=60, anchor="e", stretch=False)
            tr.tag_configure("rel", background=T.C["okbg"]); tr.tag_configure("odd", background=T.C["stripe"]); tr.tag_configure("top", background=T.C["top"], font=(T.FONT, 10, "bold"))
            sb = ttk.Scrollbar(tw, orient="vertical", command=tr.yview); tr.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); tr.pack(side="left", fill="both", expand=True)
            tr.bind("<<TreeviewSelect>>", lambda e, k=key: s.on_select(k)); tr.bind("<Double-1>", lambda e, k=key: s.toggle(e, k))
            s.met[key] = tk.Label(f, bg=card, fg=T.C["ok"], font=(T.FONT, 10, "bold"), anchor="w"); s.met[key].pack(fill="x", padx=8, pady=(0, 6)); s.trees[key] = tr
        def textbox(col, **kw):
            fr = tk.Frame(bot, bg="white", highlightbackground=T.C["line"], highlightthickness=1); fr.grid(row=1, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0))
            tx = tk.Text(fr, height=6, wrap="word", state="disabled", relief="flat", bg="white", fg=T.C["ink"], font=(T.FONT, 10), padx=10, pady=8, highlightthickness=0, **kw)
            sb = ttk.Scrollbar(fr, orient="vertical", command=tx.yview); tx.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y"); tx.pack(side="left", fill="both", expand=True); return tx
        s.why = textbox(0, width=48); s.doc = textbox(1)
        for c, txt in ((0, "WHY THIS RANK"), (1, "DOCUMENT  (query words highlighted)")):
            tk.Label(bot, text=txt, bg=T.C["bg"], fg=T.C["sub"], font=(T.FONT, 8, "bold"), anchor="w").grid(row=0, column=c, sticky="w", padx=(0 if c == 0 else 6, 0), pady=(0, 3))
        s.doc.tag_configure("rtl", justify="right"); s.doc.tag_configure("hit", background=T.C["hit"]); s.doc.tag_configure("title", font=(T.FONT, 12, "bold"), foreground=T.C["navy"])
        s.put(s.why, "Select a result to see why it was ranked there; the document opens on the right with your query words highlighted.\nDouble-click a result to mark it relevant (green); P / R / F1 appear under each list. Picking a sample query loads its judgments.\nExact phrase: put words in quotes, e.g. \"stop words\".  Press F1 for a plain-language guide.")

    # ---------- events ----------
    def typed(s):
        if s.live.get(): s.schedule(250)
    def options(s): s.schedule(60)
    def schedule(s, ms):
        if s.job: s.after_cancel(s.job)
        s.job = s.after(ms, s.search)

    def search(s, log=False):
        if s.job: s.after_cancel(s.job); s.job = None
        if not s.allowed("search"): return
        S = s.S; S.stem, S.stop = s.stem.get(), s.stop.get(); S.expand, S.boost = s.syn.get(), 3 if s.title_w.get() else 1
        S.k, S.k1, S.b = int(round(s.k.get())), round(s.k1.get(), 2), round(s.b.get(), 2)
        text = s.qv.get().strip()
        if text != s.last_text: S.rel = S.judged(text); s.last_text = text
        s.out = S.search(text); s.refresh()
        if log and text: s.record("search", text[:200], "advanced · " + ", ".join(f"{m} {s.out['total'][m]}" for m, _ in MODELS))
        if log and text:
            try:
                for m, _ in MODELS: E.log_search(LOG, text, m)
            except OSError: pass   # read-only folder (e.g. exe in Program Files): searching must still work
            if text not in s.history: s.history = ([text] + s.history)[:15]; s.q["values"] = s.vals(); s.save_history()

    def refresh(s):
        o, S = s.out, s.S; keep = s.sel; s.update_best()
        for m, _ in MODELS:
            tr = s.trees[m]; tr.delete(*tr.get_children())
            for i, (d, sc, _) in enumerate(o["res"][m], 1):
                tr.insert("", "end", iid=d, text=f"{i}. {S.docs[d]['title']}", values=("✔" if d in S.rel else "", f"{sc:.3f}" if sc else "-"), tags=("rel",) if d in S.rel else (("top",) if i == 1 and sc else ("odd",) if i % 2 == 0 else ()))
            n, tot = len(o["res"][m]), o["total"][m]
            note = f"{n} shown" + (f" of {tot}" if tot > n else "")
            if m in ("boolean", "hybrid") and tot == 0 and o["unknown"]:
                w, g = o["unknown"][0]; note = f"'{w}' is not in any document" + (f" - did you mean '{o['suggest'] or g}'?" if g else "")
            elif m in ("boolean", "hybrid") and tot == 0 and o["text"] and not o["error"] and not _OPS.search(o["text"]):
                note = "no document has ALL the words: put OR between them"
            s.cnt[m].config(text=note)
            p = S.metrics(o, m); s.met[m].config(text=f"P {p[0]:.2f}   R {p[1]:.2f}   F1 {p[2]:.2f}" if p else "double-click to judge")
        s.dym2.show(o["suggest"]); s.hint.config(text=" " + o["hint"] + (f"   |   synonyms added: {', '.join(o['added'])}" if o.get("added") else "")); s.status.config(text=f"{o['ms']:.1f} ms" + (f"   |   {o['error']}" if o["error"] else ""))
        if keep and keep[1] in s.trees[keep[0]].get_children(): s.trees[keep[0]].selection_set(keep[1])
        else: s.sel = None; s.put(s.doc, ""); s.put(s.why, "")

    def on_select(s, m):
        sel = s.trees[m].selection()
        if not sel: return
        d = sel[0]; s.sel = (m, d)
        if not s.allowed("read_docs"): return s.put(s.doc, "Your account can see which documents match, but not open them."), s.put(s.why, "")
        for k, tr in s.trees.items():
            if k != m and tr.selection(): tr.selection_remove(*tr.selection())
        why = next(w for x, _, w in s.out["res"][m] if x == d)
        s.put(s.why, f"{s.S.docs[d]['title']}  [{m}]\n" + "\n".join(why))
        title, body, spans = s.S.preview(d, s.out["text"])
        s.doc.config(state="normal"); s.doc.delete("1.0", "end"); s.doc.insert("end", title + "\n", "title"); pos = 0
        for a, b in spans: s.doc.insert("end", body[pos:a]); s.doc.insert("end", body[a:b], "hit"); pos = b
        s.doc.insert("end", body[pos:])
        if re.search(r"[\u0600-\u06FF]", body): s.doc.tag_add("rtl", "1.0", "end")   # Arabic documents read right-to-left
        s.doc.config(state="disabled")

    def report_callback_exception(s, exc, val, tb):
        if isinstance(val, AuthError) and val.code in ("expired", "disabled"): return s.lock(str(val))
        traceback.print_exception(exc, val, tb); s.status.config(text=f"Error: {val}")

    def vals(s): return s.history + [x["text"] for x in s.queries if x["text"] not in s.history]
    def save_history(s):
        try: E.json.dump(s.history, open(HIST, "w", encoding="utf-8"), ensure_ascii=False)
        except OSError: pass   # read-only folder: history is a convenience only

    def pick(s, m, d):
        tr = s.trees[m]
        if d in tr.get_children(): tr.selection_set(d); tr.see(d)

    def update_best(s):
        o, S = s.out, s.S
        if not o["text"]: title, sn, s.best_d = "Start by typing a question above", f"IR Lab searches {len(S.docs)} documents and ranks them four different ways. Press F1 for a simple explanation.", None
        elif o["res"]["bm25"]:
            d = s.best_d = o["res"]["bm25"][0][0]; title, sn = "Best match:  " + S.docs[d]["title"], S.snippet(d, o["text"])
        else: title, sn, s.best_d = "No matching document", o["hint"], None
        s.best_t.config(text=title); s.best_s.config(text=sn)

    def export_results(s):
        if not s.guard("export"): return
        if not s.out or not s.out["text"]: return messagebox.showinfo("Export", "Run a search first, then export its results.")
        p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="results.csv", filetypes=[("CSV", "*.csv")])
        if not p: return
        try:
            with open(p, "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig so Excel shows Arabic correctly
                w = csv.writer(f); w.writerow(["query", "model", "rank", "doc_id", "title", "score", "judged_relevant"]); w.writerows(s.S.results_rows(s.out))
            s.record("export", os.path.basename(p), f"results of '{s.out['text'][:80]}'")
            s.status.config(text=f"Saved {os.path.basename(p)}"); s.toast.show(f"Saved {os.path.basename(p)}", "download")
        except OSError as e: messagebox.showerror("Export", f"Could not save the file:\n{e}")

    def help(s, section=None):
        """F1 / the ? button: the 'How IR Lab works' page (optionally opened on one topic, e.g. 'health')."""
        if s._help is not None and s._help.winfo_exists():
            if section: s._help.show_id(section)
            s._help.lift(); s._help.focus_force(); return
        s._help = HW.HowItWorks(s, section, lang=i18n.LANG)      # the guide opens in the interface language

    def put(s, w, text): w.config(state="normal"); w.delete("1.0", "end"); w.insert("1.0", text); w.config(state="disabled")

    def toggle(s, e, m):
        d = s.trees[m].identify_row(e.y)
        if d: s.S.toggle(d); s.refresh()

    def open_folder(s):
        """Ctrl+O / menu: add a folder to the document library (any file types; the library remembers it between runs)."""
        if not s.guard("manage_docs"): return
        p = filedialog.askdirectory(title="Folder with documents (txt, pdf, docx, xlsx, zip ...)")
        if p: s.lib_tab.add_path(p)

    # ---------- library: finished jobs arrive here (GUI thread only) ----------
    def _poll_lib(s):
        """Every 300 ms: take finished library jobs from the queue, show progress, start a waiting sync. Never raises (the loop must survive)."""
        s._pollj = None
        try:
            for ev in s.lib.take(): s._lib_event(ev)
            if s.lib.prog is not None and s.cur_tab() is s.lib_tab: s.lib_tab.tick()
            if s._sync_when_free and not s.lib.busy: s._sync_when_free = False; s.lib.start("sync")
        except Exception: traceback.print_exc()
        try: s._pollj = s.after(300, s._poll_lib)
        except Exception: pass

    def _lib_event(s, ev):
        rep, ready, why = ev["rep"], ev["ready"], ev["why"]
        if ready: s._adopt(ready)
        manual = why in ("sync", "retry", "rebuild", "remove")
        if manual and s.handle is not None: s.lib_tab.after_job(rep, ev["error"])
        elif s.handle is not None and rep is not None and rep.changes: s.toast.show("Library updated: " + rep.text()[:70], "folder", 3000)
        if not manual and s.cur_tab() is s.lib_tab and s.handle is not None: s.lib_tab.refresh()

    def _adopt(s, ready):
        """New documents are ready (indexes already built in the background): swap them in and re-run what is on screen."""
        docs, qs = ready["docs"], ready["queries"]; changed = docs is not s.docs or qs != s.queries
        s.docs, s.queries = docs, qs
        for S in (s.S, s.S2):
            S.adopt(docs, qs, ready["built"].get(S.flags()))
            if changed: S.rel = set()
        if not changed: return
        s.last_text = None; s.sel = None; s.q["values"] = s.vals(); T.set_counts(s.hdr, len(docs), len(qs)); s.rep_done = False; s.simple_chips(); s.after(100, s._warm)
        if s.handle is not None: s.simple_search(); s.search()

    def export(s):
        if not s.guard("export"): return
        if not os.path.exists(LOG): return messagebox.showinfo("Log", "No searches yet (press Enter or Search to log a query).")
        p = filedialog.asksaveasfilename(defaultextension=".csv")
        if p:
            with open(p, "w", encoding="utf-8") as f, open(LOG, encoding="utf-8") as g: f.write(g.read())
            s.record("export_log", os.path.basename(p))

    # ---------- benchmark ----------
    def build_bench(s):
        t, card = s.bench_tab, T.C["card"]; bar = ttk.Frame(t); bar.pack(fill="x", padx=16, pady=(14, 4))
        s.gated(T.button(bar, "Run benchmark + ablation + BM25 tuning", s.bench, "chart", "Accent.TButton", "white"), "benchmark").pack(side="left")
        s.gated(T.button(bar, "Save report\u2026", s.save_report, "download"), "export").pack(side="left", padx=(8, 0))
        ttk.Label(bar, style="Sub.TLabel", text="Uses the top-k slider and the judged queries (qrels.json).").pack(side="left", padx=8)
        body = ttk.Frame(t); body.pack(fill="both", expand=True, padx=16, pady=10)
        def panel(side, title, color="accent", **kw):
            f = tk.Frame(body, bg=card, highlightbackground=T.C["line"], highlightthickness=1); f.pack(side=side, **kw)
            tk.Frame(f, bg=T.C[color], height=4).pack(fill="x")
            tk.Label(f, text=title, bg=card, fg=T.C["navy"], font=(T.FONT, 11, "bold"), anchor="w").pack(fill="x", padx=10, pady=(6, 2)); return f
        left = panel("left", "BM25 tuning grid (MAP)", "orange", fill="y", padx=(0, 10))
        s.cv = tk.Canvas(left, width=520, height=225, bg=card, highlightthickness=0); s.cv.pack(padx=8, pady=6)
        tk.Label(left, text="Model comparison (current top-k)", bg=card, fg=T.C["navy"], font=(T.FONT, 11, "bold"), anchor="w").pack(fill="x", padx=10, pady=(4, 0))
        s.cv2 = tk.Canvas(left, width=520, height=190, bg=card, highlightthickness=0); s.cv2.pack(padx=8, pady=6)
        right = panel("left", "Evaluation report", "violet", fill="both", expand=True)
        fr = tk.Frame(right, bg=card); fr.pack(fill="both", expand=True, padx=6, pady=6)
        s.rep = tk.Text(fr, font=("Consolas", 10), wrap="none", relief="flat", bg=card, fg=T.C["ink"], padx=8, pady=4, highlightthickness=0)
        sc = ttk.Scrollbar(fr, command=s.rep.yview); s.rep.config(yscrollcommand=sc.set)
        s.rep.tag_configure("rec", foreground=T.C["ok"], font=("Consolas", 10, "bold")); s.rep.tag_configure("warn", foreground="#c0392b")
        sc.pack(side="right", fill="y"); s.rep.pack(fill="both", expand=True)

    def bench(s):
        if not s.guard("benchmark"): return
        if not s.S.queries: return messagebox.showinfo("Benchmark", "This collection has no qrels.json (relevance judgments).")
        txt, tb = report.build(s.S.docs, s.S.queries, int(round(s.k.get())))
        s.rep.delete("1.0", "end"); s.rep.insert("1.0", txt); s.heat(tb); s.bars(E.benchmark(s.S.docs, s.S.queries, int(round(s.k.get())))); s.rep_done = True
        for tag, needle in (("rec", "Recommended:"), ("warn", "Warnings:")):
            i = s.rep.search(needle, "1.0", "end")
            if i: s.rep.tag_add(tag, f"{i} linestart", f"{i} lineend")
        s.record("benchmark", f"{len(s.S.queries)} queries", f"top-k {int(round(s.k.get()))}")

    def save_report(s):
        if not s.guard("export"): return
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="results.txt")
        if p:
            with open(p, "w", encoding="utf-8") as f: f.write(s.rep.get("1.0", "end"))
            s.record("save_report", os.path.basename(p))

    def bars(s, res):
        """Grouped bar chart: Precision / Recall / F1 / MAP for every model (Boolean has no MAP: unranked)."""
        c = s.cv2; c.delete("all"); base, top, x0 = 160, 36, 34; hmax = base - top;
        for i, (key, title) in enumerate(MODELS):                                   # legend
            x = 34 + i * 120; c.create_rectangle(x, 8, x + 10, 18, fill=T.MODEL_COLOR[key], outline="")
            c.create_text(x + 14, 13, text=title.split(" ")[0], anchor="w", fill=T.C["sub"], font=(T.FONT, 9))
        for v in (0, .5, 1):
            y = base - v * hmax; c.create_line(x0 - 4, y, 510, y, fill=T.C["line"]); c.create_text(x0 - 8, y, text=f"{v:g}", anchor="e", fill=T.C["sub"], font=(T.FONT, 8))
        for gi, met in enumerate(("P", "R", "F1", "MAP")):
            gx = x0 + 8 + gi * 118
            for bi, (key, _) in enumerate(MODELS):
                v = res[key][met]; x = gx + bi * 26
                if v is None: c.create_text(x + 10, base - 8, text="n/a", fill=T.C["sub"], font=(T.FONT, 8)); continue
                y = base - v * hmax; c.create_rectangle(x, y, x + 22, base, fill=T.MODEL_COLOR[key], outline="")
                c.create_text(x + 11, y - 7, text=f"{v:.2f}", fill=T.C["ink"], font=(T.FONT, 8))
            c.create_text(gx + 51, base + 14, text=i18n.tr({"P": "Precision", "R": "Recall", "F1": "F1", "MAP": "MAP"}[met]), fill=T.C["ink"], font=(T.FONT, 9, "bold"))

    def heat(s, tb):
        c = s.cv; c.delete("all"); ks = sorted({a for a, _ in tb}); bs = sorted({b for _, b in tb}); lo, hi = min(tb.values()), max(tb.values())
        c.create_text(4, 10, text=f"rows = k1, columns = b.  Colour range only {lo:.3f}-{hi:.3f}: small gaps are noise", anchor="w", fill=T.C["sub"], font=(T.FONT, 9))
        for j, b in enumerate(bs): c.create_text(90 + j * 85 + 42, 30, text=f"b={b}", fill=T.C["sub"], font=(T.FONT, 9))
        for i, k1 in enumerate(ks):
            c.create_text(44, 50 + i * 34 + 17, text=f"k1={k1}", fill=T.C["sub"], font=(T.FONT, 9))
            for j, b in enumerate(bs):
                v = tb[(k1, b)]; t = (v - lo) / (hi - lo) if hi > lo else 1
                col = "#%02x%02x%02x" % (int(236 - 177 * t), int(241 - 133 * t), int(255 - 0 * t)); x = 90 + j * 85
                c.create_rectangle(x, 44 + i * 34, x + 85, 44 + (i + 1) * 34, fill=col, outline="white"); c.create_text(x + 42, 61 + i * 34, text=f"{v:.3f}", fill="white" if t > .6 else T.C["ink"])

if __name__ == "__main__":
    try:
        import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)   # crisp text on Windows high-DPI screens
    except Exception: pass
    App().mainloop()
