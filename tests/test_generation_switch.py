from copy import deepcopy

from studybeam.generation_switch.service import inspect, materialize, run
from studybeam.runtime import instant


ROWS = [{'id': 'river-public', 'branch': 'river', 'generation': 'river-autumn', 'cap': 5},
 {'id': 'meadow-public', 'branch': 'meadow', 'generation': 'meadow-autumn', 'cap': 4}]
UPSTREAM = {'opening_gate': {'items': ['window-4'],
                  'reasons': {'window-7': 'seat_closed'},
                  'entries': {'window-4': {'title': 'Window study desk',
                                           'terms': ['desk', 'study', 'window'],
                                           'tags': ['power', 'window'],
                                           'sequence': 6,
                                           'branch': 'river',
                                           'closed': False,
                                           'facilities': ['power']}},
                  'branch': 'river',
                  'matches': {'window-4': ['window']}}}
QUERY = {'query': 'window', 'branch': 'river', 'services': ['power'], 'limit': 3, 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'items': ['window-4'], 'generation': 'river-autumn'}


def test_current_generation_switch_decision_matches_reference():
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
    accepted, rejected = materialize([], [dict(ROWS[0], branch=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('branch:')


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


def test_zero_public_capacity_returns_an_empty_generation():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    rows[0]["cap"] = 0
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["items"] == []
    assert decision["generation"] == "river-autumn"


def test_former_name_match_is_reported_on_the_issued_seat():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    gate = upstream['opening_gate']
    gate['matches'] = {'window-4': []}
    gate['former'] = {'window-4': ['window']}
    gate['aliases'] = {'recognized': {'window desk': 'window-4'}, 'contested': {}}
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision['seats'][0]['matched'] == []
    assert decision['seats'][0]['matched_former'] == ['window']
    assert decision['aliases'] == gate['aliases']
