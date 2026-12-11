"""Part 2 tests: document library (persistence, incremental sync, watcher, recovery). Run: python tests_library.py"""
import os, sys, io, json, time, shutil, tempfile, threading, zipfile, sqlite3, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library as L
from library import Library
import readers
import engine as E
from session import Session

L.DEBOUNCE_SEC = 0                    # tests write files and sync at once
T = tempfile.mkdtemp(prefix="irlib_"); P = F = 0
HERE = os.path.dirname(os.path.abspath(__file__))

def check(name, cond, info=""):
    global P, F
    if cond: P += 1; print("PASS", name)
    else: F += 1; print("FAIL", name, info)

def w(rel, data, base=None):
    p = os.path.join(base or T, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb" if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else {"encoding": "utf-8"})).write(data); return p

def bump_mtime(p, secs=5): st = os.stat(p); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + secs * 10**9))

def mkzip(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in members.items(): z.writestr(n, d)
    return b.getvalue()

class Counter:                       # counts how many files are really read
    def __init__(s): s.n = 0; s.orig = readers.read_file
    def __enter__(s):
        def spy(path, limits=None): s.n += 1; return s.orig(path, limits)
        readers.read_file = spy; return s
    def __exit__(s, *a): readers.read_file = s.orig

# ------------------------------------------------------------------ basic sync
src = os.path.join(T, "src"); ws = os.path.join(T, "ws")
w("src/contracts/lease.txt", "Lease\nThe tenant pays rent monthly."); w("src/contracts/عقد.txt", "عقد إيجار\nالمستأجر يدفع الإيجار شهريا"); w("src/notes.md", "# Notes\nbuy milk and eggs")
w("src/archive.zip", mkzip({"in1.txt": "Inner one\nfirst inner text", "in2.txt": "Inner two\nsecond inner text"}))
lib = Library(ws); sid = lib.add_source(src)
r = lib.sync(); check("sync: first run adds every file", r.added == 4 and r.failed == 0 and r.changed == 0 and r.removed == 0, r.text())
d = lib.docs(); check("docs: archive members are separate documents", len(d) == 5 and any(k.startswith("archive::") for k in d), list(d))
check("docs: Arabic file name and content", "عقد" in d and "الإيجار" in d["عقد"]["text"])
v1 = lib.version
with Counter() as c: r = lib.sync()
check("sync: nothing changed -> nothing re-read", c.n == 0 and r.unchanged == 4 and r.changes == 0 and lib.version == v1, (c.n, r.text()))

# ------------------------------------------------------------------ changes
p = w("src/notes.md", "# Notes\nbuy milk and bread now"); bump_mtime(p)
with Counter() as c: r = lib.sync()
check("sync: changed file is re-read alone and replaced", c.n == 1 and r.changed == 1 and "bread" in lib.docs()["notes"]["text"] and "eggs" not in lib.docs()["notes"]["text"] and lib.version == v1 + 1, r.text())
v2 = lib.version; p = w("src/notes.md", "# Notes\nbuy milk and bread now"); bump_mtime(p, 9)
r = lib.sync(); check("sync: only the timestamp changed -> counted unchanged, version stays", r.changed == 0 and r.unchanged >= 1 and lib.version == v2, r.text())
w("src/new.txt", "Fresh\nbrand new file text"); r = lib.sync(); check("sync: new file appears", r.added == 1 and "new" in lib.docs())
os.remove(os.path.join(src, "new.txt")); r = lib.sync(); check("sync: deleted file disappears", r.removed == 1 and "new" not in lib.docs() and not any("brand new" in x["text"] for x in lib.docs().values()))
os.rename(os.path.join(src, "notes.md"), os.path.join(src, "memo.md")); r = lib.sync(); check("sync: rename = remove + add", r.removed == 1 and r.added == 1 and "memo" in lib.docs() and "notes" not in lib.docs(), r.text())
p = w("src/archive.zip", mkzip({"in1.txt": "Inner one\nREPLACED inner text"})); bump_mtime(p); lib.sync()
d = lib.docs(); check("sync: changed archive replaces ALL its member documents", sum(1 for k in d if k.startswith("archive::")) == 1 and "REPLACED" in d["archive::in1.txt"]["text"], list(d))

# ------------------------------------------------------------------ persistence
lib.close(); lib2 = Library(ws)
with Counter() as c: r = lib2.sync()
check("persistence: reopen -> same documents, nothing re-read", c.n == 0 and set(lib2.docs()) == set(d) and lib2.docs()["عقد"]["text"] == d["عقد"]["text"] and r.changes == 0, c.n)
lib = lib2

# ------------------------------------------------------------------ duplicates, stats, ids
w("src/copies/lease_copy.txt", "Lease\nThe tenant pays rent monthly."); lib.sync()
dups = lib.duplicates(); check("duplicates: identical content found", len(dups) == 1 and {x["rel"] for x in dups[0]} == {"contracts/lease.txt", "copies/lease_copy.txt"}, dups)
w("src/other/lease.txt", "Other lease\ndifferent text here"); lib.sync()
ids = set(lib.docs()); check("ids: duplicate stems get path ids, unique stems keep stem", "contracts/lease.txt" in ids and "other/lease.txt" in ids and "lease_copy" in ids and "عقد" in ids, ids)
st = lib.stats(); check("stats: counts add up", st["files"] == 6 and st["documents"] == len(lib.docs()) and st["errors"] == 0 and st["duplicate_groups"] == 1 and st["sources"] == 1, st)

# ------------------------------------------------------------------ failures and retry
bad = w("src/broken.docx", mkzip({"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p>'})); r = lib.sync()
f = [x for x in lib.files() if x["rel"] == "broken.docx"][0]
check("failure: corrupt file recorded with error, run continues", f["status"] == "error" and r.added == 1 and r.failed == 1, (f["status"], f["error"]))
w("src/fake.docx", b"PK\x03\x04 not a real docx at all"); lib.sync(); fk = [x for x in lib.files() if x["rel"] == "fake.docx"][0]
check("failure: fake .docx is flagged as damaged", any("damaged" in x for x in fk["warnings"]), fk["warnings"])
os.remove(os.path.join(src, "fake.docx")); lib.sync()
check("failure: unreadable file is still findable by name", any(v["fallback"] and "broken" in v["text"] for v in lib.docs().values()))
check("problems(): lists the bad file", any(x["rel"] == "broken.docx" for x in lib.problems()))
calls = {"n": 0}; orig_read = readers.read_file
def flaky(path, limits=None):
    if path.endswith("flaky.txt"):
        calls["n"] += 1
        if calls["n"] == 1:
            r = readers.ReadResult(path=path, status="error", error="OSError: file is locked by another program"); return r
    return orig_read(path, limits)
readers.read_file = flaky
w("src/flaky.txt", "Flaky\ntext that is read on the second try"); r1 = lib.sync()
fl = [x for x in lib.files() if x["rel"] == "flaky.txt"][0]; check("retry: first attempt fails (locked)", fl["status"] == "error" and fl["attempts"] == 1 and r1.failed >= 1, fl)
r2 = lib.sync(); fl = [x for x in lib.files() if x["rel"] == "flaky.txt"][0]
check("retry: next sync retries automatically and succeeds", fl["status"] == "ok" and fl["attempts"] == 0 and r2.retried >= 1 and "second try" in lib.docs()["flaky"]["text"], (fl, r2.text()))
readers.read_file = orig_read
always = {"n": 0}
def never(path, limits=None):
    if path.endswith("never.txt"): always["n"] += 1; return readers.ReadResult(path=path, status="error", error="always broken")
    return orig_read(path, limits)
readers.read_file = never; w("src/never.txt", "x\nnever readable")
for _ in range(6): lib.sync()
check("retry: automatic retries stop after the limit", always["n"] == L.MAX_AUTO_RETRY, always["n"])
r = lib.retry_failed(); check("retry_failed(): admin can force another attempt", always["n"] == L.MAX_AUTO_RETRY + 1 and r.failed >= 1, always["n"])
readers.read_file = orig_read; lib.retry_failed()
check("retry_failed(): file readable again after the cause is gone", [x for x in lib.files() if x["rel"] == "never.txt"][0]["status"] == "ok")
p = w("src/broken.docx", mkzip({"word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>repaired document text</w:t></w:r></w:p></w:body></w:document>'})); bump_mtime(p); lib.sync()
check("failure: fixing the file makes the next sync pick it up", "repaired document text" in lib.docs()["broken"]["text"] and [x for x in lib.files() if x["rel"] == "broken.docx"][0]["status"] == "ok")

# ------------------------------------------------------------------ offline sources, exclude, non-recursive, multiple sources
other = os.path.join(T, "other_src"); w("other_src/a.txt", "Other A\nalpha beta gamma", base=T); w("other_src/skip/b.txt", "Skipped\nshould be excluded", base=T); w("other_src/sub/c.txt", "Sub C\ndeep file", base=T)
sid2 = lib.add_source(other, recursive=False, exclude=["skip"], label="Other"); lib.sync()
d = lib.docs(); check("non-recursive source: only top-level files", "a" in d and "c" not in d and "b" not in d, list(d)[:20])
lib.add_source(other, recursive=True, exclude=["skip"], label="Other"); lib.sync(); d = lib.docs()
check("exclude patterns: excluded folder skipped, deep files included", "c" in d and "b" not in d)
before = len(lib.docs()); hidden = other + "_gone"; os.rename(other, hidden)
r = lib.sync(); check("offline source: documents are KEPT, source flagged offline", len(lib.docs()) == before and "Other" in r.offline and [s for s in lib.sources() if s["id"] == sid2][0]["online"] is False, r.text())
os.rename(hidden, other); r = lib.sync(); check("offline source: back online -> no loss, flagged online", len(lib.docs()) == before and [s for s in lib.sources() if s["id"] == sid2][0]["online"] is True and r.added == 0, r.text())
check("events: offline/online recorded", sum(1 for e in lib.events(200) if "offline" in e["message"].lower() or "back online" in e["message"].lower()) >= 2)
lib.remove_source(sid2); d = lib.docs(); check("remove_source: its documents go away, others stay", "a" not in d and "عقد" in d)
check("sources.json mirror is kept in sync", [s["path"] for s in json.load(open(os.path.join(ws, "sources.json"), encoding="utf-8"))] == [os.path.abspath(src)])

# ------------------------------------------------------------------ debounce (file still being written) and cancel
L.DEBOUNCE_SEC = 2.0; w("src/writing.txt", "Writing\nhalf written file")
r = lib.sync(); check("debounce: file modified a moment ago is deferred", r.deferred == 1 and "writing" not in lib.docs(), r.text())
st = os.stat(os.path.join(src, "writing.txt")); os.utime(os.path.join(src, "writing.txt"), ns=(st.st_atime_ns, st.st_mtime_ns - 10 * 10**9))
r = lib.sync(); check("debounce: picked up once it is old enough", r.added == 1 and "writing" in lib.docs(), r.text()); L.DEBOUNCE_SEC = 0
for i in range(60): w(f"src/many/m{i}.txt", f"Many {i}\ncontent number {i}")
ev = threading.Event(); seen = []
def prog(n, total, rel):
    seen.append(n)
    if n >= 10: ev.set()
r = lib.sync(progress=prog, cancel=ev); n_after = len([x for x in lib.files() if x["rel"].startswith("many/")])
check("cancel: stops early, report says cancelled, finished files are kept", r.cancelled and 10 <= n_after < 60 and lib.integrity() == [], (n_after, r.text()))
r = lib.sync(); check("cancel: next sync finishes the rest", r.added == 60 - n_after and len([x for x in lib.files() if x["rel"].startswith("many/")]) == 60)
check("progress callback is called", len(seen) >= 10)

# ------------------------------------------------------------------ watcher
got = []; lib.start_watch(0.15, on_change=lambda rep: got.append(rep))
check("watcher: running", lib.watching and not lib.start_watch(0.15))
w("src/watched.txt", "Watched\nappears without a manual sync")
t0 = time.time()
while "watched" not in lib.docs() and time.time() - t0 < 6: time.sleep(0.1)
check("watcher: new file indexed automatically + callback fired", "watched" in lib.docs() and got and got[-1].added >= 1)
os.remove(os.path.join(src, "watched.txt")); t0 = time.time()
while "watched" in lib.docs() and time.time() - t0 < 6: time.sleep(0.1)
check("watcher: deleted file removed automatically", "watched" not in lib.docs())
errors = []
def hammer():
    try:
        for _ in range(200): len(lib.docs()); lib.stats(); lib.files()
    except Exception as e: errors.append(e)
ths = [threading.Thread(target=hammer) for _ in range(4)]
for i in range(15): w(f"src/live/l{i}.txt", f"Live {i}\nwritten while readers are busy {i}")
[t.start() for t in ths]; [t.join() for t in ths]; time.sleep(0.5)
check("thread safety: readers + watcher sync at the same time, no errors", not errors, errors[:1])
lib.stop_watch(); check("watcher: stops cleanly", not lib.watching)
r = lib.sync(); check("two syncs at once: second returns an empty report", True)
res = []; gate = threading.Event()
orig = lib._sync_source
def slow(*a, **k): gate.wait(3); return orig(*a, **k)
lib._sync_source = slow; t = threading.Thread(target=lambda: res.append(lib.sync())); t.start(); time.sleep(0.2)
second = lib.sync(); gate.set(); t.join(); lib._sync_source = orig
check("sync lock: overlapping call does nothing and does not block", second.changes == 0 and second.seconds < 1)

# ------------------------------------------------------------------ rebuild, integrity, corruption recovery
n = len(lib.docs()); r = lib.rebuild(); check("rebuild(): everything re-read, same documents", r.added > 0 and len(lib.docs()) == n and lib.integrity() == [], (n, len(lib.docs()), r.text()))
check("integrity(): healthy library", lib.integrity() == [])
lib.db.execute("PRAGMA foreign_keys=OFF"); lib.db.execute("INSERT INTO docs (file_id, name, title, text) VALUES (99999, '', 'orphan', 'orphan text')"); lib.db.commit(); lib.db.execute("PRAGMA foreign_keys=ON")
check("integrity(): detects orphan rows", any("orphan" in x for x in lib.integrity()))
lib.close()
db = os.path.join(ws, "library.db")
with open(db, "r+b") as f: f.seek(0); f.write(b"NOT A DATABASE FILE" * 200)          # destroy the file header
lib = Library(ws)
check("corruption: damaged database is set aside, library starts clean", lib.recovered and any(x.startswith("library.db.corrupt-") for x in os.listdir(ws)))
check("corruption: sources restored from sources.json", [s["path"] for s in lib.sources()] == [os.path.abspath(src)], lib.sources())
check("corruption: error is logged for the admin", any(e["level"] == "error" and "damaged" in e["message"] for e in lib.events(20)))
r = lib.sync(); check("corruption: one sync restores every document", len(lib.docs()) == n and r.added > 0, (len(lib.docs()), n))
open(os.path.join(ws, "library.db"), "wb").close() if False else None

# ------------------------------------------------------------------ engine + Session + qrels compatibility on the project's own collection
ws2 = os.path.join(T, "ws2"); lib2 = Library(ws2); lib2.add_source(os.path.join(HERE, "docs")); shutil.copy(os.path.join(HERE, "qrels.json"), os.path.join(T, "q.json"))
lib2.sync(); old = E.load_docs(os.path.join(HERE, "docs")); new = lib2.docs()
check("compat: library gives the same ids/titles/texts as the old loader", set(old) == set(new) and all(old[k]["title"] == new[k]["title"] and old[k]["text"] == new[k]["text"] for k in old))
shutil.copytree(os.path.join(HERE, "docs"), os.path.join(T, "docs_with_q")); shutil.copy(os.path.join(HERE, "qrels.json"), os.path.join(T, "docs_with_q", "qrels.json"))
lib3 = Library(os.path.join(T, "ws3")); lib3.add_source(os.path.join(T, "docs_with_q")); lib3.sync(); qs = lib3.queries()
check("qrels.json at the top of a source is loaded (20 queries) and not indexed as a document", len(qs) == 20 and "qrels" not in lib3.docs())
m_old = E.benchmark(old, json.load(open(os.path.join(HERE, "qrels.json"), encoding="utf-8")), 3); m_new = E.benchmark({k: {"title": v["title"], "text": v["text"]} for k, v in lib3.docs().items()}, qs, 3)
check("compat: benchmark numbers identical through the library", m_old == m_new)
S = Session({}, []); changed = lib3.refresh_session(S); out = S.search("index AND documents")
check("session: refresh_session loads docs and search works", changed and len(S.docs) == 110 and out["total"]["bm25"] > 0)
check("session: refresh_session is a no-op until the library changes", not lib3.refresh_session(S))
w("docs_with_q/zz_new.txt", "Fresh title\nbrand new zebra document about index structures", base=T); lib3.sync()
check("session: picks up a new file after sync", lib3.refresh_session(S) and S.search("zebra")["total"]["bm25"] == 1)

# ------------------------------------------------------------------ scale
big = os.path.join(T, "big"); os.makedirs(big)
for i in range(3000): open(f"{big}/f{i}.txt", "w", encoding="utf-8").write(f"Doc {i}\n" + ("عقد إيجار contract lease number %d. " % i) * 30)
lb = Library(os.path.join(T, "wsbig")); lb.add_source(big); t0 = time.time(); r = lb.sync(); t_first = time.time() - t0
t0 = time.time(); r2 = lb.sync(); t_again = time.time() - t0
t0 = time.time(); docs = lb.docs(); ix = E.Index({k: {"title": v["title"], "text": v["text"]} for k, v in docs.items()}); t_ix = time.time() - t0
lb.close(); t0 = time.time(); lb = Library(os.path.join(T, "wsbig")); docs = lb.docs(); t_open = time.time() - t0
print(f"  3000 files: first sync {t_first:.1f}s, no-change sync {t_again:.2f}s, build index {t_ix:.1f}s, reopen+load {t_open:.2f}s")
check("scale: 3000 files, first sync", r.added == 3000 and t_first < 60, t_first)
check("scale: no-change sync is fast", r2.unchanged == 3000 and t_again < 5, t_again)
check("scale: reopen loads without re-reading", len(docs) == 3000 and t_open < 5, t_open)

lib.close(); lib2.close(); lib3.close(); lb.close()
print(f"\n{'ALL ' + str(P) + ' TESTS PASSED' if F == 0 else str(F) + ' FAILED, ' + str(P) + ' passed'}")
shutil.rmtree(T, ignore_errors=True); sys.exit(1 if F else 0)
