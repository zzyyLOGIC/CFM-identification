"""ID-only result-side comparisons keep the source and reject forged edits."""
from copy import deepcopy
import json

import pytest

from demo.backend.engine import Engine
from demo.backend.condition_comparisons import ConditionComparisonService, digest


def setup(tmp_path):
    engine = Engine(tmp_path, max_api_calls=0)
    service = ConditionComparisonService(engine)
    source = {'example_id': 'partial_mean_order', 'saved_index': 0}
    prepared = service.prepare('owner', {'source': source})
    target = prepared['targets'][0]
    return engine, service, source, prepared, target


def test_joint_withdrawal_keeps_original_and_uses_no_model(tmp_path):
    engine, service, source, prepared, target = setup(tmp_path)
    before = digest(engine.examples)
    payload = dict(id=prepared['id'], binding_digest=prepared['binding_digest'],
                   target_id=target['id'], changes=[{'id': o['id'], 'adopted': False}
                   for o in target['options']], confirmed=True)
    result = service.calculate('owner', payload)
    row = result['variants'][0]
    assert row['baseline_interval'] == ['1/5', '1']
    assert row['comparison_interval'] == ['-1', '1']
    assert row['independent_replay'] is True
    assert row['unchanged_target_and_information'] is True
    assert digest(engine.examples) == before
    assert engine.calls == 0
    assert len(service.calculate('owner', payload)['variants']) == 1
    # Reload comparison history with a new service, using the same baseline.
    again = ConditionComparisonService(engine).prepare('owner', {'source': source})
    assert again['variants'] == result['variants']


def test_forged_source_and_other_owner_are_rejected(tmp_path):
    _, service, source, prepared, target = setup(tmp_path)
    with pytest.raises(ValueError):
        service.prepare('owner', {'source': source, 'certificate': {}})
    with pytest.raises(ValueError):
        service.download('other', prepared['id'])
    with pytest.raises(ValueError):
        service.download('owner', '../original')
    with pytest.raises(ValueError):
        service.calculate('owner', dict(id=prepared['id'], binding_digest=prepared['binding_digest'],
            target_id=target['id'], changes=[{'id': 'not-an-original-condition', 'adopted': False}], confirmed=True))


def test_original_change_and_missing_decision_block_comparison(tmp_path):
    engine, service, source, prepared, target = setup(tmp_path)
    payload = dict(id=prepared['id'], binding_digest=prepared['binding_digest'],
                   target_id=target['id'], changes=[{'id': target['options'][0]['id'], 'adopted': False}], confirmed=False)
    with pytest.raises(ValueError):
        service.calculate('owner', payload)
    example = next(e for e in engine.examples if e['id'] == source['example_id'])
    example['case']['business_question'] += ' changed target'
    payload['confirmed'] = True
    with pytest.raises(ValueError):
        service.calculate('owner', payload)
    assert engine.calls == 0
