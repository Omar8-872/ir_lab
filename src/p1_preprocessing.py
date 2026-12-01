"""
P1 — Preprocessing + Dataset   (المرجع: Ch 2: 2.2–2.6)
مسؤول: ____________

المطلوب:
  1) load_documents(folder)  -> {doc_id: {"title","author","year","text"}}
  2) preprocess(text, use_stopwords=True, use_stemming=True) -> list[str]
  3) تجهيز 30–50 ملف txt في data/docs/  (السطر 1: Title | 2: Author | 3: Year | الباقي: النص)
"""
import os, re

STOP_WORDS = set()   # TODO: املأها (ممكن nltk.corpus.stopwords أو قايمة بإيدك)


def load_documents(folder):
    """TODO: اقرأ كل ملفات .txt وارجع dict بالشكل المتفق عليه."""
    raise NotImplementedError


def tokenize(text):
    """TODO: lowercase + regex tokenization (r"[a-z0-9]+")."""
    raise NotImplementedError


def remove_stop_words(tokens):
    raise NotImplementedError


def stem(tokens):
    """TODO: PorterStemmer من nltk."""
    raise NotImplementedError


def preprocess(text, use_stopwords=True, use_stemming=True):
    """الدالة اللي الكل هيستخدمها. TODO: اربط الخطوات اللي فوق."""
    raise NotImplementedError
