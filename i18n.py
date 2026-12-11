"""Interface language (English / Arabic) and right-to-left layout.

How it works (so no screen has to be rewritten):
  * The choice is stored in a tiny file next to the user's data (ui_lang.json) and read once at start-up.
  * English = nothing is patched, the program behaves exactly as before.
  * Arabic   = install() wraps a few tkinter entry points so that (a) every label / button / menu / heading /
    message box text is looked up in AR (exact text first, then sentence patterns with numbers, then line by line),
    and (b) pack / grid / anchor / justify / icon side are mirrored, so the whole window reads right-to-left.
  * Changing the language restarts the program (see App.switch_lang) - that is the only way to mirror every widget reliably.
Text typed by the user and the content of documents are never translated: only whole UI sentences that are in the tables.
"""
import os, re, json

LANG = "en"
_FLIP = {"left": "right", "right": "left", "w": "e", "e": "w", "nw": "ne", "ne": "nw", "sw": "se", "se": "sw"}


def config_path():
    base = os.environ.get("APPDATA")
    d = os.path.join(base, "IRLab") if base else os.path.join(os.path.expanduser("~"), ".irlab")
    return os.path.join(d, "ui_lang.json")


def load():
    """Read the saved language ('en' or 'ar'); the IRLAB_LANG environment variable wins (handy for support and tests)."""
    global LANG
    LANG = "en"
    env = os.environ.get("IRLAB_LANG", "").strip().lower()
    if env in ("en", "ar"): LANG = env; return LANG
    try:
        with open(config_path(), encoding="utf-8") as f: v = json.load(f).get("lang")
        if v in ("en", "ar"): LANG = v
    except (OSError, ValueError, AttributeError): pass
    return LANG


def save(lang):
    try:
        p = config_path(); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f: json.dump({"lang": lang}, f)
        return True
    except OSError: return False


def rtl(): return LANG == "ar"
def other(): return "en" if LANG == "ar" else "ar"
def flip(v):
    """left<->right, w<->e ... (RTL only); anything else is returned unchanged."""
    return _FLIP.get(v, v) if LANG == "ar" and isinstance(v, str) else v


# ---------------------------------------------------------------- translation
_AR, _PAT = {}, []


def _tables():
    global _AR, _PAT
    if not _AR:
        import i18n_ar
        _AR = i18n_ar.WORDS; _PAT = [(re.compile(p, re.S), t) for p, t in i18n_ar.PATTERNS]
    return _AR, _PAT


def tr_exact(s):
    """Only an exact table hit (used for table cells, where a document title could appear)."""
    if LANG != "ar" or not isinstance(s, str) or not s.strip(): return s
    ar, _ = _tables(); core = s.strip()
    if core in ar: i = s.index(core); return s[:i] + ar[core] + s[i + len(core):]
    return s


def _one(core):
    ar, pat = _tables()
    if core in ar: return ar[core]
    for rx, t in pat:
        m = rx.fullmatch(core)
        if m: return t.format(None, *[tr_exact(g) if g else g for g in m.groups()])      # {1} = first captured part
    return None


def tr(s):
    """Translate one UI string: exact -> pattern -> line by line (a line is translated only if it is a known sentence)."""
    if LANG != "ar" or not isinstance(s, str) or not s.strip() or len(s) > 1500: return s
    core = s.strip(); i = s.index(core); head, tail = s[:i], s[i + len(core):]
    r = _one(core)
    if r is not None: return head + r + tail
    if "\n" in core:
        out, hit = [], False
        for ln in core.split("\n"):
            t = _one(ln.strip()) if ln.strip() else None
            hit = hit or t is not None; out.append(t if t is not None else ln)
        if hit: return head + "\n".join(out) + tail
    return s


# ---------------------------------------------------------------- tkinter patches (Arabic only)
_installed = False


def _opts(kw, widget=""):
    """Translate text and mirror anchor / justify / icon side in an options dict (a copy is returned)."""
    kw = dict(kw)
    if isinstance(kw.get("text"), str): kw["text"] = tr(kw["text"])
    for k in ("anchor", "justify", "compound"):
        if isinstance(kw.get(k), str): kw[k] = flip(kw[k])
    if "justify" not in kw and widget in ("entry", "ttk::entry", "ttk::combobox", "ttk::spinbox"): kw["justify"] = "right"
    return kw


def _pad(v):
    return (v[1], v[0]) if isinstance(v, (tuple, list)) and len(v) == 2 else v


def _geo(kw):
    kw = dict(kw)
    if "side" in kw: kw["side"] = flip(kw["side"])
    if isinstance(kw.get("anchor"), str): kw["anchor"] = flip(kw["anchor"])
    if "padx" in kw: kw["padx"] = _pad(kw["padx"])
    if isinstance(kw.get("sticky"), str): kw["sticky"] = "".join(flip(c) for c in kw["sticky"])
    if kw.get("column") in (0, 1): kw["column"] = 1 - kw["column"]       # every two-pane grid in the program has exactly two columns
    return kw


