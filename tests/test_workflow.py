import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from studybeam.runtime import Conflict, digest
from studybeam.workflow import CHANNELS, demonstration, fixture, open_store


def test_publication_propagates_and_rollback_recovers_after_reopen(tmp_path):
    data = fixture()
    database = tmp_path / 'service.sqlite'
    store = open_store(database)
    case = data['change']
    before = store.decide(data['request'])
    channel = case['channel']
    store.publish(channel, case['publication'])
    restarted = open_store(database)
    after = restarted.decide(dict(data['request'], at=case['after']))
    assert before['result'] != after['result']
    assert restarted.decide(data['request'])['result'] == before['result']
    starting = next(index for index, row in enumerate(before['trace']) if row['channel'] == channel)
    affected = list(zip(before['trace'][starting:], after['trace'][starting:]))
    assert len(affected) >= 3
    assert all(a['fingerprint'] != b['fingerprint'] for a, b in affected)
    for index in range(len(after['trace']) - 1):
        upstream, downstream = after['trace'][index:index + 2]
        assert downstream['depends_on'][upstream['channel']] == upstream['fingerprint']
    restarted.rollback(channel, case['rollback'])
    last = open_store(database).decide(dict(data['request'], at=case['restored']))
    assert last['result'] == before['result']
    assert open_store(database).receipt(before['receipt']) == before
    assert last['trace'][starting]['activation'] != before['trace'][starting]['activation']


