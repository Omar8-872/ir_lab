"""Part 6B: the bridge between the document library (library.py) and the running program.

No tkinter here, so everything is testable.  The GUI thread never reads files and never builds an index:
  * `LibraryService.start(...)` runs a sync / retry / re-read in a worker thread,
  * the watcher thread (optional) syncs every few seconds,
  * after a change the worker thread also builds the search Index for each session, so the window never freezes,
  * the GUI thread only calls `take()` (a queue read) and `session.adopt(...)`.
"""
import os, time, shutil, threading, queue, json
from library import Library, ProcessLock
import engine as E

WATCH_SECONDS = 5.0
SAMPLE_DIR = "sample_docs"
SAMPLE_LABEL = "Sample documents"


class LibraryService:
    def __init__(self, workspace, seed_docs=None, seed_qrels=None, sessions=None):
        """workspace: folder with library.db.  seed_docs / seed_qrels: bundled sample documents, copied into the workspace on the very first run
        (so the program is never empty and a frozen exe never points at a temporary folder).  sessions: callable -> list of Session objects."""
        self.ws = os.path.abspath(workspace); self.sessions = sessions or (lambda: [])
        self.lib = Library(self.ws); self.q = queue.Queue(); self.cancel = threading.Event()
        self.prog = None; self.thread = None; self.seeded = False; self.last = None; self._seen = -1
        with ProcessLock(os.path.join(self.ws, "seed.lock")): self._seed(seed_docs, seed_qrels)

    # ------------------------------------------------------------------ first run
    def _seed(self, docs_dir, qrels):
        """First run only: copy the sample documents (+ qrels.json) next to the library and register them as a source."""
        if self.lib.get_meta("seeded") or self.lib.sources(): return
        dest = os.path.join(self.ws, SAMPLE_DIR)
        try:
            os.makedirs(dest, exist_ok=True)
            if docs_dir and os.path.isdir(docs_dir):
                for fn in sorted(os.listdir(docs_dir)):
                    if os.path.isfile(os.path.join(docs_dir, fn)) and not os.path.exists(os.path.join(dest, fn)): shutil.copy2(os.path.join(docs_dir, fn), os.path.join(dest, fn))
                if qrels and os.path.exists(qrels) and not os.path.exists(os.path.join(dest, "qrels.json")): shutil.copy2(qrels, os.path.join(dest, "qrels.json"))
            else:                                                   # no bundled folder (damaged install): the tiny built-in demo set
                for d, x in E.DEMO_DOCS.items():
                    with open(os.path.join(dest, d + ".txt"), "w", encoding="utf-8") as f: f.write(x["title"] + "\n" + x["text"])
                with open(os.path.join(dest, "qrels.json"), "w", encoding="utf-8") as f: json.dump(E.DEMO_QUERIES, f, ensure_ascii=False)
            t = time.time() - 60                                    # our own copies are finished files: do not make the library wait for them
            for fn in os.listdir(dest):
                try: os.utime(os.path.join(dest, fn), (t, t))
                except OSError: pass
            self.lib.add_source(dest, label=SAMPLE_LABEL); self.lib.sync()
            self.seeded = True
        except OSError as e:
            self.lib.log("error", "seed", f"Could not copy the sample documents: {e}")
        self.lib.set_meta("seeded", "1")                            # even when it failed: never re-add sample documents an admin removed
        self.lib.set_meta("watch", self.lib.get_meta("watch", "1"))

    # ------------------------------------------------------------------ what the GUI needs
    def snapshot(self):
        """(docs, queries) from the database - instant, no file is read."""
        self._seen = self.lib.version
        return self.lib.docs(), self.lib.queries()

    @property
    def busy(self): return bool(self.thread and self.thread.is_alive()) or self.lib.syncing

    def _progress(self, done, total, rel): self.prog = (done, total, rel)

    def _prepare(self, rep, why):
        """Worker thread: read the new documents and build the indexes, then hand everything to the GUI thread."""
        ready = None
        if self.lib.version != self._seen or why in ("rebuild", "startup"):
            docs, qs, ver = self.lib.docs(), self.lib.queries(), self.lib.version; built = {}
            for S in self.sessions():                               # sessions with the same options share one Index
                fl = S.flags()
                if fl not in built: built[fl] = S.build_for(docs, fl)
            ready = {"docs": docs, "queries": qs, "version": ver, "built": built}; self._seen = ver
        self.last = rep
        self.q.put({"why": why, "rep": rep, "ready": ready, "error": None})

    def start(self, job="sync", source_ids=None, why=None):
        """Run a library job in a worker thread: 'sync' | 'retry' | 'rebuild'.  -> False when something is already running."""
        if self.busy: return False
        self.cancel.clear(); self.prog = (0, 0, "")
        def run():
            try:
                if job == "retry": rep = self.lib.retry_failed(progress=self._progress)
                elif job == "rebuild": rep = self.lib.rebuild(None if not source_ids else next(iter(source_ids)))
                else: rep = self.lib.sync(source_ids=source_ids, progress=self._progress, cancel=self.cancel)
                self._prepare(rep, why or job)
            except Exception as e:                                  # a worker must never die silently
                try: self.lib.log("error", "job", f"{job} failed: {type(e).__name__}: {e}")
                except Exception: pass
                self.q.put({"why": job, "rep": None, "ready": None, "error": f"{type(e).__name__}: {e}"})
            finally: self.prog = None
        self.thread = threading.Thread(target=run, name="library-job", daemon=True); self.thread.start(); return True

    def take(self):
        """GUI thread, every few hundred ms: finished jobs (oldest first).  Each = {why, rep, ready, error}."""
        out = []
        while True:
            try: out.append(self.q.get_nowait())
            except queue.Empty: return out

    # ------------------------------------------------------------------ watcher
    @property
    def watching(self): return self.lib.watching

    def watch_wanted(self): return self.lib.get_meta("watch", "1") == "1"

    def set_watch(self, on):
        self.lib.set_meta("watch", "1" if on else "0")
        if on: self.lib.start_watch(WATCH_SECONDS, on_change=self._on_watch)
        else: self.lib.stop_watch()

    def _on_watch(self, rep):
        if rep.changes:                                             # (a permanently failing file must not trigger this every tick)
            try: self._prepare(rep, "watch")
            except Exception as e:
                try: self.lib.log("error", "watch", f"{type(e).__name__}: {e}")
                except Exception: pass

    # ------------------------------------------------------------------ end
    def close(self):
        self.cancel.set()
        if self.thread and self.thread.is_alive() and self.thread is not threading.current_thread(): self.thread.join(timeout=15)
        self.lib.close()
