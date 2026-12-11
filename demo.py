"""Small demo collection used only when docs/ is missing."""

# ---------- demo collection (replace with your documents + qrels.json) ----------
DEMO_DOCS = {k: {"title": t, "text": x} for k, t, x in [
 ("d01", "Inverted index", "An inverted index maps each term to the list of documents that contain it. This list is a posting list. Lookup avoids scanning every document for each query."),
 ("d02", "Tokenization", "Tokenization splits text into tokens, usually words. Rules decide how to treat punctuation, hyphens and numbers. A regular expression is enough for a classroom example."),
 ("d03", "Stop words", "Stop words are very common words such as the and of. Removing common words shrinks the index, but it can hurt queries where small words change the meaning."),
 ("d04", "Stemming and lemmatization", "Stemming cuts word endings by rules so related words share a stem. Lemmatization uses vocabulary and grammar to reduce words to a dictionary base form."),
 ("d05", "Boolean model", "The Boolean model uses AND, OR and NOT to test logical conditions on terms. A document either matches or does not, so the result is an unranked set."),
 ("d06", "Vector space model", "The vector space model represents documents and queries as vectors of term weights. Similarity between vectors allows partial matching and ranked results."),
 ("d07", "TF-IDF weighting", "TF-IDF multiplies term frequency by inverse document frequency. A rare term gets a higher weight when it is frequent in a document but uncommon across the collection."),
 ("d08", "Cosine similarity", "Cosine similarity compares query and document vectors by the angle between them: the dot product divided by the product of their lengths. Higher values mean greater similarity."),
 ("d09", "BM25 ranking", "BM25 is a probabilistic ranking function combining inverse document frequency, term frequency saturation controlled by k1, and length normalization controlled by b. Long documents are not favored automatically, because repeated words give diminishing returns. It is the default ranking function in many search engines and does not need vectors."),
 ("d10", "Precision and recall", "Precision is the share of retrieved documents that are relevant. Recall is the share of all relevant documents that were retrieved. Broad queries tend to raise recall and lower precision."),
 ("d11", "Search strategies", "A good search strategy turns an information need into concepts, joins synonyms with OR and different concepts with AND, and refines the query after inspecting results."),
 ("d12", "Databases", "Scholarly databases store records with fields such as title, author, abstract and year. Field searching and filters make academic searches precise and repeatable."),
]}
DEMO_QUERIES = [
 {"text": "how does bm25 handle long documents", "boolean": "bm25 AND long", "relevant": ["d09"]},
 {"text": "rare terms get higher weight", "boolean": "rare AND weight", "relevant": ["d07"]},
 {"text": "compare vectors by angle", "boolean": "vectors AND angle", "relevant": ["d08", "d06"]},
 {"text": "logical operators", "boolean": "logical OR concepts", "relevant": ["d05", "d11"]},
 {"text": "share of relevant documents retrieved", "boolean": "relevant AND retrieved", "relevant": ["d10"]},
 {"text": "reduce words to base form", "boolean": "stem OR lemmatization", "relevant": ["d04"]},
 {"text": "list of documents for each term", "boolean": "posting", "relevant": ["d01"]},
 {"text": "scholarly database fields and year", "boolean": "database AND field", "relevant": ["d12"]},
 {"text": "removing common words", "boolean": "common AND words", "relevant": ["d03"]},
 {"text": "turn an information need into a query", "boolean": "concepts AND query", "relevant": ["d11"]},
]
