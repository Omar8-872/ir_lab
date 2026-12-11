"""Part 1 / folder scan: walk a folder, read every file, return documents ready for the search index."""
import os, time, fnmatch, hashlib, re
from concurrent.futures import ThreadPoolExecutor
from . import read_file, Limits
from .core import ReadResult

SKIP_DIRS = {".git", ".svn", "node_modules", "__pycache__", ".venv", "venv", "$RECYCLE.BIN", "System Volume Information", ".idea", ".vscode"}
SKIP_FILES = ["~$*", ".~lock*", "Thumbs.db", "desktop.ini", ".DS_Store", "*.tmp", "*.part", "*.crdownload", "qrels.json", "history.json", "search_log.csv"]


def _skip(name): return any(fnmatch.fnmatch(name, p) for p in SKIP_FILES)


def list_files(root, recursive=True, exclude=()):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith(".") and not any(fnmatch.fnmatch(d, p) for p in exclude))
        for fn in sorted(fns):
            if _skip(fn) or any(fnmatch.fnmatch(fn, p) for p in exclude): continue
            out.append(os.path.join(dp, fn))
        if not recursive: break
    return out


class ScanReport:
    def __init__(self): self.docs, self.results, self.seconds = {}, [], 0.0
    def count(self, status): return sum(1 for r in self.results if r.status == status)
    @property
    def problems(self): return [r for r in self.results if r.status in ("error", "skipped") or (r.status == "ok" and r.warnings)]
    def summary(self):
        by = {}
        for r in self.results: by[r.kind] = by.get(r.kind, 0) + 1
        return {"files": len(self.results), "docs": len(self.docs), "ok": self.count("ok"), "empty": self.count("empty"),
                "error": self.count("error"), "skipped": self.count("skipped"), "by_kind": by, "seconds": round(self.seconds, 2)}


def _name_only_text(rel):
    """Even an unreadable file stays findable: its name and folders become its text."""
    return re.sub(r"[_\-.]+", " ", rel.replace("\\", "/").replace("/", " "))


def scan_folder(root, recursive=True, limits=None, workers=4, progress=None, exclude=()):
    """-> ScanReport. report.docs = {doc_id: {title, text, path, kind, size, mtime, method, status, warnings}}.
    Doc ids: the file stem when it is unique (keeps old qrels.json files valid), otherwise the relative path;
    archive members / attachments get 'path::inner'."""
    t0 = time.time(); rep = ScanReport(); lim = limits or Limits()
    files = list_files(root, recursive, exclude)
    stems = {}
    for p in files: stems.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), []).append(p)
    def one(p):
        r = read_file(p, lim); return p, r
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for p, r in ex.map(one, files):
            rep.results.append(r); done += 1
            rel = os.path.relpath(p, root).replace("\\", "/"); stem = os.path.splitext(os.path.basename(p))[0]
            base_id = stem if len(stems[stem.lower()]) == 1 else rel
            try: st = os.stat(p); size, mt = st.st_size, st.st_mtime
            except OSError: size, mt = r.size, 0
            docs = [d for d in r.docs if d.text.strip()] or []
            if not docs:   # unreadable / empty: findable by name
                docs = [type("D", (), dict(title=stem, text=_name_only_text(rel), name="", warnings=[]))()]
                status = r.status if r.status != "ok" else "empty"
                method = "name-only"
            else: status, method = r.status, r.method
            for d in docs:
                did = base_id + (f"::{d.name}" if d.name else "")
                if did in rep.docs: did = rel + (f"::{d.name}" if d.name else "")
                k = 2
                while did in rep.docs: did = f"{rel}#{k}"; k += 1
                rep.docs[did] = {"title": d.title or stem, "text": d.text, "path": rel + (f"::{d.name}" if d.name else ""),
                                 "kind": r.kind, "size": size, "mtime": mt, "method": method, "status": status,
                                 "warnings": list(d.warnings) + (list(r.warnings) if d is docs[0] else []) + ([r.error] if r.error and d is docs[0] else [])}
            if progress: progress(done, len(files), rel)
    rep.seconds = time.time() - t0
    return rep
