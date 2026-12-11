"""Part 6A tests: diagnostics + self-repair (no GUI). Run: python tests_diagnostics.py"""
import os, sys, io, json, time, shutil, tempfile, zipfile, sqlite3, threading, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library as L
from library import Library
import accounts as A
import diagnostics as D
from diagnostics import Diagnostics, OK, INFO, WARN, FAIL
import engine as E
from session import Session

L.DEBOUNCE_SEC = 0
HERE = os.path.dirname(os.path.abspath(__file__)); P = F = 0
PW = "Str0ng!Pass-9x"

def check(name, cond, info=""):
    global P, F
    if cond: P += 1; print("PASS", name)
    else: F += 1; print("FAIL", name, info)

def fresh(n=12, accounts=True, base=True):
    """workspace + docs folder with n real project documents, synced; returns (ws, docs_dir, base_dir)."""
    root = tempfile.mkdtemp(prefix="irdiag_"); ws, dd, bd = (os.path.join(root, x) for x in ("ws", "docs", "base")); os.makedirs(dd); os.makedirs(bd)
    names = sorted(os.listdir(os.path.join(HERE, "docs")))[:n]
    for nm in names: shutil.copy(os.path.join(HERE, "docs", nm), dd)
    lib = Library(ws); lib.add_source(dd, label="docs"); lib.sync(); lib.close()
    if accounts: a = A.Accounts(ws); a.create_first_admin("admin", PW); a.close()
    if base: json.dump(["boolean", "bm25"], open(os.path.join(bd, "history.json"), "w"))
    return ws, dd, bd

def diag(ws, bd=None, **kw): return Diagnostics(ws, base_dir=bd, need_gui=False, **kw)
def nlib(ws):
    c = sqlite3.connect(os.path.join(ws, "library.db")); n = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]; c.close(); return n
def sql(ws, db, q, args=()):
    c = sqlite3.connect(os.path.join(ws, db)); c.execute(q, args); c.commit(); c.close()
def raw(p): return open(p, "rb").read()

# ---------------------------------------------------------------- 1. healthy workspace
ws, dd, bd = fresh()
r = diag(ws, bd).run()
check("healthy: no failures or warnings", r.healthy and not r.problems(), r.text())
check("healthy: worst status is ok or info", r.worst in (OK, INFO))
check("healthy: nothing fixable", not r.fixable())
check("healthy: all main groups present", {f.group for f in r.findings} >= {"Environment", "Workspace", "Library", "Documents", "Accounts", "Search engine", "Program files"})
check("healthy: library, documents and accounts reported ok", all(r.get(i).status == OK for i in ("lib.file", "lib.integrity", "files.stale", "acc.file", "acc.admin", "acc.log", "eng.build", "eng.models")), r.text())
check("healthy: a document is found by its own title", r.get("eng.self") and r.get("eng.self").status == OK, r.text())
check("healthy: mirror is up to date", r.get("lib.mirror").status == OK)
check("healthy: history file valid", r.get("usr.history").status == OK)
c = r.counts(); check("counts add up to the number of findings", sum(c.values()) == len(r.findings))
check("to_dict is JSON serialisable", bool(json.dumps(r.to_dict())))
check("text report is non-empty and lists the sections in order", r.text().index("== Environment") < r.text().index("== Library") < r.text().index("== Accounts"))
check("a diagnostic run never creates a library or accounts file in an empty workspace", True)
empty = tempfile.mkdtemp(); diag(empty).run(); check("empty workspace stays empty (no db created)", not os.path.exists(os.path.join(empty, "library.db")) and not os.path.exists(os.path.join(empty, "accounts.db")), os.listdir(empty))
check("every finding id has an Arabic title", all(f.title_ar for f in r.findings), [f.id for f in r.findings if not f.title_ar])

# ---------------------------------------------------------------- 2. first run
r0 = diag(empty).run()
check("first run: library is INFO not a failure", r0.get("lib.file").status == INFO and r0.get("acc.file").status == INFO)
check("first run: engine says nothing to index", r0.get("eng.build") is None or r0.get("eng.build").status in (INFO, OK))
check("first run: workspace writable", r0.get("ws.writable").status == OK)

