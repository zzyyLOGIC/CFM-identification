"""A scoped omission may locate one blank. It does not settle the premise."""
import json
from copy import deepcopy

import pytest

from cfm_id.local_bundle_entry import condition_scope
from cfm_id_llm import local_bundle_reading as reader, source_field_repair as repair
from demo.tests.test_local_bundle_entry import fixture


@pytest.mark.parametrize('key', ['status', 'code', 'record_scope'])
def test_condition_patch_never_peels_a_guard_on_the_requested_field(tmp_path, key):
    case, _, _, _ = fixture(tmp_path)
    schema = json.loads(reader.request(case)['user_prompt'])['output_schema']
    with pytest.raises(KeyError):
        repair._schema(schema, ['conditions', '0', key])
    schema['$defs']['ScopedCondition']['allOf'].append({'$ref':'#/$defs/Other'})
    with pytest.raises(KeyError):
        repair._schema(schema, ['conditions', '0', 'all_assignments'])


def pending(tmp_path, code):
    case, _, table, source = fixture(tmp_path)
    source['conditions'] = [row for row in source['conditions'] if row['code'] != code]
    evidence = source['study']['evidence']
    row = dict(code=code, status='ADOPTED', statement='Check the stated scope.',
               covered_nodes=list(table.nodes), all_assignments=None, evidence=evidence)
    source['conditions'].append(row)
    gap = dict(cause='READING_OMISSION', field='targets.0.conditions.'+code,
               evidence=deepcopy(evidence), reason='This record needs a scope check.')
    return case,source,gap


@pytest.mark.parametrize('code',['randomization','first_stage_exclusion','single_period_response'])
@pytest.mark.parametrize('scope,state',[(False,'UNSUPPORTED'),(None,'NEEDS_INPUT'),(True,'READY')])
def test_repair_scope_is_local_and_does_not_choose_its_value(tmp_path, code, scope, state):
    case,source,gap=pending(tmp_path,code)
    plan=repair.gap_request(case,reader,source,[gap])
    path=f"conditions.{len(source['conditions'])-1}.all_assignments"
    assert plan['paths']==[path]
    props=json.loads(plan['request']['user_prompt'])['output_schema']['properties']['updates']['properties']
    assert list(props)==[path] and 'single_period_response' in props[path]['description']
    change=dict(binding=plan['binding'],updates={path:scope})
    revised=repair.apply(plan,change)
    expected=deepcopy(source)
    expected['conditions'][-1]['all_assignments']=scope
    assert revised==expected and source['conditions'][-1]['all_assignments'] is None
    reading=reader.inspect(case,revised)
    row=reading['conditions'][-1]
    assert condition_scope([row],set(row['covered_nodes']),code=code)[0]==state
    change['updates']['conditions']=[]
    with pytest.raises(ValueError,match='FIELD_REPAIR_PATHS_CHANGED'):
        repair.apply(plan,change)


@pytest.mark.parametrize('fault', ['declined','unknown','duplicate','partial','wrong_source',
                                    'already_limited','resolved','out_of_range','user_gap'])
def test_ambiguous_scope_does_not_authorize_a_single_field_change(tmp_path, fault):
    case,s,gap=pending(tmp_path,'single_period_response')
    row=s['conditions'][-1]
    if fault=='declined':row['status']='NOT_ADOPTED'
    if fault=='unknown':row['status']='UNKNOWN'
    if fault=='duplicate':s['conditions'].append(deepcopy(row))
    if fault=='partial':row['covered_nodes']=row['covered_nodes'][:1]
    if fault=='wrong_source':gap['evidence']=[{'source_id':'question'}]
    if fault=='already_limited':row['all_assignments']=False
    if fault=='resolved':row['all_assignments']=True
    if fault=='out_of_range':gap['field']='targets.99.conditions.single_period_response'
    if fault=='user_gap':gap['cause']='MISSING_IN_SOURCE'
    assert repair.gap_request(case,reader,s,[gap]) is None
