from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def seat_postings_distribution(records):
    snapshot = {}
    term_samples = (item['term'] for item in records)
    snapshot['term'] = categories(term_samples)
    weight_samples = (item['weight'] for item in records)
    snapshot['weight'] = magnitudes(weight_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=seat_postings_distribution)
    impact["prior_warnings"] = seat_postings_warnings(previous)
    impact["current_warnings"] = seat_postings_warnings(proposed)
    return impact


def seat_postings_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['weight'] <= 0:
            signals.append('nonpositive_retrieval_weight')
        if len(entry['term'].split()) > 1:
            signals.append('posting_key_is_a_phrase')
        if entry['weight'] > 50:
            signals.append('unbounded_posting_weight')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def seat_postings_filters(record, query):
    if 'term' in query and record.get('term') != query['term']:
        return False
    if 'weight_minimum' in query:
        threshold = query['weight_minimum']
        if 'weight' not in record or record['weight'] < threshold:
            return False
    if 'weight_maximum' in query:
        threshold = query['weight_maximum']
        if 'weight' not in record or record['weight'] > threshold:
            return False
    return True


def normalize_seat_postings_filters(options):
    filters = {}
    if 'term' in options:
        filters['term'] = Field('term', 'text', True).parse(options['term'])
    if 'weight_minimum' in options:
        filters['weight_minimum'] = Field('weight_minimum', 'decimal', True).parse(options['weight_minimum'])
    if 'weight_maximum' in options:
        filters['weight_maximum'] = Field('weight_maximum', 'decimal', True).parse(options['weight_maximum'])
    if 'weight_minimum' in filters and 'weight_maximum' in filters:
        if filters['weight_minimum'] > filters['weight_maximum']:
            raise ValueError('weight:invalid_range')
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'term',
        'weight_minimum',
        'weight_maximum',
    })
    query = normalize_seat_postings_filters(options)
    matching = [record for record in rows if live(record, at) and seat_postings_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
