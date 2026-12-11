"""Run: python tests.py  (engine + session logic; no GUI needed)"""
import json, os, sys, tempfile
import engine as E
import random
from session import Session, ranking_text, snap
B = os.path.dirname(os.path.abspath(__file__))
docs = E.load_docs(os.path.join(B, "docs")); qs = json.load(open(os.path.join(B, "qrels.json"), encoding="utf-8")); ix = E.Index(docs)
n = 0
def T(name, cond):
    global n; n += 1; print(("PASS " if cond else "FAIL ") + name)
    if not cond: sys.exit(1)
bl = lambda q: [d for d, _, _ in E.boolean(ix, q)]
def err(q):
    try: E.boolean(ix, q); return False
    except ValueError: return True
T("collection 110 docs, 20 queries / qrels valid", len(docs) == 110 and len(qs) == 20 and {d for q in qs for d in q["relevant"]} <= set(docs))
T("no query warnings", E.check_queries(ix, qs) == [])
T("lowercase or == OR", bl("index or stemming") == bl("index OR stemming") and len(bl("index or stemming")) > 5)
T("lowercase not == NOT", bl("index not stemming") == bl("index NOT stemming"))
T("stop word alone is an error", err("the") and err("") and err("AND") and err("(index"))
T("stop word neutral inside query", bl("the AND index") == bl("index"))
T("implicit AND", bl("index documents") == bl("index AND documents"))
T("hyphenated term", isinstance(bl("tf-idf"), list))
T("Arabic stop words removed", E.tokens("ذهب الى البيت على الطاولة") == ["ذهب", "بيت", "طاول"])   # Part 3: ة is stripped too, so طاولة = طاولات
T("Arabic punctuation not in tokens", all("،" not in t and "؟" not in t for t in E.tokens("المقلوب، السريع؟")))
T("Arabic variants unify", E.tokens("ترتيب") == E.tokens("ترتب") and E.tokens("وطول") == E.tokens("طول"))
T("English stems sane", [E.stem_en(w) for w in ("string", "during", "thing", "speed", "running", "connected", "ranking")] == ["string", "during", "thing", "speed", "run", "connect", "rank"])
T("metrics", E.prf(["a", "b"], {"a", "c"}) == (0.5, 0.5, 0.5) and abs(E.avg_prec(["a", "x", "b"], {"a", "b"}) - 5 / 6) < 1e-9)
r = E.benchmark(docs, qs); T("Boolean MAP is None, others numeric", r["boolean"]["MAP"] is None and all(r[m]["MAP"] is not None for m in ("tfidf", "bm25", "hybrid")))
T("benchmark deterministic", r == E.benchmark(docs, qs))
T("ranking_text", ranking_text("index AND (a OR b) AND NOT stemming").split() == ["index", "a", "b"])
S = Session(docs, qs); o = S.search("index AND documents")
T("session: all models answer", set(o["res"]) == set(E.MODELS) and len(o["res"]["bm25"]) <= 3 and o["error"] is None)
T("session: judgments for sample query", S.judged(qs[0]["text"]) == set(qs[0]["relevant"]) and S.judged("zzz") == set())
S.rel = {"d09"}; T("session: metrics", S.metrics(o, "boolean") is not None); S.toggle("d09"); T("toggle", S.metrics(o, "bm25") is None)
o = S.search("the"); T("session: stop-word query gives message, no crash", o["error"] and all(not v for v in o["res"].values()))
o = S.search(""); T("session: empty query", o["total"]["bm25"] == 0)
S.stem = False; o = S.search("running documents"); T("session: index rebuilt when options change", S.ix.stem is False)
t, body, sp = Session(docs, qs).preview("d07", "connecting stemming"); T("highlight uses stems", any(body[a:b].lower() in ("connected", "connecting", "stemming") for a, b in sp))
u = Session(docs, qs).search("index AND doucument")["unknown"]; T("typo help suggests 'document'", u and u[0] == ("doucument", "document"))
T("no false typo warnings", Session(docs, qs).search("index AND documents")["unknown"] == [])
p = tempfile.mktemp(); E.log_search(p, 'a,"b"', "bm25"); T("log written", os.path.exists(p))
# ---- slider maths
T("snap grid/clamp", snap(1.46, 0, 3, .1) == 1.5 and snap(9, 1, 10, 1) == 9 and snap(-4, 0, 1, .05) == 0 and snap(99, 0, 3, .1) == 3 and snap(0.78, 0, 1, .05) == 0.8)
# ---- fuzz: 4000 random queries/options must never raise and must keep invariants
random.seed(11); vocab = list(ix.post)[:80] + ["AND", "OR", "NOT", "(", ")", "and", "or", "not", "the", "zzz", "tf-idf", "ترتيب", "الفهرس", "،", "؟", '"', "*", "", "  ", "bm25", "k1"]
F = Session(docs, qs); bad = 0
for _ in range(4000):
    q = " ".join(random.choice(vocab) for _ in range(random.randint(0, 9)))
    F.stem, F.stop, F.k, F.k1, F.b = random.random() < .5, random.random() < .5, random.randint(1, 10), random.choice([0, .5, 1.5, 3]), random.choice([0, .5, 1])
    o = F.search(q); bset = {d for d, _, _ in o["res"]["boolean"]}
    for m in E.MODELS:
        ids = [d for d, _, _ in o["res"][m]]
        ok_ = set(ids) <= set(docs) and len(set(ids)) == len(ids) and (m == "boolean" or len(ids) <= F.k)
        if m == "hybrid": ok_ = ok_ and set(ids) <= bset
        sc = [x for _, x, _ in o["res"][m]]
        if m in ("tfidf", "bm25", "hybrid"): ok_ = ok_ and sc == sorted(sc, reverse=True) and all(v >= 0 for v in sc)
        if m == "tfidf": ok_ = ok_ and all(v <= 1.000001 for v in sc)
        if not ok_: bad += 1; print("  invariant broken:", repr(q), m)
    F.rel = {"d01"}; [F.metrics(o, m) for m in E.MODELS]
