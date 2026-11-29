"""Small explicit BM25 implementation and rank-only reciprocal rank fusion."""

from collections import Counter
import math
import re


def terms(text):
    # Keep complete hyphenated identifiers and index components as extra terms.
    tokens = re.findall(r"[\w]+(?:-[\w]+)*", text.casefold())
    return tokens + [part for token in tokens if "-" in token for part in token.split("-")]


def bm25(question, documents, limit=20, *, k1=1.5, b=0.75):
    frequencies = {cid: Counter(terms(text)) for cid, text in documents.items()}
    sizes = {cid: sum(freq.values()) for cid, freq in frequencies.items()}
    average = sum(sizes.values()) / max(1, len(sizes)) or 1
    query = set(terms(question))
    df = {word: sum(word in freq for freq in frequencies.values()) for word in query}
    scores = {}
    for cid, freq in frequencies.items():
        score = 0.0
        for word in query:
            count = freq[word]
            idf = math.log(1 + (len(frequencies) - df[word] + .5) / (df[word] + .5))
            score += idf * count * (k1 + 1) / (count + k1 * (1 - b + b * sizes[cid] / average))
        if score > 0:
            scores[cid] = score
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]


def reciprocal_rank_fusion(*rankings, limit=20, constant=60):
    scores = {}
    for ranking in rankings:
        seen = set()
        for rank, (cid, _) in enumerate(ranking, 1):
            if cid not in seen:
                scores[cid] = scores.get(cid, 0.0) + 1 / (constant + rank)
                seen.add(cid)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]
