"""A STRICT fake of tkinter / ttk for headless tests (no display needed).

Unlike a permissive mock it raises on the mistakes that really crash a Tk program:
  - unknown widget / tag options (typos), bad colours (not #rgb / #rrggbb / a known name)
  - mixing pack() and grid() inside the same parent
  - using a ttk style that was never configured
  - bad pack/grid arguments (side, fill, anchor, sticky)
  - widget.pack()/grid() return None (like real Tk), so `x = Frame().pack()` bugs show up
It also keeps Text contents, Entry/Var values and Treeview rows so tests can assert what the user would see.
Install with:  fake_tk.install()
"""
import re, sys, types

COLOR = re.compile(r"^(#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}|white|black|red|green|blue|gray|grey|yellow|orange|)$")
COLOR_KEYS = {"bg", "background", "fg", "foreground", "highlightbackground", "highlightcolor", "selectbackground", "selectforeground",
              "activebackground", "activeforeground", "disabledforeground", "insertbackground", "fill", "outline", "troughcolor", "readonlybackground"}
STD = {"cursor", "takefocus", "width", "height", "padx", "pady", "bg", "background", "fg", "foreground", "font", "relief", "bd", "borderwidth",
       "highlightthickness", "highlightbackground", "highlightcolor", "text", "textvariable", "anchor", "justify", "wraplength", "image", "compound",
       "state", "command", "style", "class_", "name", "padding", "orient", "underline", "activebackground", "activeforeground", "disabledforeground",
       "exportselection", "selectbackground", "selectforeground", "insertbackground", "insertwidth", "values", "show", "validate", "validatecommand",
       "variable", "onvalue", "offvalue", "columns", "displaycolumns", "selectmode", "xscrollcommand", "yscrollcommand", "menu", "direction", "postcommand",
       "spacing1", "spacing2", "spacing3", "wrap", "undo", "tabs", "maxundo", "autoseparators", "blockcursor", "inactiveselectbackground", "tearoff", "mode",
       "length", "maximum", "value", "from_", "to", "sashwidth", "sashrelief", "takefocus", "labelanchor", "labelwidget", "default", "invalidcommand",
       "selectborderwidth", "setgrid", "insertborderwidth", "insertofftime", "insertontime", "buttonbackground", "activerelief", "elementborderwidth",
       "jump", "repeatdelay", "repeatinterval", "troughcolor", "highlightcolor", "offset", "overrelief", "repeatdelay", "width", "closeenough", "confine",
       "scrollregion", "xscrollincrement", "yscrollincrement", "tabstyle", "stretch", "weight", "readonlybackground", "disabledbackground", "data", "file", "format"}
PACK_ARGS = {"side", "fill", "expand", "padx", "pady", "ipadx", "ipady", "anchor", "before", "after", "in_"}
GRID_ARGS = {"row", "column", "rowspan", "columnspan", "sticky", "padx", "pady", "ipadx", "ipady", "in_"}
SIDES, FILLS = {"left", "right", "top", "bottom"}, {"x", "y", "both", "none"}
ANCHORS = {"n", "s", "e", "w", "ne", "nw", "se", "sw", "center"}
STYLES = set()          # style names configured through ttk.Style
CALLS = []              # (widget, method, args) log of interesting calls (e.g. clipboard, after)
ALL_BINDS = {}          # bind_all(event) -> [callbacks]


def _check_opts(cls, kw):
    for k, v in kw.items():
        if k not in STD: raise AssertionError(f"{cls}: unknown option '{k}'")
        if k in COLOR_KEYS and isinstance(v, str) and not COLOR.match(v): raise AssertionError(f"{cls}: bad colour {k}={v!r}")
        if k == "state" and v not in ("normal", "disabled", "readonly", "active", "hidden"): raise AssertionError(f"{cls}: bad state {v!r}")
        if k == "font":
            ok = isinstance(v, (tuple, str)) and (isinstance(v, str) or (len(v) >= 2 and isinstance(v[0], str) and isinstance(v[1], int)))
            if not ok: raise AssertionError(f"{cls}: bad font {v!r}")
        if k == "style" and v not in STYLES and not v.startswith("T"): raise AssertionError(f"{cls}: style {v!r} was never configured")
        if k == "style" and v.startswith("T") and v not in STYLES and "." not in v and v not in {"TButton", "TLabel", "TFrame", "TEntry"}:
            raise AssertionError(f"{cls}: style {v!r} was never configured")


