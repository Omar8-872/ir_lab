"""Member 5: evaluation, ablation, tuning, log."""
import os, csv, json, math, datetime
from expand import expand_query
from index import Index
from models import boolean, tfidf, bm25, hybrid

# ---------- evaluation ----------
def prf(ret, rel):
    hit = len(set(ret) & rel)
    P = hit / len(ret) if ret else 0.0; R = hit / len(rel) if rel else 0.0
    return P, R, (2 * P * R / (P + R) if P + R else 0.0)

def avg_prec(ranked, rel):
    hits = s = 0
    for i, d in enumerate(ranked, 1):
        if d in rel: hits += 1; s += hits / i
    return s / len(rel) if rel else 0.0

def ndcg(ranked, rel, k=3):
    """NDCG@k with binary relevance (1 = perfect ranking, rewards relevant documents near the top)."""
    dcg = sum(1 / math.log2(i + 1) for i, d in enumerate(ranked[:k], 1) if d in rel)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return dcg / ideal if ideal else 0.0

def run(ix, model, qe, k=3, k1=1.5, b=0.75, expand=False):
    text = expand_query(qe["text"]) if expand else qe["text"]
    try:
        if model == "boolean": r = boolean(ix, qe["boolean"])
        elif model == "tfidf": r = tfidf(ix, text)[:k]
        elif model == "bm25": r = bm25(ix, text, k1, b)[:k]
        else: r = hybrid(ix, qe["boolean"], text, k1=k1, b=b)[:k]
    except ValueError:
        r = []
    return [d for d, _, _ in r]

MODELS = ("boolean", "tfidf", "bm25", "hybrid")

def benchmark(docs, queries, k=3, stem=True, stop=True, k1=1.5, b=0.75, expand=False, boost=1):
    ix = Index(docs, stem, stop, boost); res = {}
    for m in MODELS:
        rows = []
        for qe in queries:
            rel = set(qe["relevant"]); ret = run(ix, m, qe, k, k1, b, expand)
            rows.append((*prf(ret, rel), avg_prec(ret, rel), ndcg(ret, rel, k)))
        n = len(rows)
        # Boolean returns an unranked set: P/R/F1 are valid, MAP is not (ordered by doc id) -> None
        res[m] = dict(P=sum(r[0] for r in rows) / n, R=sum(r[1] for r in rows) / n, F1=sum(r[2] for r in rows) / n,
                      MAP=None if m == "boolean" else sum(r[3] for r in rows) / n,
                      NDCG=None if m == "boolean" else sum(r[4] for r in rows) / n)
    return res

def recommend(res):
    m = max(res, key=lambda x: (res[x]["F1"], res[x]["MAP"] or 0))
    return m, res[m]

def ablation(docs, queries, k=3):
    """Effect of stemming / stop-word removal on every model (F1)."""
    return {(st, sp): benchmark(docs, queries, k, st, sp) for st in (False, True) for sp in (False, True)}

def grid_search(docs, queries, k=3, k1s=(0.5, 1.0, 1.5, 2.0, 2.5), bs=(0, .25, .5, .75, 1.0)):
    ix = Index(docs); table = {}
    for k1 in k1s:
        for b in bs:
            table[(k1, b)] = sum(avg_prec(run(ix, "bm25", qe, k, k1, b), set(qe["relevant"])) for qe in queries) / len(queries)
    best = max(table, key=lambda x: (table[x], -abs(x[0] - 1.5) - abs(x[1] - .75)))
    return best, table

def experiments(docs, queries, k=3):
    """Baseline vs query expansion vs title weighting vs both (same 4 models, same judgments)."""
    setups = {"baseline": (False, 1), "synonyms": (True, 1), "title x3": (False, 3), "synonyms + title x3": (True, 3)}
    return {name: benchmark(docs, queries, k, expand=e, boost=bo) for name, (e, bo) in setups.items()}

def advise(n_results, n_terms):
    """Query refinement hints (Chapter 3)."""
    if n_results == 0: return "No results: remove a restrictive term, add synonyms with OR, or check spelling."
    if n_results <= 1 and n_terms > 2: return "Very few results: too many required concepts. Try OR between synonyms."
    if n_results > 5: return "Many results: add a concept with AND or use a more specific phrase."
    return "Result size looks reasonable. Inspect titles to judge relevance."

def log_search(path, query, model):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new: w.writerow(["date", "query", "model"])
        w.writerow([datetime.datetime.now().isoformat(timespec="seconds"), query, model])

def load_docs(folder):
    docs = {}
    for fn in sorted(os.listdir(folder)):
        if fn.endswith(".txt"):
            with open(os.path.join(folder, fn), encoding="utf-8-sig") as fh: txt = fh.read().strip()
            title, _, body = txt.partition("\n")
            docs[fn[:-4]] = {"title": title.strip(), "text": body.strip() or title}
    return docs


def cv_tuning(docs, queries, k=3):
    """2-fold check: tune k1/b on half the queries, test on the other half. -> (default MAP, tuned MAP)."""
    ix = Index(docs)
    mp = lambda qs, k1, b: sum(avg_prec(run(ix, "bm25", q, k, k1, b), set(q["relevant"])) for q in qs) / len(qs)
    A, B = queries[0::2], queries[1::2]; d = t = 0
    for tr, te in ((A, B), (B, A)):
        best, _ = grid_search(docs, tr, k); d += mp(te, 1.5, .75); t += mp(te, *best)
    return d / 2, t / 2

def check_queries(ix, queries):
    """Warnings about judgments: Boolean query errors / empty matches / unknown doc ids."""
    bad = []
    for i, q in enumerate(queries, 1):
        try:
            if not boolean(ix, q["boolean"]): bad.append(f"query {i}: Boolean matches nothing ({q['boolean']})")
        except ValueError as e: bad.append(f"query {i}: Boolean error: {e} ({q['boolean']})")
        bad += [f"query {i}: unknown document {d}" for d in q["relevant"] if d not in ix.docs]
    return bad
