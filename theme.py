"""Visual identity: palette, ttk styling and the vector logo (drawn in code, no image files needed)."""
import tkinter as tk
from tkinter import ttk
from session import snap
from icons_data import ICONS
import i18n

FONT = "Segoe UI"
C = dict(bg="#f3f5fa", card="#ffffff", ink="#0f172a", sub="#5a6577", line="#dde3ee", navy="#0b1a38", navy2="#16294f",
         accent="#2563eb", accent2="#1d4ed8", soft="#e8f0fe", soft2="#d3e2fd", gold="#f5a524", ok="#15803d", okbg="#dcfce7",
         stripe="#f8fafc", hit="#fde68a", sel="#dbe7ff", top="#fffbeb", hover="#eef2f8", mute="#94a3b8",
         bad="#b91c1c", badbg="#fee2e2", warnbg="#fef3c7", warn="#b45309", chip="#cfe0ff",
         teal="#0f9d8a", violet="#7c3aed", orange="#ea580c", rose="#e11d48", sky="#0ea5e9")
MODEL_COLOR = {"boolean": "#0f9d8a", "tfidf": "#e08a00", "bm25": "#2563eb", "hybrid": "#7c3aed"}
# who is signed in: (badge background, badge text, header line) - the administrator is gold, so the privileged screens are never mistaken for a normal user's
TAB_COLOR = {"Simple": "accent", "Advanced": "violet", "Benchmark": "orange", "Library": "teal", "Admin": "rose"}      # every tab has its own colour (icon, label, underline)
STRIPES = {"#f5a524": ("#f5a524", "#ea580c", "#e11d48", "#7c3aed"), "#0f9d8a": ("#0f9d8a", "#0ea5e9", "#2563eb", "#7c3aed"), "#2563eb": ("#2563eb", "#0ea5e9", "#0f9d8a", "#f5a524")}
ROLE_STYLE = {"admin": ("#f5a524", "#0b1a38", "#f5a524"), "editor": ("#0f9d8a", "#ffffff", "#0f9d8a"), "viewer": ("#475569", "#ffffff", "#2563eb")}

# ---- design tokens (one place for spacing and type, so every screen uses the same rhythm) ----
SP = dict(xs=4, s=8, m=12, l=16, xl=28)                        # spacing scale in px
TYPE = dict(cap=8, small=9, body=10, lead=11, h3=12, h2=14, h1=20)   # font sizes
_scale = [1.0]
_icons = {}

def icon(name, color="sub", big=False):
    """A crisp PhotoImage of a built-in line icon, sized for the screen's DPI (cached; no image files, no Pillow)."""
    sizes = (24, 32, 32) if big else (16, 24, 32)
    px = sizes[0 if _scale[0] < 1.25 else 1 if _scale[0] < 1.75 else 2]
    have = ICONS[name]; col = color if color in have else next(iter(have)); key = (name, col, px)
    if key not in _icons: _icons[key] = tk.PhotoImage(data=have[col][px])
    return _icons[key]

def button(parent, text, command, icon_name=None, style="TButton", color="sub", side="left", **kw):
    """ttk button with an optional leading icon (side='right' puts the icon after the text)."""
    if icon_name and i18n.rtl() and icon_name in ("arrow_left", "arrow_right"): icon_name = "arrow_left" if icon_name == "arrow_right" else "arrow_right"
    if icon_name: kw.update(image=icon(icon_name, color), compound=side)
    return ttk.Button(parent, text=text, command=command, style=style, **kw)

