"""Builds the full evaluation text (used by run_report.py and the GUI Benchmark tab)."""
import engine as E

def build(docs, qs, k=3):
    L = []; P = L.append
    f = lambda v: "     -" if v is None else f"{v:6.2f}"
    res = E.benchmark(docs, qs, k)
    P(f"Collection: {len(docs)} documents, {len(qs)} queries, top-{k}  (Boolean = full unranked set, so MAP is n/a)")
    P(f"{'model':8} {'P':>6} {'R':>6} {'F1':>6} {'MAP':>6} {'NDCG':>6}")
    for m, v in res.items(): P(f"{m:8} {f(v['P'])} {f(v['R'])} {f(v['F1'])} {f(v['MAP'])} {f(v['NDCG'])}")
    m, v = E.recommend(res); P(f"Recommended: {m} (F1 {v['F1']:.2f})")
    P("\nF1 vs top-k (the winner can change with k):")
    P(f"{'k':>3} " + " ".join(f"{x:>8}" for x in E.MODELS))
    for kk in (1, 2, 3, 5):
        r = E.benchmark(docs, qs, kk); P(f"{kk:>3} " + " ".join(f"{r[x]['F1']:8.2f}" for x in E.MODELS))
    P("\nAblation F1: stem  stop " + " ".join(f"{x:>8}" for x in E.MODELS))
    for (st, sp), r in E.ablation(docs, qs, k).items(): P(f"{str(st):>10} {str(sp):>5} " + " ".join(f"{r[x]['F1']:8.2f}" for x in E.MODELS))
    P("\nExperiments (query expansion with synonyms, title weighting x3):")
    P(f"{'setup':22} {'tfidf MAP':>9} {'bm25 MAP':>9} {'bm25 NDCG':>9} {'hybrid F1':>9}")
    for name, r in E.experiments(docs, qs, k).items(): P(f"{name:22} {r['tfidf']['MAP']:9.3f} {r['bm25']['MAP']:9.3f} {r['bm25']['NDCG']:9.3f} {r['hybrid']['F1']:9.2f}")
    best, tb = E.grid_search(docs, qs, k)
    P(f"\nBM25 grid (MAP): best k1={best[0]}, b={best[1]} -> {tb[best]:.3f}; default 1.5/0.75 -> {tb[(1.5, .75)]:.3f}; spread {max(tb.values()) - min(tb.values()):.3f}")
    bs = sorted({b for _, b in tb}); P("k1\\b  " + " ".join(f"{b:>6}" for b in bs))
    for k1 in sorted({a for a, _ in tb}): P(f"{k1:<4} " + " ".join(f"{tb[(k1, b)]:6.3f}" for b in bs))
    d, t = E.cv_tuning(docs, qs, k)
    P(f"2-fold check (tune on half, test on other half): default {d:.3f} vs tuned {t:.3f} -> " + ("tuning helps" if t - d > 0.02 else "no reliable gain (differences are noise)"))
    w = E.check_queries(E.Index(docs), qs)
    if w: P("\nWarnings:\n" + "\n".join(" - " + x for x in w))
    return "\n".join(L), tb