class W:
    def __init__(s, master=None, **kw):
        _check_opts(type(s).__name__, kw)
        s.master, s.kw, s._mgr, s.children, s._sel, s._binds = master, dict(kw), None, [], (), {}
        s._tags, s._buf, s._rows = {}, "", {}
        if isinstance(master, W): master.children.append(s)
    # geometry
    def _geom(s, mgr):
        m = s.master
        if isinstance(m, W):
            if m._mgr not in (None, mgr): raise AssertionError(f"cannot mix pack and grid in the same parent ({type(m).__name__})")
            m._mgr = mgr
    def pack(s, **k):
        bad = set(k) - PACK_ARGS
        if bad: raise AssertionError(f"pack: unknown {bad}")
        if "side" in k and k["side"] not in SIDES: raise AssertionError(f"pack: side={k['side']}")
        if "fill" in k and k["fill"] not in FILLS: raise AssertionError(f"pack: fill={k['fill']}")
        if "anchor" in k and k["anchor"] not in ANCHORS: raise AssertionError(f"pack: anchor={k['anchor']}")
        s._geom("pack")
    def grid(s, **k):
        bad = set(k) - GRID_ARGS
        if bad: raise AssertionError(f"grid: unknown {bad}")
        if not set(k.get("sticky", "")) <= set("nsew"): raise AssertionError(f"grid: sticky={k.get('sticky')}")
        s._geom("grid")
    def place(s, **k):             # place() may be combined with pack/grid in real Tk
        bad = set(k) - {"x", "y", "relx", "rely", "anchor", "width", "height", "relwidth", "relheight", "in_"}
        if bad: raise AssertionError(f"place: unknown {bad}")
        if "anchor" in k and k["anchor"] not in ANCHORS: raise AssertionError(f"place: anchor={k['anchor']}")
    def pack_forget(s): pass
    def place_forget(s): pass
    def winfo_fpixels(s, v): return 96.0
    def grid_forget(s): pass
    def destroy(s):
        for c in list(s.children): c.destroy()              # like real Tk: children are destroyed too (and their own destroy() runs)
        if isinstance(s.master, W) and s in s.master.children: s.master.children.remove(s)
        s.children = []
    # config
    def config(s, *a, **k): _check_opts(type(s).__name__, k); s.kw.update(k)
    configure = config
    def cget(s, k): return s.kw.get(k)
    def __getitem__(s, k): return s.kw.get(k)
    def __setitem__(s, k, v): _check_opts(type(s).__name__, {k: v}); s.kw[k] = v
    def bind(s, ev, fn=None, add=None): s._binds[ev] = fn
    def bind_all(s, ev, fn=None, add=None): ALL_BINDS.setdefault(ev, []).append(fn)
    def tag_bind(s, tag, ev, fn=None, add=None): s._binds[(tag, ev)] = fn
    def columnconfigure(s, i, **k): s._mgr = s._mgr or "grid"; assert s._mgr == "grid", "columnconfigure on a pack parent"
    def rowconfigure(s, i, **k): s._mgr = s._mgr or "grid"; assert s._mgr == "grid", "rowconfigure on a pack parent"
    def grid_columnconfigure(s, *a, **k): pass
    def grid_rowconfigure(s, *a, **k): pass
    def add(s, w, **k): s.children.append(w)
    def pack_propagate(s, f): pass
    def grid_propagate(s, f): pass
    def focus_set(s): pass
    def focus_force(s): pass
    def lift(s): pass
    def after(s, ms, fn=None, *a): CALLS.append(("after", ms)); return "after#1"
    def after_cancel(s, j): pass
    def update_idletasks(s): pass
    def update(s): pass
    def title(s, t=None): s._title = t
    def geometry(s, g=None): s._geom_str = g
    def minsize(s, *a): pass
    def configure_bg(s, *a): pass
    def option_add(s, *a): pass
    def iconphoto(s, *a): pass
    def wm_overrideredirect(s, f): pass
    def wm_geometry(s, g): pass
    def protocol(s, *a): pass
    def transient(s, *a): pass
    def grab_set(s): pass
    def resizable(s, *a): pass
    def mainloop(s): pass
    def clipboard_clear(s): CALLS.append(("clipboard_clear",))
    def clipboard_append(s, t): CALLS.append(("clipboard_append", t))
    def winfo_screenwidth(s): return 1366
    def winfo_screenheight(s): return 768
    def winfo_rootx(s): return 100
    def winfo_rooty(s): return 100
    def winfo_height(s): return 30
    def winfo_width(s): return 300
    def winfo_exists(s): return True
    def winfo_children(s): return list(s.children)
    def select(s, w=None): s._cur = w if w is not None else getattr(s, "_cur", None)
    def index(s, *a): return 1 if not (a and a[0] == "end") else len(s._buf)
    def select_range(s, *a): pass
    def icursor(s, *a): pass
    def current(s, *a): pass
    def invoke(s): fn = s.kw.get("command"); return fn() if fn else None
    def winfo_reqwidth(s): return 100
    def tk_focusNext(s): return s
    # Entry / Combobox
    def get(s, *a):
        if type(s).__name__ in ("Text",): return s._buf
        return s.kw["textvariable"].get() if "textvariable" in s.kw else s._buf
    # Text
    def insert(s, idx, text="", *tags):
        if type(s).__name__ == "Treeview":
            raise AssertionError("Treeview.insert must use (parent, index, ...)")
        if s.kw.get("state") == "disabled" and type(s).__name__ == "Text": raise AssertionError("insert into a DISABLED Text (nothing would appear)")
        t = text; s._buf = t + s._buf if idx == "1.0" and s._buf == "" else (s._buf + t if idx == "end" else t + s._buf if idx == "1.0" else s._buf + t)
    def delete(s, *a):
        if type(s).__name__ == "Text":
            if s.kw.get("state") == "disabled": raise AssertionError("delete from a DISABLED Text")
            s._buf = ""
    def tag_configure(s, name, **k):
        for key in k:
            if key not in {"font", "foreground", "background", "spacing1", "spacing2", "spacing3", "justify", "lmargin1", "lmargin2", "rmargin", "underline",
                           "relief", "borderwidth", "bgstipple", "fgstipple", "offset", "overstrike", "wrap", "tabs", "elide", "selectbackground", "selectforeground"}:
                raise AssertionError(f"tag_configure: unknown option '{key}'")
            if key in COLOR_KEYS and not COLOR.match(k[key]): raise AssertionError(f"tag_configure: bad colour {key}={k[key]!r}")
        s._tags.setdefault(name, {}).update(k)
    def tag_add(s, name, *idx):
        if name not in s._tags and not name.startswith("r"): s._tags.setdefault(name, {})
        s._tags.setdefault(name, {})
    def tag_remove(s, *a): pass
    def tag_raise(s, *a): pass
    def tag_ranges(s, name): return ("1.0", "2.0")
    def see(s, *a): pass
    def yview(s, *a): pass
    def set(s, *a): pass
    def search(s, *a, **k): return ""
    def _item(s, kind, k):
        for key in ("fill", "outline"):
            if key in k and not COLOR.match(k[key]): raise AssertionError(f"canvas {kind}: bad colour {key}={k[key]!r}")
        if "font" in k and not (isinstance(k["font"], tuple) and isinstance(k["font"][1], int)): raise AssertionError(f"canvas {kind}: bad font {k['font']!r}")
        return 1
    def create_line(s, *a, **k): return s._item("line", k)
    def create_oval(s, *a, **k): return s._item("oval", k)
    def create_rectangle(s, *a, **k): return s._item("rect", k)
    def create_polygon(s, *a, **k): return s._item("polygon", k)
    def create_text(s, *a, **k): return s._item("text", k)
    # Treeview
    def heading(s, *a, **k): pass
    def column(s, *a, **k): pass
    def tag_has(s, *a): return ()
    def get_children(s, *a): return tuple(s._rows)
    def selection(s): return s._sel
    def selection_set(s, d): s._sel = (d,) if isinstance(d, str) else tuple(d)
    def selection_remove(s, *a): s._sel = ()
    def identify_row(s, y): return next(iter(s._rows), "")
    # ttk.Style
    # Notebook
    def tab(s, w, **k):
        if set(k) - {"text", "image", "compound", "state", "sticky", "padding", "underline"}: raise AssertionError(f"Notebook.tab: unknown {set(k)}")
        if k.get("state", "normal") not in ("normal", "disabled", "hidden"): raise AssertionError(f"Notebook.tab: state={k['state']}")
        s.__dict__.setdefault("tabstate", {})[id(w)] = k.get("state", s.__dict__.get("tabstate", {}).get(id(w), "normal"))


