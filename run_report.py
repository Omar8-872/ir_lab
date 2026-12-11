"""Prints the full evaluation report on docs/ + qrels.json (and saves results.txt)."""
import os, engine as E, report
B = os.path.dirname(os.path.abspath(__file__))
docs = E.load_docs(os.path.join(B, "docs"))
qs = E.json.load(open(os.path.join(B, "qrels.json"), encoding="utf-8"))
txt, _ = report.build(docs, qs, 3)
print(txt); open(os.path.join(B, "results.txt"), "w", encoding="utf-8").write(txt + "\n")
