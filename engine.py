"""Facade: imports every module so app.py can use `import engine as E`."""
import json, os
from preprocess import *
from index import *
from models import *
from evaluate import *
from demo import *

# ---- names used in the project brief (thin wrappers over the real functions) ----
preprocess = tokens                                   # preprocess(text) -> list of tokens
build_index = Index                                   # build_index(docs) -> inverted index
boolean_search = boolean                              # boolean_search(index, query)
vsm_search = tfidf                                    # vsm_search(index, query)  (TF-IDF + cosine)
bm25_search = bm25                                    # bm25_search(index, query, k1, b)
evaluate = benchmark                                  # evaluate(docs, queries, k)

def explain(ix, model, query, doc_id, **kw):
    """Why `doc_id` got its rank for `query` under `model` -> list of lines ([] if the model did not return it)."""
    fn = {"boolean": boolean, "tfidf": tfidf, "bm25": bm25}[model]
    return next((why for d, _, why in fn(ix, query, **kw) if d == doc_id), [])
