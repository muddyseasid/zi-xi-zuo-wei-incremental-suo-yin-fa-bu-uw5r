from ..semantics import count, outcome


def release_profile(rows, branch):
    entries = [entry for entry in rows if entry['branch'] == branch and entry['cap'] >= 0]
    versions = {entry['generation'] for entry in entries}
    if len(versions) != 1:
        return None
    return min(entries, key=lambda entry: (entry['cap'], entry['id']))


def evaluate(rows, request, upstream, at):
    opened = upstream['opening_gate']
    profile = release_profile(rows, opened['branch'])
    count_requested = count(request, 'limit', 5, lower=0, upper=30)
    reasons = dict(opened['reasons'])
    if profile is None:
        reasons['index'] = 'generation_ambiguous_or_missing'
        return outcome(reasons=reasons, generation=None, seats=[])
    keys = opened['items'][:min(profile['cap'], count_requested)]
    matched_former = opened.get('former', {})
    seats = []
    for key in keys:
        record = opened['entries'][key]
        seats.append({'seat': key, 'name': record['title'], 'source_sequence': record['sequence'],
                      'facilities': record['facilities'], 'matched': opened['matches'][key],
                      'matched_former': matched_former.get(key, [])})
    return outcome(keys, reasons=reasons, generation=profile['generation'], seats=seats,
                   aliases=opened.get('aliases', {'recognized': {}, 'contested': {}}))
