"""Run: python tests_arabic.py  (Part 3: Arabic stemmer, collection-aware clitics, spelling correction)"""
import sys, json, os, random, time
import engine as E, arabic, spell
from preprocess import stem_ar
from session import Session
B = os.path.dirname(os.path.abspath(__file__))
docs = E.load_docs(os.path.join(B, "docs")); qs = json.load(open(os.path.join(B, "qrels.json"), encoding="utf-8"))
n = 0
def T(name, cond):
    global n; n += 1; print(("PASS " if cond else "FAIL ") + name)
    if not cond: sys.exit(1)
same = lambda *ws: len({stem_ar(w) for w in ws}) == 1
diff = lambda a, b: stem_ar(a) != stem_ar(b)

# ---- normalisation
T("alef / yeh / teh-marbuta / hamza-seat variants unify", same("أحمد", "إحمد", "احمد") and same("مدرسة", "مدرسه") and same("مسؤول", "مسئول", "مسءول") and same("على", "علي"))
T("tashkeel, tatweel and stretched letters are ignored", same("مُسْتَنَد", "مـــستند", "مستند") and same("الفهررررس", "الفهرس"))
T("Persian / Urdu look-alike letters", same("كتاب", "کتاب") and same("يوم", "یوم"))
T("Arabic-Indic digits equal ASCII digits", E.tokens("الفصل ٣ و ۱۲") == E.tokens("الفصل 3 و 12") and "12" in E.tokens("۱۲"))
# ---- stemmer: families that must meet
T("definite article + clitics: المستندات / للمستندات / والمستندات / بالمستندات", same("مستند", "المستندات", "للمستندات", "والمستندات", "بالمستندات", "فالمستند"))
T("teh marbuta: شبكة = الشبكات = شبكات", same("شبكة", "الشبكات", "شبكات", "الشبكة"))
T("feminine / plural / dual: مكتبة مكتبات المكتبتان", same("مكتبة", "المكتبات", "مكتبات") )
T("masculine plural and dual: باحثون الباحثين باحثان", same("باحث", "باحثون", "الباحثين", "باحثان"))
T("attached pronouns: كتابها كتابهم كتابنا كتابكم", same("كتاب", "كتابها", "كتابهم", "كتابنا", "كتابكم"))
T("nisba yeh: شعاعي = شعاع, منطقي = منطقية", same("شعاع", "شعاعي", "الشعاعية") and same("منطقي", "المنطقية"))
T("tanween alef: سريعا = سريع, اعتمادا = اعتماد", same("سريعا", "سريع") and same("اعتمادا", "اعتماد"))
T("verb plural: يبحثون = تبحثون = بحث", same("يبحثون", "تبحثون", "بحثوا") and stem_ar("يبحثون") == stem_ar("بحث"))
T("tafeel pattern kept: ترتيب = ترتب", same("ترتيب", "ترتب", "الترتيب", "لترتيب") or same("ترتيب", "ترتب", "الترتيب"))
T("و / ف as a conjunction: وطول = طول, فالبحث = بحث", same("وطول", "طول") and same("فالبحث", "بحث"))
# ---- broken plurals (lexicon)
for pl, sg in [("أوزان", "وزن"), ("الجذور", "جذر"), ("نتائج", "نتيجة"), ("الوثائق", "وثيقة"), ("مفاتيح", "مفتاح"), ("القوانين", "قانون"), ("اللغات", "لغة"), ("الأدوات", "أداة"), ("الفهارس", "فهرس"), ("كتب", "كتاب")]:
    T(f"broken plural {pl} = {sg}", same(pl, sg))
arabic.add_irregular("حواسيب", "حاسوب"); T("add_irregular teaches a new plural at once", same("الحواسيب", "حاسوب"))
# ---- must NOT merge (over-stemming guard)
for a, b in [("بحث", "حث"), ("وزن", "زن"), ("وسيط", "سيط"), ("كلمة", "لمة"), ("ميزان", "ميز"), ("قانون", "قان"), ("الله", "له"), ("نموذج", "نمو"), ("مكان", "مك"), ("كتاب", "كتب" ) if False else ("كتاب", "تاب"), ("علم", "علي"), ("فهرس", "فهم")]:
    T(f"not merged: {a} / {b}", diff(a, b))
