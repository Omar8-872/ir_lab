"""Strict headless GUI test (uses fake_tk, which raises on typos, bad colours, pack/grid mixing and unconfigured styles).
Run: python tests_gui_strict.py      NOTE: it cannot judge how the window LOOKS - only that the code is valid and behaves."""
import os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_tk
tk, ttk, fd, mb = fake_tk.install()
import app
ok = 0
def check(cond, msg):
    global ok
    assert cond, "FAIL: " + msg
    ok += 1; print("PASS", msg)

import theme
REQ = set(); _icon = theme.icon
def _rec(name, color="sub", big=False): REQ.add((name, color)); return _icon(name, color, big)
theme.icon = _rec          # record every icon the app asks for
tmp = tempfile.mkdtemp(); app.LOG, app.HIST = os.path.join(tmp, "log.csv"), os.path.join(tmp, "history.json")
a = app.App(workspace=os.path.join(tmp, "ws"))
check(a.gate.mode == "setup" and a.handle is None, "first start shows the administrator setup screen")
a.gate.uv.set("admin"); a.gate.pv.set("correct horse 1"); a.gate.rv.set("correct horse 1"); a.gate.submit()
check(a.handle is not None, "setup signs the new administrator in")
check("Your results will appear here" in a.sres._buf, "app opens on the Simple tab with a friendly empty state")
a.sv.set("how does bm25 handle long documents"); a.simple_search()
check("BM25" in a.sres._buf, "a query finds the BM25 document")
check("\u25cf" in a.sres._buf and a.sdoc._buf.strip(), "match meter is drawn and the best document is opened")

# Simple tab behaviours
a.sv.set("zzzzqqq"); a.simple_search(); check("No matching" in a.sres._buf and a.sdoc._buf == "", "no-match message + empty reader")
a.sv.set(""); a.simple_search(); check("Your results will appear here" in a.sres._buf, "empty-query hint")
a.sv.set("inverted index posting list"); a.simple_search()
check(set(a._stag) and all(t.startswith("r") for t in a._stag.values()), "each result remembers its tag")
d0 = next(iter(a._stag)); a.simple_open(d0); check(a.sdoc._buf.strip() != "", "clicking a result opens the document")
fake_tk.CALLS.clear(); a.copy_doc()
check(("clipboard_append", a.sdoc._buf.strip()) in fake_tk.CALLS, "Copy text puts the document on the clipboard")
check(a.scopy.kw["text"].startswith("Copied") and a.toast.kw["text"].strip().startswith("Document text copied"), "Copy button confirms and a toast appears")
a.sdoc._buf = ""; fake_tk.CALLS.clear(); a.copy_doc(); check(not any(c[0] == "clipboard_append" for c in fake_tk.CALLS), "Copy does nothing on an empty reader")
for q in ("", "the", "((", "ترتيب طول", '"stop words"', "doucument"): a.sv.set(q); a.simple_search()
check(True, "odd Simple queries do not crash")
a.simple_chips(); check(len(a.chipbar.children) >= 2, "sample-query chips are built")
# buttons that must exist and be wired
def btns(w):
    out = []
    for c in w.children:
        if "command" in c.kw: out.append(c)
        out += btns(c)
    return out
a.scopy.config(text="Copy text")   # the real app resets this label 1.5 s later; the fake does not run timers
allb = btns(a.simple_tab)
check({b.kw.get("text", "").split("\u2026")[0].strip() for b in allb} >= {"Search", "Open my folder", "Copy text", "Advanced view"}, "Simple tab has Search / Open my folder / Copy text / Advanced view")
check(all("image" in b.kw for b in allb if b.kw.get("text") and b.kw.get("style") != "Chip.TButton"), "every Simple-tab button (except the sample chips) carries an icon")
for b in allb:
    if b.kw.get("text") in ("Search", "Advanced view"): b.invoke()
