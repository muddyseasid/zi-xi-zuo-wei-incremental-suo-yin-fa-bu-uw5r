from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def branch_projection_distribution(records):
    snapshot = {}
    branch_samples = (item['branch'] for item in records)
    snapshot['branch'] = categories(branch_samples)
    tag_samples = (item['tag'] for item in records)
    snapshot['tag'] = categories(tag_samples)
    in_service_samples = (item['in_service'] for item in records)
    snapshot['in_service'] = toggles(in_service_samples)
    normalized_samples = (item['normalized'] for item in records)
    snapshot['normalized'] = categories(normalized_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=branch_projection_distribution)
    impact["prior_warnings"] = branch_projection_warnings(previous)
    impact["current_warnings"] = branch_projection_warnings(proposed)
    return impact


def branch_projection_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if not entry['in_service'] and entry['normalized'] != entry['tag']:
            signals.append('disabled_facility_still_has_alias')
        if entry['normalized'].count('/') > 0:
            signals.append('facility_cross_list')
        if entry['branch'] == '*':
            signals.append('unscoped_facility')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def branch_projection_filters(record, query):
    if 'branch' in query and record.get('branch') != query['branch']:
        return False
    if 'tag' in query and record.get('tag') != query['tag']:
        return False
    if 'in_service' in query and record.get('in_service') != query['in_service']:
        return False
    if 'normalized' in query and record.get('normalized') != query['normalized']:
        return False
    return True


def normalize_branch_projection_filters(options):
    filters = {}
    if 'branch' in options:
        filters['branch'] = Field('branch', 'text', True).parse(options['branch'])
    if 'tag' in options:
        filters['tag'] = Field('tag', 'text', True).parse(options['tag'])
    if 'in_service' in options:
        filters['in_service'] = Field('in_service', 'flag', True).parse(options['in_service'])
    if 'normalized' in options:
        filters['normalized'] = Field('normalized', 'text', True).parse(options['normalized'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'branch',
        'tag',
        'in_service',
        'normalized',
    })
    query = normalize_branch_projection_filters(options)
    matching = [record for record in rows if live(record, at) and branch_projection_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
