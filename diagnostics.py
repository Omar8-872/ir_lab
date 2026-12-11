"""Part 6A: diagnostics and self-repair (no GUI here, standard library only).

    python diagnostics.py [workspace] [--fix] [--auto] [--json]

`Diagnostics.run()` looks at the whole program and returns a `Report` of `Finding`s (ok / info / warn / fail), each with a plain
explanation and, when the program can solve it alone, a `fix` id.  `Diagnostics.repair()` runs those fixes.

Rules the repairs follow
  * They NEVER touch the user's own documents or source folders and never delete a user account or an activity-log row.
  * A repair that changes library.db first saves a copy in <workspace>/backups (the last 5 are kept).
  * A check can never crash the run (a crashing check becomes a "fail" finding), a repair can never crash it either.
  * `self_heal()` (for start-up) runs only the repairs marked `auto` (housekeeping nobody needs to be asked about).
  * Everything repaired is written to the library event log and, if `audit` is given, to the activity log.
"""
import os, sys, re, json, time, shutil, sqlite3, zipfile, platform, importlib.util, tempfile, glob
import library as L
from dataclasses import dataclass, field, asdict

OK, INFO, WARN, FAIL = "ok", "info", "warn", "fail"
RANK = {FAIL: 0, WARN: 1, INFO: 2, OK: 3}
MARK = {OK: "[ OK ]", INFO: "[ i  ]", WARN: "[ !  ]", FAIL: "[FAIL]"}
CORE_MODULES = ("engine", "session", "library", "accounts", "readers", "arabic", "preprocess", "index", "models", "evaluate", "spell")
GROUPS = ("Environment", "Workspace", "Optional components", "Library", "Sources", "Documents", "Accounts", "Search engine", "Your files", "Program files", "Diagnostics")
KEEP_BACKUPS = 5
CORRUPT_KEEP_DAYS = 30

# Arabic titles for the admin screen (Part 6B); dynamic ids (src.<n>, opt.<name>) fall back to their prefix
TITLES_AR = {
    "env.python": "إصدار بايثون", "env.tk": "مكتبة النوافذ (tkinter)", "env.sqlite": "قاعدة البيانات SQLite", "ws.writable": "مجلد العمل قابل للكتابة",
    "ws.space": "المساحة الفاضية على القرص", "ws.tmp": "ملفات مؤقتة متبقية", "ws.pathlen": "طول مسار مجلد العمل", "opt": "مكوّن اختياري",
    "lib.file": "ملف المكتبة library.db", "lib.recovered": "المكتبة اتبنت من جديد", "lib.integrity": "سلامة بيانات المكتبة", "lib.wal": "حجم ملف الكتابة المؤقت",
    "lib.corrupt": "نسخ تالفة قديمة", "lib.mirror": "نسخة المصادر sources.json", "lib.watch": "المراقب التلقائي", "src": "مصدر مستندات",
    "files.failed": "ملفات فشلت قراءتها", "files.stale": "ملفات اتغيرت أو اتحذفت من القرص", "files.empty": "المكتبة فاضية", "files.dups": "ملفات مكررة",
    "files.skipped": "ملفات اتخطت", "files.nameonly": "ملفات بالاسم بس", "acc.file": "ملف الحسابات accounts.db", "acc.recovered": "ملف الحسابات اتلف واتحط على جنب",
    "acc.admin": "وجود أدمن فعّال", "acc.log": "سلامة سجل النشاط", "acc.locked": "حسابات مقفولة", "eng.build": "بناء الفهرس", "eng.models": "نماذج البحث الأربعة",
    "eng.self": "البحث بعنوان المستند", "eng.qrels": "أحكام الصلة (qrels)", "usr.history": "ملف history.json", "prog.modules": "ملفات البرنامج",
}


@dataclass
class Finding:
    id: str
    group: str
    title: str
    status: str
    detail: str = ""
    advice: str = ""
    fix: str = ""            # id of the repair that solves it ("" = the user has to act)
    auto: bool = False       # repair is housekeeping: safe to run at start-up without asking

    @property
    def title_ar(self): return TITLES_AR.get(self.id) or TITLES_AR.get(self.id.split(".")[0], "")


@dataclass
class Repair:
    fix: str
    ok: bool
    message: str
    seconds: float = 0.0


