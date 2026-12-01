from collections import defaultdict

from ..semantics import outcome, ranked, text, words


def match_postings(terms, entries, weights):
    postings = defaultdict(set)
    for key, entry in entries.items():
        for token in entry['terms']:
            postings[token].add(key)
    scores, matches = defaultdict(float), defaultdict(list)
    for token in sorted(terms):
        weight = weights.get(token, 1)
        docs = postings[token]
        for key in sorted(docs):
            matches[key].append(token)
            scores[key] += weight / (1 + len(docs))
    return ranked(scores), dict(matches)


def evaluate(rows, request, upstream, at):
    source = upstream['branch_projection']
    query = set(words(text(request, 'query')))
    weights = {}
    for entry in rows:
        if entry['weight'] > 0:
            term = entry['term'].casefold()
            weights[term] = max(weights.get(term, 0), entry['weight'])
    candidates, matches = match_postings(query, source['entries'], weights)
    return outcome(candidates, reasons=source['reasons'], matches=matches, count=len(candidates),
                   entries=source['entries'], branch=source['branch'])
