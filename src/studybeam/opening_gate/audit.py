from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def opening_gate_distribution(records):
    snapshot = {}
    target_samples = (item['target'] for item in records)
    snapshot['target'] = categories(target_samples)
    kind_samples = (item['kind'] for item in records)
    snapshot['kind'] = categories(kind_samples)
    closed_samples = (item['closed'] for item in records)
    snapshot['closed'] = toggles(closed_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=opening_gate_distribution)
    impact["prior_warnings"] = opening_gate_warnings(previous)
    impact["current_warnings"] = opening_gate_warnings(proposed)
    return impact


def opening_gate_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['kind'] not in {'branch','seat'}:
            signals.append('unknown_schedule_layer')
        if entry['target'] == '*':
            signals.append('restriction_without_scope')
        if entry['kind'] == 'seat' and not entry['closed']:
            signals.append('open_seat_override_ineffective')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def opening_gate_filters(record, query):
    if 'target' in query and record.get('target') != query['target']:
        return False
    if 'kind' in query and record.get('kind') != query['kind']:
        return False
    if 'closed' in query and record.get('closed') != query['closed']:
        return False
    return True


def normalize_opening_gate_filters(options):
    filters = {}
    if 'target' in options:
        filters['target'] = Field('target', 'text', True).parse(options['target'])
    if 'kind' in options:
        filters['kind'] = Field('kind', 'text', True).parse(options['kind'])
    if 'closed' in options:
        filters['closed'] = Field('closed', 'flag', True).parse(options['closed'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'target',
        'kind',
        'closed',
    })
    query = normalize_opening_gate_filters(options)
    matching = [record for record in rows if live(record, at) and opening_gate_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
