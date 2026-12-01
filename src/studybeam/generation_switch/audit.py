from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def generation_switch_distribution(records):
    snapshot = {}
    branch_samples = (item['branch'] for item in records)
    snapshot['branch'] = categories(branch_samples)
    generation_samples = (item['generation'] for item in records)
    snapshot['generation'] = categories(generation_samples)
    cap_samples = (item['cap'] for item in records)
    snapshot['cap'] = magnitudes(cap_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=generation_switch_distribution)
    impact["prior_warnings"] = generation_switch_warnings(previous)
    impact["current_warnings"] = generation_switch_warnings(proposed)
    return impact


def generation_switch_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if not 0 <= entry['cap'] <= 100:
            signals.append('invalid_paging_cap')
        if not entry['generation'].startswith(entry['branch']+'-'):
            signals.append('generation_has_no_branch_prefix')
        if entry['branch'] == '*':
            signals.append('branch_scope_wildcard')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def generation_switch_filters(record, query):
    if 'branch' in query and record.get('branch') != query['branch']:
        return False
    if 'generation' in query and record.get('generation') != query['generation']:
        return False
    if 'cap_minimum' in query:
        threshold = query['cap_minimum']
        if 'cap' not in record or record['cap'] < threshold:
            return False
    if 'cap_maximum' in query:
        threshold = query['cap_maximum']
        if 'cap' not in record or record['cap'] > threshold:
            return False
    return True


def normalize_generation_switch_filters(options):
    filters = {}
    if 'branch' in options:
        filters['branch'] = Field('branch', 'text', True).parse(options['branch'])
    if 'generation' in options:
        filters['generation'] = Field('generation', 'text', True).parse(options['generation'])
    if 'cap_minimum' in options:
        filters['cap_minimum'] = Field('cap_minimum', 'integer', True).parse(options['cap_minimum'])
    if 'cap_maximum' in options:
        filters['cap_maximum'] = Field('cap_maximum', 'integer', True).parse(options['cap_maximum'])
    if 'cap_minimum' in filters and 'cap_maximum' in filters:
        if filters['cap_minimum'] > filters['cap_maximum']:
            raise ValueError('cap:invalid_range')
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'branch',
        'generation',
        'cap_minimum',
        'cap_maximum',
    })
    query = normalize_generation_switch_filters(options)
    matching = [record for record in rows if live(record, at) and generation_switch_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
