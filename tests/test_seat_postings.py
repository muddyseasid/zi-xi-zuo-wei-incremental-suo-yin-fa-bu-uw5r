from copy import deepcopy

from studybeam.seat_postings.service import inspect, materialize, run
from studybeam.runtime import instant


ROWS = [{'id': 'window', 'term': 'window', 'weight': 3}, {'id': 'study', 'term': 'study', 'weight': 2}]
UPSTREAM = {'branch_projection': {'items': ['window-4'],
                       'reasons': {'window-7': 'seat_closed'},
                       'entries': {'window-4': {'title': 'Window study desk',
                                                'terms': ['desk', 'study', 'window'],
                                                'tags': ['power', 'window'],
                                                'sequence': 6,
                                                'branch': 'river',
                                                'closed': False,
                                                'facilities': ['power']}},
                       'branch': 'river'}}
QUERY = {'query': 'window', 'branch': 'river', 'services': ['power'], 'limit': 3, 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'items': ['window-4'], 'matches': {'window-4': ['window']}}


def test_current_seat_postings_decision_matches_reference():
    receipt = inspect(deepcopy(ROWS), QUERY, UPSTREAM, AT)
    assert receipt['evaluated'] == len(ROWS)
    assert receipt['rejected'] == []
    for key, value in EXPECTED.items():
        assert receipt['decision'][key] == value


def test_duplicate_identifiers_leave_previous_revision_intact():
    accepted, rejected = materialize(ROWS, [ROWS[0], dict(ROWS[0], operation='remove')], allow_remove=True)
    assert sorted(row['id'] for row in accepted) == sorted(row['id'] for row in ROWS)
    assert [item['reason'] for item in rejected] == ['ambiguous_identifier', 'ambiguous_identifier']


def test_invalid_supplier_value_is_quarantined_at_its_row():
    accepted, rejected = materialize([], [dict(ROWS[0], term=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('term:')


def test_temporal_window_is_half_open():
    effective, _ = materialize([], [dict(row, ends=QUERY['at']) for row in ROWS], allow_remove=False)
    assert len(effective) == len(ROWS)
    assert run(effective, QUERY, UPSTREAM, AT) == run([], QUERY, UPSTREAM, AT)


def test_delta_withdrawal_removes_only_its_object():
    baseline, _ = materialize([], ROWS, allow_remove=False)
    removed = ROWS[0]['id']
    accepted, rejected = materialize(baseline, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert [row['id'] for row in accepted] == sorted(row['id'] for row in baseline if row['id'] != removed)
    unchanged, duplicate = materialize(accepted, [{'id': removed, 'operation': 'remove'}], allow_remove=True)
    assert rejected == []
    assert duplicate[0]['reason'] == 'unknown_withdrawal'
    assert unchanged == accepted


def test_superseded_name_is_absent_from_postings():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    request["query"] = "old wing"
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["items"] == []
    assert decision["count"] == 0


def with_entry(upstream, key, title, terms, former=None):
    entry = {'title': title, 'terms': terms, 'tags': ['power'], 'sequence': 8,
             'branch': 'river', 'closed': False, 'facilities': ['power']}
    if former:
        entry['former'] = former
    upstream['branch_projection']['entries'][key] = entry
    upstream['branch_projection']['items'] = sorted(upstream['branch_projection']['entries'])
    return upstream


def test_former_name_hit_ranks_after_current_name_hit():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    with_entry(upstream, 'window-9', 'River pod', ['pod', 'river'], former={'Window nook': 8})
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['items'] == ['window-4', 'window-9']
    assert decision['matches'] == {'window-4': ['window'], 'window-9': []}
    assert decision['former'] == {'window-9': ['window']}
    assert decision['count'] == 2
    repeat = inspect(rows, request, upstream, AT)['decision']
    assert repeat['items'] == decision['items']


def test_seat_matching_current_and_former_name_appears_once():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    upstream['branch_projection']['entries']['window-4']['former'] = {'Study alcove': 6}
    request['query'] = 'window study'
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['items'] == ['window-4']
    assert decision['former'] == {}


def test_conflicting_former_names_are_attributed_to_the_latest_holder():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    with_entry(upstream, 'oak-1', 'Birch desk', ['birch', 'desk'], former={'Oak Desk': 4})
    with_entry(upstream, 'oak-2', 'Maple desk', ['maple', 'desk'], former={'Oak Desk': 9})
    request['query'] = 'oak'
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['items'] == ['oak-2']
    assert decision['aliases']['recognized'] == {'oak desk': 'oak-2'}
    assert decision['aliases']['contested'] == {'oak desk': {'recognized': 'oak-2',
                                                             'superseded': ['oak-1']}}
    repeat = inspect(rows, request, upstream, AT)['decision']
    assert repeat['items'] == decision['items']


def test_contested_alias_tie_breaks_by_seat_identifier():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    with_entry(upstream, 'oak-2', 'Maple desk', ['maple', 'desk'], former={'Oak Desk': 9})
    with_entry(upstream, 'oak-1', 'Birch desk', ['birch', 'desk'], former={'Oak Desk': 9})
    request['query'] = 'oak'
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['items'] == ['oak-1']
    assert decision['aliases']['contested'] == {'oak desk': {'recognized': 'oak-1',
                                                             'superseded': ['oak-2']}}