# ---------------------------------------------------------------- 3. stale / missing files
ws, dd, bd = fresh()
p0 = os.path.join(dd, sorted(os.listdir(dd))[0]); os.remove(p0)
p1 = os.path.join(dd, sorted(os.listdir(dd))[1]); open(p1, "a", encoding="utf-8").write("\nextra words added later\n")
open(os.path.join(dd, "brand_new.txt"), "w").write("New\nbrand new file")
r = diag(ws, bd).run(); f = r.get("files.stale")
check("stale: new, changed and deleted files noticed", f.status == WARN and "1 new, 1 changed and 1 deleted" in f.detail, f.detail)
check("stale: fix is sync", f.fix == "sync")
before = nlib(ws); fx = diag(ws, bd).repair(r)
check("stale: repair ran sync ok", len(fx) == 1 and fx[0].ok and fx[0].fix == "sync", fx)
r = diag(ws, bd).run(); check("stale: clean after repair", r.get("files.stale").status == OK, r.text())
check("stale: the new file was read and the deleted one forgotten", nlib(ws) == before, (before, nlib(ws)))
check("repair twice: second time nothing to do", diag(ws, bd).repair() == [])

# ---------------------------------------------------------------- 4. failed files -> retry
ws, dd, bd = fresh()
sql(ws, "library.db", "UPDATE files SET status='error', error='simulated crash', attempts=3 WHERE id=(SELECT MIN(id) FROM files)")
r = diag(ws, bd).run(); f = r.get("files.failed")
check("failed: warned with the reason", f.status == WARN and "simulated crash" in f.detail, f.detail)
check("failed: fix is retry_failed", f.fix == "retry_failed")
fx = diag(ws, bd).repair(r); r2 = diag(ws, bd).run()
check("failed: retry re-read the file", fx[0].ok and r2.get("files.failed") is None, r2.text())

# ---------------------------------------------------------------- 5. inconsistent rows -> repair_rows with backup
ws, dd, bd = fresh(); n0 = nlib(ws)
sql(ws, "library.db", "INSERT INTO docs (file_id, name, title, text) VALUES (9999, '', 'ghost', 'ghost text')")
sql(ws, "library.db", "DELETE FROM docs WHERE file_id=(SELECT MIN(id) FROM files)")
r = diag(ws, bd).run(); f = r.get("lib.integrity")
check("rows: inconsistency found (orphan + file without text)", f.status == WARN and "1 orphan" in f.detail and "1 files without" in f.detail, f.detail)
fx = diag(ws, bd).repair(r)
check("rows: repair ok", fx and fx[0].fix == "repair_rows" and fx[0].ok, fx)
check("rows: a backup was saved first", len(os.listdir(os.path.join(ws, "backups"))) == 1)
check("rows: documents are back, ghost gone", nlib(ws) == n0, (n0, nlib(ws)))
check("rows: consistent afterwards", diag(ws, bd).run().get("lib.integrity").status == OK)
bk = os.path.join(ws, "backups", os.listdir(os.path.join(ws, "backups"))[0]); c = sqlite3.connect(bk)
check("rows: the backup is a readable database containing the ghost row (state before repair)", c.execute("SELECT COUNT(*) FROM docs WHERE title='ghost'").fetchone()[0] == 1); c.close()

# ---------------------------------------------------------------- 6. damaged library.db
ws, dd, bd = fresh(); n0 = nlib(ws); path = os.path.join(ws, "library.db")
for ext in ("-wal", "-shm"):
    if os.path.exists(path + ext): os.remove(path + ext)
open(path, "r+b").write(b"NOT A DATABASE" * 800)
bytes_before = raw(path); r = diag(ws, bd).run(); f = r.get("lib.file")
check("damaged: reported as FAIL", f.status == FAIL and f.fix == "recover_library", f)
check("damaged: diagnosing did not touch the file", raw(path) == bytes_before)
fx = diag(ws, bd).repair(r)
check("damaged: recovery ok", any(x.fix == "recover_library" and x.ok for x in fx), fx)
check("damaged: the old file was set aside", any(".corrupt-" in n for n in os.listdir(ws)))
check("damaged: sources restored and documents re-read", nlib(ws) == n0, (n0, nlib(ws)))
r = diag(ws, bd).run(); check("damaged: healthy again (corrupt copy is only a note)", not r.problems(), r.text())
check("damaged: the user's own documents were not touched", len(os.listdir(dd)) == 12)

