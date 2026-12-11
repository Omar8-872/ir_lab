"""Part 2: the document library.

A *workspace* folder holds one SQLite file (library.db) plus a sources.json mirror.
The library remembers every source folder, every file it read (size, time, content hash, status) and the
extracted text of each document, so:
  * start-up is instant (nothing is re-read),
  * a sync reads only new / changed files and forgets deleted ones,
  * failed files are retried (and listed for the admin page), duplicates are detected,
  * a source that is temporarily missing (unplugged drive) never wipes its documents,
  * a corrupted database is set aside and rebuilt automatically from sources.json.
Only the standard library is used.  Thread-safe: a watcher thread can sync while the GUI reads.
"""
import os, re, json, time, sqlite3, hashlib, threading, shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, asdict

import readers
from readers import Limits
from readers.core import safe_str
from readers.scan import list_files

SCHEMA_VERSION = 1
DEBOUNCE_SEC = 2.0          # files modified less than this many seconds ago are still being written: wait
# (a timestamp in the far future - clock skew, copied files - is NOT 'recent': such files are read normally)
MAX_AUTO_RETRY = 3          # a failing file is retried at most this many times unless it changes

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS sources (id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT UNIQUE NOT NULL, recursive INTEGER DEFAULT 1,
    exclude TEXT DEFAULT '[]', label TEXT DEFAULT '', online INTEGER DEFAULT 1, last_sync REAL DEFAULT 0, added REAL);
CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    rel TEXT NOT NULL, size INTEGER, mtime_ns INTEGER, sha1 TEXT, kind TEXT, status TEXT, method TEXT, error TEXT DEFAULT '',
    warnings TEXT DEFAULT '[]', attempts INTEGER DEFAULT 0, last_read REAL, seconds REAL DEFAULT 0, UNIQUE(source_id, rel));
CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY AUTOINCREMENT, file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    name TEXT DEFAULT '', title TEXT, text TEXT, fallback INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS docs_file ON docs(file_id);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, level TEXT, kind TEXT, message TEXT);
"""


@dataclass
class SyncReport:
    added: int = 0
    changed: int = 0
    removed: int = 0
    unchanged: int = 0
    failed: int = 0
    retried: int = 0
    deferred: int = 0
    offline: list = field(default_factory=list)
    cancelled: bool = False
    seconds: float = 0.0
    version: int = 0
    @property
    def changes(self): return self.added + self.changed + self.removed
    def text(self):
        return (f"+{self.added} new, ~{self.changed} changed, -{self.removed} removed, {self.unchanged} unchanged, "
                f"{self.failed} failed" + (f", {self.deferred} still being written" if self.deferred else "")
                + (f", offline: {', '.join(self.offline)}" if self.offline else "") + (" (cancelled)" if self.cancelled else ""))


class ProcessLock:
    """Advisory lock on a file in the workspace, shared by every process using it (two copies of the program started at once)."""
    def __init__(self, path, timeout=120.0): self.path, self.timeout, self.f = path, timeout, None
    def __enter__(self):
        self.f = open(self.path, "a+b"); t0 = time.time()
        while True:
            try:
                if os.name == "nt":
                    import msvcrt; self.f.seek(0); msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl; fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() - t0 > self.timeout: return self      # give up waiting; the database transactions below still protect the data
                time.sleep(0.1)
    def __exit__(self, *a):
        try:
            if os.name == "nt":
                import msvcrt; self.f.seek(0); msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            self.f.close()
        except Exception: pass


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()


def _name_text(rel): return re.sub(r"[_\-.]+", " ", rel.replace("\\", "/").replace("/", " "))


class Library:
    def __init__(self, workspace, limits=None, workers=4, clock=time.time):
        self.dir = os.path.abspath(workspace); os.makedirs(self.dir, exist_ok=True)
        self.db_path = os.path.join(self.dir, "library.db"); self.mirror = os.path.join(self.dir, "sources.json")
        self.limits, self.workers, self.clock = limits or Limits(), workers, clock
        self._lock = threading.RLock(); self._sync_lock = threading.Lock()
        self._cache = None; self._cache_ver = -1; self._watch = None; self._watch_stop = threading.Event()
        self.recovered = False; self._dirty = False
        self._open()

    # ------------------------------------------------------------------ database
    def _connect(self):
        c = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30)
        c.row_factory = sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
        return c

    def _open(self):
        try:
            self.db = self._connect()
            if self.db.execute("PRAGMA quick_check").fetchone()[0] != "ok": raise sqlite3.DatabaseError("quick_check failed")
            self.db.executescript(SCHEMA)
        except sqlite3.DatabaseError as e:
            self._recover(str(e))
        self.db.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
        self.db.execute("INSERT OR IGNORE INTO meta VALUES ('version', '0')"); self.db.commit()

    def _recover(self, why):
        """Set the broken database aside, start a fresh one and restore the source list from sources.json."""
        try: self.db.close()
        except Exception: pass
        if os.path.exists(self.db_path):
            bad = f"{self.db_path}.corrupt-{int(self.clock())}"; shutil.move(self.db_path, bad)
            for ext in ("-wal", "-shm"):
                try: os.remove(self.db_path + ext)
                except OSError: pass
        self.db = self._connect(); self.db.executescript(SCHEMA); self.recovered = True
        restored = 0
        if os.path.exists(self.mirror):
            try:
                for s in json.load(open(self.mirror, encoding="utf-8")):
                    self.db.execute("INSERT OR IGNORE INTO sources (path, recursive, exclude, label, added) VALUES (?,?,?,?,?)",
                                    (s["path"], int(s.get("recursive", 1)), json.dumps(s.get("exclude", [])), s.get("label", ""), self.clock())); restored += 1
            except (OSError, ValueError, KeyError): pass
        self.db.commit()
        self.log("error", "database", f"Database was damaged ({why}); it was set aside and rebuilt. {restored} source(s) restored: run a sync to re-read the files.")

    def _q(self, sql, args=()):
        with self._lock: return self.db.execute(sql, args).fetchall()

    def _x(self, sql, args=()):
        with self._lock:
            cur = self.db.execute(sql, args); self.db.commit(); return cur

    def close(self):
        self.stop_watch()
        with self._lock:
            try: self.db.commit(); self.db.close()
            except Exception: pass

    # ------------------------------------------------------------------ small settings kept with the library (Part 6B)
    def get_meta(self, k, default=None):
        r = self._q("SELECT v FROM meta WHERE k=?", (k,))
        return r[0][0] if r else default

    def set_meta(self, k, v):
        self._x("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (k, str(v)))

    @property
    def syncing(self):
        """True while a sync (manual or watcher) is running."""
        return self._sync_lock.locked()

    # ------------------------------------------------------------------ log + version
    def log(self, level, kind, message):
        with self._lock:
            self.db.execute("INSERT INTO events (ts, level, kind, message) VALUES (?,?,?,?)", (self.clock(), level, safe_str(kind), safe_str(message))); self.db.commit()

    def events(self, limit=100, level=None):
        rows = self._q("SELECT * FROM events" + (" WHERE level=?" if level else "") + " ORDER BY id DESC LIMIT ?", ((level, limit) if level else (limit,)))
        return [dict(r) for r in rows]

    @property
    def version(self): return int(self._q("SELECT v FROM meta WHERE k='version'")[0][0])

    def _bump(self):
        self.db.execute("UPDATE meta SET v = CAST(v AS INTEGER) + 1 WHERE k='version'")

    # ------------------------------------------------------------------ sources
    def _write_mirror(self):
        data = [{"path": s["path"], "recursive": bool(s["recursive"]), "exclude": json.loads(s["exclude"]), "label": s["label"]} for s in self._q("SELECT * FROM sources ORDER BY id")]
        tmp = self.mirror + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.mirror)

    def add_source(self, path, recursive=True, exclude=(), label=""):
        path = os.path.abspath(path)
        if not os.path.isdir(path): raise ValueError(f"Not a folder: {path}")
        with self._lock:
            self.db.execute("INSERT OR IGNORE INTO sources (path, recursive, exclude, label, added) VALUES (?,?,?,?,?)",
                            (path, int(recursive), json.dumps(list(exclude)), label or os.path.basename(path), self.clock()))
            row = self.db.execute("SELECT id FROM sources WHERE path=?", (path,)).fetchone()
            if row:
                self.db.execute("UPDATE sources SET recursive=?, exclude=?, label=? WHERE id=?", (int(recursive), json.dumps(list(exclude)), label or "", row[0])); sid = row[0]
            else:
                sid = self.db.execute("INSERT INTO sources (path, recursive, exclude, label, added) VALUES (?,?,?,?,?)", (path, int(recursive), json.dumps(list(exclude)), label or os.path.basename(path), self.clock())).lastrowid
            self.db.commit(); self._write_mirror()
        self.log("info", "source", f"Source added: {path}"); return sid

    def remove_source(self, sid):
        row = self._q("SELECT path FROM sources WHERE id=?", (sid,))
        if not row: return False
        with self._lock:
            self.db.execute("DELETE FROM sources WHERE id=?", (sid,)); self._bump(); self.db.commit(); self._write_mirror()
        self.log("info", "source", f"Source removed: {row[0][0]}"); return True

    def sources(self):
        out = []
        for s in self._q("SELECT * FROM sources ORDER BY id"):
            n = self._q("SELECT COUNT(*), SUM(status='error') FROM files WHERE source_id=?", (s["id"],))[0]
            out.append({**dict(s), "exclude": json.loads(s["exclude"]), "files": n[0], "errors": n[1] or 0, "online": bool(s["online"])})
        return out

    # ------------------------------------------------------------------ sync
    def _read(self, root, rel, real=None):
        """rel = the (UTF-8 safe) name we store; real = the name exactly as the file system gave it (may hold a lone surrogate)."""
        full = os.path.join(root, real or rel)
        try: digest = _sha1(full)
        except OSError as e: return rel, None, safe_str(f"cannot open: {e}"), ""
        try: r = readers.read_file(full, self.limits)
        except Exception as e: return rel, None, safe_str(f"{type(e).__name__}: {e}"), digest
        return rel, r, "", digest

    def _store(self, sid, rel, size, mtime_ns, r, digest, err, attempts):
        """Replace everything known about one file in a single transaction."""
        rel = safe_str(rel); stem = os.path.splitext(os.path.basename(rel))[0]
        with self._lock:
            if self.db.in_transaction: self.db.commit()
            self.db.execute("BEGIN IMMEDIATE")           # write lock first: another process cannot insert this file between our check and our insert
            try: return self._store_tx(sid, rel, size, mtime_ns, r, digest, err, attempts, stem)
            except BaseException: self.db.rollback(); raise

    def _store_tx(self, sid, rel, size, mtime_ns, r, digest, err, attempts, stem):
        if True:
            rel, error_s = safe_str(rel), safe_str(err)
            old = self.db.execute("SELECT id, sha1 FROM files WHERE source_id=? AND rel=?", (sid, rel)).fetchone()
            if r is None: kind, status, method, error, warns, secs, docs = "unknown", "error", "", error_s, [], 0.0, []
            else: kind, status, method, error, warns, secs, docs = r.kind, r.status, r.method, safe_str(r.error), [safe_str(w) for w in r.warnings], r.seconds, [d for d in r.docs if d.text.strip()]
            fallback = not docs
            if fallback: docs = [type("D", (), dict(title=stem, text=_name_text(rel), name="", warnings=[]))()]
            if old: self.db.execute("DELETE FROM files WHERE id=?", (old[0],))
            fid = self.db.execute("INSERT INTO files (source_id, rel, size, mtime_ns, sha1, kind, status, method, error, warnings, attempts, last_read, seconds) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (sid, rel, size, mtime_ns, digest, kind, status, "name-only" if fallback else method, error, safe_str(json.dumps([safe_str(w) for w in warns + [w for d in docs for w in getattr(d, "warnings", [])]], ensure_ascii=False)),
                                   attempts, self.clock(), secs)).lastrowid
            self.db.executemany("INSERT INTO docs (file_id, name, title, text, fallback) VALUES (?,?,?,?,?)",
                                [(fid, safe_str(d.name), safe_str(d.title or stem), safe_str(d.text), int(fallback)) for d in docs])
            self.db.commit()
        return old

    def sync(self, source_ids=None, progress=None, cancel=None, only_retry=False):
        """Bring the library up to date with the folders. Returns a SyncReport. Safe to call from any thread
        (a second call while one is running returns immediately with an empty report)."""
        rep = SyncReport(); t0 = time.time(); self._dirty = False
        if not self._sync_lock.acquire(blocking=False): return rep
        try:
            srcs = [s for s in self._q("SELECT * FROM sources ORDER BY id") if source_ids is None or s["id"] in source_ids]
            for s in srcs:
                if cancel and cancel.is_set(): rep.cancelled = True; break
                self._sync_source(s, rep, progress, cancel, only_retry)
        finally:
            with self._lock:
                if self._dirty: self._bump(); self.db.commit(); self._dirty = False
            rep.version = self.version
            self._sync_lock.release()
        rep.seconds = round(time.time() - t0, 2)
        if rep.changes or rep.failed or rep.offline or rep.cancelled: self.log("warn" if (rep.failed or rep.offline) else "info", "sync", rep.text())
        return rep

    def _sync_source(self, s, rep, progress, cancel, only_retry):
        sid, root = s["id"], s["path"]
        if not os.path.isdir(root):                      # drive unplugged / folder renamed: keep what we know
            if s["online"]: self.log("warn", "source", f"Source is offline, its documents are kept: {root}")
            self._x("UPDATE sources SET online=0 WHERE id=?", (sid,)); rep.offline.append(s["label"] or root); return
        if not s["online"]: self.log("info", "source", f"Source is back online: {root}")
        self._x("UPDATE sources SET online=1, last_sync=? WHERE id=?", (self.clock(), sid))
        found, real = {}, {}
        for p in list_files(root, bool(s["recursive"]), json.loads(s["exclude"])):
            try: st = os.stat(p)
            except OSError: continue
            rr = os.path.relpath(p, root).replace("\\", "/"); key = safe_str(rr)
            found[key] = (st.st_size, st.st_mtime_ns); real[key] = rr
        known = {r["rel"]: r for r in self._q("SELECT * FROM files WHERE source_id=?", (sid,))}
        todo, now = [], self.clock()
        for rel, (size, mt) in found.items():
            k = known.get(rel)
            if k is None: new = True
            else: new = (k["size"], k["mtime_ns"]) != (size, mt)
            retry = (k is not None and not new and k["status"] == "error" and k["attempts"] < MAX_AUTO_RETRY)
            if only_retry and not retry: continue
            if not (new or retry):
                rep.unchanged += 1; continue
            if -1.0 < now - mt / 1e9 < DEBOUNCE_SEC and not only_retry: rep.deferred += 1; continue   # still being written
            todo.append((rel, size, mt, new, retry))
        gone = [rel for rel in known if rel not in found] if not only_retry else []
        if gone:
            with self._lock:
                self.db.executemany("DELETE FROM files WHERE source_id=? AND rel=?", [(sid, g) for g in gone]); self.db.commit(); self._dirty = True
            rep.removed += len(gone)
        if not todo: return
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as ex:
            futs = []
            for item in todo:
                futs.append((item, ex.submit(self._read, root, item[0], real.get(item[0]))))
            for (rel, size, mt, new, retry), fu in futs:
                if cancel and cancel.is_set():
                    rep.cancelled = True
                    for _, f2 in futs: f2.cancel()
                    break
                try: _, r, err, digest = fu.result()
                except Exception as e: r, err, digest = None, safe_str(f"{type(e).__name__}: {e}"), ""
                k = known.get(rel); attempts = (k["attempts"] + 1) if (k is not None and not new) else 1
                failed = r is None or r.status == "error"
                if not failed: attempts = 0
                try: old = self._store(sid, rel, size, mt, r, digest, err or (r.error if r else ""), attempts)
                except Exception as e:                      # ONE bad file must never stop the whole job: keep it as a failed file
                    msg = safe_str(f"{type(e).__name__}: {e}")
                    self.log("error", "file", f"{rel}: {msg}")
                    try: old = self._store(sid, rel, size, mt, None, digest, msg, attempts); failed = True
                    except Exception as e2:
                        self.log("error", "file", f"{rel}: could not even be listed ({type(e2).__name__}: {e2})"); rep.failed += 1; done += 1; continue
                content_changed = old is None or old[1] != digest or failed or (k is not None and k["status"] == "error")
                if failed: rep.failed += 1
                if retry and not new: rep.retried += 1
                if new and old is None: rep.added += 1
                elif new and content_changed: rep.changed += 1
                elif new: rep.unchanged += 1               # only the timestamp changed
                if content_changed: self._dirty = True
                done += 1
                if progress: progress(done, len(todo), rel)

    # ------------------------------------------------------------------ views
    def docs(self):
        """{doc_id: {title, text, path, kind, ...}} for the search engine (cached until the library changes).
        Ids: the file stem when unique (old qrels.json files keep working), else the path; archive members 'id::inner'."""
        with self._lock:
            ver = self.version
            if self._cache is not None and self._cache_ver == ver: return self._cache
            rows = self.db.execute("""SELECT d.id AS did, d.name, d.title, d.text, d.fallback, f.rel, f.kind, f.size, f.mtime_ns, f.status, f.method, f.warnings, f.error, s.id AS sid, s.label
                                      FROM docs d JOIN files f ON f.id=d.file_id JOIN sources s ON s.id=f.source_id ORDER BY s.id, f.rel, d.id""").fetchall()
        stems = {}
        for r in rows: stems.setdefault(os.path.splitext(os.path.basename(r["rel"]))[0].lower(), set()).add((r["sid"], r["rel"]))
        multi = len({r["sid"] for r in rows}) > 1; out = {}
        for r in rows:
            stem = os.path.splitext(os.path.basename(r["rel"]))[0]
            base = stem if len(stems[stem.lower()]) == 1 else ((r["label"] + "/" if multi else "") + r["rel"])
            did = base + (f"::{r['name']}" if r["name"] else ""); k = 2
            while did in out: did = f"{base}#{k}"; k += 1
            out[did] = {"title": r["title"], "text": r["text"], "path": r["rel"] + (f"::{r['name']}" if r["name"] else ""), "source": r["label"], "kind": r["kind"],
                        "size": r["size"], "mtime": r["mtime_ns"] / 1e9, "status": r["status"], "method": r["method"], "fallback": bool(r["fallback"]),
                        "warnings": json.loads(r["warnings"])}
        with self._lock: self._cache, self._cache_ver = out, ver
        return out

    def files(self, status=None):
        sql = "SELECT f.*, s.path AS root, s.label, (SELECT COUNT(*) FROM docs d WHERE d.file_id=f.id) AS ndocs FROM files f JOIN sources s ON s.id=f.source_id"
        rows = self._q(sql + (" WHERE f.status=?" if status else "") + " ORDER BY f.rel", (status,) if status else ())
        return [{**dict(r), "warnings": json.loads(r["warnings"])} for r in rows]

    def problems(self):
        """Files the admin should look at: errors, skipped, files with warnings, name-only files."""
        return [f for f in self.files() if f["status"] in ("error", "skipped") or f["warnings"] or f["method"] == "name-only"]

    def duplicates(self):
        """Groups of files with identical content (same SHA-1) -> [[{source, rel, size}, ...], ...]"""
        rows = self._q("""SELECT f.sha1, f.rel, f.size, s.label FROM files f JOIN sources s ON s.id=f.source_id WHERE f.sha1 IN
                          (SELECT sha1 FROM files WHERE sha1 != '' AND size > 0 GROUP BY sha1 HAVING COUNT(*) > 1) ORDER BY f.sha1, f.rel""")
        groups = {}
        for r in rows: groups.setdefault(r["sha1"], []).append({"source": r["label"], "rel": r["rel"], "size": r["size"]})
        return list(groups.values())

    def stats(self):
        f = self._q("SELECT COUNT(*) n, SUM(status='ok') ok, SUM(status='empty') empty, SUM(status='error') err, SUM(status='skipped') skipped, SUM(size) bytes FROM files")[0]
        d = self._q("SELECT COUNT(*) n, COALESCE(SUM(LENGTH(text)),0) chars FROM docs")[0]
        kinds = {r["kind"]: r["n"] for r in self._q("SELECT kind, COUNT(*) n FROM files GROUP BY kind ORDER BY n DESC")}
        last = self._q("SELECT MAX(last_sync) FROM sources")[0][0] or 0
        return {"sources": len(self._q("SELECT id FROM sources")), "files": f["n"], "documents": d["n"], "characters": d["chars"], "ok": f["ok"] or 0, "empty": f["empty"] or 0,
                "errors": f["err"] or 0, "skipped": f["skipped"] or 0, "bytes": f["bytes"] or 0, "kinds": kinds, "last_sync": last, "version": self.version,
                "duplicate_groups": len(self.duplicates()), "db_bytes": os.path.getsize(self.db_path) if os.path.exists(self.db_path) else 0}

    def queries(self):
        """Relevance judgments: every qrels.json found at the top of a source folder (merged)."""
        out = []
        for s in self._q("SELECT path FROM sources ORDER BY id"):
            p = os.path.join(s["path"], "qrels.json")
            if os.path.exists(p):
                try: out += json.load(open(p, encoding="utf-8-sig"))
                except (OSError, ValueError): self.log("warn", "qrels", f"Could not read {p}")
        return out

    # ------------------------------------------------------------------ maintenance
    def retry_failed(self, progress=None):
        """Re-read files that failed (also those that used up their automatic retries)."""
        self._x("UPDATE files SET attempts=0 WHERE status='error'")
        return self.sync(progress=progress, only_retry=True)

    def rebuild(self, source_id=None):
        """Forget what was read for a source (or all) and read everything again."""
        with self._lock:
            if source_id is None: self.db.execute("DELETE FROM files")
            else: self.db.execute("DELETE FROM files WHERE source_id=?", (source_id,))
            self._bump(); self.db.commit()
        self.log("info", "rebuild", "Library cleared, re-reading all files")
        return self.sync(source_ids=None if source_id is None else {source_id})

    def integrity(self):
        """-> list of problem strings (empty = healthy)."""
        out = []
        with self._lock:
            try:
                r = self.db.execute("PRAGMA integrity_check").fetchall()
                if [x[0] for x in r] != ["ok"]: out.append("database integrity check failed: " + "; ".join(x[0] for x in r[:3]))
                orphan = self.db.execute("SELECT COUNT(*) FROM docs WHERE file_id NOT IN (SELECT id FROM files)").fetchone()[0]
                if orphan: out.append(f"{orphan} orphan document rows")
                nofiles = self.db.execute("SELECT COUNT(*) FROM files WHERE id NOT IN (SELECT file_id FROM docs)").fetchone()[0]
                if nofiles: out.append(f"{nofiles} files without documents")
            except sqlite3.DatabaseError as e: out.append(f"database error: {e}")
        return out

    # ------------------------------------------------------------------ watcher
    def start_watch(self, interval=5.0, on_change=None):
        """Poll the folders every `interval` seconds in a background thread; calls on_change(report) after a sync that changed something."""
        if self._watch and self._watch.is_alive(): return False
        self._watch_stop.clear()
        def loop():
            while not self._watch_stop.wait(interval):
                try:
                    rep = self.sync()
                    if on_change and (rep.changes or rep.failed): on_change(rep)
                except Exception as e:
                    try: self.log("error", "watch", f"Watcher error: {type(e).__name__}: {e}")
                    except Exception: pass
        self._watch = threading.Thread(target=loop, name="library-watch", daemon=True); self._watch.start(); return True

    def stop_watch(self):
        self._watch_stop.set()
        if self._watch and self._watch.is_alive() and self._watch is not threading.current_thread(): self._watch.join(timeout=10)
        self._watch = None

    @property
    def watching(self): return bool(self._watch and self._watch.is_alive())

    # ------------------------------------------------------------------ session helper
    def refresh_session(self, session):
        """Give a session.Session the current documents when the library changed. Returns True if it was updated."""
        if getattr(session, "_lib_version", None) == self.version and session.docs is not None and getattr(session, "_lib_id", None) == id(self): return False
        session.set_docs(self.docs(), self.queries()); session._lib_version, session._lib_id = self.version, id(self); return True