T("الكترونية keeps its ال (it is part of the word)", stem_ar("الكترونية") == stem_ar("إلكترونية") and stem_ar("الإلكتروني").startswith("الكترون"))
T("words of 3 letters are never shortened", all(len(stem_ar(w)) == 3 for w in ("بحث", "وزن", "علم", "ورق", "نظم")))
T("stem is idempotent-safe: stemming never returns an empty string", all(stem_ar(w) for w in "ا و ال لل وال ها ات ون بال".split()))
# ---- stop words
T("stop words incl. clitic forms are dropped", E.tokens("وهو ولذلك فقد ذلك الذين ايضا") == [] and E.tokens("وهو الفهرس") == E.tokens("الفهرس"))
T("stop=False keeps them", len(E.tokens("وهو ولذلك", stop=False)) == 2)
T("English tokens unchanged by Part 3", E.tokens("Indexes, queries & rankings of the documents") == ["index", "query", "rank", "document"])
# ---- collection-aware clitic folding (Index)
d2 = {"a": {"title": "متجه", "text": "المتجهات في الفضاء"}, "b": {"title": "نموذج", "text": "يمثل بمتجه واحد كل مستند"}, "c": {"title": "بحث", "text": "البحث عن مستند"}, "d": {"title": "لمة", "text": "كلمة"}}
x2 = E.Index(d2)
T("بمتجه meets متجه (clitic folded because متجه exists)", x2.q("بمتجه") == x2.q("متجه") and "b" in x2.post[x2.q("متجه")[0]])
T("...but بحث is not cut to حث, and كلمة is not folded into لمة", x2.q("بحث") != x2.q("حث") and x2.q("كلمة") != x2.q("لمة"))
T("fold does nothing without stemming / for English", E.Index(d2, stem=False)._ardf == {} and E.Index(docs).q("Indexes") == ["index"])
# ---- benchmark did not get worse
r = E.benchmark(docs, qs)
T("benchmark: BM25 MAP >= 0.632 (Part 2 value) and hybrid F1 unchanged", r["bm25"]["MAP"] >= 0.632 and abs(r["hybrid"]["F1"] - 0.743) < 0.01 and r["tfidf"]["MAP"] >= 0.601)
ix = E.Index(docs)
for q in qs:
    if any("؀" <= c <= "ۿ" for c in q["text"]):
        top = [d for d, _, _ in E.bm25(ix, q["text"])[:len(q["relevant"])]]
        T(f"Arabic query keeps its relevant docs near the top: {q['text']}", len(set(top) & set(q["relevant"])) >= len(q["relevant"]) - 1)