# ---------------------------------------------------------------- 7. housekeeping + self_heal
ws, dd, bd = fresh()
os.remove(os.path.join(ws, "sources.json")); open(os.path.join(ws, "sources.json.tmp"), "w").write("{}"); open(os.path.join(bd, "history.json"), "w").write("{{{ broken")
old = os.path.join(ws, "library.db.corrupt-1000"); new = os.path.join(ws, "accounts.db.corrupt-2000"); open(old, "wb").write(b"x"); open(new, "wb").write(b"y")
os.utime(old, (time.time() - 90 * 86400,) * 2)
r = diag(ws, bd).run()
check("housekeeping: mirror missing detected (auto)", r.get("lib.mirror").status == WARN and r.get("lib.mirror").auto)
check("housekeeping: tmp file detected (auto)", r.get("ws.tmp") and r.get("ws.tmp").auto)
check("housekeeping: damaged history detected (auto)", r.get("usr.history").status == WARN and r.get("usr.history").auto)
check("housekeeping: old corrupt copy detected (auto)", r.get("lib.corrupt") and r.get("lib.corrupt").auto)
rep, fixes = diag(ws, bd).self_heal()
check("self_heal: four housekeeping repairs", sorted(x.fix for x in fixes) == ["clean_corrupt", "clean_tmp", "reset_history", "write_mirror"], [x.fix for x in fixes])
check("self_heal: all succeeded", all(x.ok for x in fixes), fixes)
check("self_heal: mirror rewritten", os.path.exists(os.path.join(ws, "sources.json")) and json.load(open(os.path.join(ws, "sources.json")))[0]["path"] == dd)
check("self_heal: tmp removed", not os.path.exists(os.path.join(ws, "sources.json.tmp")))
check("self_heal: old corrupt copy removed, recent kept", not os.path.exists(old) and os.path.exists(new))
check("self_heal: history reset and the broken file kept as .bad", json.load(open(os.path.join(bd, "history.json"))) == [] and any(".bad-" in n for n in os.listdir(bd)))
check("self_heal: no repair that changes data (sync/rows) was run", not os.path.exists(os.path.join(ws, "backups")))
check("self_heal: healthy afterwards", diag(ws, bd).run().healthy)
good = json.dumps(["a"]); open(os.path.join(bd, "history.json"), "w").write(good); diag(ws, bd).self_heal()
check("self_heal: a valid history is left alone", open(os.path.join(bd, "history.json")).read() == good)

# ---------------------------------------------------------------- 8. sources offline: never delete
ws, dd, bd = fresh(); n0 = nlib(ws); moved = dd + "_unplugged"; os.rename(dd, moved)
r = diag(ws, bd).run(); s = [f for f in r.findings if f.id.startswith("src.")][0]
check("offline: source reported as WARN with its path", s.status == WARN and dd in s.detail, s)
check("offline: not auto fixable (the user must plug it in)", s.fix == "")
check("offline: files are not reported as deleted", r.get("files.stale") is None or r.get("files.stale").status == OK, r.get("files.stale"))
diag(ws, bd).repair(r); check("offline: repair deleted nothing", nlib(ws) == n0)
check("offline: Arabic title for dynamic source id", s.title_ar)
os.rename(moved, dd)
ws2, dd2, bd2 = fresh(); lib = Library(ws2); sid = lib.sources()[0]["id"]; lib.close()
sql(ws2, "library.db", "UPDATE sources SET last_sync=0"); r = diag(ws2, bd2).run(); check("never-synced source gets a sync fix", [f for f in r.findings if f.id.startswith("src.")][0].fix == "sync")

# ---------------------------------------------------------------- 9. accounts
ws, dd, bd = fresh()
sql(ws, "accounts.db", "UPDATE users SET active=0")
r = diag(ws, bd).run(); f = r.get("acc.admin")
check("accounts: no active admin is a FAIL", f.status == FAIL, f)
check("accounts: advice gives the emergency command with the workspace", "reset-admin" in f.advice and ws in f.advice, f.advice)
check("accounts: not auto fixable", f.fix == "")
sql(ws, "accounts.db", "UPDATE users SET active=1, locked_until=?", (time.time() + 600,))
check("accounts: a locked account is a note", diag(ws, bd).run().get("acc.locked").status == INFO)
sql(ws, "accounts.db", "UPDATE users SET locked_until=0")
a = A.Accounts(ws); h = a.login("admin", PW); a.record(h, "search", "q", "x"); a.record(h, "search", "q2", "y"); a.close()
sql(ws, "accounts.db", "UPDATE activity SET detail='EDITED' WHERE id=(SELECT MIN(id) FROM activity WHERE action='search')")
r = diag(ws, bd).run(); f = r.get("acc.log")
check("accounts: tampered activity log is a FAIL naming the entry", f.status == FAIL and "entry #" in f.detail, f)
check("accounts: tampering is NOT auto repaired", f.fix == "" and not any(x.fix for x in [f]))
fx = diag(ws, bd).repair(r)
check("accounts: repair() leaves the log alone", diag(ws, bd).run().get("acc.log").status == FAIL)
ws, dd, bd = fresh(); path = os.path.join(ws, "accounts.db")
for ext in ("-wal", "-shm"):
    if os.path.exists(path + ext): os.remove(path + ext)
