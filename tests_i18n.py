"""Language layer checks (pure Python, no window): translation tables, sentence patterns, mirroring helpers.
Run: python tests_i18n.py"""
import os, sys
os.environ["IRLAB_LANG"] = "ar"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n, i18n_ar
ok = 0
def check(c, m):
    global ok
    assert c, "FAIL: " + m
    ok += 1; print("PASS", m)

T = i18n.tr
check(i18n.rtl() and i18n.other() == "en", "IRLAB_LANG=ar selects Arabic")
check(T("Search") == "\u0628\u062d\u062b" and T("  Simple ") == "  \u0628\u0633\u064a\u0637 ", "exact texts are translated and the surrounding spaces are kept")
check("42" in T("Best 3 of 42 matching documents   \u00b7   7 ms   \u00b7   click a result to read it"), "a sentence with numbers is translated by pattern")
check(T("My own query") == "My own query" and T("") == "", "unknown text and user text stay as they are")
check(i18n.tr_exact("Boolean notes") == "Boolean notes" and i18n.tr_exact("Boolean") != "Boolean", "table cells use exact matches only")
check(T("Your results will appear here.\nTry one of the examples above, or type your own question.").count("\n") == 1, "two-line messages are translated line by line")
check(all(v.strip() for v in i18n_ar.WORDS.values()), "no empty translation")
check(all("{" not in v or "{1}" in v for _, v in i18n_ar.PATTERNS), "every pattern template uses {1}, {2} ... only")
import re
for rx, t in i18n_ar.PATTERNS:
    n = re.compile(rx).groups
    check(all(("{%d}" % i) in t for i in range(1, n + 1)) or n == 0, "pattern uses all its groups: " + rx[:40])
check(i18n.flip("left") == "right" and i18n.flip("nw") == "ne" and i18n.flip("center") == "center", "flip() mirrors sides and anchors")
check(i18n._pad((0, 8)) == (8, 0) and i18n._pad(5) == 5, "padding pairs are mirrored")
g = i18n._geo({"side": "left", "anchor": "w", "padx": (0, 10), "sticky": "nsw", "column": 0})
check(g == {"side": "right", "anchor": "e", "padx": (10, 0), "sticky": "nse", "column": 1}, "pack / grid options are mirrored")
o = i18n._opts({"text": "Cancel", "anchor": "w", "justify": "left", "compound": "left"})
check(o["text"] == "\u0625\u0644\u063a\u0627\u0621" and o["anchor"] == "e" and o["justify"] == "right" and o["compound"] == "right", "widget options are translated and mirrored")
os.environ["IRLAB_LANG"] = "en"; i18n.load()
check(T("Search") == "Search" and i18n.flip("left") == "left" and i18n._tables, "English: nothing is translated or mirrored")
print(f"\nLANGUAGE LAYER TEST: {ok} checks passed")
