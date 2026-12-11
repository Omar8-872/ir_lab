"""Member 1: preprocessing (English + Arabic).  The Arabic rules live in arabic.py (Part 3)."""
import re
from functools import lru_cache
import arabic
from arabic import normalize as norm_ar, STOP as STOP_AR      # names kept for older code

STOP_EN = set("the a an of in is are and to for it its on by as be can that this with from or at so not their them each how does".split())

def stem_ar(w):
    """Stem of one Arabic word (spelling is normalised first)."""
    return arabic.stem(norm_ar(w))

_KEEP = {"during", "string", "thing", "bring", "spring", "king", "ring", "sing", "wing", "evening", "morning", "ceiling"}

def stem_en(w):
    # FIX: no over-stemming (string->str, speed->spe, thing->th ...)
    # FIX: plurals first, so indexes->index (was "indexe"), queries->query, searches->search, rankings->rank
    if len(w) > 4 and w.endswith("ies"): w = w[:-3] + "y"
    elif len(w) > 4 and re.search(r"(x|ch|sh|ss|z)es$", w): w = w[:-2]
    elif len(w) > 3 and not w.endswith("ss"): w = re.sub(r"s$", "", w)
    if len(w) > 4 and w not in _KEEP:
        m = re.search(r"(ing|ed)$", w)
        if m:
            n = w[:m.start()]
            if len(n) >= 3 and re.search(r"[aeiouy]", n) and not (m.group(1) == "ed" and n[-1] in "aeiou"):
                w = n[:-1] if n[-1] == n[-2] and n[-1] not in "lsz" else n
    return w

_WORD = re.compile(r"[a-z0-9]+|[ء-ْ]+")
_IS_AR = re.compile(r"[؀-ۿ]")

@lru_cache(maxsize=200000)
def _tok(w, stem, stop):
    """One raw word -> its token, or None when it is a stop word. (Cached: a collection repeats the same words a lot.)"""
    if _IS_AR.match(w):
        w = norm_ar(w)
        if not w or (stop and arabic.is_stop(w)): return None
        return arabic.stem(w) if stem else w
    if stop and w in STOP_EN: return None
    return stem_en(w) if stem else w

def tokens(text, stem=True, stop=True):
    return [t for t in (_tok(w, stem, stop) for w in _WORD.findall(arabic.digits(text).lower())) if t]
