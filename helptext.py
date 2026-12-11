"""One-line tooltips (the full help page is howitworks.py). Pure data, no tkinter."""

MODEL_TIP = {
    "boolean": "Strict yes/no matching. A document is shown only if it satisfies your AND / OR / NOT rule. Results are NOT ranked.",
    "tfidf": "Ranks by word importance: words that are frequent in a document but rare in the collection count more. Cosine measures how close the document is to your query.",
    "bm25": "The modern ranking formula used by real search engines. Like TF-IDF, but repeating a word has diminishing returns and long documents are not favoured unfairly.",
    "hybrid": "Boolean filter first (documents must satisfy your rule), then BM25 ranks what is left.",
}

OPTION_TIP = {
    "live search": "Search while you type. Turn off to search only when you press Enter.",
    "stemming": "Treat word forms as one word: searching, searched and searches all match 'search'.",
    "stop words": "Ignore very common words (the, of, is...) that carry no meaning for ranking.",
    "synonyms": "Add related words to your query (fast + quick + speed) so documents using other words can match.",
    "title x3": "Count words in the title three times, because a title usually says what the document is about.",
    "top-k": "How many results to show for each ranked model.",
    "k1": "BM25: how fast repeated words stop adding score. Higher = repetition matters longer.",
    "b": "BM25: how strongly long documents are penalised. 0 = ignore length, 1 = full penalty.",
}