T("fuzz 4000 queries: no crash, invariants hold", bad == 0)
# ---- benchmark ranges + shipped report in sync + build script
import report
txt, tb = report.build(docs, qs, 3); T("report mentions recommendation", "Recommended:" in txt)
T("results.txt is up to date", open(os.path.join(B, "results.txt"), encoding="utf-8").read().strip() == txt.strip())
T("all metrics within [0,1]", all(0 <= v[k] <= 1 for v in r.values() for k in ("P", "R", "F1")) and all(0 <= v["MAP"] <= 1 for m, v in r.items() if m != "boolean"))
T("grid covers 25 settings", len(tb) == 25)
bat = open(os.path.join(B, "build_exe.bat"), encoding="utf-8").read()
T("build script bundles docs, qrels, icon", all(x in bat for x in ('--add-data "docs;docs"', 'qrels.json', "--icon icon.ico")) and os.path.exists(os.path.join(B, "icon.ico")))
T("every source file compiles", all(compile(open(os.path.join(B, f), encoding="utf-8").read(), f, "exec") for f in os.listdir(B) if f.endswith(".py")))
# ---- v2 additions: synonyms, title weighting, NDCG, experiments, brief aliases, entry point
from expand import expand_query, added_terms
T("expand: adds synonyms, keeps original, no duplicates", expand_query("reduce words to their root").startswith("reduce words to their root") and "stem" in expand_query("root") and expand_query("root stem").split().count("stem") == 1)
T("expand: unknown words unchanged, empty ok", expand_query("zzz qqq") == "zzz qqq" and expand_query("") == "" and added_terms("zzz") == [])
T("expand: Arabic text untouched", expand_query("الفهرس المقلوب") == "الفهرس المقلوب")
i1, i3 = E.Index(docs, boost=1), E.Index(docs, boost=3)
T("title boost raises title-word tf and length", i3.tf["d09"]["invert"] > i1.tf["d09"]["invert"] and i3.len["d09"] > i1.len["d09"] and E.Index(docs).len == i1.len)
T("ndcg: perfect, worst, partial", E.ndcg(["a", "b"], {"a", "b"}, 3) == 1.0 and E.ndcg(["x", "y"], {"a"}, 3) == 0.0 and 0 < E.ndcg(["x", "a"], {"a"}, 3) < 1 and E.ndcg([], set(), 3) == 0.0)
T("ndcg in benchmark: None for Boolean, [0,1] for ranked", r["boolean"]["NDCG"] is None and all(0 <= r[m]["NDCG"] <= 1 for m in ("tfidf", "bm25", "hybrid")))
ex = E.experiments(docs, qs); T("experiments: 4 setups x 4 models, baseline == benchmark", len(ex) == 4 and ex["baseline"] == r and all(set(v) == set(E.MODELS) for v in ex.values()))
T("synonyms improve BM25 MAP on this collection", ex["synonyms"]["bm25"]["MAP"] >= ex["baseline"]["bm25"]["MAP"])
Sx = Session(docs, qs); Sx.expand = True; ox = Sx.search("reduce words to their root")
T("session: synonyms option adds terms and still returns results", ox["added"] and ox["res"]["bm25"] and Session(docs, qs).search("reduce words to their root")["added"] == [])
Sx.boost = 3; Sx.search("index"); T("session: index rebuilt when title weight changes", Sx.ix.boost == 3)
Sx.expand = False; Sx.boost = 1; T("session: back to baseline gives identical ranking", [d for d, _, _ in Sx.search("index AND documents")["res"]["bm25"]] == [d for d, _, _ in Session(docs, qs).search("index AND documents")["res"]["bm25"]])
T("brief aliases work", E.preprocess("Running") == ["run"] and E.build_index(docs).N == 110 and E.boolean_search(ix, "index AND documents") == E.boolean(ix, "index AND documents") and E.vsm_search(ix, "index") == E.tfidf(ix, "index") and E.bm25_search(ix, "index") == E.bm25(ix, "index") and E.evaluate(docs, qs) == r)
T("explain(): gives tf/idf/length lines, empty for non-result", "tf=" in E.explain(ix, "bm25", "inverted index", "d09")[0] and E.explain(ix, "bm25", "inverted index", "d30") == [])
T("main.py exists and build script uses it + one python for pip and PyInstaller", os.path.exists(os.path.join(B, "main.py")) and "main.py" in bat and "python -m PyInstaller" in bat and "python -m pip" in bat and "errorlevel" in bat)
F2 = Session(docs, qs); bad2 = 0
for _ in range(1500):
    q = " ".join(random.choice(vocab) for _ in range(random.randint(0, 8))); F2.expand, F2.boost = random.random() < .5, random.choice([1, 2, 3])
    try:
        o = F2.search(q)
        for m in ("tfidf", "bm25", "hybrid"): sc = [x for _, x, _ in o["res"][m]]; bad2 += sc != sorted(sc, reverse=True) or any(v < 0 for v in sc)
    except Exception as e: bad2 += 1; print("  crash:", repr(q), e)
