"""
P6 — GUI + Integration + exe   (المرجع: Ch 1 Figure 1، Ch 5: 5.5.7)
مسؤول: ____________

المطلوب (Tkinter):
  - خانة query + اختيار النموذج (Boolean / TF-IDF / BM25 / Compare all)
  - إعدادات: stemming, stop words, k1, b, top_k
  - 3 أعمدة نتايج جنب بعض (doc, score, snippet)
  - زرار Explain (P3 vsm_details + P4 explain)
  - شاشة Evaluation (P5) + رسمة TF saturation (matplotlib)
  - فلاتر سنة/مؤلف + Search log
  - اختبار الدمج + بناء الـexe (build_exe.bat)
"""
import tkinter as tk
from tkinter import ttk

from p1_preprocessing import load_documents
from p2_index_boolean import build_index, boolean_search
from p3_vsm import vsm_search, vsm_details
from p4_bm25 import bm25_search, explain, tf_saturation_data
from p5_evaluation import load_qrels, evaluate, compare_models, log_search, suggest_query


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("IR Lab")
        self.geometry("1100x650")
        # TODO: ابني الواجهة
        ttk.Label(self, text="IR Lab — TODO").pack(pady=20)


if __name__ == "__main__":
    App().mainloop()
