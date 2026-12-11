"""Member 2: inverted index."""
from collections import Counter, defaultdict
from preprocess import tokens
from arabic import clitic_target

_is_ar = lambda t: "\u0621" <= t[0] <= "\u064a"

# ---------- inverted index ----------
class Index:
    def __init__(s, docs, stem=True, stop=True, boost=1):
        s.docs, s.stem, s.stop, s.boost = docs, stem, stop, max(1, int(boost))   # boost = how many times title words count (field weighting)
        s.tf, s.len, s.post, s.pos = {}, {}, defaultdict(dict), defaultdict(dict)   # pos: term -> doc -> [positions] (phrase search)
        toks = {d: (tokens(x["title"], stem, stop), tokens(x["text"], stem, stop)) for d, x in docs.items()}
        s._ardf = Counter()                  # Arabic stems -> document frequency (before clitic folding)
        if stem:
            for tt, bt in toks.values(): s._ardf.update({t for t in tt + bt if _is_ar(t)})
        if s._ardf: toks = {d: ([s._fold(t) for t in tt], [s._fold(t) for t in bt]) for d, (tt, bt) in toks.items()}
        for d, (tt, bt) in toks.items():
            t = tt * s.boost + bt
            s.tf[d], s.len[d] = Counter(t), len(t)
            for i, w in enumerate(tt + [None] + bt):   # None = gap, so a phrase never runs from the title into the text
                if w is not None: s.pos[w].setdefault(d, []).append(i)
            for w, c in s.tf[d].items(): s.post[w][d] = c
        s.N = len(docs); s.avg = sum(s.len.values()) / max(s.N, 1)
    def _fold(s, t):
        """Arabic only: بمتجه -> متجه when the shorter word exists in the collection (see arabic.clitic_target)."""
        return (clitic_target(t, s._ardf) or t) if _is_ar(t) else t
    def df(s, t): return len(s.post.get(t, ()))
    def q(s, text): return [s._fold(t) for t in tokens(text, s.stem, s.stop)] if s._ardf else tokens(text, s.stem, s.stop)
    def phrase(s, text):
        """Documents where the query words appear next to each other, in order (stop words are skipped, like in the index).
        Returns None when the phrase has no content word (it is then ignored, like a stop word)."""
        w = s.q(text)
        if not w: return None
        cand = set.intersection(*[set(s.post.get(x, {})) for x in w])
        out = set()
        for d in cand:
            sets = [set(s.pos[x][d]) for x in w]
            if any(all(p + i in sets[i] for i in range(1, len(w))) for p in sets[0]): out.add(d)
        return out