def install():
    """Patch tkinter for Arabic. Safe to call twice; does nothing for English."""
    global _installed
    if LANG != "ar" or _installed: return
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
    if not hasattr(tk, "BaseWidget"): return                    # not the real tkinter (headless test double): nothing to patch
    _installed = True

    orig_init = tk.BaseWidget.__init__
    def init(self, master, widgetName, cnf={}, kw={}, extra=()):
        orig_init(self, master, widgetName, _opts(cnf or {}, widgetName), _opts(kw or {}, widgetName), extra)
    tk.BaseWidget.__init__ = init

    orig_conf = tk.Misc._configure
    def conf(self, cmd, cnf, kw):
        if cmd == "configure":                                   # plain widget options only (tag / entry / item options are handled by their own wrappers)
            if isinstance(cnf, dict): cnf = _opts(cnf)
            if kw: kw = _opts(kw)
        return orig_conf(self, cmd, cnf, kw)
    tk.Misc._configure = conf

    for name in ("pack_configure", "pack"):
        o = getattr(tk.Pack, name)
        def mk(o):
            return lambda self, cnf={}, **kw: o(self, **_geo({**(cnf or {}), **kw}))
        setattr(tk.Pack, name, mk(o))
    for name in ("grid_configure", "grid"):
        o = getattr(tk.Grid, name)
        def mk(o):
            return lambda self, cnf={}, **kw: o(self, **_geo({**(cnf or {}), **kw}))
        setattr(tk.Grid, name, mk(o))
    for name in ("grid_columnconfigure", "columnconfigure"):
        o = getattr(tk.Misc, name)
        def mk(o):
            return lambda self, index, cnf={}, **kw: o(self, (1 - index) if index in (0, 1) else index, cnf, **kw)
        setattr(tk.Misc, name, mk(o))

    o_add = tk.Menu.add
    def add(self, itemType, cnf={}, **kw):
        cnf = dict(cnf or {}); cnf.update(kw)
        if isinstance(cnf.get("label"), str): cnf["label"] = tr(cnf["label"])
        return o_add(self, itemType, cnf)
    tk.Menu.add = add
    o_ent = tk.Menu.entryconfigure
    def entryconfigure(self, index, cnf=None, **kw):
        if isinstance(cnf, dict): cnf = dict(cnf)
        if isinstance(kw.get("label"), str): kw["label"] = tr(kw["label"])
        return o_ent(self, index, cnf, **kw)
    tk.Menu.entryconfigure = entryconfigure; tk.Menu.entryconfig = entryconfigure

    o_ti = tk.Text.insert
    def tinsert(self, index, chars, *args):
        tags = args[0] if args else ()
        tags = (tags,) if isinstance(tags, str) else tuple(tags or ())
        if isinstance(chars, str) and len(chars) < 600 and not {"title", "hit", "snip"} & set(tags): chars = tr(chars)      # never touch document titles / text
        return o_ti(self, index, chars, *args)
    tk.Text.insert = tinsert
    o_tag = tk.Text.tag_configure
    def tag_configure(self, tagName, cnf=None, **kw):
        kw = dict(kw)
        m = max([kw.pop(k) for k in ("lmargin1", "lmargin2") if isinstance(kw.get(k), int)] or [0])
        if m and "rmargin" not in kw: kw["rmargin"] = m
        if "justify" not in kw and tagName not in ("sel", "hit", "rec", "warn"): kw["justify"] = "right"
        return o_tag(self, tagName, cnf, **kw)
    tk.Text.tag_configure = tag_configure; tk.Text.tag_config = tag_configure

    o_head = ttk.Treeview.heading
    def heading(self, column, option=None, **kw):
        kw = _opts(kw)
        return o_head(self, column, option, **kw)
    ttk.Treeview.heading = heading
    o_col = ttk.Treeview.column
    def column(self, column, option=None, **kw):
        if isinstance(kw.get("anchor"), str): kw["anchor"] = flip(kw["anchor"])
        return o_col(self, column, option, **kw)
    ttk.Treeview.column = column
    o_tins = ttk.Treeview.insert
    def tins(self, parent, index, iid=None, **kw):
        if isinstance(kw.get("values"), (list, tuple)): kw["values"] = tuple(tr_exact(v) if isinstance(v, str) else v for v in kw["values"])
        return o_tins(self, parent, index, iid, **kw)
    ttk.Treeview.insert = tins
    o_item = ttk.Treeview.item
    def item(self, item, option=None, **kw):
        if isinstance(kw.get("values"), (list, tuple)): kw["values"] = tuple(tr_exact(v) if isinstance(v, str) else v for v in kw["values"])
        return o_item(self, item, option, **kw)
    ttk.Treeview.item = item

    def wrap_title(cls, names):
        for n in names:
            o = getattr(cls, n)
            setattr(cls, n, (lambda o: lambda self, string=None: o(self, tr(string) if isinstance(string, str) else string))(o))
    wrap_title(tk.Wm, ("wm_title", "title"))

    for n in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askretrycancel", "askquestion", "askyesnocancel"):
        o = getattr(messagebox, n, None)
        if o: setattr(messagebox, n, (lambda o: lambda title=None, message=None, **k: o(tr(title) if title else title, tr(message) if message else message, **k))(o))
    for n in ("askdirectory", "asksaveasfilename", "askopenfilename"):
        o = getattr(filedialog, n, None)
        if o: setattr(filedialog, n, (lambda o: lambda *a, **k: o(*a, **{**k, **({"title": tr(k["title"])} if isinstance(k.get("title"), str) else {})}))(o))


load()