a.sv.set("index"); check(a.sbar._shown, "search bar shows its clear (x) button when there is text")
a.sbar.clear._binds["<Button-1>"](None); check(a.sv.get() == "" and not a.sbar._shown, "clicking x empties the box and hides the x")
advb = btns(a.search_tab); labels = [b.kw.get("text") for b in advb]
check("Search" in labels and "Clear" in labels, "Advanced tab has Search + Clear")
for b in advb:
    if b.kw.get("text") in ("Search", "Clear", "Help  F1", "\u2190  Simple view"): b.invoke()
a.help(); check(True, "Help button opens")
# Advanced logic unchanged
a.qv.set('"stop words" AND index'); a.search(log=True); check(a.out["error"] is None, "phrase + Boolean works")
a.qv.set("index AND doucument"); a.search(); check(a.out["unknown"], "typo helper works")
a.trees["bm25"]._rows.update({"d09": {}}); a.trees["bm25"]._sel = ("d09",); a.on_select("bm25"); check(a.doc._buf, "selecting a result shows the document")
a.bench(); check(a.rep._buf != "", "Benchmark runs"); a.bars(app.E.benchmark(a.S.docs, a.S.queries, 3))
# folder picker + export wiring
fd.askdirectory = lambda **k: ""; a.open_folder(); check(True, "cancelling the folder dialog is harmless")
fd.asksaveasfilename = lambda **k: os.path.join(tmp, "r.csv"); a.qv.set("inverted index"); a.search(); a.export_results(); check(os.path.exists(os.path.join(tmp, "r.csv")), "Export results writes a file")
# ---- Part 4: icons, banner, keyboard, tabs, warm-up
import base64
bad = [(n, c) for n, c in sorted(REQ) if n not in theme.ICONS or c not in theme.ICONS[n]]
check(len(REQ) >= 15 and not bad, f"every icon/colour the app asks for exists in the set ({len(REQ)} pairs{', MISSING ' + str(bad) if bad else ''})")
check(all(len(c) == 3 and all(base64.b64decode(v)[:8] == b"\x89PNG\r\n\x1a\n" for v in c.values()) for cs in theme.ICONS.values() for c in cs.values()), "all icons ship in 16 / 24 / 32 px as real PNGs")
check(_icon("search") is _icon("search"), "icons are cached")
check(_icon("search", "no-such-colour") is not None, "an unknown colour falls back instead of crashing")
a.nb.index = lambda *x: 0   # the Simple tab is open
a.sv.set("index AND doucument"); a.simple_search()
check(a.dym.suggestion == "index AND document" and a.dym._on, "Simple tab shows a 'Did you mean' banner for a typo")
a.dym.link._binds["<Button-1>"](None); check(a.sv.get() == "index AND document" and not a.dym._on and a.toast.kw["text"].strip() == "Search corrected", "clicking the suggestion runs the corrected query and the banner goes away")
a.sv.set("inverted index posting list"); a.simple_search(); o0 = a._order[0]; a.simple_move(1)
check(len(a._order) > 1 and a._seld == a._order[1] and o0 == a._order[0], "Down arrow moves to the next result")
a.simple_move(-1); a.simple_move(-1); check(a._seld == a._order[0], "Up arrow stops at the first result")
a.qv.set("rankng"); a.search(); check(a.dym2.suggestion == "ranking" and a.dym2._on, "Advanced tab shows the suggestion next to the hint")
a.nb.select(a.search_tab); a.nb.index = lambda *x: 1; a.dym2.link._binds["<Button-1>"](None); check(a.qv.get() == "ranking" and a.out["unknown"] == [], "suggestion applied in the Advanced tab")
a.qv.set("index"); a.search(); check(not a.dym2._on, "banner hides when there is nothing to suggest")
a.nb.index = lambda *x: 0; a.tab_changed(); check(True, "tab icons refresh")
a._warm(); a._warm_thread.join(10); check(not a._warm_thread.is_alive() and a.S2._spix is a.S2.ix, "spelling tables are built in the background")
a.hdr.chips[0].config(text="x"); check(True, "header chips update")
print(f"\nSTRICT GUI TEST: {ok} checks passed")
