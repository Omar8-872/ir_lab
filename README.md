# IR Lab — مقارنة نماذج الاسترجاع (Boolean / TF-IDF+Cosine / BM25)

## ازاي كل واحد يشتغل
1. حدّ واحد (رقم 6) يعمل repo على GitHub (Private) ويضيف الـ5 التانيين Collaborators.
2. كل واحد يعمل: `git clone <repo-link>`
3. كل واحد يشتغل **في ملفه بس** (الجدول تحت) — كده مفيش تعارض.
4. بعد ما يخلص جزء: `git add .` ثم `git commit -m "P3: tfidf done"` ثم `git push`
5. قبل ما تبدأ كل مرة: `git pull`

لو مش عايزين Git: فولدر مشترك على Google Drive، كل واحد يرفع ملفه بس.

## مين بيشتغل في أنهي ملف
| # | الشخص | الملف | يسلّم |
|---|---|---|---|
| 1 | Preprocessing + Dataset | src/p1_preprocessing.py + data/docs/ | load_documents, preprocess |
| 2 | Index + Boolean | src/p2_index_boolean.py | build_index, boolean_search |
| 3 | TF-IDF + Cosine | src/p3_vsm.py | vsm_search |
| 4 | BM25 + Explainer | src/p4_bm25.py | bm25_search, explain |
| 5 | Evaluation + Log | src/p5_evaluation.py + data/qrels.json | evaluate, log_search |
| 6 | GUI + exe + دمج | src/main.py | main.py + exe |

كل واحد كمان يكتب جزءه في: report/partN_*.md

## الـ Index المتفق عليه (ممنوع حد يغيّر شكله من غير ما يبلّغ الكل)
```python
index = {
  "postings": {term: {doc_id: tf}},   # term -> {doc: raw frequency}
  "doc_len":  {doc_id: int},          # |D| عدد التوكنز بعد preprocessing
  "df":       {term: int},            # عدد الـdocs اللي فيها الـterm
  "N":        int,                    # عدد الـdocs
  "avgdl":    float,                  # متوسط الأطوال
  "docs":     {doc_id: {"title","author","year","text"}},
  "opts":     {"use_stopwords": bool, "use_stemming": bool},
}
```
- doc_id نص (اسم الملف بدون .txt).
- كل دوال البحث ترجع: `list[(doc_id, score)]` مرتبة تنازليًا (Boolean ترجع score=1.0).

## تشغيل وبناء exe
```
pip install -r requirements.txt
python src/main.py
build_exe.bat      (Windows)   ->  dist/IR_Lab.exe
```
