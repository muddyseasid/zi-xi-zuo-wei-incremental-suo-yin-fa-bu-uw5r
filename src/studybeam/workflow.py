from collections.abc import Mapping
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .runtime import Registry
from .seat_feed import service as seat_feed
from .seat_mutations import service as seat_mutations
from .branch_projection import service as branch_projection
from .seat_postings import service as seat_postings
from .opening_gate import service as opening_gate
from .generation_switch import service as generation_switch

TITLE = '自习座位增量索引发布'
CHANNELS = {
    'seat_feed': seat_feed,
    'seat_mutations': seat_mutations,
    'branch_projection': branch_projection,
    'seat_postings': seat_postings,
    'opening_gate': opening_gate,
    'generation_switch': generation_switch,
}
SAMPLE = Path(__file__).resolve().parents[2] / 'sample_data' / 'operations.json'


def fixture():
    source = Path(os.environ.get('SERVICE_FIXTURE', SAMPLE))
    return json.loads(source.read_text(encoding='utf-8'))


def open_store(path=None):
    target = path or os.environ.get('SERVICE_DB', 'var/state.sqlite3')
    store = Registry(target, CHANNELS)
    store.provision(fixture())
    return store


def summarize(result):
    if result['status'] != 'served':
        return result
    return {'receipt': result.get('receipt'), 'result': result['result'],
            'versions': {stage['channel']: stage['revision'] for stage in result['trace']},
            'quarantined': {stage['channel']: stage['quarantined'] for stage in result['trace'] if stage['quarantined']}}


def demonstration():
    sample = fixture()
    with TemporaryDirectory(prefix='service-demo-') as directory:
        database = Path(directory) / 'decisions.sqlite'
        store = open_store(database)
        change = sample['change']
        channel = change['channel']
        baseline = store.decide(sample['request'])
        update = store.publish(channel, change['publication'])
        changed = open_store(database).decide(dict(sample['request'], at=change['after']))
        reversal = store.rollback(channel, change['rollback'])
        restored = open_store(database).decide(dict(sample['request'], at=change['restored']))
        dirty_request = sample['degraded']
        if not isinstance(dirty_request, Mapping):
            raise ValueError('degraded fixture must be a request object')
        degraded = store.decide(dirty_request)
        return {'service': TITLE, 'baseline': summarize(baseline), 'publication': update,
                'changed': summarize(changed), 'rollback': reversal,
                'restored': summarize(restored), 'degraded': summarize(degraded)}
