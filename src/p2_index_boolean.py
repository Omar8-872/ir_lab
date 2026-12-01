"""
P2 — Inverted Index + Boolean Search   (المرجع: Ch 2: 2.7–2.8، Ch 3: 3.4، Ch 4: 4.2)
مسؤول: ____________

المطلوب:
  1) build_index(docs, use_stopwords=True, use_stemming=True) -> index   (الشكل في README)
  2) boolean_search(index, query) -> list[(doc_id, 1.0)]   يدعم AND OR NOT والأقواس
  3) save_index(index, path) / load_index(path)
"""
import pickle
from p1_preprocessing import preprocess


def build_index(docs, use_stopwords=True, use_stemming=True):
    """TODO: postings{term:{doc:tf}} + doc_len + df + N + avgdl + docs + opts"""
    raise NotImplementedError


def boolean_search(index, query):
    """TODO: Parser للـ AND / OR / NOT والأقواس (Shunting-yard أو recursive).
    تلميح: AND = تقاطع sets، OR = اتحاد، NOT = كل الـdocs ناقص الـset.
    لازم تعمل preprocess لكل term في الـquery بنفس opts بتاعة الـindex."""
    raise NotImplementedError


def save_index(index, path):
    with open(path, "wb") as f:
        pickle.dump(index, f)


def load_index(path):
    with open(path, "rb") as f:
        return pickle.load(f)
