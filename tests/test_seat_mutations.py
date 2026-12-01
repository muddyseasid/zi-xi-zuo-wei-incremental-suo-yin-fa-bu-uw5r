from copy import deepcopy

from studybeam.seat_mutations.service import inspect, materialize, run
from studybeam.runtime import instant


ROWS = [{'id': 'late-old-name', 'seat': 'window-4', 'sequence': 4, 'event': 'rename', 'value': 'Old wing'},
 {'id': 'current-name',
  'seat': 'window-4',
  'sequence': 6,
  'event': 'rename',
  'value': 'Window study desk'},
 {'id': 'close-seven', 'seat': 'window-7', 'sequence': 3, 'event': 'close'}]
UPSTREAM = {'seat_feed': {'items': ['window-4', 'window-7'],
               'reasons': {},
               'entries': {'window-4': {'title': 'Window desk',
                                        'terms': ['desk', 'window'],
                                        'tags': ['power', 'window'],
                                        'sequence': 5,
                                        'branch': 'river'},
                           'window-7': {'title': 'Window carrel',
                                        'terms': ['carrel', 'window'],
                                        'tags': ['power', 'quiet'],
                                        'sequence': 2,
                                        'branch': 'river'}},
               'branch': 'river',
               'foreign': 1}}
QUERY = {'query': 'window', 'branch': 'river', 'services': ['power'], 'limit': 3, 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'items': ['window-4'], 'closed': ['window-7']}


def test_current_seat_mutations_decision_matches_reference():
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
    accepted, rejected = materialize([], [dict(ROWS[0], seat=None), *ROWS[1:]], allow_remove=False)
    assert {row['id'] for row in accepted} == {row['id'] for row in ROWS[1:]}
    assert len(rejected) == 1
    assert rejected[0]['row'] == 1
    assert rejected[0]['reason'].startswith('seat:')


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


def test_late_closure_cannot_override_newer_base():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    rows[1].update(sequence=3, event="close")
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["items"] == ["window-4"]
    assert decision["ignored"]["current-name"] == "already_applied"


def test_rename_records_former_name_with_superseded_sequence():
    decision = inspect(deepcopy(ROWS), QUERY, UPSTREAM, AT)['decision']
    entry = decision['entries']['window-4']
    assert entry['title'] == 'Window study desk'
    assert entry['former'] == {'Window desk': 6}
    assert 'Old wing' not in entry['former']


def test_rename_chain_keeps_each_superseded_title():
    rows = [{'id': 'first-rename', 'seat': 'window-4', 'sequence': 6, 'event': 'rename', 'value': 'Nook'},
            {'id': 'second-rename', 'seat': 'window-4', 'sequence': 7, 'event': 'rename', 'value': 'Pod'}]
    decision = inspect(rows, QUERY, UPSTREAM, AT)['decision']
    entry = decision['entries']['window-4']
    assert entry['title'] == 'Pod'
    assert entry['former'] == {'Window desk': 6, 'Nook': 7}


def test_reverting_to_original_title_drops_it_from_former_names():
    rows = [{'id': 'away-rename', 'seat': 'window-4', 'sequence': 6, 'event': 'rename', 'value': 'Nook'},
            {'id': 'back-rename', 'seat': 'window-4', 'sequence': 7, 'event': 'rename', 'value': 'Window desk'}]
    decision = inspect(rows, QUERY, UPSTREAM, AT)['decision']
    entry = decision['entries']['window-4']
    assert entry['title'] == 'Window desk'
    assert entry['former'] == {'Nook': 7}
