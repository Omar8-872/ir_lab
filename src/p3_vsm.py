"""
P3 — Vector Space Model: TF-IDF + Cosine   (المرجع: Ch 4: 4.3–4.7)
مسؤول: ____________

المطلوب:
  1) vsm_search(index, query, top_k=10, use_stopwords=None, use_stemming=None) -> list[(doc_id, cosine)]
  2) vsm_details(index, doc_id, query) -> list[dict]  لكل term: tf, df, idf, tfidf_doc, tfidf_query
     (بتتعرض في شاشة الشرح)
  - IDF = log10(N/df)  (زي المحاضرة)  — سجّل أي تعديل في الـReport
  - zero-length vector -> score 0
"""
import math
from p1_preprocessing import preprocess


def tf_idf_vector(index, tokens):
    """TODO: ارجع {term: weight}"""
    raise NotImplementedError


def cosine(v1, v2):
    raise NotImplementedError


def vsm_search(index, query, top_k=10):
    raise NotImplementedError


def vsm_details(index, doc_id, query):
    raise NotImplementedError