open(path, "r+b").write(b"GARBAGE" * 1000); b4 = raw(path); r = diag(ws, bd).run()
check("accounts: damaged file is a FAIL", r.get("acc.file").status == FAIL)
check("accounts: diagnosing did not touch it", raw(path) == b4)
check("accounts: no silent repair of users", r.get("acc.file").fix == "")

# ---------------------------------------------------------------- 10. engine
ws, dd, bd = fresh(); orig = E.bm25
def boom(*a, **k): raise RuntimeError("bm25 exploded")
E.bm25 = boom
try: r = diag(ws, bd).run()
finally: E.bm25 = orig
check("engine: a failing model is a FAIL with the model name", r.get("eng.models").status == FAIL and "bm25" in r.get("eng.models").detail, r.get("eng.models"))
check("engine: the run itself survived", r.get("acc.file") is not None)
lib = Library(ws); sess = Session(lib.docs(), [{"text": "q", "boolean": "zzzunknownword", "relevant": ["nope"]}]); r = diag(ws, bd, library=lib, session=sess).run()
check("engine: bad judgments are a WARN", r.get("eng.qrels").status == WARN and "issue" in r.get("eng.qrels").detail, r.get("eng.qrels"))
sess2 = Session(lib.docs(), [])
check("engine: no judgments -> no qrels finding", diag(ws, bd, library=lib, session=sess2).run().get("eng.qrels") is None)
dup = {k: dict(v) for k, v in list(lib.docs().items())[:3]}
check("engine: live session docs are used", diag(ws, bd, library=lib, session=Session(dup, [])).run().get("eng.build").detail.startswith("3 document"))
lib.close()
ws, dd, bd = fresh(); lib = Library(ws); lib.remove_source(lib.sources()[0]["id"]); lib.close()
check("engine: empty library -> nothing to index is a note", diag(ws).run().get("eng.build").status == INFO)

# ---------------------------------------------------------------- 11. environment / workspace
check("env: tkinter finding appears only when asked for", Diagnostics(ws, need_gui=False).run().get("env.tk") is None and Diagnostics(ws, need_gui=True).run().get("env.tk") is not None)
real = shutil.disk_usage
shutil.disk_usage = lambda p: type("U", (), {"free": 5 * 1048576, "total": 10**9, "used": 0})()
try: r = diag(ws).run()
finally: shutil.disk_usage = real
check("workspace: almost no free space is a FAIL", r.get("ws.space").status == FAIL)
shutil.disk_usage = lambda p: type("U", (), {"free": 100 * 1048576, "total": 10**9, "used": 0})()
try: r = diag(ws).run()
finally: shutil.disk_usage = real
check("workspace: low space is a WARN", r.get("ws.space").status == WARN)
blocker = os.path.join(tempfile.mkdtemp(), "afile"); open(blocker, "w").write("x")
r = Diagnostics(os.path.join(blocker, "sub"), need_gui=False).run()
check("workspace: unwritable path is a FAIL and the run still completes", r.get("ws.writable").status == FAIL and len(r.findings) > 3)

# ---------------------------------------------------------------- 12. optional components
import readers
cap0 = readers.capabilities
cap_missing = lambda: {**cap0(), "ocr": False, "ocr_arabic": False, "ocr_note": "Tesseract is not installed", "pdftotext": False, "python_packages": {**cap0()["python_packages"], "pypdf": False}, "libreoffice": False}
readers.capabilities = cap_missing
try:
    ws, dd, bd = fresh(); r = diag(ws, bd).run()
    check("optional: missing OCR/PDF with no such files is only a note", r.get("opt.ocr").status == INFO and r.get("opt.pdf").status == INFO)
    sql(ws, "library.db", "UPDATE files SET kind='image' WHERE id IN (SELECT id FROM files LIMIT 2)")
    r = diag(ws, bd).run()
    check("optional: missing OCR while the library holds images is a WARN naming the count", r.get("opt.ocr").status == WARN and "2 image" in r.get("opt.ocr").detail, r.get("opt.ocr"))
