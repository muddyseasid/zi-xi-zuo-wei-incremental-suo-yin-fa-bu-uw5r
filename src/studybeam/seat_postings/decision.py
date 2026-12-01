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


def alias_key(name):
    return ' '.join(words(name))


def resolve_aliases(entries):
    claims = defaultdict(list)
    for key in sorted(entries):
        for name, superseded in entries[key].get('former', {}).items():
            token = alias_key(name)
            if token:
                claims[token].append((superseded, key))
    recognized, contested = {}, {}
    for token in sorted(claims):
        holders = sorted(claims[token], key=lambda claim: (-claim[0], claim[1]))
        recognized[token] = holders[0][1]
        if len(holders) > 1:
            contested[token] = {'recognized': holders[0][1],
                                'superseded': sorted(key for _, key in holders[1:])}
    return recognized, contested


def match_former(terms, recognized, weights):
    postings = defaultdict(set)
    for token, key in recognized.items():
        for part in token.split():
            postings[part].add(key)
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
    current, matches = match_postings(query, source['entries'], weights)
    recognized, contested = resolve_aliases(source['entries'])
    former_ranked, former_matches = match_former(query, recognized, weights)
    alias_only = [key for key in former_ranked if key not in matches]
    items = current + alias_only
    for key in alias_only:
        matches[key] = []
    former = {key: former_matches[key] for key in alias_only}
    return outcome(items, reasons=source['reasons'], matches=matches, former=former,
                   count=len(items), entries=source['entries'], branch=source['branch'],
                   aliases={'recognized': recognized, 'contested': contested})
