from ..semantics import categories, magnitudes, page_records, toggles, update_impact, use_filters
from .contracts import Field, live


def seat_mutations_distribution(records):
    snapshot = {}
    seat_samples = (item['seat'] for item in records)
    snapshot['seat'] = categories(seat_samples)
    sequence_samples = (item['sequence'] for item in records)
    snapshot['sequence'] = magnitudes(sequence_samples)
    event_samples = (item['event'] for item in records)
    snapshot['event'] = categories(event_samples)
    value_samples = (item['value'] for item in records if 'value' in item)
    snapshot['value'] = categories(value_samples)
    return snapshot


def review(previous, proposed):
    impact = update_impact(previous, proposed, metrics=seat_mutations_distribution)
    impact["prior_warnings"] = seat_mutations_warnings(previous)
    impact["current_warnings"] = seat_mutations_warnings(proposed)
    return impact


def seat_mutations_warnings(entries):
    warnings = []
    for entry in entries:
        signals = []
        if entry['event'] == 'rename' and not any(character.isalnum() for character in entry.get('value','')):
            signals.append('rename_without_searchable_title')
        if entry['event'] not in {'open','close','rename'}:
            signals.append('unknown_seat_event')
        if entry['sequence'] <= 0:
            signals.append('nonpositive_mutation_sequence')
        if signals:
            warnings.append({'id': entry['id'], 'conditions': signals})
    return warnings


def seat_mutations_filters(record, query):
    if 'seat' in query and record.get('seat') != query['seat']:
        return False
    if 'sequence_minimum' in query:
        threshold = query['sequence_minimum']
        if 'sequence' not in record or record['sequence'] < threshold:
            return False
    if 'sequence_maximum' in query:
        threshold = query['sequence_maximum']
        if 'sequence' not in record or record['sequence'] > threshold:
            return False
    if 'event' in query and record.get('event') != query['event']:
        return False
    if 'value' in query and record.get('value') != query['value']:
        return False
    return True


def normalize_seat_mutations_filters(options):
    filters = {}
    if 'seat' in options:
        filters['seat'] = Field('seat', 'text', True).parse(options['seat'])
    if 'sequence_minimum' in options:
        filters['sequence_minimum'] = Field('sequence_minimum', 'integer', True).parse(options['sequence_minimum'])
    if 'sequence_maximum' in options:
        filters['sequence_maximum'] = Field('sequence_maximum', 'integer', True).parse(options['sequence_maximum'])
    if 'sequence_minimum' in filters and 'sequence_maximum' in filters:
        if filters['sequence_minimum'] > filters['sequence_maximum']:
            raise ValueError('sequence:invalid_range')
    if 'event' in options:
        filters['event'] = Field('event', 'text', True).parse(options['event'])
    if 'value' in options:
        filters['value'] = Field('value', 'text', True).parse(options['value'])
    return filters


def browse(rows, options, at):
    offset, limit, after_id = use_filters(options, {
        'seat',
        'sequence_minimum',
        'sequence_maximum',
        'event',
        'value',
    })
    query = normalize_seat_mutations_filters(options)
    matching = [record for record in rows if live(record, at) and seat_mutations_filters(record, query)]
    return page_records(matching, offset, limit, after_id)