@dataclass
class Report:
    findings: list
    took: float = 0.0
    when: float = 0.0
    workspace: str = ""

    def counts(self):
        c = {OK: 0, INFO: 0, WARN: 0, FAIL: 0}
        for f in self.findings: c[f.status] += 1
        return c

    @property
    def worst(self): return min((f.status for f in self.findings), key=RANK.get, default=OK)
    @property
    def healthy(self): return self.worst in (OK, INFO)
    def fixable(self): return [f for f in self.findings if f.fix and f.status in (WARN, FAIL)]
    def get(self, fid): return next((f for f in self.findings if f.id == fid), None)
    def problems(self): return [f for f in self.findings if f.status in (WARN, FAIL)]

    def text(self, redact=True):
        """Plain-text report (safe to e-mail: the home folder and user name are hidden when redact=True)."""
        home = os.path.expanduser("~")
        def clean(s):
            if not redact or not s: return s
            s = s.replace(home, "~")
            return re.sub(r"(?i)([A-Z]:\\Users\\)[^\\]+", r"\1<user>", s)
        c = self.counts(); lines = [f"IR Lab health report - {time.strftime('%Y-%m-%d %H:%M', time.localtime(self.when or time.time()))}",
                                    f"{c[FAIL]} failed, {c[WARN]} warnings, {c[INFO]} notes, {c[OK]} ok  ({self.took:.2f} s)", ""]
        group = None
        order = {g: i for i, g in enumerate(GROUPS)}
        for f in sorted(self.findings, key=lambda f: (order.get(f.group, 99), RANK[f.status])):
            if f.group != group: group = f.group; lines += [f"== {group}"]
            lines.append(f"{MARK[f.status]} {f.title}" + (f": {clean(f.detail)}" if f.detail else ""))
            if f.advice and f.status in (WARN, FAIL, INFO): lines.append(f"         -> {clean(f.advice)}" + ("   (can be fixed automatically)" if f.fix else ""))
        return "\n".join(lines)

    def to_dict(self): return {"when": self.when, "took": self.took, "counts": self.counts(), "worst": self.worst, "findings": [asdict(f) for f in self.findings]}


def _has_module(name):
    """True when a module can be imported.  find_spec raises ValueError for a module that is already loaded without a spec (embedded launchers,
    test doubles): then the module being loaded is the answer."""
    try: return importlib.util.find_spec(name) is not None
    except (ValueError, ImportError, AttributeError): return name in sys.modules


def _ro(path):
    """Read-only connection (never creates or recovers anything)."""
    c = sqlite3.connect("file:" + path.replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=10); c.row_factory = sqlite3.Row; return c


def _raw_check(path):
    """-> (ok, message) for a SQLite file without opening it the way the program does (which would repair it)."""
    try:
        c = _ro(path)
        try:
            r = c.execute("PRAGMA quick_check").fetchone()[0]
            return (r == "ok", "" if r == "ok" else str(r))
        finally: c.close()
    except sqlite3.Error as e: return False, str(e)


