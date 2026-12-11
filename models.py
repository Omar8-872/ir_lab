"""Members 2-4: Boolean, TF-IDF + cosine, BM25, hybrid."""
import re, math
from collections import Counter

# ---------- retrieval models: each returns [(doc, score, explanation)] ----------
def boolean(ix, query):
    """AND / OR / NOT / ( ) in any letter case; juxtaposition = AND; "quoted words" = exact phrase. Stop words are neutral."""
    if query.count('"') % 2: raise ValueError('missing closing quote (")')
    tk = [t.upper() if t.upper() in ("AND", "OR", "NOT") else t for t in re.findall(r'\(|\)|"[^"]*"|[^\s()"]+', query)]
    p = [0]; every = set(ix.docs)
    peek = lambda: tk[p[0]] if p[0] < len(tk) else None
    def nxt(): v = peek(); p[0] += 1; return v
    both = lambda a, b: b if a is None else a if b is None else a & b
    either = lambda a, b: b if a is None else a if b is None else a | b
    def expr():
        a = term()
        while peek() == "OR": nxt(); a = either(a, term())
        return a
    def term():
        a = fact()
        while peek() not in (None, "OR", ")"):
            if peek() == "AND": nxt()
            a = both(a, fact())
        return a
    def fact():
        t = nxt()
        if t is None: raise ValueError("query ends too early")
        if t == "NOT":
            r = fact(); return None if r is None else every - r
        if t == "(":
            r = expr()
            if nxt() != ")": raise ValueError("missing )")
            return r
        if t in (")", "AND", "OR"): raise ValueError("unexpected " + t)
        if t[0] == '"': return ix.phrase(t[1:-1])   # "exact phrase" (None = only stop words, ignored)
        w = ix.q(t)
        return set.intersection(*[set(ix.post.get(x, {})) for x in w]) if w else None  # None = stop word, ignored
    r = expr()
    if p[0] < len(tk): raise ValueError("unexpected " + tk[p[0]])
    if r is None: raise ValueError("only stop words: add a content word")
    return [(d, 0.0, ["logical match"]) for d in sorted(r)]

def tfidf(ix, query):
    idf = lambda t: math.log10(ix.N / ix.df(t))
    qv = Counter(t for t in ix.q(query) if ix.df(t))
    qn = math.sqrt(sum((f * idf(t)) ** 2 for t, f in qv.items()))
    out = []
    for d in ix.docs:
        dn = math.sqrt(sum((f * idf(t)) ** 2 for t, f in ix.tf[d].items()))
        parts = {t: qv[t] * idf(t) * ix.tf[d][t] * idf(t) for t in qv if ix.tf[d].get(t)}
        if parts and qn and dn:
            out.append((d, sum(parts.values()) / (qn * dn),
                        [f"{t}: tf={ix.tf[d][t]}, idf={idf(t):.2f}" for t in parts]))
    return sorted(out, key=lambda x: (-x[1], x[0]))

def bm25(ix, query, k1=1.5, b=0.75):
    out = []
    for d in ix.docs:
        sc, why = 0.0, []
        for t in set(ix.q(query)):
            f = ix.tf[d].get(t, 0)
            if not f: continue
            idf = math.log(1 + (ix.N - ix.df(t) + .5) / (ix.df(t) + .5))
            part = idf * f * (k1 + 1) / (f + k1 * (1 - b + b * ix.len[d] / ix.avg))
            sc += part
            why.append(f"{t}: tf={f}, idf={idf:.2f}, length {ix.len[d]} vs avg {ix.avg:.0f} -> {part:.3f}")
        if sc > 0: out.append((d, sc, why))
    return sorted(out, key=lambda x: (-x[1], x[0]))

def hybrid(ix, flt, query, **kw):
    """Boolean filter first, BM25 ranking second (how real systems combine them)."""
    keep = {d for d, _, _ in boolean(ix, flt)}
    return [r for r in bm25(ix, query, **kw) if r[0] in keep]

