"""Find the best candidate for a query."""
from matching.distance import similarity
from matching.normalise import normalise


def best_match(query, candidates, minimum=0.3):
    wanted = normalise(query)
    best = None
    best_score = minimum
    for candidate in candidates:
        score = similarity(wanted, normalise(candidate))
        if score > best_score:
            best = candidate
            best_score = score
    return best, round(best_score, 4)


def explain(query, result):
    name, score = result
    if name is None:
        return "no match for " + query
    return query + " -> " + name + " (" + str(round(score * 100)) + "%)"
