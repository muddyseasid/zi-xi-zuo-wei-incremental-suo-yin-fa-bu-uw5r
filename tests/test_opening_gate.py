from copy import deepcopy

from studybeam.opening_gate.service import inspect, materialize, run
from studybeam.runtime import instant


ROWS = [{'id': 'river-branch', 'target': 'river', 'kind': 'branch', 'closed': False},
 {'id': 'seven-policy', 'target': 'window-7', 'kind': 'seat', 'closed': True}]
UPSTREAM = {'seat_postings': {'items': ['window-4'],
                   'reasons': {'window-7': 'seat_closed'},
                   'matches': {'window-4': ['window']},
                   'count': 1,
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
EXPECTED = {'items': ['window-4']}


def test_current_opening_gate_decision_matches_reference():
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
    accepted, rejected = materialize([], [dict(ROWS[0], target=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('target:')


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


def test_branch_closure_wins_over_available_index_entry():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    rows[0]["closed"] = True
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["items"] == []
    assert decision["reasons"]["window-4"] == "branch_closed"


def test_former_name_hit_is_gated_like_any_other_item():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    index = upstream['seat_postings']
    index['entries']['window-9'] = {'title': 'River pod', 'terms': ['pod', 'river'],
                                    'tags': ['power'], 'sequence': 8, 'branch': 'river',
                                    'closed': False, 'facilities': ['power'],
                                    'former': {'Window nook': 8}}
    index['items'] = ['window-4', 'window-9']
    index['matches']['window-9'] = []
    index['former'] = {'window-9': ['window']}
    index['aliases'] = {'recognized': {'window nook': 'window-9'}, 'contested': {}}
    rows.append({'id': 'nine-policy', 'target': 'window-9', 'kind': 'seat', 'closed': True})
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['items'] == ['window-4']
    assert decision['reasons']['window-9'] == 'booking_paused'
    assert decision['former'] == {}
    assert decision['aliases'] == index['aliases']
