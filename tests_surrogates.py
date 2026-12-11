"""Lone-surrogate regression test (the 'utf-8 codec can't encode character \\ud83d' library-job failure). Run: python tests_surrogates.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library as L, readers
from readers.core import Doc, ReadResult, safe_str, clean_text
L.DEBOUNCE_SEC = 0
P = F = 0
def check(n, c, i=""):
    global P, F
    if c: P += 1; print("PASS", n)
    else: F += 1; print("FAIL", n, i)

check("lone surrogate -> replaced", safe_str("ab\ud83dcd").encode("utf-8") and "\ud83d" not in safe_str("ab\ud83dcd"))
check("valid pair joined", safe_str("x\ud83d\ude00y") == "x\U0001F600y")
check("clean_text safe", clean_text("نص \ud83d نهاية").encode("utf-8") is not None)

T = tempfile.mkdtemp(); src = os.path.join(T, "src"); os.makedirs(src)
for n in ("a.txt", "b.txt", "c.txt"): open(os.path.join(src, n), "w", encoding="utf-8").write("hello " + n)
orig = readers.read_file
def bad(path, limits=None):
    r = orig(path, limits)
    if path.endswith("b.txt"):
        r.docs = [Doc.__new__(Doc)]; d = r.docs[0]; d.title = "t\ud83d"; d.text = "text \ud83d broken"; d.name = ""; d.meta = {}; d.warnings = ["w\ud83d"]
        r.error = ""
    return r
readers.read_file = bad
lib = L.Library(os.path.join(T, "ws")); lib.add_source(src)
try: rep = lib.sync(); ok = True
except Exception as e: ok = False; print(e)
readers.read_file = orig
check("sync survives surrogates", ok)
check("all 3 files stored", lib.stats()["files"] == 3, lib.stats())
check("text stored", any("broken" in d["text"] for d in lib.docs().values()))
lib.close()
print(f"{P} passed, {F} failed"); sys.exit(1 if F else 0)
