from copy import deepcopy

from studybeam.seat_feed.service import inspect, materialize, run
from studybeam.runtime import instant


ROWS = [{'id': 'window-4',
  'branch': 'river',
  'title': 'Window desk',
  'tags': ['power', 'window'],
  'sequence': 5},
 {'id': 'window-7',
  'branch': 'river',
  'title': 'Window carrel',
  'tags': ['power', 'quiet'],
  'sequence': 2},
 {'id': 'meadow-8', 'branch': 'meadow', 'title': 'Window table', 'tags': ['power'], 'sequence': 9}]
UPSTREAM = {}
QUERY = {'query': 'window', 'branch': 'river', 'services': ['power'], 'limit': 3, 'at': '2026-12-01T08:00:00Z'}
AT = instant(QUERY['at'])
EXPECTED = {'items': ['window-4', 'window-7']}


def test_current_seat_feed_decision_matches_reference():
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


def test_branch_namespace_excludes_other_window_seats():
    rows, request, upstream = deepcopy((ROWS, QUERY, UPSTREAM))
    request["branch"] = "meadow"
    decision = inspect(rows, request, upstream, AT)['decision']
    assert decision["items"] == ["meadow-8"]
    assert decision["entries"]["meadow-8"]["sequence"] == 9
