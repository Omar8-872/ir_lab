"""Part 3: spelling correction for query words (English + Arabic), no external packages.

Speller(df).suggest("doucument")  -> [("document", 1.0), ...]       weighted edit distance over the indexed words
layout_candidates("hgfhsj")       -> ["الفهرس"-like Arabic word]       the keyboard was on the wrong language
How the cost works (why Arabic typos are cheap to fix):
  - insert / delete / swap-two-neighbours = 1,  repeating or dropping a doubled letter = 0.6
  - replacing a letter by one that SOUNDS or LOOKS alike in Arabic (ص/س, ض/ظ, ز/ذ, ت/ط, ك/ق, ه/ح, ع/ء ...) = 0.5
  - replacing a letter by its neighbour on the English keyboard (e/r, a/s ...) = 0.7,  any other replacement = 1
  - a wrong FIRST letter costs +0.25 more (people rarely get the first letter wrong)
A suggestion must cost at most 1 for words of 4-6 letters and at most 2 for 7+ letters; shorter words get no suggestion
(a valid word that simply is not in the collection must not be 'corrected' into another word).
"""
import math
from collections import defaultdict, Counter

# ----- letters that people confuse (written in the normalised spelling used by the index: ة->ه, ى->ي, أ/إ->ا, ؤ/ئ->ء) -----
_AR_PAIRS = ["سص", "سث", "ثص", "زذ", "دذ", "تط", "ضظ", "ضد", "كق", "هح", "خح", "عء", "غع", "ءا", "ءي", "ءو", "هه", "طظ", "جش"]
_AR = {frozenset(p) for p in _AR_PAIRS if len(set(p)) == 2}
_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
_NEAR = set()
for _r, _row in enumerate(_ROWS):
    for _i, _c in enumerate(_row):
        if _i + 1 < len(_row): _NEAR.add(frozenset((_c, _row[_i + 1])))
        if _r + 1 < len(_ROWS):
            for _j in (_i - 1, _i, _i + 1):
                if 0 <= _j < len(_ROWS[_r + 1]): _NEAR.add(frozenset((_c, _ROWS[_r + 1][_j])))

def _sub(a, b):
    if a == b: return 0.0
    p = frozenset((a, b))
    return 0.5 if p in _AR else 0.7 if p in _NEAR else 1.0

def edit_cost(a, b, limit=2.0):
    """Weighted Damerau-Levenshtein distance; returns a value > limit as soon as it is certain to exceed it."""
    la, lb = len(a), len(b)
    if abs(la - lb) > limit + 1: return limit + 1
    prev2, prev = None, [float(j) for j in range(lb + 1)]
    for i in range(1, la + 1):
        cur = [float(i)] + [0.0] * lb
        for j in range(1, lb + 1):
            dele = prev[j] + (0.6 if i > 1 and a[i - 1] == a[i - 2] else 1.0)         # dropping a doubled letter is cheaper
            ins = cur[j - 1] + (0.6 if j > 1 and b[j - 1] == b[j - 2] else 1.0)
            v = min(dele, ins, prev[j - 1] + _sub(a[i - 1], b[j - 1]))
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, prev2[j - 2] + 1.0)                                          # two neighbours swapped
            cur[j] = v
        if min(cur) > limit: return limit + 1
        prev2, prev = prev, cur
    return prev[lb]

def _grams(w):
    w = "^" + w + "$"
    return {w[i:i + 2] for i in range(len(w) - 1)}

class Speller:
    """df: {indexed term: document frequency}. Candidate words come from a bigram index (fast even with 50 000 words)."""
    def __init__(s, df):
        s.df = dict(df); s._g = defaultdict(list)
        for t in s.df:
            for g in _grams(t): s._g[g].append(t)
    MIN_LEN = 4                                                  # 2-3 letter words are too ambiguous ("do" is not a typo of "dot")
    def limit(s, w): return 1.0 if len(w) <= 6 else 2.0
    def suggest(s, w, n=3):
        if len(w) < s.MIN_LEN or w in s.df: return []
        lim = s.limit(w); gs = _grams(w); hits = Counter()
        for g in gs:
            for t in s._g.get(g, ()): hits[t] += 1
        need = max(1, len(gs) - 2 * math.ceil(lim * 2))
        out = []
        for t, h in hits.items():
            if h < need or abs(len(t) - len(w)) > lim + 1: continue
            c = edit_cost(w, t, lim)
            if t[0] != w[0] and _sub(t[0], w[0]) >= 1.0: c += 0.25
            if c <= lim: out.append((t, round(c, 3)))
        out.sort(key=lambda x: (x[1], -s.df[x[0]], x[0]))
        return out[:n]
    def best(s, w):
        r = s.suggest(w, 1)
        return r[0][0] if r else None

# ---------------- wrong keyboard language ----------------
_EN2AR = {"q": "ض", "w": "ص", "e": "ث", "r": "ق", "t": "ف", "y": "غ", "u": "ع", "i": "ه", "o": "خ", "p": "ح", "a": "ش", "s": "س",
          "d": "ي", "f": "ب", "g": "ل", "h": "ا", "j": "ت", "k": "ن", "l": "م", "z": "ئ", "x": "ء", "c": "ؤ", "v": "ر", "b": "لا",
          "n": "ى", "m": "ة"}
_AR2EN = {v: k for k, v in _EN2AR.items() if len(v) == 1}
_AR2EN.update({"أ": "h", "إ": "h", "آ": "h"})

def layout_candidates(word):
    """The same keystrokes read on the other keyboard: English-layout letters -> the Arabic word that was meant,
    or Arabic letters -> the English word. [] when the word is not made only of one layout's letters."""
    w = word.lower()
    if w.isascii() and w.isalpha(): return ["".join(_EN2AR[c] for c in w)]
    w = w.replace("لا", "b")
    if w and all(c in _AR2EN or c == "b" for c in w): return ["".join(_AR2EN.get(c, c) for c in w)]
    return []
