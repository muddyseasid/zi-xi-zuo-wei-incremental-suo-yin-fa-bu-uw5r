from collections import Counter, defaultdict

from ..semantics import outcome, words


def fold(entry, changes):
    state = dict(entry, closed=False)
    former = {}
    ignored = {}
    occurrences = Counter(event['sequence'] for event in changes)
    for event in sorted(changes, key=lambda line: (line['sequence'], line['id'])):
        seq = event['sequence']
        if seq <= state['sequence']:
            ignored[event['id']] = 'already_applied'
            continue
        if seq != state['sequence'] + 1 or occurrences[seq] != 1:
            ignored[event['id']] = 'sequence_gap_or_collision'
            continue
        kind = event['event']
        if kind == 'rename' and event.get('value') and words(event['value']):
            former[state['title']] = seq
            state.update(title=event['value'], terms=sorted(set(words(event['value']))))
        elif kind in ('close', 'open'):
            state['closed'] = kind == 'close'
        else:
            ignored[event['id']] = 'invalid_mutation'
            continue
        state['sequence'] = seq
    former.pop(state['title'], None)
    state['former'] = {name: former[name] for name in sorted(former)}
    return state, ignored


def evaluate(rows, request, upstream, at):
    source = upstream['seat_feed']
    changes = defaultdict(list)
    for event in rows:
        changes[event['seat']].append(event)
    current, closed, ignored = {}, [], {}
    for key, base in source['entries'].items():
        state, rejected = fold(base, changes[key])
        ignored.update(rejected)
        if state['closed']:
            closed.append(key)
        else:
            current[key] = state
    return outcome(sorted(current), reasons=source['reasons'], closed=sorted(closed),
                   entries=current, ignored=ignored, branch=source['branch'])
