"""
P5 — Evaluation + Search Log   (المرجع: Ch 3: 3.6–3.9، Ch 4: 4.11، Ch 5: 5.9)
مسؤول: ____________

المطلوب:
  1) data/qrels.json : {"query": ["relevant_doc_id", ...]}  لـ 5–10 queries (اتفق مع P1)
  2) evaluate(retrieved_ids, relevant_ids, all_ids) -> {"TP","FP","FN","TN","precision","recall"}
  3) compare_models(results_by_model, relevant_ids, all_ids) -> {model: metrics}
  4) log_search(query, model, n_results, path="search_log.csv")  + export
  5) suggest_query(query, n_results) -> str   (0 نتايج = وسّع، كتير = ضيّق — Ch 3.6)
"""
import csv, json, datetime


def load_qrels(path="data/qrels.json"):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def evaluate(retrieved_ids, relevant_ids, all_ids):
    raise NotImplementedError


def compare_models(results_by_model, relevant_ids, all_ids):
    raise NotImplementedError


def log_search(query, model, n_results, path="search_log.csv"):
    raise NotImplementedError


def suggest_query(query, n_results):
    raise NotImplementedError
