"""Headless smoke test of app.py with a fake tkinter (checks the Python logic of every GUI callback). Run: python tests_gui_smoke.py"""
import sys, types, os
class W:
    def __init__(s, *a, **k): s._sel = ()
    def __getattr__(s, n):
        if n.startswith("__"): raise AttributeError(n)
        return lambda *a, **k: W()
    def __getitem__(s, k): return None
    def __setitem__(s, k, v): pass
    def get_children(s, *a): return ()
    def winfo_screenwidth(s): return 1366
    def winfo_screenheight(s): return 768
    def selection(s): return s._sel
    def identify_row(s, y): return "d09"
    def index(s, *a): return 1
    def winfo_rootx(s): return 100
    def winfo_rooty(s): return 100
    def winfo_height(s): return 30
    def winfo_exists(s): return True
    def winfo_children(s): return []
class Var:
    def __init__(s, value=None, **k): s.v = value
    def get(s): return s.v
    def set(s, v): s.v = v
    def trace_add(s, *a): pass
tk, ttk, fd, mb = (types.ModuleType(n) for n in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"))
for m in (tk, ttk):
    for n in ("Frame", "Label", "Button", "Entry", "Combobox", "Checkbutton", "Scale", "PanedWindow", "LabelFrame", "Treeview", "Notebook", "Scrollbar", "Text", "Canvas", "Style", "PhotoImage", "Toplevel", "Menubutton", "Progressbar"): setattr(m, n, W)
tk.Tk = W; tk.Menu = W; tk.StringVar = tk.DoubleVar = tk.BooleanVar = Var; tk.ttk, tk.filedialog, tk.messagebox = ttk, fd, mb
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.filedialog": fd, "tkinter.messagebox": mb})
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, tempfile
a = app.App(workspace=tempfile.mkdtemp()); a.signed_in(a.acc.create_first_admin("admin", "correct horse 1")); assert a.handle
a.qv.set("index AND doucument"); a.search(log=False)
assert a.out["unknown"], "typo helper"
for q in ("index AND documents", "ترتيب AND طول", "the", "", "((", "bm25 OR"):
    a.qv.set(q); a.search()
a.trees["bm25"]._sel = ("d09",); a.qv.set("index AND documents"); a.search(); a.on_select("bm25")
a.toggle(types.SimpleNamespace(y=1), "bm25"); a.bench(); a.bars(app.E.benchmark(a.S.docs, a.S.queries, 3)); a.heat({(k1, b): .8 + k1 * b / 100 for k1 in (.5, 1.0) for b in (0, .5)})
a.syn.set(True); a.title_w.set(True); a.qv.set("reduce words to their root"); a.search(); assert a.out["added"], "synonyms"; a.syn.set(False); a.title_w.set(False)
a.k.set(5); a.options(); a.search(); a.report_callback_exception(ValueError, ValueError("x"), None)
sl = [w for w in (app.T.Slider,)][0]; v = Var(1.5); x = sl(a, "k1", v, 0, 3, .1, 1, lambda: None); x._click(types.SimpleNamespace(x=75)); x._wheel(types.SimpleNamespace(delta=120))

# ---- v3: best-match card, phrase search, export, help, tooltip, history ----
import tempfile, csv as _csv
tmp = tempfile.mkdtemp(); app.LOG, app.HIST = os.path.join(tmp, "log.csv"), os.path.join(tmp, "history.json")
a.qv.set("how do search engines find documents quickly"); a.search(); assert a.best_d, "best match card has a document"
a.qv.set(""); a.search(); assert a.best_d is None, "best match card is empty without a query"
a.qv.set("zzzzqqq"); a.search(); assert a.best_d is None
a.qv.set('"stop words" AND index'); a.search(log=True); assert a.out["error"] is None
a.qv.set('"unclosed'); a.search(); assert a.out["error"] and "quote" in a.out["error"]
a.qv.set("inverted index"); a.search(log=True)
assert app.load_history()[:2] == ["inverted index", '"stop words" AND index'], app.load_history()
fd.asksaveasfilename = lambda **k: os.path.join(tmp, "r.csv"); mb.showinfo = mb.showerror = mb.showwarning = lambda *x, **k: None
a.export_results(); rows = list(_csv.reader(open(os.path.join(tmp, "r.csv"), encoding="utf-8-sig")))
assert rows[0][:3] == ["query", "model", "rank"] and len(rows) > 1, rows[:2]
a.help(); a.help(); tp = app.T.Tip(W(), "tip text"); tp._on(); tp._show(); tp._off()
a.qv.set("index"); a.search(); a.sel = None; a.update_best()
# ---- v4: simple tab ----
a.sv.set("how does bm25 handle long documents"); a.simple_search(); a.simple_open("d09")
for q in ("", "zzzqqq", "doucument", "ترتيب طول", '"stop words"', "the", "(("): a.sv.set(q); a.simple_search()
a.simple_typed(); a.simple_chips(); a.focus_query(); a.sv.set("index"); a.simple_search()
print("GUI v3 extras OK")
print("GUI smoke OK")
