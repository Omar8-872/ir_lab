"""
P4 — BM25 + Ranking Explainer   (المرجع: Ch 4: 4.8 + BM25_Lecture.pdf)
مسؤول: ____________

المطلوب:
  1) bm25_search(index, query, k1=1.5, b=0.75, top_k=10) -> list[(doc_id, score)]
  2) explain(index, doc_id, query, k1=1.5, b=0.75) -> list[dict]
        لكل term: {"term","tf","df","idf","len_ratio","term_score"} + المجموع
  3) tf_saturation_data(k1, b, doc_len_ratio=1.0, max_f=20) -> (xs, ys)   للرسم
  - اختاروا صيغة IDF وسجّلوها في الـReport.
"""
import math
from p1_preprocessing import preprocess


def bm25_search(index, query, k1=1.5, b=0.75, top_k=10):
    raise NotImplementedError


def explain(index, doc_id, query, k1=1.5, b=0.75):
    raise NotImplementedError


def tf_saturation_data(k1=1.5, b=0.75, doc_len_ratio=1.0, max_f=20):
    raise NotImplementedError