class SearchBar(tk.Frame):
    """One-line search field: magnifier icon, borderless entry, clear (x) button that appears when there is text; border turns indigo on focus."""
    def __init__(self, parent, var, font=None):
        super().__init__(parent, bg="white", highlightbackground=C["line"], highlightcolor=C["accent"], highlightthickness=2)
        self.var = var
        tk.Label(self, image=icon("search"), bg="white").pack(side="left", padx=(12, 4))
        self.entry = tk.Entry(self, textvariable=var, relief="flat", bd=0, bg="white", fg=C["ink"], insertbackground=C["ink"], font=font or (FONT, TYPE["h2"]), highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.clear = tk.Label(self, image=icon("x"), bg="white", cursor="hand2"); self._shown = False
        self.clear.bind("<Button-1>", lambda e: (var.set(""), self.entry.focus_set()))
        self.entry.bind("<FocusIn>", lambda e: self.config(highlightbackground=C["accent"])); self.entry.bind("<FocusOut>", lambda e: self.config(highlightbackground=C["line"]))
        var.trace_add("write", lambda *a: self.sync()); self.sync()
    def sync(self):
        want = bool(self.var.get())
        if want and not self._shown: self.clear.pack(side="right", padx=(0, 12), before=self.entry); self._shown = True
        elif not want and self._shown: self.clear.pack_forget(); self._shown = False

class Toast(tk.Label):
    """Small dark message that appears bottom-right for a moment (replaces changing a button label)."""
    def __init__(self, root):
        super().__init__(root, bg=C["navy"], fg="white", font=(FONT, TYPE["body"]), padx=16, pady=10, compound="left"); self._job = None
    def show(self, text, icon_name="check", ms=2200):
        self.config(text="  " + text, image=icon(icon_name, "white")); self.place(relx=0.0 if i18n.rtl() else 1.0, rely=1.0, x=22 if i18n.rtl() else -22, y=-22, anchor="sw" if i18n.rtl() else "se"); self.lift()
        if self._job: self.after_cancel(self._job)
        self._job = self.after(ms, self.hide)
    def hide(self): self._job = None; self.place_forget()

class Banner(tk.Frame):
    """'Did you mean ...?' strip: lightbulb, text and a clickable suggestion. show(text) hides it when text is falsy."""
    def __init__(self, parent, command, bg=None):
        super().__init__(parent, bg=bg or C["bg"]); self._cmd, self._on = command, False
        self.box = tk.Frame(self, bg=C["top"], highlightbackground="#fde68a", highlightthickness=1)
        tk.Label(self.box, image=icon("bulb", "warn"), bg=C["top"]).pack(side="left", padx=(10, 4), pady=6)
        tk.Label(self.box, text="Did you mean", bg=C["top"], fg=C["ink"], font=(FONT, TYPE["body"])).pack(side="left")
        self.link = tk.Label(self.box, bg=C["top"], fg=C["accent2"], font=(FONT, TYPE["body"], "bold underline"), cursor="hand2"); self.link.pack(side="left", padx=(6, 0))
        tk.Label(self.box, text="?", bg=C["top"], fg=C["ink"], font=(FONT, TYPE["body"])).pack(side="left", padx=(0, 12))
        self.link.bind("<Button-1>", lambda e: self.suggestion and self._cmd(self.suggestion)); self.suggestion = None
    def show(self, text):
        self.suggestion = text or None
        if text:
            self.link.config(text=text if len(text) <= 70 else text[:69] + "\u2026")
            if not self._on: self.box.pack(side="left", pady=(8, 0)); self._on = True
        elif self._on: self.box.pack_forget(); self._on = False

def setup(root):
    try: _scale[0] = root.winfo_fpixels("1i") / 96.0
    except Exception: _scale[0] = 1.0
    st = ttk.Style(root); st.theme_use("clam"); root.configure(bg=C["bg"])
    st.configure(".", background=C["bg"], foreground=C["ink"], font=(FONT, 10), borderwidth=0, focuscolor=C["bg"])
    st.configure("TLabel", background=C["bg"], foreground=C["ink"]); st.configure("Sub.TLabel", foreground=C["sub"])
    st.configure("Title.TLabel", font=(FONT, 22, "bold"), foreground=C["navy"]); st.configure("Cap.TLabel", font=(FONT, 8, "bold"), foreground=C["sub"])
    # tabs: flat, the selected one is a white tab with an indigo label
    st.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(16, 10, 0, 0))
    st.configure("TNotebook.Tab", padding=(22, 9), background=C["bg"], foreground=C["sub"], font=(FONT, 10, "bold"), borderwidth=0)
    st.map("TNotebook.Tab", background=[("selected", C["card"]), ("active", C["hover"])], foreground=[("selected", C["accent"]), ("active", C["ink"])])
    # buttons: Accent = the one main action, TButton = normal, Ghost = quiet / navigation, Chip = quick suggestions
    st.configure("TButton", padding=(14, 8), background=C["card"], foreground=C["ink"], bordercolor=C["line"], lightcolor=C["card"], darkcolor=C["card"], relief="flat", focusthickness=0, font=(FONT, 10))
    st.map("TButton", background=[("active", C["hover"])], bordercolor=[("active", C["mute"])])
    st.configure("Accent.TButton", background=C["accent"], foreground="white", font=(FONT, 10, "bold"), bordercolor=C["accent"], lightcolor=C["accent"], darkcolor=C["accent"], padding=(20, 8))
    st.map("Accent.TButton", background=[("active", C["accent2"])], bordercolor=[("active", C["accent2"])])
    st.configure("Ghost.TButton", background=C["bg"], foreground=C["sub"], bordercolor=C["bg"], lightcolor=C["bg"], darkcolor=C["bg"], padding=(10, 8))
    st.map("Ghost.TButton", background=[("active", C["line"])], foreground=[("active", C["ink"])], bordercolor=[("active", C["line"])])
    st.configure("Chip.TButton", background=C["soft"], foreground=C["accent2"], bordercolor=C["soft"], lightcolor=C["soft"], darkcolor=C["soft"], padding=(12, 4), font=(FONT, 9))
    st.map("Chip.TButton", background=[("active", C["soft2"])], bordercolor=[("active", C["soft2"])])
    st.configure("Danger.TButton", background=C["card"], foreground=C["bad"], bordercolor=C["badbg"], lightcolor=C["card"], darkcolor=C["card"])
    st.map("Danger.TButton", background=[("active", C["badbg"])], bordercolor=[("active", C["bad"])])
    # segmented control (Admin tab: Users / Activity / Settings)
    st.configure("Seg.TButton", background=C["bg"], foreground=C["sub"], bordercolor=C["bg"], lightcolor=C["bg"], darkcolor=C["bg"], padding=(14, 7), font=(FONT, 10, "bold"))
    st.map("Seg.TButton", background=[("active", C["hover"])], foreground=[("active", C["ink"])])
    st.configure("SegOn.TButton", background=C["soft"], foreground=C["accent2"], bordercolor=C["soft2"], lightcolor=C["soft"], darkcolor=C["soft"], padding=(14, 7), font=(FONT, 10, "bold"))
    st.map("SegOn.TButton", background=[("active", C["soft2"])])
    st.map("TButton", foreground=[("disabled", C["mute"])]); st.map("Accent.TButton", background=[("disabled", C["soft2"]), ("active", C["accent2"])], foreground=[("disabled", "white")])
    st.configure("TMenubutton", padding=(14, 8), background=C["card"], foreground=C["ink"], bordercolor=C["line"], arrowcolor=C["accent"], relief="flat", font=(FONT, 10))
    st.map("TMenubutton", background=[("active", C["hover"])])
    st.configure("TCheckbutton", background=C["bg"], indicatorbackground="white", indicatorforeground=C["accent"], indicatordiameter=15,
                 upperbordercolor=C["line"], lowerbordercolor=C["line"], padding=(2, 3))
    st.map("TCheckbutton", background=[("active", C["bg"])], indicatorbackground=[("selected", "white")])
    st.configure("Card.TCheckbutton", background=C["card"], indicatorbackground="white", indicatorforeground=C["accent"], indicatordiameter=15,
                 upperbordercolor=C["line"], lowerbordercolor=C["line"], padding=(2, 3))
    st.map("Card.TCheckbutton", background=[("active", C["card"])], indicatorbackground=[("disabled", C["hover"]), ("selected", "white")], foreground=[("disabled", C["sub"])])
    # inputs
    st.configure("Search.TEntry", fieldbackground="white", bordercolor=C["line"], lightcolor=C["line"], darkcolor=C["line"], padding=(10, 6))
    st.map("Search.TEntry", bordercolor=[("focus", C["accent"])], lightcolor=[("focus", C["accent"])], darkcolor=[("focus", C["accent"])])
    root.option_add("*TCombobox*Listbox.font", (FONT, 11)); root.option_add("*TCombobox*Listbox.selectBackground", C["sel"])
    root.option_add("*TCombobox*Listbox.selectForeground", C["ink"]); root.option_add("*TCombobox*Listbox.background", "white")
    st.configure("TCombobox", fieldbackground="white", padding=7, arrowcolor=C["accent"], bordercolor=C["line"], lightcolor=C["line"], darkcolor=C["line"])
    st.map("TCombobox", bordercolor=[("focus", C["accent"])])
    # lists
    st.configure("Treeview", background="white", fieldbackground="white", rowheight=34, font=(FONT, 10), borderwidth=0)
    st.map("Treeview", background=[("selected", C["sel"])], foreground=[("selected", C["ink"])])
    st.configure("Treeview.Heading", background=C["stripe"], foreground=C["sub"], font=(FONT, 9, "bold"), relief="flat", padding=(8, 7))
    st.map("Treeview.Heading", background=[("active", C["hover"])])
    st.configure("TPanedwindow", background=C["bg"]); st.configure("Sash", sashthickness=8, background=C["bg"])
    st.configure("Vertical.TScrollbar", background=C["line"], troughcolor=C["card"], arrowcolor=C["sub"], bordercolor=C["card"], relief="flat")
    st.map("Vertical.TScrollbar", background=[("active", C["mute"])])
    st.configure("Horizontal.TScrollbar", background=C["line"], troughcolor=C["card"], arrowcolor=C["sub"], bordercolor=C["card"], relief="flat")
    st.configure("Horizontal.TProgressbar", background=C["accent"], troughcolor=C["line"], bordercolor=C["line"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=8)

def set_icon(root):
    try:
        from icon_data import ICON_B64
        root._icon = tk.PhotoImage(data=ICON_B64); root.iconphoto(True, root._icon)
    except Exception: pass

class Slider(tk.Frame):
    """Flat custom slider (label, track, knob, value) so it looks identical on every Windows theme."""
    W, PAD = 150, 10
    def __init__(self, parent, name, var, lo, hi, step, nd, command):
        super().__init__(parent, bg=C["bg"])
        self._var, self._lo, self._hi, self._step, self._nd, self._cmd = var, lo, hi, step, nd, command
        self._lbl = tk.Label(self, text=name, bg=C["bg"], fg=C["ink"], font=(FONT, 10)); self._lbl.pack(side="left", padx=(0, 6))
        self._cv = tk.Canvas(self, width=self.W, height=26, bg=C["bg"], highlightthickness=0, cursor="hand2"); self._cv.pack(side="left")
        self._val = tk.Label(self, width=5, anchor="w", bg=C["bg"], fg=C["accent"], font=(FONT, 10, "bold")); self._val.pack(side="left", padx=(6, 0))
        for ev in ("<Button-1>", "<B1-Motion>"): self._cv.bind(ev, self._click)
        self._cv.bind("<MouseWheel>", self._wheel); self._draw()
    def tip(self, text):
        for w in (self._lbl, self._cv, self._val): Tip(w, text)
    def _x(self, v): return self.PAD + (v - self._lo) / (self._hi - self._lo) * (self.W - 2 * self.PAD)
    def _click(self, e): self._put(snap(self._lo + (e.x - self.PAD) / (self.W - 2 * self.PAD) * (self._hi - self._lo), self._lo, self._hi, self._step))
    def _wheel(self, e): self._put(snap(self._var.get() + (self._step if e.delta > 0 else -self._step), self._lo, self._hi, self._step))
    def _put(self, v):
        if abs(v - self._var.get()) > 1e-9: self._var.set(v); self._draw(); self._cmd()
    def _draw(self):
        c, v = self._cv, self._var.get(); c.delete("all"); x = self._x(v)
        c.create_line(self.PAD, 13, self.W - self.PAD, 13, fill=C["line"], width=5, capstyle="round")
        c.create_line(self.PAD, 13, x, 13, fill=C["accent"], width=5, capstyle="round")
        c.create_oval(x - 8, 5, x + 8, 21, fill="white", outline=C["accent"], width=2)
        self._val.config(text=f"{v:.{self._nd}f}")

class Tip:
    """Small dark tooltip (appears after a short hover)."""
    def __init__(self, widget, text, delay=450):
        self.w, self.text, self.delay, self.tw, self.job = widget, text, delay, None, None
        for ev, fn in (("<Enter>", self._on), ("<Leave>", self._off), ("<ButtonPress>", self._off)): widget.bind(ev, fn, add="+")
    def _on(self, e=None): self._off(); self.job = self.w.after(self.delay, self._show)
    def _off(self, e=None):
        if self.job: self.w.after_cancel(self.job); self.job = None
        if self.tw: self.tw.destroy(); self.tw = None
    def _show(self):
        self.job = None
        x, y = self.w.winfo_rootx() + 14, self.w.winfo_rooty() + self.w.winfo_height() + 6
        self.tw = tk.Toplevel(self.w); self.tw.wm_overrideredirect(True); self.tw.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tw, text=self.text, bg=C["navy"], fg="white", font=(FONT, 9), padx=10, pady=6, justify="left", wraplength=330).pack()