class Text(W):
    def insert(s, idx, text="", *tags):
        if s.kw.get("state") == "disabled": raise AssertionError("insert into a DISABLED Text (nothing would appear)")
        s._buf += text
    def delete(s, *a):
        if s.kw.get("state") == "disabled": raise AssertionError("delete from a DISABLED Text")
        s._buf = ""
    def get(s, *a): return s._buf


class Treeview(W):
    def insert(s, parent, idx, iid=None, **k):
        _check_opts("Treeview.insert", {x: y for x, y in k.items() if x in ("text", "values")})
        if set(k) - {"text", "values", "tags", "open", "image"}: raise AssertionError(f"Treeview.insert: unknown {set(k)}")
        s._rows[iid] = k; return iid
    def delete(s, *ids): [s._rows.pop(i, None) for i in ids]
    def tag_configure(s, name, **k): s._tags[name] = k
    def get_children(s, *a): return tuple(s._rows)
    def set(s, *a): pass


class Var:
    def __init__(s, master=None, value=None, **k): s.v = value
    def get(s): return s.v
    def set(s, v):
        s.v = v
        for fn in getattr(s, "_traces", []): fn("", "", "write")      # like real Tk: writing a variable fires its traces
    def trace_add(s, mode, fn): s._traces = getattr(s, "_traces", []) + [fn]


