from ..semantics import outcome, text, words


def indexed_profile(record):
    return {'title': record['title'], 'terms': sorted(set(words(record['title']))),
            'tags': record['tags'], 'sequence': record['sequence'], 'branch': record['branch']}


def evaluate(rows, request, upstream, at):
    branch = text(request, 'branch')
    entries, reasons = {}, {}
    foreign = 0
    for record in rows:
        if record['branch'] != branch:
            foreign += 1
            continue
        if record['sequence'] < 0:
            reasons[record['id']] = 'invalid_source_sequence'
            continue
        profile = indexed_profile(record)
        if not profile['terms']:
            reasons[record['id']] = 'unsearchable_name'
            continue
        entries[record['id']] = profile
    return outcome(sorted(entries), reasons=reasons, entries=entries, branch=branch, foreign=foreign)
