from ..semantics import outcome


def opening_state(rows, branch):
    active = [entry['closed'] for entry in rows if entry['kind'] == 'branch' and entry['target'] == branch]
    if not active:
        return 'opening_schedule_missing'
    if any(active):
        return 'branch_closed'
    return None


def evaluate(rows, request, upstream, at):
    index = upstream['seat_postings']
    lock = opening_state(rows, index['branch'])
    restrictions = {entry['target'] for entry in rows if entry['kind'] == 'seat' and entry['closed']}
    visible, reasons = [], dict(index['reasons'])
    for key in index['items']:
        if lock:
            reasons[key] = lock
        elif key in restrictions:
            reasons[key] = 'booking_paused'
        else:
            visible.append(key)
    matched_former = index.get('former', {})
    return outcome(visible, reasons=reasons, entries=index['entries'], branch=index['branch'],
                   matches={key: index['matches'][key] for key in visible},
                   former={key: matched_former[key] for key in visible if key in matched_former},
                   aliases=index.get('aliases', {'recognized': {}, 'contested': {}}))