finally: readers.capabilities = cap0

# ---------------------------------------------------------------- 13. robustness
ws, dd, bd = fresh(); d = diag(ws, bd); orig = d.c_files
def bad_check(): raise ValueError("boom")
d.c_files = bad_check; r = d.run()
check("robust: a crashing check becomes a FAIL finding", r.get("check.files").status == FAIL and "boom" in r.get("check.files").detail)
check("robust: other checks still ran", r.get("acc.file") and r.get("lib.file"))
d = diag(ws, bd); d._fix_sync = lambda: (_ for _ in ()).throw(RuntimeError("sync broke"))
open(os.path.join(dd, "zz.txt"), "w").write("Zed\nzed")
fx = d.repair()
check("robust: a crashing repair is reported, not raised", fx and not fx[0].ok and "sync broke" in fx[0].message, fx)
os.remove(os.path.join(dd, "zz.txt"))
ws, dd, bd = fresh(); open(os.path.join(dd, "n.txt"), "w").write("N\nnew"); n0 = nlib(ws)
dr = diag(ws, bd).repair(dry_run=True)
check("dry run lists the repair but changes nothing", dr and dr[0].message.startswith("would run") and nlib(ws) == n0)

# ---------------------------------------------------------------- 14. audit + event log + live objects
ws, dd, bd = fresh(); open(os.path.join(dd, "n.txt"), "w").write("N\nnew"); calls = []
lib = Library(ws); acc = A.Accounts(ws)
d = Diagnostics(ws, library=lib, accounts=acc, base_dir=bd, need_gui=False, audit=lambda *a: calls.append(a))
fx = d.repair()
check("audit: hook called once per repair with the fix id", len(calls) == len(fx) == 1 and calls[0][0] == "repair" and calls[0][1] == "sync" and calls[0][3] is True, calls)
check("events: the repair is in the library event log", any(e["kind"] == "repair" and "sync" in e["message"] for e in lib.events(10)))
check("live: a passed-in library stays open and usable", len(lib.docs()) == 13 and lib.sources())
r = d.run(); check("live: run with live library/accounts is healthy", r.healthy, r.text())
check("live: watcher state is reported", r.get("lib.watch") is not None and "not running" in r.get("lib.watch").detail)
lib.start_watch(0.2); r = d.run(); check("live: watcher running is reported", "running" in r.get("lib.watch").detail and "not" not in r.get("lib.watch").detail); lib.stop_watch()
a_h = acc.login("admin", PW); d2 = Diagnostics(ws, library=lib, accounts=acc, base_dir=bd, need_gui=False, audit=lambda act, t, det, ok: acc.record(a_h, act, t, det, ok))
os.remove(os.path.join(dd, "n.txt")); d2.repair()
check("audit: the repair reached the real activity log and the chain is still valid", any(x["action"] == "repair" for x in acc.activity(a_h, limit=20)) and acc.verify_log()[0])
lib.close(); acc.close()

# ---------------------------------------------------------------- 15. recovered flag on a live library
ws, dd, bd = fresh(); path = os.path.join(ws, "library.db")
for ext in ("-wal", "-shm"):
    if os.path.exists(path + ext): os.remove(path + ext)
open(path, "r+b").write(b"XXXX" * 5000); lib = Library(ws); check("recovered: library self-recovered at open", lib.recovered)
r = Diagnostics(ws, library=lib, base_dir=bd, need_gui=False).run(); f = r.get("lib.recovered")
check("recovered: reported as WARN with a sync fix", f and f.status == WARN and f.fix == "sync", r.text())
Diagnostics(ws, library=lib, base_dir=bd, need_gui=False).repair(); check("recovered: sync brings the documents back", len(lib.docs()) == 12); lib.close()

# ---------------------------------------------------------------- 16. backups
ws, dd, bd = fresh(); t = [1_700_000_000.0]; d = Diagnostics(ws, base_dir=bd, need_gui=False, clock=lambda: t[0])
paths = []
for i in range(8): t[0] += 10; paths.append(d.backup("library"))
check("backup: only the last 5 are kept", len(os.listdir(os.path.join(ws, "backups"))) == 5)
check("backup: the newest one is kept and restorable", os.path.exists(paths[-1]) and sqlite3.connect(paths[-1]).execute("SELECT COUNT(*) FROM docs").fetchone()[0] == 12)
check("backup: same-second backups do not overwrite each other", len({*paths}) == 8)
check("backup of a missing database is None", Diagnostics(tempfile.mkdtemp(), need_gui=False).backup("accounts") is None)

