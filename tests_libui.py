"""Part 6B: the document library inside the running program (libsvc.py, libui.py, app.py wiring).
Strict fake tkinter, real threads, real files.  Run: python tests_libui.py
NOTE: like the other GUI tests this proves the code is valid and behaves; it cannot show how the window looks."""
import os, sys, time, json, shutil, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_tk
tk, ttk, fd, mb = fake_tk.install()
import accounts; accounts.ITERATIONS = 2000
import app, libsvc, libui as LB, library
from library import SyncReport
from session import Session
ok = 0
def check(cond, msg):
    global ok
    assert cond, "FAIL: " + msg
    ok += 1; print("PASS", msg)

def mk(path, text="", old=True):
    """Write a file and make it look finished (files younger than 2 s are 'still being written' and wait)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(text, bytes) else "w", **({} if isinstance(text, bytes) else {"encoding": "utf-8"})) as f: f.write(text)
    if old: t = time.time() - 100; os.utime(path, (t, t))
    return path

def until(fn, secs=10):
    t0 = time.time()
    while time.time() - t0 < secs:
        if fn(): return True
        time.sleep(0.02)
    return False

def settle(a):
    """Wait for the running library job, then let the GUI thread take its result (what the 300 ms poll does)."""
    t = a.lib.thread
    if t: t.join(15)
    a._poll_lib()

def btns(w):
    out = []
    for c in w.children:
        if "command" in c.kw: out.append(c)
        out += btns(c)
    return out
def btn(w, text): return next(b for b in btns(w) if str(b.kw.get("text", "")).startswith(text))
def toast(a): return a.toast.kw.get("text", "").strip()
SEED = app.SEED_DOCS
n_seed = len([f for f in os.listdir(SEED) if f.endswith(".txt")])

tmp = tempfile.mkdtemp(); ws = os.path.join(tmp, "ws"); app.LOG, app.HIST = os.path.join(tmp, "log.csv"), os.path.join(tmp, "history.json")

# ================================================================= 1. the service on its own (no window)
print("--- service")
svc = libsvc.LibraryService(os.path.join(tmp, "svc"), SEED, app.SEED_QRELS, sessions=lambda: [])
docs, qs = svc.snapshot()
check(svc.seeded and len(docs) == n_seed and len(qs) == 20, f"first run: the {n_seed} sample documents and the 20 judged queries are in the library")
src = svc.lib.sources()
check(len(src) == 1 and src[0]["label"] == libsvc.SAMPLE_LABEL and os.path.dirname(src[0]["path"]) == os.path.abspath(os.path.join(tmp, "svc")),
      "the sample documents were COPIED into the workspace (a frozen exe never points at its temporary folder)")
check(os.path.exists(os.path.join(src[0]["path"], "qrels.json")), "qrels.json travels with the sample copy")
svc.close()
t0 = time.perf_counter(); svc = libsvc.LibraryService(os.path.join(tmp, "svc"), SEED, app.SEED_QRELS); docs2, qs2 = svc.snapshot(); dt = time.perf_counter() - t0
check(not svc.seeded and len(docs2) == n_seed and dt < 1.0, f"second start: nothing is copied or read again, documents are back in {dt * 1000:.0f} ms")
svc.lib.remove_source(svc.lib.sources()[0]["id"]); svc.close()
svc = libsvc.LibraryService(os.path.join(tmp, "svc"), SEED, app.SEED_QRELS); d3, q3 = svc.snapshot()
check(d3 == {} and q3 == [] and not svc.lib.sources(), "a sample source removed by an admin does not come back at the next start")
check(Session(d3, q3).search("index")["res"]["bm25"] == [] and Session(d3, q3).search("")["res"]["bm25"] == [], "searching an EMPTY library is harmless")
svc.close()
os.makedirs(os.path.join(tmp, "nodocs")); s0 = libsvc.LibraryService(os.path.join(tmp, "nodocs"), os.path.join(tmp, "missing"), None); d0, q0 = s0.snapshot()
check(len(d0) >= 10 and len(q0) >= 1, "bundled folder missing (damaged install): the small built-in demo set is used instead"); s0.close()

# ---- jobs, index preparation, errors, cancel
folder = os.path.join(tmp, "mine"); mk(os.path.join(folder, "alpha.txt"), "Alpha report\nzebra stripes are unique."); mk(os.path.join(folder, "beta.txt"), "Beta report\nsecond file about giraffes.")
S1, S2 = Session({}, []), Session({}, []); S2.stem = False
svc = libsvc.LibraryService(os.path.join(tmp, "svc2"), SEED, app.SEED_QRELS, sessions=lambda: [S1, Session({}, []), S2]); svc.snapshot()
check(svc.start("sync", why="startup"), "a job starts")
svc.thread.join(15); ev = svc.take()
check(len(ev) == 1 and ev[0]["why"] == "startup" and ev[0]["ready"] is not None and ev[0]["error"] is None, "'startup' always hands over a ready index, even when nothing changed")
r = ev[0]["ready"]; fl1, fl2 = S1.flags(), S2.flags()
check(set(r["built"]) == {fl1, fl2} and r["built"][fl1][1].N == len(r["docs"]), "one Index per distinct option set (two sessions with the same options share it)")
S1.adopt(r["docs"], r["queries"], r["built"][fl1]); check(S1._ix is r["built"][fl1][1] and S1.ix is S1._ix, "adopting a prepared index means the first search does not rebuild it")
S1.stem = False; S1.adopt(r["docs"], r["queries"], r["built"][fl1]); check(S1._ix is None, "options changed while it was being built: the stale index is ignored, not used")
sid = svc.lib.add_source(folder); svc.start("sync", {sid}); svc.thread.join(15); ev = svc.take()[0]
check(ev["rep"].added == 2 and ev["ready"] and any("zebra" in d["text"] for d in ev["ready"]["docs"].values()), "a new folder: its files are read, the changed documents + indexes arrive ready")
svc.start("sync"); svc.thread.join(15); ev = svc.take()[0]
check(ev["rep"].changes == 0 and ev["ready"] is None, "nothing changed: no index is rebuilt (a no-change sync costs almost nothing)")
# busy / cancel / worker errors
gate = threading.Event(); orig = svc.lib.sync
def blocked(source_ids=None, progress=None, cancel=None, only_retry=False):
    if progress: progress(5, 10, "x/y.txt")
    cancel.wait(10) if cancel else None
    return SyncReport(cancelled=bool(cancel and cancel.is_set()))
svc.lib.sync = blocked
check(svc.start("sync") and svc.busy and not svc.start("sync"), "a second job while one runs is refused (no two syncs at once)")
check(until(lambda: svc.prog == (5, 10, "x/y.txt")), "progress is published for the window")
svc.cancel.set(); svc.thread.join(10); ev = svc.take()[0]
check(ev["rep"].cancelled and not svc.busy and svc.prog is None, "cancel stops the job and clears the progress")
def boom(*a, **k): raise RuntimeError("disk exploded")
svc.lib.sync = boom; svc.start("sync"); svc.thread.join(10); ev = svc.take()[0]
check(ev["error"] and "disk exploded" in ev["error"] and not svc.busy, "an exception inside a job becomes an error event; the service stays usable")
check(any("disk exploded" in e["message"] for e in svc.lib.events(5)), "...and it is written to the library event log")
svc.lib.sync = orig; check(svc.start("sync") and (svc.thread.join(10) or True) and svc.take()[0]["error"] is None, "after an error the next job works")

# ---- watcher
libsvc.WATCH_SECONDS = 0.2
svc.set_watch(True); check(svc.watching and svc.watch_wanted(), "watcher on")
mk(os.path.join(folder, "gamma.txt"), "Gamma note\nnew penguins arrived."); got = []
check(until(lambda: got.extend(svc.take()) or any(e["why"] == "watch" and e["ready"] for e in got)), "a file added while the watcher runs arrives as a ready index by itself")
mk(os.path.join(folder, "broken.docx"), b"this is not a word file at all", old=True); until(lambda: got.extend(svc.take()) or any(e["rep"] and e["rep"].added for e in got[-3:]), 5)
time.sleep(1.2); svc.take(); time.sleep(1.2); quiet = svc.take()
check(not quiet, "a file that keeps failing does not wake the window every tick")
svc.set_watch(False); check(not svc.watching and not svc.watch_wanted(), "watcher off, and the choice is remembered")
svc.close(); svc2 = libsvc.LibraryService(os.path.join(tmp, "svc2"), SEED, app.SEED_QRELS); check(not svc2.watch_wanted(), "the 'off' choice survives a restart"); svc2.close()
libsvc.WATCH_SECONDS = 5.0
check(not any(t.name in ("library-job", "library-watch") and t.is_alive() for t in threading.enumerate()), "closing the service leaves no thread running")

# ================================================================= 2. the window
print("--- window")
a = app.App(workspace=ws); h = a.acc.create_first_admin("boss", "good password 1", "The Boss"); settle(a)
check(a.heal is not None and len(a.docs) == n_seed and a.S.docs is a.docs and a.hdr.chips[0].kw["text"] == f"{n_seed} documents", "start-up: the window shows the library's documents, header says how many")
check(a.S._ix is not None and a.S2._ix is a.S._ix, "the search index was built in the background during start-up (and shared)")
a.signed_in(h)
check([t[1] for t in a.tabs] == ["Simple", "Advanced", "Benchmark", "Library", "Admin"], "tabs: Simple, Advanced, Benchmark, Library, Admin")
check(a.nb.tabstate[id(a.lib_tab)] == "normal" and a.nb.tabstate[id(a.admin_tab)] == "normal", "administrator sees Library and Admin")
lt = a.lib_tab; a.nb.index = lambda *x: 3; a.tab_changed(); lt.refresh()
check(lt.tile["documents"].kw["text"] == f"{n_seed:,}", "Library tab: document count tile")
row = next(iter(lt.stree._rows.values())); check("Sample documents" in row["values"][0] and row["values"][1] == "Online", "source list shows the sample folder, online")
check(lt.tile["attention"].kw["text"] == "0" and "Nothing needs attention" in lt.rinfo.kw["text"], "nothing needs attention on a healthy library")
check(a.cur_tab() is a.lib_tab, "the selected tab is found by identity, not by a number")

# ---- add a folder
fd.askdirectory = lambda **k: ""; a.open_folder(); check(not a.lib.busy, "cancelling the folder dialog does nothing")
big = os.path.join(tmp, "docs2"); mk(os.path.join(big, "one.txt"), "Zebra handbook\nThe quagga is a zebra relative.")
mk(os.path.join(big, "two.txt"), "Copy of one\nSame words twice.");  shutil.copy2(os.path.join(big, "two.txt"), os.path.join(big, "two_copy.txt"))
mk(os.path.join(big, "عربي.txt"), "دليل البحث\nهذا مستند عربي عن الفهرس المقلوب.")
mk(os.path.join(big, "bad.docx"), b"PK-not-really a docx")
fd.askdirectory = lambda **k: big; a.open_folder(); check(a.lib.thread is not None and toast(a).startswith("Folder added"), "Add folder starts a background read (the window stays free) and says so")
settle(a)
check(len(a.docs) == n_seed + 5 and a.hdr.chips[0].kw["text"] == f"{n_seed + 5} documents", "when the job is done the new documents are in the sessions and the header counter moved")
a.sv.set("zebra quagga"); a.simple_search(); check("Zebra handbook" in a.sres._buf, "Simple tab finds a document from the new folder")
a.sv.set("المقلوب"); a.simple_search(); check("دليل البحث" in a.sres._buf, "...and an Arabic one")
check(a.S.docs is a.docs and a.S2.docs is a.docs and a.S._ix is not None, "both sessions hold the new documents and a ready index")
check(len(lt.stree._rows) == 2 and lt.tile["documents"].kw["text"] == f"{n_seed + 5:,}", "Library tab refreshed after the job")
rows = {v["values"][0].split("   ")[0]: v for v in lt.stree._rows.values()}; check(rows["docs2"]["values"][2] == 5 and rows["docs2"]["values"][3] == 1, "new source row: 5 files, 1 problem")
log = [r for r in a.acc.activity(h) if r["action"].startswith("library")]; check(log and log[0]["action"] == "library.add_source" and log[0]["target"] == "docs2", "adding a folder is written to the activity log")
a.qv.set("zebra"); a.search(); check(a.out["res"]["bm25"], "Advanced tab searches the new documents too")

# ---- needs attention / duplicates / events
lt.refresh(); check(lt.tile["attention"].kw["text"] == "1", "'Need attention' counts the broken file")
rt = lt.rtree; vals = [v["values"] for v in rt._rows.values()]; check(len(vals) == 1 and vals[0][0] == "bad.docx" and vals[0][1] in ("Could not read", "Warning", "Found by name only"), f"the broken file is listed with a plain reason ({vals[0][1]})")
lt.rtree.selection_set(next(iter(rt._rows))); mb.box["info"].clear(); lt.detail(); check(mb.box["info"] and "bad.docx" in mb.box["info"][-1][1], "double-click shows the file's details")
lt.view.set("Duplicates"); lt.fill_right(); check(any(v["values"][0] == "two_copy.txt" and v["values"][1] == "two.txt" for v in rt._rows.values()), "Duplicates view: the copy is listed next to the original")
lt.view.set("Recent events"); lt.fill_right(); check(len(rt._rows) >= 2 and any("Source added" in v["values"][2] for v in rt._rows.values()), "Recent events view shows what the library did")
lt.view.set("Needs attention"); lt.fill_right()
f_bad = next(f for f in a.lib.lib.files() if f["rel"] == "bad.docx"); check(lt.b_retry.kw["state"] == ("normal" if f_bad["status"] == "error" else "disabled"), "Retry failed is enabled only when a file really failed")
mk(os.path.join(big, "bad.docx"), b"PK-not-really a docx, edited")
lt.sync_now(); check(lt.b_sync.kw["state"] == "disabled" and lt.b_remove.kw["state"] == "disabled" and lt.b_add.kw["state"] == "disabled", "while a job runs the buttons that change documents are greyed out")
settle(a); check(lt.b_sync.kw["state"] == "normal" and "Library:" in toast(a), "...and come back when it ends, with a summary toast")
lt.retry_failed(); settle(a); check(True, "Retry failed runs without trouble")

# ---- progress, cancel, search keeps working
gate = threading.Event(); orig = a.lib.lib.sync
def slow(source_ids=None, progress=None, cancel=None, only_retry=False):
    if progress: progress(40, 120, "deep/folder/report.pdf")
    gate.wait(10); return orig(source_ids, progress, cancel, only_retry)
a.lib.lib.sync = slow; lt.sync_now()
check(until(lambda: a.lib.prog == (40, 120, "deep/folder/report.pdf")), "job is reading")
lt.tick(); check("Reading 40 of 120" in lt.plabel.kw["text"] and "report.pdf" in lt.plabel.kw["text"] and lt.pbar.kw["value"] > 30, "progress strip: 'Reading 40 of 120 · report.pdf' and the bar moves")
a.sv.set("inverted index"); a.simple_search(); check("nverted" in a.sres._buf, "searching keeps working while the library is syncing")
lt.cancel(); check("Stopping" in lt.plabel.kw["text"], "Cancel button says it is stopping"); gate.set(); settle(a); a.lib.lib.sync = orig

# ---- re-read / remove (with confirmation)
lt.sel_sid = a.lib.lib.sources()[1]["id"]; lt._sources = a.lib.lib.sources()
mb.answer[0] = False; lt.reread(); check(not a.lib.busy, "Re-read asks first; 'No' does nothing")
mb.answer[0] = True; lt.reread(); settle(a); check(len(a.docs) == n_seed + 5, "Re-read reads the folder again and the documents are the same")
mb.answer[0] = False; lt.remove(); check(len(a.docs) == n_seed + 5, "Remove asks first; 'No' keeps everything")
mb.answer[0] = True; lt.remove(); settle(a)
check(len(a.docs) == n_seed and not any("quagga" in d["text"] for d in a.docs.values()), "Remove: the folder's documents leave the search at once")
check(os.path.exists(os.path.join(big, "one.txt")), "...and the files on disk are untouched")
a.sv.set("zebra quagga"); a.simple_search(); check("Zebra handbook" not in a.sres._buf, "removed documents no longer match")
log = [r["action"] for r in a.acc.activity(h) if r["action"].startswith("library")]; check({"library.remove_source", "library.rebuild", "library.sync"} <= set(log), "sync / re-read / remove are all in the activity log")
# offline source keeps its documents
off = os.path.join(tmp, "usb"); mk(os.path.join(off, "usb1.txt"), "Usb file\nlives on a flash drive about narwhals."); lt.add_path(off); settle(a)
check(any("narwhals" in d["text"] for d in a.docs.values()), "a folder on a flash drive is added")
os.rename(off, off + "_unplugged"); lt.sync_now(); settle(a)
check(any("narwhals" in d["text"] for d in a.docs.values()), "flash drive unplugged: its documents stay searchable")
lt.refresh(); row = [v for v in lt.stree._rows.values() if "usb" in v["values"][0]][0]; check(row["values"][1] == "Offline" and "Offline folders keep" in lt.note.kw["text"], "...and the list says Offline, with the reason")
os.rename(off + "_unplugged", off)
check(lt.add_path(os.path.join(tmp, "does-not-exist")) is False and mb.box["warn"], "adding a folder that does not exist is explained, nothing crashes")

# ---- watcher switch
libsvc.WATCH_SECONDS = 0.2
lt.watch.set(False); lt.toggle_watch(); check(not a.lib.watching and "off" in toast(a), "checkbox: automatic updates off")
lt.watch.set(True); lt.toggle_watch(); check(a.lib.watching, "checkbox: automatic updates on")
mk(os.path.join(tmp, "usb", "usb2.txt"), "Another usb file\nabout pelicans.")
check(until(lambda: (a._poll_lib(), any("pelicans" in d["text"] for d in a.docs.values()))[1]), "watcher: a file dropped into a folder shows up in search without pressing anything")
check(toast(a).startswith("Library updated"), "...with a small 'Library updated' toast")
libsvc.WATCH_SECONDS = 5.0

# ---- an empty library tells people what to do
for s in a.lib.lib.sources(): a.lib.lib.remove_source(s["id"])
a.lib.start("sync", why="remove"); settle(a)
check(len(a.docs) == 0 and a.hdr.chips[0].kw["text"] == "0 documents" and a.hdr.chips[1].kw["text"] == "0 judged queries", "all folders removed: header says 0 documents, 0 judged queries")
a.sv.set("index"); a.simple_search(); check("library is empty" in a.sres._buf and "Library tab" in a.sres._buf, "empty library: the Simple tab says what to do (administrator)")
a.qv.set("index"); a.search(); check(a.out["res"]["bm25"] == [], "Advanced tab: empty result, no crash")
lt.refresh(); check("library is empty" in lt.note.kw["text"].lower(), "Library tab explains an empty library")
lt.add_path(SEED); settle(a); check(len(a.docs) == n_seed, "adding a folder to an empty library brings the search back")

# ================================================================= 3. permissions
print("--- permissions")
a.acc.create_user(h, "edna", "editor password 1", "editor", "Ed", must_change=False); a.acc.create_user(h, "vivi", "viewer password 1", "viewer", "Vi", must_change=False)
a.lock(None); ge = a.acc.login("edna", "editor password 1"); a.signed_in(ge)
check(a.nb.tabstate[id(a.lib_tab)] == "normal" and a.nb.tabstate[id(a.admin_tab)] == "hidden", "an editor (Open folders / sync library) sees Library but not Admin")
n0 = len(a.lib.lib.sources()); a.lib_tab.add_path(big); settle(a); check(len(a.lib.lib.sources()) == n0 + 1 and any("quagga" in d["text"] for d in a.docs.values()), "the editor can add a folder")
a.lock(None); gv = a.acc.login("vivi", "viewer password 1"); a.signed_in(gv)
check(a.nb.tabstate[id(a.lib_tab)] == "hidden", "a viewer does not see the Library tab")
n1 = len(a.lib.lib.sources()); check(a.lib_tab.add_path(os.path.join(tmp, "usb")) is False and len(a.lib.lib.sources()) == n1 and "permission" in toast(a), "a viewer calling it anyway is refused with a toast")
a.lib_tab.sync_now(); a.lib_tab.remove(); a.lib_tab.toggle_watch(); check(not a.lib.busy and len(a.lib.lib.sources()) == n1, "sync / remove / watch are refused for a viewer too")
vlog = [r for r in a.acc.activity(a.acc.login("boss", "good password 1"), user="vivi") if r["action"] == "denied"]; check(len(vlog) >= 4, "...and every refusal is in the activity log")
a.sv.set("zebra"); a.simple_search(); check("Zebra handbook" in a.sres._buf, "the viewer still searches everything the library holds")
a.lock(None); a.signed_in(a.acc.login("boss", "good password 1"))
a.lib.lib.add_source(os.path.join(tmp, "usb")); a.lib.start("sync"); a.lib.thread.join(10); a.lock(None); settle(a)
check(any("pelicans" in d["text"] for d in a.docs.values()), "a result that arrives while nobody is signed in is applied quietly (no toast, no crash)")

# ================================================================= 4. close / restart / self-repair
print("--- restart")
a.signed_in(a.acc.login("boss", "good password 1")); a.lib.set_watch(True); app_docs_before = dict(a.docs); a.on_close()
check(not a.lib.watching and not any(t.name in ("library-job", "library-watch") and t.is_alive() for t in threading.enumerate()), "closing the window stops the watcher and every library thread")
t0 = time.perf_counter(); a2 = app.App(workspace=ws); dt = time.perf_counter() - t0; n_docs = len(a2.docs)
check(n_docs == len(app_docs_before), f"restart: all {n_docs} documents are there immediately, nothing is re-read ({dt:.2f} s incl. window)"); settle(a2)
check(a2.lib.last is not None and a2.lib.last.changes == 0, "the start-up sync found nothing to change"); a2.on_close()
# damaged database at start-up
ws_bad = os.path.join(tmp, "ws_bad"); b = app.App(workspace=ws_bad); settle(b); n_b = len(b.docs); b.on_close()
with open(os.path.join(ws_bad, "library.db"), "wb") as f: f.write(b"garbage" * 500)
for ext in ("-wal", "-shm"):
    try: os.remove(os.path.join(ws_bad, "library.db" + ext))
    except OSError: pass
c = app.App(workspace=ws_bad); settle(c)
check(len(c.docs) == n_b and len(c.queries) == 20, f"library.db destroyed: at the next start it is set aside, rebuilt from sources.json and all {n_b} documents are read again")
check(any(f.startswith("library.db.corrupt-") for f in os.listdir(ws_bad)), "the damaged file is kept for inspection, not deleted"); c.on_close()
# bundled sample folder missing AND first run
shutil.rmtree(os.path.join(tmp, "ws_demo"), ignore_errors=True); orig_seed = app.SEED_DOCS; app.SEED_DOCS = os.path.join(tmp, "nothing-here")
d = app.App(workspace=os.path.join(tmp, "ws_demo")); settle(d); check(len(d.docs) >= 10, "first run without the bundled folder still opens with the built-in demo set"); d.on_close(); app.SEED_DOCS = orig_seed
print(f"\nLIBRARY IN THE APP TEST: {ok} checks passed")