class Style:
    def __init__(s, *a, **k): pass
    def theme_use(s, name=None): pass
    def configure(s, name, **k):
        if name != ".": STYLES.add(name)
    def map(s, name, **k):
        if name != ".": STYLES.add(name)
    def layout(s, name, *a): STYLES.add(name)


class Menu(W):
    def add_command(s, **k):
        if set(k) - {"label", "command", "state", "accelerator", "image", "compound", "underline"}: raise AssertionError(f"Menu.add_command: unknown {set(k)}")
        s.__dict__.setdefault("items", []).append(dict(k))
    def entryconfig(s, i, **k):
        if set(k) - {"label", "command", "state"}: raise AssertionError(f"Menu.entryconfig: unknown {set(k)}")
        if k.get("state", "normal") not in ("normal", "disabled", "active"): raise AssertionError(f"Menu.entryconfig: state={k['state']}")
        s.items[i].update(k)
    def delete(s, *a): s.__dict__["items"] = []
    def add_separator(s): pass
    def tk_popup(s, *a): pass
    def grab_release(s): pass


def install():
    tk, ttk, fd, mb, tkfont = (types.ModuleType(n) for n in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox", "tkinter.font"))
    for m in (tk, ttk):
        for n in ("Frame", "Label", "Button", "Entry", "Combobox", "Checkbutton", "Scale", "PanedWindow", "LabelFrame", "Notebook", "Scrollbar", "Canvas",
                  "Toplevel", "Separator", "Menubutton", "Radiobutton", "PhotoImage", "Progressbar"):
            setattr(m, n, type(n, (W,), {}))
        m.Text, m.Treeview, m.Menu, m.Style = Text, Treeview, Menu, Style
    tk.Tk = type("Tk", (W,), {})
    # like real Tk, a variable created without a value reads as "" / 0 / False, never None
    tk.StringVar, tk.DoubleVar, tk.BooleanVar, tk.IntVar = (type(n, (Var,), {"__init__": (lambda d: lambda s, master=None, value=None, **k: Var.__init__(s, master, d if value is None else value))(d)})
                                                          for n, d in (("StringVar", ""), ("DoubleVar", 0.0), ("BooleanVar", False), ("IntVar", 0)))
    tk.ttk, tk.filedialog, tk.messagebox, tk.font = ttk, fd, mb, tkfont
    tkfont.families = lambda root=None: ("Segoe UI", "Consolas", "Arial")
    box = {"info": [], "warn": [], "error": []}
    mb.showinfo = lambda *a, **k: box["info"].append(a); mb.showwarning = lambda *a, **k: box["warn"].append(a); mb.showerror = lambda *a, **k: box["error"].append(a)
    fd.asksaveasfilename = lambda **k: ""; fd.askdirectory = lambda **k: ""
    mb.box = box; mb.answer = [True]
    mb.askyesno = lambda *a, **k: (box["info"].append(("ask",) + a), mb.answer[0])[1]
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd, "tkinter.messagebox": mb, "tkinter.font": tkfont})
    return tk, ttk, fd, mb