T("fuzz 1500 queries with synonyms/title weighting: no crash, sorted scores", bad2 == 0)
# ---- v3 additions: plural stemming, phrase search, snippet, results export
T("plural stemming: indexes / queries / searches / rankings / boxes", E.tokens("indexes queries searches rankings boxes") == ["index", "query", "search", "rank", "box"])
T("'index' now also finds documents that only say 'indexes'", "d33" in bl("index") and "d33" in bl("indexes"))
T("phrase search is order-sensitive", bl('"engine answer"') == ["d31"] and bl('"answer engine"') == [])
T("phrase never runs from the title into the text", bl('"search fast"') == ["d31"] and bl('"fast search"') == [])
T("phrase works with AND / NOT / hybrid and with title weighting", set(bl('"engine answer"')) <= set(bl("engine AND answer")) and "d31" not in bl('index NOT "engine answer"') and E.hybrid(ix, '"engine answer"', "search")[0][0] == "d31" and E.Index(docs, boost=3).phrase("search fast") == ix.phrase("search fast"))
T("unclosed quote and stop-word-only phrase are errors", err('"engine answer') and err('"the"') and err('"the of"'))
T("ranking_text drops NOT \"phrase\"", ranking_text('index NOT "stop words" AND search').split() == ["index", "search"])
F3 = Session(docs, qs); o3 = F3.search("how do search engines find documents quickly"); d3 = o3["res"]["bm25"][0][0]; sn3 = F3.snippet(d3, o3["text"])
T("snippet: a real sentence of the best document", sn3 in docs[d3]["text"] and "search" in sn3.lower())
T("snippet is short and never empty (all 110 documents)", all(0 < len(F3.snippet(x, "index")) <= 191 for x in docs))
F3.rel = F3.judged(o3["text"]); rows3 = F3.results_rows(o3)
T("results_rows: one row per shown result, judgments column filled", len(rows3) == sum(len(v) for v in o3["res"].values()) and {r[6] for r in rows3} <= {"yes", "no"} and F3.results_rows(F3.search("")) == [])
fz = 0
for _ in range(800):
    q = " ".join(random.choice(vocab + ['"', '"index search"', 'NOT', '(', ')', 'OR', '"x y"']) for _ in range(random.randint(0, 7)))
    try: F3.search(q)
    except Exception as e: fz += 1; print("  crash:", repr(q), repr(e))
T("fuzz 800 queries with quotes / operators: no crash", fz == 0)
print(f"\nALL {n} TESTS PASSED")
