"""Query expansion with a small general-purpose English synonym list (used by the 'synonyms' option)."""
import re

GROUPS = [
    "root stem stemming lemma base", "fast quick quickly speed rapid", "rank ranking order sort",
    "similar similarity closeness resemblance", "rare uncommon infrequent unusual", "paper article journal publication",
    "credibility authority trust reliable", "find search retrieve lookup", "remove delete drop discard",
    "reduce shrink decrease cut", "wildcard truncation prefix", "join combine connect merge",
    "relevant relevance pertinent", "length size long", "score weight grade",
    "few little scarce insufficient", "result results hits output", "word term token",
    "synonym synonyms alternative equivalent", "evaluate assess judge", "database repository",
    "angle cosine", "logical boolean",
]
SYN = {}
for g in GROUPS:
    ws = g.split()
    for w in ws: SYN[w] = [x for x in ws if x != w]

def expand_query(text, per_word=3):
    """Append synonyms of every query word (already present words are not repeated). Returns the new query text."""
    words = re.findall(r"[A-Za-z0-9]+|[ء-ْ]+", text); have = {w.lower() for w in words}; extra = []
    for w in words:
        for s in SYN.get(w.lower(), [])[:per_word]:
            if s not in have: have.add(s); extra.append(s)
    return (text + " " + " ".join(extra)).strip() if extra else text

def added_terms(text, per_word=3):
    """Only the words expand_query() would add (shown to the user in the GUI)."""
    return expand_query(text, per_word)[len(text):].split()