# ---------------------------------------------------------------- 17. report text / privacy / bundle
ws, dd, bd = fresh(); r = diag(ws, bd).run()
home = os.path.expanduser("~"); r.findings.append(D.Finding("x.y", "Library", "Path test", WARN, f"{home}/secret/file.txt and C:\\Users\\Mohamed\\Desktop\\a.txt", "do it"))
t = r.text(); check("text: home folder is hidden when redact=True", home not in t and "~/secret" in t and "C:\\Users\\<user>" in t, t[-300:])
check("text: redact=False shows the real path", home in r.text(redact=False))
ws, dd, bd = fresh(); open(os.path.join(dd, "zz_new.txt"), "w").write("New\nunsynced"); t = diag(ws, bd).run().text()
check("text: fixable warning carries the marker", "can be fixed automatically" in t, t)
z = os.path.join(tempfile.mkdtemp(), "support.zip"); diag(ws, bd).bundle(z)
with zipfile.ZipFile(z) as zf:
    names = set(zf.namelist()); blob = b" ".join(zf.read(n) for n in names)
check("bundle: expected files", names == {"report.txt", "report.json", "library_events.json", "capabilities.json", "system.txt"}, names)
check("bundle: JSON parts are valid", all(json.loads(zf_.read(n)) is not None for zf_ in [zipfile.ZipFile(z)] for n in ("report.json", "library_events.json", "capabilities.json")))
doc_text = open(os.path.join(dd, sorted(os.listdir(dd))[0]), encoding="utf-8").read().strip()[40:90].encode()
check("bundle: contains no document text and no password hashes", doc_text not in blob and b"pbkdf2" not in blob.lower() and PW.encode() not in blob)

# ---------------------------------------------------------------- 18. command line
def cli(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): code = D.main(args)
    return code, buf.getvalue()
ws, dd, bd = fresh(); code, out = cli([ws]); check("cli: healthy workspace exits 0 and prints a report", code == 0 and "IR Lab health report" in out, (code, out[:200]))
code, out = cli([ws, "--json"]); check("cli: --json prints valid JSON", json.loads(out)["worst"] in ("ok", "info"))
open(os.path.join(dd, "n.txt"), "w").write("N\nx"); code, out = cli([ws]); check("cli: a warning exits 1", code == 1, code)
code, out = cli([ws, "--fix"]); check("cli: --fix repairs and exits 0", code == 0 and "sync" in out, (code, out[-300:]))
sql(ws, "accounts.db", "UPDATE users SET active=0"); code, out = cli([ws]); check("cli: a failure exits 2", code == 2, code)
sql(ws, "accounts.db", "UPDATE users SET active=1")
os.remove(os.path.join(ws, "sources.json")); code, out = cli([ws, "--auto"]); check("cli: --auto runs only housekeeping", "write_mirror" in out and os.path.exists(os.path.join(ws, "sources.json")))

# ---------------------------------------------------------------- 19. speed + concurrency
ws, dd, bd = fresh(n=110); t0 = time.perf_counter(); q = diag(ws, bd).quick(); tq = time.perf_counter() - t0
t0 = time.perf_counter(); r = diag(ws, bd).run(); tf = time.perf_counter() - t0
check("speed: quick check under 1 s", tq < 1.0, tq); check("speed: full check of 110 documents under 5 s", tf < 5.0, tf)
check("quick: skips the heavy checks", q.get("eng.build") is None and q.get("files.stale") is None)
lib = Library(ws); errs = []; stop = threading.Event()
def churn():
    i = 0
    while not stop.is_set():
        open(os.path.join(dd, f"churn{i % 3}.txt"), "w").write(f"Churn {i}\nsome words {i}"); 
        try: lib.sync()
        except Exception as e: errs.append(e)
        i += 1
th = threading.Thread(target=churn); th.start()
try:
    for _ in range(4): diag(ws, bd, library=lib).run()
except Exception as e: errs.append(e)
stop.set(); th.join(); lib.close()
check("concurrency: diagnostics while the library syncs raises nothing", not errs, errs)

print(f"\n{P} passed, {F} failed"); sys.exit(1 if F else 0)
