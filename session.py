"""GUI logic without tkinter (so it can be tested): index cache, search, judgments, metrics, highlighting."""
import re, time, threading
from collections import Counter
import engine as E
from arabic import normalize, _MARKS
from spell import Speller, layout_candidates
from expand import expand_query, added_terms

_NOT = re.compile(r'\bNOT\s+(?:"[^"]*"|[^\s()]+)', re.I)
_OPS = re.compile(r"\b(AND|OR|NOT)\b|[()]")
_WORDS = re.compile(r"[A-Za-z0-9]+|[\u0621-\u0652]+")

def ranking_text(q):
    """Query text for the ranked models: Boolean operators and negated terms removed."""
    return _OPS.sub(" ", _NOT.sub(" ", q)).strip()

def snap(v, lo, hi, step):
    """Round v to the slider grid and clamp to [lo, hi]."""
    return round(min(hi, max(lo, round((v - lo) / step) * step + lo)), 6)

class Session:
    def __init__(s, docs, queries):
        s.set_docs(docs, queries); s.stem = s.stop = True; s.expand = False; s.boost = 1; s.k, s.k1, s.b = 3, 1.5, 0.75; s.rel = set(); s._sp = s._surf = s._spix = None; s._lock = threading.Lock()
    def set_docs(s, docs, queries): s.docs, s.queries, s._ix, s._key = docs, queries, None, None
    def flags(s): return (s.stem, s.stop, s.boost)
    def build_for(s, docs, flags=None):
        """Build an Index for `docs` (safe to call from a background thread; nothing on the session changes). -> (flags, Index)"""
        fl = flags or s.flags(); return fl, E.Index(docs, *fl)
    def adopt(s, docs, queries, built=None):
        """Switch to new documents on the GUI thread. `built` = (flags, Index) from build_for: used only if the options did not change meanwhile."""
        s.docs, s.queries, s._ix, s._key = docs, queries, None, None
        if built and built[0] == s.flags(): s._ix, s._key = built[1], built[0] + (id(docs),)
    @property
    def ix(s):
        key = (s.stem, s.stop, s.boost, id(s.docs))
        if key != s._key: s._ix, s._key = E.Index(s.docs, s.stem, s.stop, s.boost), key
        return s._ix
    def judged(s, text):
        t = text.strip().lower()
        for q in s.queries:
            if t in (q["text"].strip().lower(), q["boolean"].strip().lower()): return set(q["relevant"])
        return set()
    def search(s, text):
        t0 = time.perf_counter(); ix, text = s.ix, text.strip(); rt0 = ranking_text(text); rt = expand_query(rt0) if s.expand else rt0
        out = dict(suggest=None, res={m: [] for m in E.MODELS}, total={m: 0 for m in E.MODELS}, error=None, text=text, added=added_terms(rt0) if (s.expand and text) else [], hint="Type a query (AND / OR / NOT / parentheses work too).")
        if text:
            runs = {"boolean": lambda: E.boolean(ix, text), "tfidf": lambda: E.tfidf(ix, rt),
                    "bm25": lambda: E.bm25(ix, rt, s.k1, s.b), "hybrid": lambda: E.hybrid(ix, text, rt, k1=s.k1, b=s.b)}
            for m, fn in runs.items():
                try: r = fn()
                except ValueError as e: r = []; out["error"] = out["error"] or str(e)
                out["total"][m] = len(r); out["res"][m] = r if m == "boolean" else r[:s.k]
            out["hint"] = E.advise(out["total"]["bm25"], len(ix.q(rt0)))
        out["unknown"] = s.unknown(text) if text else []
        out["suggest"] = s.did_you_mean(text, out["unknown"]) if out["unknown"] else None
        out["ms"] = (time.perf_counter() - t0) * 1000
        return out
    # ---------- spelling help (Part 3) ----------
    def _speller(s):
        """Speller over the index terms AND the words as written in the documents (people type inflected words: 'stemmng').
        Built on the first typo, rebuilt when the index changes."""
        ix = s.ix
        with s._lock:                                    # the GUI may warm this up in a background thread
          if s._spix is not ix:
            forms, by_stem, stem_of = {}, {}, {}; seen = Counter()
            for x in s.docs.values(): seen.update(_WORDS.findall((x["title"] + " " + x["text"]).lower()))   # one pass, distinct words only after this
            for raw0, cnt in seen.items():
                raw = _MARKS.sub("", raw0); t = ix.q(raw)
                if not t: continue
                key = normalize(raw); stem_of[key] = t[0]
                forms.setdefault(key, Counter())[raw] += cnt; by_stem.setdefault(t[0], Counter())[raw] += cnt
            df = {t: len(p) for t, p in ix.post.items()}; vocab = {k: df.get(t, 1) for k, t in stem_of.items()}; vocab.update(df)
            s._sp, s._forms, s._surf, s._spix = Speller(vocab), forms, by_stem, ix
        return s._sp
    def warm_spelling(s):
        """Build the spelling tables now (the GUI can call this in a background thread so the first typo is instant)."""
        s._speller()
    def _shown(s, cand):
        """Display form of a candidate: a word of the documents as written (hamza etc. kept), or the best word for an index term."""
        c = s._forms.get(cand) or s._surf.get(cand)
        if not c: return cand
        exact = [w for w in c if normalize(w) == cand]
        return max(exact or c, key=lambda w: (c[w], -len(w)))
    def suggest_word(s, word, term):
        """Best correction (display form) for a query word whose index term is not in the collection, or None."""
        sp = s._speller()
        for alt in layout_candidates(word):                      # keyboard was on the wrong language
            t = s.ix.q(alt)
            if len(alt) >= 3 and t and t[0] in s.ix.post: return s._shown(t[0])
        key = normalize(word.lower())
        cands = sp.suggest(key, 3) + (sp.suggest(term, 3) if term != key else [])
        if not cands: return None
        return s._shown(min(cands, key=lambda x: (x[1], -sp.df[x[0]], x[0]))[0])
    def unknown(s, text):
        """Query words that are not in the index -> [(word, suggested replacement or None)] (typo help, English + Arabic)."""
        ix, res = s.ix, []
        for w in _WORDS.findall(_OPS.sub(" ", text)):
            for t in ix.q(w):
                if t not in ix.post: res.append((w, s.suggest_word(w, t)))
        return res
    def did_you_mean(s, text, unknown=None):
        """The query with every misspelt word replaced by its suggestion (operators, quotes and brackets kept), or None."""
        fix = {w.lower(): g for w, g in (s.unknown(text) if unknown is None else unknown) if g}
        if not fix: return None
        out = _WORDS.sub(lambda m: fix.get(m.group().lower(), m.group()) if m.group() not in ("AND", "OR", "NOT") else m.group(), text)
        return out if out != text else None
    def metrics(s, out, m):
        if not s.rel: return None
        return E.prf([d for d, _, _ in out["res"][m]], s.rel)
    def toggle(s, d): s.rel.symmetric_difference_update({d})
    def preview(s, d, text):
        """-> (title, body, [(start, end)] spans of words matching the query after stemming/stop-word removal)"""
        x = s.docs[d]; q = set(s.ix.q(ranking_text(text)))
        spans = [(m.start(), m.end()) for m in re.finditer(r"[A-Za-z0-9]+|[\u0621-\u0652]+", x["text"])
                 if set(s.ix.q(m.group())) & q]
        return x["title"], x["text"], spans
    def snippet(s, d, text, width=190):
        """One-sentence preview of document d: the sentence that contains most of the query words (first sentence if none)."""
        body = s.docs[d]["text"]; q = set(s.ix.q(ranking_text(text)))
        sents = [x.strip() for x in re.split(r"(?<=[.!?\u061F])\s+", body) if x.strip()] or [body.strip()]
        i = max(range(len(sents)), key=lambda j: (len(q & set(s.ix.q(sents[j]))), -j))
        sn = sents[i]
        return sn if len(sn) <= width else sn[:width].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"
    def results_rows(s, out):
        """Flat rows for CSV export: (query, model, rank, doc id, title, score, judged relevant)."""
        return [(out["text"], m, i, d, s.docs[d]["title"], round(sc, 4), "yes" if d in s.rel else ("no" if s.rel else ""))
                for m, _ in ((m, 0) for m in E.MODELS) for i, (d, sc, _) in enumerate(out["res"][m], 1)]