_logos = {}

def logo(parent, size=48, bg=None):
    """The IR Lab logo (document + magnifier on a blue-violet tile) from logo_data.py - a Label showing a PNG, sharp at 100 / 150 / 200 % scaling."""
    from logo_data import LOGOS
    want = size * (1.0 if _scale[0] < 1.25 else 1.5 if _scale[0] < 1.75 else 2.0); px = min(LOGOS, key=lambda s: abs(s - want))
    if px not in _logos: _logos[px] = tk.PhotoImage(data=LOGOS[px])
    img = _logos[px]
    if px > size * 1.2 and px % size == 0: img = img.subsample(px // size)
    lb = tk.Label(parent, image=img, bg=bg or C["navy"], bd=0, highlightthickness=0); lb.image = img
    return lb

class Stripe(tk.Frame):
    """Thin multi-colour line under the header. config(bg=...) with a role colour selects that role's palette."""
    def __init__(self, parent, colors, height=3):
        super().__init__(parent, bg=colors[0], height=height); self.segs, self._h = [], height
        for c in colors:
            f = tk.Frame(self, bg=c, height=height); f.pack(side="left", fill="both", expand=True); self.segs.append(f)
    def paint(self, colors):
        for f, c in zip(self.segs, colors): f.config(bg=c)
    def configure(self, cnf=None, **kw):
        if "bg" in kw: self.paint(STRIPES.get(kw.pop("bg"), STRIPES["#2563eb"]))
        return super().configure(cnf, **kw) if (kw or cnf) else None
    config = configure

def tile(parent, label, color, icon_name, first=False, big=True):
    """Statistic tile: coloured top bar, small icon + CAPTION, big number. -> (card, value Label)"""
    f = card(parent); f.pack(side="left", fill="x", expand=True, padx=(0 if first else SP["m"], 0))
    tk.Frame(f, bg=C[color], height=4).pack(fill="x")
    row = tk.Frame(f, bg=C["card"]); row.pack(fill="x", padx=SP["m"], pady=(SP["s"], 0))
    have = ICONS[icon_name]; ic = color if color in have else {"orange": "warn"}.get(color) if {"orange": "warn"}.get(color) in have else next(iter(have))
    tk.Label(row, image=icon(icon_name, ic), bg=C["card"]).pack(side="left", padx=(0, 6))
    tk.Label(row, text=label.upper(), bg=C["card"], fg=C["sub"], font=(FONT, TYPE["cap"], "bold"), anchor="w").pack(side="left")
    v = tk.Label(f, text="0", bg=C["card"], fg=C[color], font=(FONT, TYPE["h1"] if big else TYPE["h2"], "bold"), anchor="w"); v.pack(fill="x", padx=SP["m"], pady=(0, SP["s"]))
    return f, v

def card(parent, bg=None):
    """White rounded-look panel: 1 px border, used for every result list / reader so the screens look the same."""
    return tk.Frame(parent, bg=bg or C["card"], highlightbackground=C["line"], highlightthickness=1)

class Nav(tk.Frame):
    """Top navigation: a white strip of tabs, the open one has a blue label and underline.
    Same small API as ttk.Notebook (add / tab / select / index / bind('<<NotebookTabChanged>>')) so the screens did not have to change."""
    def __init__(self, parent):
        super().__init__(parent, bg=C["bg"]); self.tabs, self.cur, self._cb = [], None, None
        self.strip = tk.Frame(self, bg=C["card"]); self.strip.pack(fill="x")
        tk.Frame(self, bg=C["line"], height=1).pack(fill="x")
        self.body = tk.Frame(self, bg=C["bg"]); self.body.pack(fill="both", expand=True)

    def bind(self, seq=None, func=None, add=None):
        if seq == "<<NotebookTabChanged>>": self._cb = func; return None
        return super().bind(seq, func, add)

    @property
    def tabstate(self):
        """{id(page): 'normal' | 'hidden'} - what the tests (and callers) look at."""
        return {id(e["page"]): e["state"] for e in self.tabs}

    def _find(self, frame):
        for e in self.tabs:
            if e["page"] is frame: return e
        raise KeyError("no such tab")

    def add(self, page, text="", image=None, compound="left"):
        f = tk.Frame(self.strip, bg=C["card"], cursor="hand2"); row = tk.Frame(f, bg=C["card"]); row.pack(padx=18, pady=(11, 8))
        e = dict(page=page, state="normal", f=f, row=row, ul=tk.Frame(f, bg=C["card"], height=3), color=C[TAB_COLOR.get(text.strip(), "accent")])
        kw = {"image": image} if image is not None else {}
        e["ic"] = tk.Label(row, bg=C["card"], cursor="hand2", **kw); e["ic"].pack(side="left", padx=(0, 7))
        e["tl"] = tk.Label(row, text=text.strip(), bg=C["card"], fg=C["sub"], font=(FONT, TYPE["body"], "bold"), cursor="hand2"); e["tl"].pack(side="left")
        e["ul"].pack(side="bottom", fill="x")
        for w in (f, row, e["ic"], e["tl"]):
            w.bind("<Button-1>", lambda ev, e=e: self.select(e["page"])); w.bind("<Enter>", lambda ev, e=e: self._tint(e, True)); w.bind("<Leave>", lambda ev, e=e: self._tint(e, False))
        self.tabs.append(e)
        if self.cur is None: self.cur = e; self._show()
        self._layout()

    def _tint(self, e, on):
        if e is self.cur: return
        bg = C["hover"] if on else C["card"]
        for w in (e["f"], e["row"], e["ic"], e["tl"]): w.config(bg=bg)
        e["tl"].config(fg=C["ink"] if on else C["sub"]); e["ul"].config(bg=bg)

    def _layout(self):
        for e in self.tabs: e["f"].pack_forget()
        for e in self.tabs:
            if e["state"] == "normal": e["f"].pack(side="left", padx=(14, 0) if e is self.tabs[0] else (2, 0))
        self._paint()

    def _paint(self):
        for e in self.tabs:
            on = e is self.cur
            for w in (e["f"], e["row"], e["ic"], e["tl"]): w.config(bg=C["card"])
            e["tl"].config(fg=e["color"] if on else C["sub"]); e["ul"].config(bg=e["color"] if on else C["card"])

    def _show(self):
        for e in self.tabs:
            if e is not self.cur: e["page"].pack_forget()
        if self.cur: self.cur["page"].pack(in_=self.body, fill="both", expand=True)

    def tab(self, page, option=None, **kw):
        e = self._find(page)
        if "image" in kw and kw["image"] is not None: e["ic"].config(image=kw["image"])
        if "text" in kw: e["tl"].config(text=kw["text"].strip())
        if "state" in kw: e["state"] = kw["state"]; self._layout()

    def select(self, page=None):
        if page is None: return self.cur["page"] if self.cur else None
        e = self._find(page)
        if e["state"] != "normal": return None
        changed = e is not self.cur; self.cur = e; self._paint(); self._show()
        if changed and self._cb: self._cb(None)
        return None

    def index(self, what):
        if what == "current": return self.tabs.index(self.cur) if self.cur else 0
        return self.tabs.index(self._find(what))


def role_style(role):
    return ROLE_STYLE.get(role, ROLE_STYLE["viewer"])


def lang_label():
    """What the language button offers: the OTHER language, written in that language."""
    return "English" if i18n.rtl() else "\u0627\u0644\u0639\u0631\u0628\u064a\u0629"


def header(root, ndocs, nq, on_help=None, on_lang=None):
    h = tk.Frame(root, bg=C["navy"]); h.pack(fill="x")
    logo(h, 44).pack(side="left", padx=(20, 12), pady=9)
    box = tk.Frame(h, bg=C["navy"]); box.pack(side="left")
    tk.Label(box, text="IR Lab", bg=C["navy"], fg="white", font=(FONT, 17, "bold"), anchor="w").pack(anchor="w")
    tk.Label(box, text="Smart document search  \u00b7  Boolean  \u00b7  TF-IDF  \u00b7  BM25  \u00b7  Hybrid", bg=C["navy"], fg="#9db8f5", font=(FONT, 9), anchor="w").pack(anchor="w")
    if on_help:                                           # round-ish help button in the corner
        hb = tk.Label(h, image=icon("help", "white"), bg=C["navy"], cursor="hand2", padx=8, pady=8); hb.pack(side="right", padx=(0, 14))
        hb.bind("<Button-1>", lambda e: on_help()); hb.bind("<Enter>", lambda e: hb.config(bg=C["navy2"])); hb.bind("<Leave>", lambda e: hb.config(bg=C["navy"])); Tip(hb, "How IR Lab works  (F1)")
    chip = tk.Frame(h, bg=C["navy"]); chip.pack(side="right", padx=8); h.chips = []
    for i in range(3):
        lb = tk.Label(chip, bg=C["navy2"], fg=C["chip"], font=(FONT, 9, "bold"), padx=11, pady=5); lb.pack(side="left", padx=4); h.chips.append(lb)
    lang = h.chips[2]; lang.config(image=icon("globe", "white"), compound="left", cursor="hand2")      # the third chip is the language switch
    if on_lang:
        lang.bind("<Button-1>", lambda e: on_lang()); lang.bind("<Enter>", lambda e: lang.config(bg=C["accent"])); lang.bind("<Leave>", lambda e: lang.config(bg=C["navy2"]))
        Tip(lang, "Switch language")
    set_counts(h, ndocs, nq)
    h.line = Stripe(root, STRIPES["#2563eb"]); h.line.pack(fill="x")
    return h

def set_counts(h, ndocs, nq):
    for lb, text in zip(h.chips, (f"{ndocs} documents", f"{nq} judged queries", "  " + lang_label())): lb.config(text=text)