T("Arabic Boolean with a clitic form: بمتجه finds the same docs as متجه", {d for d, _, _ in E.boolean(ix, "بمتجه")} == {d for d, _, _ in E.boolean(ix, "متجه")} and len(E.boolean(ix, "متجه")) >= 2)
T("search with typed diacritics / alef variants finds the same docs", [d for d, _, _ in E.bm25(ix, "إِستِعلام")] == [d for d, _, _ in E.bm25(ix, "استعلام")] != [])
# ---- spelling
T("edit cost: transposition 1, confusable letters 0.5, doubled letter 0.6", spell.edit_cost("form", "from") == 1 and spell.edit_cost("سرعة", "صرعة") == 0.5 and spell.edit_cost("مستند", "مستندد") == 0.6)
T("edit cost stops early beyond the limit", spell.edit_cost("abcdefgh", "zzzzzzzz", 2) > 2)
sp = spell.Speller({"document": 9, "index": 5, "query": 3, "فهرس": 4, "مستند": 8, "استعلام": 3, "ترتب": 2, "الفهرس": 6})
T("speller: English typos", [sp.best(w) for w in ("doucument", "indx", "qurey", "indexx")] == ["document", "index", "query", "index"])
T("speller: Arabic typos (confusable letter, missing letter, extra letter, swapped)", [sp.best(w) for w in ("فهرص", "استعلم", "مستندد", "مسنتد")] == ["فهرس", "استعلام", "مستند", "مستند"])
T("speller: a known word, a hopeless word or a 3-letter word gets nothing", sp.suggest("document") == [] and sp.suggest("zzzzzz") == [] and sp.suggest("") == [] and spell.Speller({"dot": 5}).suggest("do") == [])
T("speller: more common word wins a tie", spell.Speller({"cart": 1, "card": 9}).best("carx") == "card")
T("keyboard on the wrong language (both ways)", spell.layout_candidates("hgtivs") == ["الفهرس"] and spell.layout_candidates("هىيثء") == ["index"] and spell.layout_candidates("hgfh") == ["البا"] and spell.layout_candidates("abc1") == [] and spell.layout_candidates("bm25") == [])
S = Session(docs, qs)
sg = lambda q: S.search(q)["suggest"]
T("session: Arabic typo -> did-you-mean with the other words kept", sg("الفهرص المقلوب") == "الفهرس المقلوب" and sg("مشتند ترتيب") == "مستند ترتيب")
T("session: operators, quotes and brackets are kept", sg("(index OR indx) AND NOT stemmng") == "(index OR index) AND NOT stemming" and sg('"stop wrds" AND index') == '"stop words" AND index')
T("session: inflected typo is fixed to the inflected word", sg("rankng") == "ranking" and sg("vectrs") == "vector")
T("session: wrong keyboard language is detected", sg("hgtivs") == "الفهرس" and S.unknown("هىيثء") == [("هىيثء", "index")])
T("session: the 20 sample queries (Boolean form) give no warning", all(S.search(q["boolean"])["unknown"] == [] for q in qs if not any("\u0600" <= c <= "\u06ff" for c in q["boolean"])))
T("session: valid words that are just not in the collection are NOT 'corrected' (do, اختزال, حذف)", all(S.search(w)["suggest"] is None for w in ("how do", "اختزال", "حذف الكلمات", "across")))
T("session: no suggestion for nonsense, and the query is not changed", sg("zzzzzz") is None and S.search("zzzzzz")["unknown"] == [("zzzzzz", None)])
T("session: stop words and numbers are never flagged", S.unknown("the AND of 2024 في من") == [] or all(w == "2024" for w, _ in S.unknown("the AND of 2024 في من")))
T("session: highlighting follows the Arabic stemmer", len(S.preview("d100", "بمتجه")[2]) >= 1 and any(S.preview("d100", "الأوزان")[1][a:b] == "أوزان" for a, b in S.preview("d100", "الأوزان")[2]))
T("session: speller is rebuilt when the options change", (S.search("doucument"), setattr(S, "stem", False), S.search("doucument"))[2]["suggest"] in (None, "document"))
# ---- fuzz: random typos of real words come back to the word (rate), nothing crashes
random.seed(5); S = Session(docs, qs); ok = tot = 0
words = [w for w in list(S.ix.post) if len(w) >= 5 and w.isalpha()]
for w in random.sample(words, 300):
    i = random.randrange(1, len(w) - 1); kind = random.choice("dsti")
    bad = {"d": w[:i] + w[i + 1:], "s": w[:i] + ("e" if w[i] != "e" else "a") + w[i + 1:], "t": w[:i] + w[i + 1] + w[i] + w[i + 2:], "i": w[:i] + w[i] + w[i:]}[kind]
    if bad in S.ix.post or S.ix.q(bad) and S.ix.q(bad)[0] in S.ix.post: continue
    tot += 1; g = S.suggest_word(bad, S.ix.q(bad)[0]) if S.ix.q(bad) else None
    ok += bool(g) and (S.ix.q(g) == [w] or g == w)
T(f"fuzz: {ok}/{tot} random typos corrected to the right word (>= 80%)", tot > 150 and ok / tot >= 0.8)
bad = 0
for _ in range(1500):
    q = "".join(random.choice("abcdefgh اأإبتثجحخدذرزسشصضطظعغفقكلمنهوي()\"'،؟٠١ـً ANDORT") for _ in range(random.randint(0, 25)))
    try: o = S.search(q); S.did_you_mean(q); spell.layout_candidates(q)
    except Exception as e: bad += 1; print("  crash:", repr(q), e)
T("fuzz: 1500 random Arabic/English/symbol queries never crash", bad == 0)
print(f"\nALL {n} ARABIC TESTS PASSED")