def test_replayed_publication_is_idempotent_and_regression_is_refused(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    envelope = case['publication']
    original = store.publish(channel, envelope)
    repeated = store.publish(channel, envelope)
    assert repeated == original
    with pytest.raises(Conflict):
        store.publish(channel, dict(envelope, revision='another-revision'))
    assert [row['revision'] for row in store.history(channel)] == [envelope['revision'], 'baseline']


def test_unreviewed_partial_revision_is_atomic(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    original = store.history(channel)
    envelope = dict(case['publication'], rows=[{}, *case['publication']['rows']], accept_partial=False)
    with pytest.raises(ValueError, match='rejected rows'):
        store.publish(channel, envelope)
    assert store.history(channel) == original


def test_demo_reports_actual_quarantine_and_changed_decision():
    report = demonstration()
    assert report['baseline']['result'] == report['restored']['result']
    assert report['baseline']['result'] != report['changed']['result']
    assert len(report['degraded']['quarantined']) >= 3
    assert report['degraded']['result'] != report['baseline']['result']
    assert digest(report['baseline']['result']) == digest(report['restored']['result'])


def test_cli_round_trip_persists_business_receipt(tmp_path):
    prefix = [sys.executable, '-m', 'studybeam.cli', '--db', str(tmp_path / 'state.db'), '--brief']
    environment = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
    served = subprocess.run([*prefix, 'find-seat'], check=True, text=True, capture_output=True, env=environment)
    output = json.loads(served.stdout)
    assert output['status'] == 'served'
    assert [step['channel'] for step in output['trace']] == list(CHANNELS)
    response = subprocess.run([*prefix, 'receipt', output['receipt']], check=True, text=True, capture_output=True, env=environment)
    assert json.loads(response.stdout) == output


def test_publication_review_reports_the_change_without_moving_the_head(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    case = fixture()['change']
    channel = case['channel']
    original = store.history(channel)
    plan = store.review(channel, case['publication'])
    assert plan['publishable']
    assert plan['impact']['inserted'] or plan['impact']['updated'] or plan['impact']['withdrawn']
    assert plan['impact']['old_profile'] != plan['impact']['new_profile']
    assert store.history(channel) == original
    malformed = store.review(channel, dict(case['publication'], rows=[{}]))
    assert malformed['publishable'] is False
    assert malformed['rejected'] == [{'row': 1, 'id': None, 'reason': 'missing_identifier'}]


def test_browse_pages_only_the_current_published_records(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()
    channel = data['change']['channel']
    when = data['request']['at']
    full = store.browse(channel, {'at': when})
    first = store.browse(channel, {'at': when, 'limit': 1})
    assert first['version'] == 'baseline'
    assert first['next_after_id'] == first['records'][0]['id']
    rest = store.browse(channel, {'at': when, 'after_id': first['next_after_id']})
    assert first['records'] + rest['records'] == full['records']
    store.publish(channel, data['change']['publication'])
    assert store.browse(channel, {'at': when}) == full
    assert store.browse(channel, {'at': data['change']['after']})['version'] != full['version']
    with pytest.raises(ValueError, match='unrecognized filters'):
        store.browse(channel, {'at': when, 'unknown_column': 1})


def test_concurrent_writers_publish_only_one_head(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()['change']
    barrier = Barrier(2)

    def publish(revision):
        barrier.wait(timeout=5)
        try:
            return store.publish(data['channel'], dict(data['publication'], revision=revision))['revision']
        except Conflict:
            return 'conflict'

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(publish, ('candidate-a', 'candidate-b')))
    assert results.count('conflict') == 1
    assert len(store.history(data['channel'])) == 2


def rename_to_pod(revision='rename-pod', effective='2026-12-01T09:00:00Z', expected='baseline'):
    return {'revision': revision, 'effective': effective, 'expected': expected, 'mode': 'delta',
            'rows': [{'id': 'rename-pod', 'seat': 'window-4', 'sequence': 7,
                      'event': 'rename', 'value': 'River pod'}]}


def test_renamed_seat_stays_findable_by_former_name_until_closed(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()
    store.publish('seat_mutations', rename_to_pod())
    query = dict(data['request'], query='window', at='2026-12-01T09:30:00Z')
    found = store.decide(query)
    assert found['result']['items'] == ['window-4']
    seat = found['result']['seats'][0]
    assert seat['matched'] == []
    assert seat['matched_former'] == ['window']
    assert found['result']['aliases']['recognized']['window study desk'] == 'window-4'
    repeat = store.decide(query)
    assert repeat['result']['items'] == found['result']['items']
    store.publish('seat_mutations', {'revision': 'close-pod', 'effective': '2026-12-01T10:00:00Z',
                                     'expected': 'rename-pod', 'mode': 'delta',
                                     'rows': [{'id': 'close-pod', 'seat': 'window-4', 'sequence': 8,
                                               'event': 'close'}]})
    closed = store.decide(dict(query, at='2026-12-01T10:30:00Z'))
    assert closed['result']['items'] == []
    assert closed['result']['reasons']['window-4'] == 'seat_closed'


def test_unqualified_seat_cannot_return_via_former_name(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()
    store.publish('seat_mutations', rename_to_pod())
    query = dict(data['request'], query='window', services=['scanner'], at='2026-12-01T09:30:00Z')
    result = store.decide(query)
    assert result['result']['items'] == []
    assert result['result']['reasons']['window-4'] == 'missing_facility'


def test_former_names_do_not_match_across_branches(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    store.publish('seat_mutations', {'revision': 'meadow-rename', 'effective': '2026-12-01T09:00:00Z',
                                     'expected': 'baseline', 'mode': 'delta',
                                     'rows': [{'id': 'meadow-rename', 'seat': 'meadow-8', 'sequence': 10,
                                               'event': 'rename', 'value': 'Meadow pod'}]})
    store.publish('opening_gate', {'revision': 'meadow-gate', 'effective': '2026-12-01T09:00:00Z',
                                   'expected': 'baseline', 'mode': 'delta',
                                   'rows': [{'id': 'meadow-branch', 'target': 'meadow',
                                             'kind': 'branch', 'closed': False}]})
    store.publish('branch_projection', {'revision': 'meadow-facility', 'effective': '2026-12-01T09:00:00Z',
                                        'expected': 'baseline', 'mode': 'delta',
                                        'rows': [{'id': 'meadow-power', 'branch': 'meadow', 'tag': 'power',
                                                  'in_service': True, 'normalized': 'power'}]})
    at = '2026-12-01T09:30:00Z'
    river = store.decide({'query': 'window table', 'branch': 'river', 'services': [], 'limit': 5, 'at': at})
    meadow = store.decide({'query': 'window table', 'branch': 'meadow', 'services': [], 'limit': 5, 'at': at})
    assert 'meadow-8' not in river['result']['items']
    assert meadow['result']['items'] == ['meadow-8']
    assert meadow['result']['aliases']['recognized'] == {'window table': 'meadow-8'}


def test_contested_former_name_is_attributed_to_a_single_seat(tmp_path):
    store = open_store(tmp_path / 'service.sqlite')
    data = fixture()
    store.publish('seat_mutations', {
        'revision': 'oak-era', 'effective': '2026-12-01T09:00:00Z', 'expected': 'baseline',
        'mode': 'delta',
        'rows': [
            {'id': 'reopen-seven', 'seat': 'window-7', 'sequence': 4, 'event': 'open'},
            {'id': 'oak-seven', 'seat': 'window-7', 'sequence': 5, 'event': 'rename', 'value': 'Oak desk'},
            {'id': 'pod-seven', 'seat': 'window-7', 'sequence': 6, 'event': 'rename', 'value': 'Pod seven'},
            {'id': 'oak-four', 'seat': 'window-4', 'sequence': 7, 'event': 'rename', 'value': 'Oak desk'},
            {'id': 'pod-four', 'seat': 'window-4', 'sequence': 8, 'event': 'rename', 'value': 'Pod four'},
        ]})
    query = dict(data['request'], query='oak', at='2026-12-01T09:30:00Z')
    result = store.decide(query)
    assert result['result']['items'] == ['window-4']
    aliases = result['result']['aliases']
    assert aliases['recognized']['oak desk'] == 'window-4'
    assert aliases['contested'] == {'oak desk': {'recognized': 'window-4', 'superseded': ['window-7']}}
    repeat = store.decide(query)
    assert repeat['result']['items'] == result['result']['items']
