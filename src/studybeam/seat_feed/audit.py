from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def seat_feed_distribution(records):
    snapshot = {}
    branch_samples = (item['branch'] for item in records)
    snapshot['branch'] = categories(branch_samples)
    title_samples = (item['title'] for item in records)
    snapshot['title'] = categories(title_samples)
    tags_samples = (item['tags'] for item in records)
    snapshot['tags'] = categories(term for terms in tags_samples for term in terms)
    sequence_samples = (item['sequence'] for item in records)
    snapshot['sequence'] = magnitudes(sequence_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=seat_feed_distribution)
    impact["prior_warnings"] = seat_feed_warnings(previous)
    impact["current_warnings"] = seat_feed_warnings(proposed)
    return impact


def seat_feed_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['sequence'] < 0:
            signals.append('initial_sequence_negative')
        if not entry['tags']:
            signals.append('no_facilities_entered')
        if len(entry['title']) < 4 or entry['title'].casefold() in {'none','unknown'}:
            signals.append('title_looks_like_a_placeholder')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def seat_feed_filters(record, query):
    if 'branch' in query and record.get('branch') != query['branch']:
        return False
    if 'title' in query and record.get('title') != query['title']:
        return False
    if 'tags_has' in query and query['tags_has'] not in record.get('tags', ()):
        return False
    if 'sequence_minimum' in query:
        threshold = query['sequence_minimum']
        if 'sequence' not in record or record['sequence'] < threshold:
            return False
    if 'sequence_maximum' in query:
        threshold = query['sequence_maximum']
        if 'sequence' not in record or record['sequence'] > threshold:
            return False
    return True


def normalize_seat_feed_filters(options):
    filters = {}
    if 'branch' in options:
        filters['branch'] = Field('branch', 'text', True).parse(options['branch'])
    if 'title' in options:
        filters['title'] = Field('title', 'text', True).parse(options['title'])
    if 'tags_has' in options:
        filters['tags_has'] = Field('tags_has', 'text', True).parse(options['tags_has'])
    if 'sequence_minimum' in options:
        filters['sequence_minimum'] = Field('sequence_minimum', 'integer', True).parse(options['sequence_minimum'])
    if 'sequence_maximum' in options:
        filters['sequence_maximum'] = Field('sequence_maximum', 'integer', True).parse(options['sequence_maximum'])
    if 'sequence_minimum' in filters and 'sequence_maximum' in filters:
        if filters['sequence_minimum'] > filters['sequence_maximum']:
            raise ValueError('sequence:invalid_range')
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'branch',
        'title',
        'tags_has',
        'sequence_minimum',
        'sequence_maximum',
    })
    query = normalize_seat_feed_filters(options)
    matching = [record for record in rows if live(record, at) and seat_feed_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
