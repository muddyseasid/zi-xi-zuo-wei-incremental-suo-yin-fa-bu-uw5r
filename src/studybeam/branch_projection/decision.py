from collections import defaultdict

from ..semantics import outcome, strings


def map_facilities(rows, branch):
    installed = defaultdict(set)
    disabled = set()
    for item in rows:
        if item['branch'] != branch:
            continue
        tag = item['tag'].casefold()
        if item['in_service']:
            installed[tag].add(item['normalized'].casefold())
        else:
            disabled.add(tag)
    return {tag: next(iter(choices)) for tag, choices in installed.items()
            if tag not in disabled and len(choices) == 1}


def evaluate(rows, request, upstream, at):
    seats = upstream['seat_mutations']
    mapping = map_facilities(rows, seats['branch'])
    required = {service.casefold() for service in strings(request, 'services')}
    projection, reasons = {}, dict(seats['reasons'])
    for key in seats['closed']:
        reasons[key] = 'seat_closed'
    for key, entry in seats['entries'].items():
        reachable = {mapping[tag.casefold()] for tag in entry['tags'] if tag.casefold() in mapping}
        if not required.issubset(reachable):
            reasons[key] = 'missing_facility'
            continue
        projection[key] = dict(entry, facilities=sorted(reachable))
    return outcome(sorted(projection), reasons=reasons, entries=projection, branch=seats['branch'])