class Diagnostics:
    def __init__(self, workspace, library=None, accounts=None, session=None, base_dir=None, audit=None, clock=time.time,
                 need_gui=True, free_warn_mb=200, free_fail_mb=20):
        """library / accounts / session: the live objects of the running program (optional - the checks open their own when omitted).
        base_dir: the program folder (history.json, search_log.csv).  audit(action, target, detail, ok): activity-log hook."""
        self.ws = os.path.abspath(workspace); self.lib, self.acc, self.session = library, accounts, session
        self.base, self.audit, self.clock, self.need_gui = base_dir, audit, clock, need_gui
        self.free_warn, self.free_fail = free_warn_mb, free_fail_mb
        self.lib_path, self.acc_path = os.path.join(self.ws, "library.db"), os.path.join(self.ws, "accounts.db")
        self._own = []

    # ------------------------------------------------------------------ plumbing
    def _library(self):
        if self.lib is None:
            import library; self.lib = library.Library(self.ws); self._own.append("lib")
        return self.lib

    def _release(self):
        if "lib" in self._own and self.lib is not None:
            try: self.lib.close()
            except Exception: pass
            self.lib = None
        self._own = []

    def _F(self, id, group, title, status, detail="", advice="", fix="", auto=False): return Finding(id, group, title, status, detail, advice, fix, auto)

    CHECKS = ("environment", "workspace", "optional", "library_file", "sources", "files", "accounts", "engine", "user_files", "program")

    def run(self, only=None):
        """Run every check (or just the names in `only`).  Never raises."""
        t0 = time.perf_counter(); out = []
        try:
            for name in self.CHECKS:
                if only and name not in only: continue
                try: out += getattr(self, "c_" + name)()
                except Exception as e:
                    out.append(self._F(f"check.{name}", "Diagnostics", f"The '{name}' check crashed", FAIL, f"{type(e).__name__}: {e}", "Send this report to the developer; the other checks still ran."))
        finally: self._release()
        return Report(out, time.perf_counter() - t0, self.clock(), self.ws)

    def quick(self):
        """Cheap start-up subset (about 0.1 s): environment, workspace, library/accounts files, mirror."""
        return self.run(only={"environment", "workspace", "library_file", "accounts", "user_files"})

    # ------------------------------------------------------------------ checks
    def c_environment(self):
        G = "Environment"; out = []
        v = sys.version_info
        out.append(self._F("env.python", G, "Python", OK if v >= (3, 8) else FAIL, f"{v.major}.{v.minor}.{v.micro} on {platform.system()} {platform.release()}" + (" (packaged .exe)" if getattr(sys, "frozen", False) else ""),
                           "" if v >= (3, 8) else "Install Python 3.8 or newer."))
        if self.need_gui:
            ok = _has_module("tkinter")
            if ok:
                try: import tkinter  # noqa: F401
                except Exception as e: ok, why = False, str(e)
            out.append(self._F("env.tk", G, "tkinter (the window toolkit)", OK if ok else FAIL, "available" if ok else "cannot be imported",
                               "" if ok else "Reinstall Python with the 'tcl/tk' option ticked (Windows installer: Modify > Optional features > tcl/tk)."))
        sv = sqlite3.sqlite_version_info
        out.append(self._F("env.sqlite", G, "SQLite", OK if sv >= (3, 8, 0) else FAIL, sqlite3.sqlite_version, "" if sv >= (3, 8, 0) else "SQLite 3.8 or newer is needed for the library."))
        return out

    def c_workspace(self):
        G = "Workspace"; out = []
        try:
            os.makedirs(self.ws, exist_ok=True)
            with tempfile.TemporaryFile(dir=self.ws) as t: t.write(b"x")
            out.append(self._F("ws.writable", G, "Workspace folder is writable", OK, self.ws))
        except OSError as e:
            out.append(self._F("ws.writable", G, "Workspace folder is not writable", FAIL, f"{self.ws}: {e}", "Move the program out of a protected folder (e.g. Program Files) or run it from your Documents folder."))
        try:
            free = shutil.disk_usage(self.ws if os.path.isdir(self.ws) else os.path.dirname(self.ws) or ".").free / 1048576
            st = FAIL if free < self.free_fail else WARN if free < self.free_warn else OK
            out.append(self._F("ws.space", G, "Free disk space", st, f"{free:,.0f} MB free", "" if st == OK else "Free some space: indexing and backups need room, and a full disk can damage the database."))
        except OSError: pass
        tmp = [p for p in glob.glob(os.path.join(self.ws, "*.tmp"))]
        if tmp: out.append(self._F("ws.tmp", G, "Leftover temporary files", INFO, f"{len(tmp)} file(s): " + ", ".join(os.path.basename(p) for p in tmp[:5]), "Left behind by a crash or power cut; safe to delete.", "clean_tmp", True))
        if platform.system() == "Windows" and len(self.ws) > 200:
            out.append(self._F("ws.pathlen", G, "Workspace path is very long", WARN, f"{len(self.ws)} characters", "Windows can fail on paths over 260 characters. Move the program to a shorter folder."))
        return out

    def c_optional(self):
        G = "Optional components"; out = []
        try:
            import readers; cap = readers.capabilities()
        except Exception as e: return [self._F("opt.readers", G, "Could not query the file readers", WARN, str(e))]
        kinds = {}
        try:
            lib = self._library() if os.path.exists(self.lib_path) and _raw_check(self.lib_path)[0] else None
            if lib: kinds = lib.stats()["kinds"]
        except Exception: pass
        need = lambda *ks: sum(kinds.get(k, 0) for k in ks)
        pk = cap["python_packages"]
        items = [("ocr", cap["ocr"], "OCR (reads scanned PDFs and images)", cap["ocr_note"] or "Install Tesseract + pytesseract + Pillow.", need("image"), "image files"),
                 ("ocr_arabic", cap["ocr_arabic"] or not cap["ocr"], "Arabic OCR", "Install the 'ara' language pack for Tesseract.", 0, ""),
                 ("pdf", pk.get("pypdf") or cap["pdftotext"], "PDF text reader", "pip install pypdf (or install poppler's pdftotext).", need("pdf"), "PDF files"),
                 ("libreoffice", cap["libreoffice"], "LibreOffice (old .doc / .xls / .ppt)", "Install LibreOffice; without it only readable fragments of old Office files are found.", need("doc", "xls", "ppt"), "old Office files"),
                 ("chardet", pk.get("chardet"), "chardet (guesses old text encodings)", "pip install chardet (optional).", 0, "")]
        for key, ok, title, how, needed, what in items:
            if ok: out.append(self._F(f"opt.{key}", G, title, OK, "available"))
            else:
                st = WARN if needed else INFO
                out.append(self._F(f"opt.{key}", G, title, st, "not available" + (f" - and the library holds {needed} {what}" if needed else ""), how))
        return out

    def c_library_file(self):
        G = "Library"; out = []
        if not os.path.exists(self.lib_path):
            return [self._F("lib.file", G, "Library database", INFO, "none yet (first run)", "Add a folder of documents to create it.")]
        ok, msg = _raw_check(self.lib_path)
        if not ok:
            out.append(self._F("lib.file", G, "library.db is damaged", FAIL, msg[:200], "The program can set it aside and rebuild it from the saved source list, then re-read your folders (your documents are not touched).", "recover_library"))
            return out
        out.append(self._F("lib.file", G, "library.db is readable", OK, f"{os.path.getsize(self.lib_path) / 1048576:.1f} MB"))
        lib = self.lib
        if lib is not None and getattr(lib, "recovered", False):
            out.append(self._F("lib.recovered", G, "Library was rebuilt at start-up", WARN, "the old database was damaged and set aside", "Re-read your folders so the documents come back.", "sync"))
        try:
            c = _ro(self.lib_path)
            try:
                orphan = c.execute("SELECT COUNT(*) FROM docs WHERE file_id NOT IN (SELECT id FROM files)").fetchone()[0]
                nodocs = c.execute("SELECT COUNT(*) FROM files WHERE id NOT IN (SELECT file_id FROM docs)").fetchone()[0]
                pages, free = c.execute("PRAGMA page_count").fetchone()[0], c.execute("PRAGMA freelist_count").fetchone()[0]
            finally: c.close()
            if orphan or nodocs:
                out.append(self._F("lib.integrity", G, "Library bookkeeping is inconsistent", WARN, f"{orphan} orphan text rows, {nodocs} files without text", "The affected entries can be dropped and re-read from disk (a backup is saved first).", "repair_rows"))
            else: out.append(self._F("lib.integrity", G, "Library bookkeeping is consistent", OK))
            wal = os.path.getsize(self.lib_path + "-wal") if os.path.exists(self.lib_path + "-wal") else 0
            if wal > 50 * 1048576 or (pages > 200 and free / pages > 0.3):
                out.append(self._F("lib.wal", G, "Database file can be compacted", INFO, f"write-ahead file {wal / 1048576:.0f} MB, {free} of {pages} pages unused", "Compacting makes it smaller and faster.", "compact"))
        except sqlite3.Error as e: out.append(self._F("lib.integrity", G, "Could not inspect library.db", WARN, str(e)))
        old = self._corrupt_copies()
        if old:
            stale = [p for p in old if self.clock() - os.path.getmtime(p) > CORRUPT_KEEP_DAYS * 86400]
            out.append(self._F("lib.corrupt", G, "Set-aside damaged copies", INFO, f"{len(old)} file(s), {sum(os.path.getsize(p) for p in old) / 1048576:.1f} MB" + (f", {len(stale)} older than {CORRUPT_KEEP_DAYS} days" if stale else ""),
                               "Kept for a while in case someone wants to look inside; old ones are removed automatically." if stale else "Newer ones are kept on purpose.", "clean_corrupt" if stale else "", bool(stale)))
        mp = os.path.join(self.ws, "sources.json")
        try:
            c = _ro(self.lib_path)
            try: rows = [(r["path"], bool(r["recursive"]), json.loads(r["exclude"]), r["label"]) for r in c.execute("SELECT * FROM sources ORDER BY id")]
            finally: c.close()
            mirror = None
            if os.path.exists(mp):
                try: mirror = [(m["path"], bool(m.get("recursive", 1)), m.get("exclude", []), m.get("label", "")) for m in json.load(open(mp, encoding="utf-8"))]
                except (OSError, ValueError, KeyError, TypeError): mirror = None
            if rows and mirror != rows:
                out.append(self._F("lib.mirror", G, "Saved source list is missing or out of date", WARN, "sources.json does not match the database", "It is the safety copy used to rebuild the library, so it should be refreshed.", "write_mirror", True))
            elif rows: out.append(self._F("lib.mirror", G, "Saved source list is up to date", OK, f"{len(rows)} source(s)"))
        except (sqlite3.Error, OSError, ValueError): pass
        if lib is not None:
            try: out.append(self._F("lib.watch", G, "Automatic folder watcher", INFO, "running" if lib.watching else "not running", "" if lib.watching else "New files are picked up when you press Sync."))
            except Exception: pass
        return out

    def _corrupt_copies(self): return sorted(p for p in glob.glob(self.lib_path + ".corrupt-*") + glob.glob(self.acc_path + ".corrupt-*") if not p.endswith(("-wal", "-shm")))

    def c_sources(self):
        G = "Sources"
        if not os.path.exists(self.lib_path) or not _raw_check(self.lib_path)[0]: return []
        out = []; c = _ro(self.lib_path)
        try:
            for s in c.execute("SELECT s.*, (SELECT COUNT(*) FROM files f WHERE f.source_id=s.id) n FROM sources s ORDER BY s.id"):
                name = s["label"] or os.path.basename(s["path"].rstrip("/\\")) or s["path"]; fid = f"src.{s['id']}"
                if not os.path.exists(s["path"]):
                    out.append(self._F(fid, G, f"Source '{name}' cannot be found", WARN, s["path"], "Plug the drive back in or fix the path. Its documents stay in the library meanwhile; nothing is deleted."))
                elif not os.access(s["path"], os.R_OK):
                    out.append(self._F(fid, G, f"Source '{name}' cannot be read", WARN, s["path"], "Check the folder permissions."))
                elif s["last_sync"] == 0:
                    out.append(self._F(fid, G, f"Source '{name}' was never read", WARN, s["path"], "Run a sync.", "sync"))
                elif s["n"] == 0:
                    out.append(self._F(fid, G, f"Source '{name}' has no files", INFO, s["path"], "The folder is empty, or everything in it is excluded."))
                else: out.append(self._F(fid, G, f"Source '{name}'", OK, f"{s['n']} file(s)"))
        finally: c.close()
        return out

    def c_files(self):
        G = "Documents"
        if not os.path.exists(self.lib_path) or not _raw_check(self.lib_path)[0]: return []
        out = []; c = _ro(self.lib_path)
        try:
            n_src = c.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
            files = c.execute("SELECT f.rel, f.size, f.mtime_ns, f.status, f.method, f.error, f.attempts, f.warnings, f.sha1, s.path root FROM files f JOIN sources s ON s.id=f.source_id").fetchall()
            ndocs = c.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        finally: c.close()
        if n_src and not ndocs:
            out.append(self._F("files.empty", G, "The library has sources but no documents", WARN, f"{n_src} source(s), 0 documents", "Run a sync.", "sync"))
        bad = [f for f in files if f["status"] == "error"]
        if bad:
            out.append(self._F("files.failed", G, "Files that could not be read", WARN, f"{len(bad)} file(s), e.g. " + "; ".join(f"{os.path.basename(f['rel'])}: {(f['error'] or '?')[:60]}" for f in bad[:3]),
                               "They stay findable by name. Fix the cause (damaged file, missing component) then retry.", "retry_failed"))
        sk = [f for f in files if f["status"] == "skipped"]
        if sk: out.append(self._F("files.skipped", G, "Files that were skipped", INFO, f"{len(sk)} file(s) (too big or unsupported)", "Raise the size limit or convert them."))
        nm = [f for f in files if f["method"] == "name-only" and f["status"] != "error"]
        if nm: out.append(self._F("files.nameonly", G, "Files searchable by name only", INFO, f"{len(nm)} file(s)", "Their text could not be extracted (scanned? needs OCR?)."))
        new = changed = gone = 0; seen = 0
        c = _ro(self.lib_path)
        try: srcs = c.execute("SELECT id, path, recursive, exclude FROM sources").fetchall()
        finally: c.close()
        from readers.scan import list_files
        by_src = {}
        for f in files: by_src.setdefault(f["root"], {})[f["rel"]] = f
        for s_ in srcs:
            if not os.path.isdir(s_["path"]): continue                   # offline source: nothing is "missing", the Sources check reports it
            known = by_src.get(s_["path"], {}); found = set()
            for p in list_files(s_["path"], bool(s_["recursive"]), json.loads(s_["exclude"])):
                seen += 1
                if seen > 50000: break
                rel = os.path.relpath(p, s_["path"]).replace("\\", "/"); found.add(rel)
                try: st = os.stat(p)
                except OSError: continue
                k = known.get(rel)
                if k is None:
                    if not (-1.0 < self.clock() - st.st_mtime < L.DEBOUNCE_SEC): new += 1   # same rule as the library: a file still being written is not "new" yet
                elif st.st_size != k["size"] or abs(st.st_mtime_ns - k["mtime_ns"]) > 2 * 10**9: changed += 1
            gone += sum(1 for rel in known if rel not in found)
        if new or changed or gone:
            out.append(self._F("files.stale", G, "The library is out of date", WARN, f"{new} new, {changed} changed and {gone} deleted file(s) since the last sync", "A sync reads the changes and forgets the deleted files.", "sync"))
        elif files: out.append(self._F("files.stale", G, "The library matches the folders", OK, f"{len(files)} file(s) checked"))
        h = {}
        for f in files:
            if f["sha1"] and f["size"]: h.setdefault(f["sha1"], 0); h[f["sha1"]] += 1
        d = sum(1 for v in h.values() if v > 1)
        if d: out.append(self._F("files.dups", G, "Duplicate files", INFO, f"{d} group(s) of identical files", "They count twice in the statistics; consider removing the copies."))
        return out

    def c_accounts(self):
        G = "Accounts"
        if not os.path.exists(self.acc_path): return [self._F("acc.file", G, "Accounts database", INFO, "none yet (first run)", "The first start asks you to create the administrator.")]
        ok, msg = _raw_check(self.acc_path)
        if not ok: return [self._F("acc.file", G, "accounts.db is damaged", FAIL, msg[:200], "Opening the program sets it aside and asks to create the administrator again. Users must be re-created.")]
        out = [self._F("acc.file", G, "accounts.db is readable", OK)]
        if self.acc is not None and getattr(self.acc, "recovered", False):
            out.append(self._F("acc.recovered", G, "Accounts were reset at start-up", WARN, "the old file was damaged and set aside", "Create the administrator again and re-create the users."))
        try:
            c = _ro(self.acc_path)
            try:
                users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]; admins = c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]
                locked = c.execute("SELECT COUNT(*) FROM users WHERE locked_until>?", (self.clock(),)).fetchone()[0]
            finally: c.close()
            if users and not admins:
                out.append(self._F("acc.admin", G, "There is no active administrator", FAIL, f"{users} user(s), none an active admin", f"Run: python accounts.py reset-admin \"{self.ws}\" <username>"))
            elif users: out.append(self._F("acc.admin", G, "At least one active administrator", OK, f"{admins} admin(s), {users} user(s)"))
            if locked: out.append(self._F("acc.locked", G, "Locked accounts", INFO, f"{locked} account(s) locked after wrong passwords", "An administrator can unlock them in Admin > Users."))
            import accounts
            a = self.acc or accounts.Accounts(self.ws)
            try:
                good, bad_id, n = a.verify_log()
            finally:
                if a is not self.acc: a.close()
            out.append(self._F("acc.log", G, "Activity log is intact" if good else "Activity log has been tampered with", OK if good else FAIL, f"{n} entries checked" if good else f"entry #{bad_id} was edited, or entries before it were deleted",
                               "" if good else "Export the log as evidence first. This is deliberately NOT repaired automatically: re-sealing the chain would hide who changed it."))
        except Exception as e: out.append(self._F("acc.log", G, "Could not check the accounts", WARN, f"{type(e).__name__}: {e}"))
        return out

    def c_engine(self):
        G = "Search engine"
        try:
            import engine as E
            docs = self.session.docs if self.session is not None else (self._library().docs() if os.path.exists(self.lib_path) and _raw_check(self.lib_path)[0] else None)
            if docs is None and self.base and os.path.isdir(os.path.join(self.base, "docs")):
                docs = {}
                for n in sorted(os.listdir(os.path.join(self.base, "docs"))):
                    if n.endswith(".txt"):
                        t = open(os.path.join(self.base, "docs", n), encoding="utf-8", errors="replace").read(); docs[os.path.splitext(n)[0]] = {"title": (t.strip().splitlines() or [n])[0], "text": t}
            if not docs: return [self._F("eng.build", G, "Nothing to index yet", INFO, "no documents", "Add a folder of documents.")]
            sample = dict(list(docs.items())[:500]) if len(docs) > 500 else docs
            t0 = time.perf_counter(); ix = E.Index(sample); took = time.perf_counter() - t0
            out = [self._F("eng.build", G, "Index builds", OK, f"{len(sample)} document(s), {len(ix.post)} terms, {took:.2f} s" + (" (first 500 tested)" if len(docs) > len(sample) else ""))]
        except Exception as e: return [self._F("eng.build", G, "The index cannot be built", FAIL, f"{type(e).__name__}: {e}", "A document may contain something unexpected; look at the library problems list.")]
        # probe: the title words of one real document
        probe = next(((d, v) for d, v in sample.items() if len(E.tokens((v.get("title") or "") + " " + (v.get("text") or "")[:200])) >= 3 and (v.get("title") or "").strip()), None)
        if probe:
            did, v = probe; q = v["title"]; errs = []; hits = {}
            for m, fn in (("boolean", lambda: E.boolean(ix, " OR ".join(E.tokens(q, False, False)[:3]))), ("tfidf", lambda: E.tfidf(ix, q)), ("bm25", lambda: E.bm25(ix, q)), ("hybrid", lambda: E.hybrid(ix, " OR ".join(E.tokens(q, False, False)[:3]), q))):
                try: hits[m] = [r[0] for r in fn()]
                except Exception as e: errs.append(f"{m}: {type(e).__name__}: {e}")
            if errs: out.append(self._F("eng.models", G, "A search model failed", FAIL, "; ".join(errs), "Report this: it should never happen."))
            else:
                out.append(self._F("eng.models", G, "All four search models answer", OK, "Boolean, TF-IDF, BM25, Hybrid"))
                found = did in hits["bm25"][:10]
                out.append(self._F("eng.self", G, "A document is found by its own title" if found else "A document is NOT found by its own title", OK if found else WARN,
                                   f"'{q[:50]}'" + ("" if found else " did not return its own document in the first 10 BM25 results"), "" if found else "Possible cause: many near-identical documents, or title words that are all stop words."))
        qs = self.session.queries if self.session is not None else []
        if qs:
            try:
                bad = E.check_queries(E.Index(docs) if docs is not sample else ix, qs)
                out.append(self._F("eng.qrels", G, "Relevance judgments match the documents" if not bad else "Relevance judgments have problems", OK if not bad else WARN, f"{len(qs)} queries" if not bad else f"{len(bad)} issue(s), e.g. {bad[0]}", "" if not bad else "Fix qrels.json (unknown document names or a Boolean query that matches nothing)."))
            except Exception as e: out.append(self._F("eng.qrels", G, "Could not check the judgments", WARN, str(e)))
        return out

    def c_user_files(self):
        G = "Your files"; out = []
        if not self.base: return out
        h = os.path.join(self.base, "history.json")
        if os.path.exists(h):
            try:
                v = json.load(open(h, encoding="utf-8"))
                out.append(self._F("usr.history", G, "Query history file is valid", OK if isinstance(v, list) else WARN, f"{len(v)} entries" if isinstance(v, list) else "not a list", "" if isinstance(v, list) else "It will be reset.", "" if isinstance(v, list) else "reset_history", not isinstance(v, list)))
            except (OSError, ValueError): out.append(self._F("usr.history", G, "Query history file is damaged", WARN, h, "The history is only a convenience; it is set aside and started again.", "reset_history", True))
        return out

    def c_program(self):
        G = "Program files"
        if getattr(sys, "frozen", False): return [self._F("prog.modules", G, "Packaged program", OK, "modules are inside the .exe")]
        miss = [m for m in CORE_MODULES if not _has_module(m)]
        return [self._F("prog.modules", G, "All program modules are present" if not miss else "Program files are missing", OK if not miss else FAIL, f"{len(CORE_MODULES)} core modules" if not miss else ", ".join(miss),
                        "" if not miss else "Extract the zip again (all files must stay together)." )]

    # ------------------------------------------------------------------ repairs
    def backup(self, which="library"):
        """Consistent copy of library.db / accounts.db in <workspace>/backups (uses SQLite's online backup, safe while the program runs)."""
        src = {"library": self.lib_path, "accounts": self.acc_path}[which]
        if not os.path.exists(src): return None
        d = os.path.join(self.ws, "backups"); os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, f"{which}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(self.clock()))}.db"); k = 2
        while os.path.exists(dst): dst = dst[:-3].split("_")[0] + f"_{k}.db"; k += 1
        a = sqlite3.connect(src, timeout=30); b = sqlite3.connect(dst)
        try: a.backup(b)
        finally: a.close(); b.close()
        mine = sorted(glob.glob(os.path.join(d, which + "-*.db")), key=os.path.getmtime)
        for old in mine[:-KEEP_BACKUPS]:
            try: os.remove(old)
            except OSError: pass
        return dst

    def _fix_clean_tmp(self):
        n = 0
        for p in glob.glob(os.path.join(self.ws, "*.tmp")):
            try: os.remove(p); n += 1
            except OSError: pass
        return True, f"removed {n} temporary file(s)"

    def _fix_clean_corrupt(self):
        n = 0
        for p in self._corrupt_copies():
            if self.clock() - os.path.getmtime(p) > CORRUPT_KEEP_DAYS * 86400:
                for q in (p, p + "-wal", p + "-shm"):
                    try: os.remove(q)
                    except OSError: pass
                n += 1
        return True, f"removed {n} old damaged copy(ies)"

    def _fix_write_mirror(self):
        lib = self._library(); lib._write_mirror(); return True, "sources.json rewritten from the database"

    def _fix_reset_history(self):
        h = os.path.join(self.base or self.ws, "history.json")
        if os.path.exists(h): shutil.move(h, h + f".bad-{int(self.clock())}")
        with open(h, "w", encoding="utf-8") as f: f.write("[]")
        return True, "history.json set aside and started again"

    def _fix_sync(self):
        r = self._library().sync(); return True, "sync: " + r.text()

    def _fix_retry_failed(self):
        r = self._library().retry_failed(); return True, "retry: " + r.text()

    def _fix_repair_rows(self):
        lib = self._library(); b = self.backup("library")
        with lib._lock:
            o = lib.db.execute("DELETE FROM docs WHERE file_id NOT IN (SELECT id FROM files)").rowcount
            f = lib.db.execute("DELETE FROM files WHERE id NOT IN (SELECT file_id FROM docs)").rowcount
            lib._bump(); lib.db.commit()
        r = lib.sync()
        return True, f"dropped {o} orphan text row(s) and {f} file entry(ies), then re-read: {r.text()} (backup: {os.path.basename(b) if b else 'none'})"

    def _fix_compact(self):
        lib = self._library(); b = self.backup("library")
        with lib._lock:
            lib.db.commit(); lib.db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); lib.db.execute("VACUUM")
        return True, f"database compacted ({os.path.getsize(self.lib_path) / 1048576:.1f} MB; backup: {os.path.basename(b) if b else 'none'})"

    def _fix_recover_library(self):
        lib = self._library()
        if not lib.recovered:                       # opening a damaged file already recovers it; only do it by hand when it was still open
            with lib._lock:
                lib._recover("found damaged by diagnostics")
                lib.db.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(L.SCHEMA_VERSION),)); lib.db.execute("INSERT OR IGNORE INTO meta VALUES ('version', '0')"); lib.db.commit()
        r = lib.sync(); return True, "library rebuilt from the saved source list, then re-read: " + r.text()

    def repair(self, report=None, only=None, auto_only=False, dry_run=False):
        """Run the repairs for the fixable findings of `report` (a fresh run when omitted).
        only: iterable of fix ids; auto_only: housekeeping fixes only.  -> list[Repair]"""
        report = report or self.run(); done = {}; out = []
        for f in report.fixable() + [f for f in report.findings if f.fix and f.status == INFO]:
            if f.fix in done or (only and f.fix not in only) or (auto_only and not f.auto): continue
            done[f.fix] = f
        order = ["clean_tmp", "clean_corrupt", "reset_history", "recover_library", "write_mirror", "repair_rows", "retry_failed", "sync", "compact"]
        try:
            for fid in sorted(done, key=lambda x: order.index(x) if x in order else 99):
                t0 = time.perf_counter()
                if dry_run: out.append(Repair(fid, True, "would run: " + done[fid].title)); continue
                try: ok, msg = getattr(self, "_fix_" + fid)()
                except Exception as e: ok, msg = False, f"{type(e).__name__}: {e}"
                out.append(Repair(fid, ok, msg, time.perf_counter() - t0))
                try:
                    if self.lib is not None: self.lib.log("info" if ok else "error", "repair", f"{fid}: {msg}")
                except Exception: pass
                if self.audit:
                    try: self.audit("repair", fid, msg[:200], ok)
                    except Exception: pass
        finally: self._release_if_idle()
        return out

    def _release_if_idle(self): self._release()

    def self_heal(self):
        """Start-up: quick check, then only the housekeeping repairs.  -> (Report, [Repair])"""
        rep = self.quick(); return rep, self.repair(rep, auto_only=True)

    def fix_and_verify(self, only=None):
        """Repair everything repairable, then run the checks again.  -> (before, repairs, after)"""
        before = self.run(); fixes = self.repair(before, only=only); return before, fixes, self.run()

    def bundle(self, path, redact=True):
        """Zip for a support request: report.txt + report.json + library events + capabilities. Never includes document text or user data."""
        rep = self.run(); ev = []
        try:
            if os.path.exists(self.lib_path) and _raw_check(self.lib_path)[0]:
                ev = [dict(r) for r in _ro(self.lib_path).execute("SELECT ts, level, kind, message FROM events ORDER BY id DESC LIMIT 200")]
        except sqlite3.Error: pass
        try:
            import readers; cap = readers.capabilities()
        except Exception as e: cap = {"error": str(e)}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("report.txt", rep.text(redact)); z.writestr("report.json", json.dumps(rep.to_dict(), ensure_ascii=False, indent=1))
            z.writestr("library_events.json", json.dumps(ev, ensure_ascii=False, indent=1)); z.writestr("capabilities.json", json.dumps(cap, ensure_ascii=False, indent=1))
            z.writestr("system.txt", f"python {sys.version}\n{platform.platform()}\nsqlite {sqlite3.sqlite_version}\nfrozen={getattr(sys, 'frozen', False)}\n")
        return path


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv); fix, auto, js = "--fix" in a, "--auto" in a, "--json" in a
    a = [x for x in a if not x.startswith("--")]; here = os.path.dirname(os.path.abspath(__file__))
    ws = a[0] if a else os.path.join(here, "workspace")
    d = Diagnostics(ws, base_dir=here, need_gui=False)
    if auto or fix:
        before = d.run(); fixes = d.repair(before, auto_only=auto and not fix); after = d.run()
        if js: print(json.dumps({"before": before.to_dict(), "repairs": [asdict(r) for r in fixes], "after": after.to_dict()}, ensure_ascii=False, indent=1))
        else:
            print(before.text()); print("\n-- repairs"); [print(("done  " if r.ok else "FAILED"), r.fix, "-", r.message) for r in fixes] or print("nothing to repair"); print("\n-- after"); print(after.text())
        return 2 if after.worst == FAIL else 1 if after.worst == WARN else 0
    rep = d.run(); print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=1) if js else rep.text())
    return 2 if rep.worst == FAIL else 1 if rep.worst == WARN else 0


if __name__ == "__main__":
    sys.exit(main())
