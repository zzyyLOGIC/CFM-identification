"""Only existing contract fixtures, with mutations at the reader/audit boundary."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, local_bundle_entry as entry
from cfm_id_llm import (local_bundle_reading as reader, local_mean_scope as means,
                        source_coverage as coverage, source_role_repair as roles)
from cfm_id_llm.compact_study import digest
from demo.tests.test_local_bundle_entry import fixture
from demo.tests.test_network_clarification import audit
from demo.tests.test_source_conflict_boundaries import finding, source


def inputs(tmp_path, sample=False, *, design=True):
    case, draft, table, raw = fixture(tmp_path)
    row = raw['information'][0]
    doc = next(d for d in case['sources'] if d['source_id']=='info')
    if sample:
        doc['text'] = 'Every round contains every assignment and all outcomes for the same round.'
        row['value'].update(operator='FINITE_SAMPLE', availability='FINITE_SAMPLE',
            observation=dict(complete_assignment_recorded=True, outcomes_with_assignment=None,
                             complete_outcome_recording=True, treatment_matches_definition=True))
        facts = dict(outcomes_with_assignment=dict(value=True, source_id='info#L1'))
    else:
        doc['text'] = 'All attainable own and exposure means for each listed unit.'
        row['value'].update(operator='NODE_ARM_MEANS')
        facts = {means.KEY: 'info#L1'}
    if not design:
        raw['design']=dict(value=None, evidence=[])
    row['evidence'] = [dict(source_id='info#L1')]
    s = reader.inspect_current(case, raw)
    a = audit(case, s)
    if not sample:
        a['information_scopes'][0].update(statistic='MEANS', treatments='OWN_AND_EXPOSURE')
    finding(a,'information.0')['verdict']='READING_ERROR'
    a[coverage.KEY]={'information.0':facts}
    return case, dict(draft=draft, draft_sha256=digest(draft), input_sha256=digest(case),
                      checks=[], network_manifest=table.manifest()), s, a


@pytest.mark.parametrize('sample', [True,False])
@pytest.mark.parametrize('decision', ['match','disputed','no_source'])
def test_local_source_proposal_needs_independent_reaudit(tmp_path,sample,decision):
    case, report, s, a = inputs(tmp_path, sample)
    original=deepcopy(s)
    first=reader.check_audit_current(case,s,a)
    proposed=coverage.plan(case,reader,s,first)
    updated=proposed['candidate']
    assert updated['conditions']==s['conditions'] and s==original
    assert {k for k in s if s[k]!=updated[k]}=={'information'}
    new=updated['information'][0]['value']
    if sample:
        assert new['observation']['outcomes_with_assignment'] is True
        assert new['availability']=='FINITE_SAMPLE' and not new['arm_cells']
    else:
        assert new[means.KEY]=='info#L1' and new['arm_cells']
    second=audit(case,updated)
    if not sample:
        second['information_scopes'][0].update(statistic='MEANS', treatments='OWN_AND_EXPOSURE')
        second[means.REVIEW]={'information.0':'ALL_ATTAINABLE'}
    if decision=='disputed':
        finding(second,'information.0')['verdict']='READING_ERROR'
    if decision=='no_source':
        finding(second,'information.0')['evidence']=[]
    seen=[]
    def call(req,stage):
        seen.append(stage)
        if stage=='joint_source_read':
            return deepcopy(s)
        if stage=='joint_source_audit':
            assert coverage.KEY in json.loads(req['user_prompt'])['output_schema']['required']
            return deepcopy(a)
        if stage in ('joint_source_audit_retry1','joint_audit_format_retry_retry1'):
            assert json.loads(req['user_prompt'])['input_binding']==reader.binding(case,updated)
            return deepcopy(second)
        raise AssertionError(stage)
    result=entry.prepare(case,report,call)
    e=result['joint_entry']
    assert seen[:3]==['joint_source_read','joint_source_audit','joint_source_audit_retry1']
    assert not result.get('proof') and not result.get('estimation_handoff_allowed')
    if decision=='match':
        assert e['reading']==updated
        assert e['attempts'][-1]['field_repair']['source']==coverage.VERSION
        assert reader.check_audit(case,updated,e['audit'])==e['audit']
    else:
        assert e['state']=='READING_RECHECK_REQUIRED' and not result.get('condition_review')


@pytest.mark.parametrize('sample', [True,False])
@pytest.mark.parametrize('fault', ['new_ref','not_cited','other_slot','match','extra','untyped'])
def test_evidence_patch_cannot_add_claims(tmp_path,sample,fault):
    case,_,s,a=inputs(tmp_path,sample)
    fact=a[coverage.KEY]['information.0']
    key=next(iter(fact))
    if fault=='new_ref':
        fact[key]=dict(value=True,source_id='graph#L1') if sample else 'graph#L1'
    if fault=='not_cited':
        finding(a,'information.0')['evidence']=deepcopy(s['design']['evidence'])
    if fault=='other_slot':
        fact['complete_assignment_recorded']=None
    if fault=='match':
        finding(a,'information.0')['verdict']='MATCH'
    if fault=='extra':
        a[coverage.KEY]['design']=fact
    if fault=='untyped':
        fact[key]=dict(value=1,source_id='info#L1') if sample else True
    with pytest.raises(ValueError,match='SOURCE_FACT'):
        reader.check_audit_current(case,s,a)


def test_missing_design_leaves_cited_mean_scope_symbolic(tmp_path):
    case,_,s,a=inputs(tmp_path,design=False)
    first=reader.check_audit_current(case,s,a)
    plan=coverage.plan(case,reader,s,first)
    info=plan['candidate']['information'][0]['value']
    assert info[means.KEY]=='info#L1' and info['arm_cells']==[]
    assert plan['candidate']['design']==s['design']
    finding(first,'targets.0')['verdict']='READING_ERROR'
    assert coverage.plan(case,reader,s,first) is None


@pytest.mark.parametrize('fault',['known_false','known_true','no_statement','mixed_source','scope','unrelated','stale'])
def test_no_auto_fill_of_known_or_unsupported_claims(tmp_path,fault):
    case,_,s,a=inputs(tmp_path, True)
    v=s['information'][0]['value']
    if fault in ('known_false','known_true','mixed_source','scope'):
        if fault.startswith('known'):
            v['observation']['outcomes_with_assignment']=fault=='known_true'
        if fault=='mixed_source':
            v['operator']='NODE_ARM_MEANS'
        if fault=='scope':
            v['same_scope']=None
        assert not list(coverage._slots(s))
        return
    if fault=='no_statement':
        a[coverage.KEY]['information.0']['outcomes_with_assignment']=None
    if fault=='unrelated':
        finding(a,'conditions.0')['verdict']='READING_ERROR'
    if fault=='stale':
        a['binding']='unbound'
    assert coverage.plan(case,reader,s,a) is None


def test_separate_inventory_for_each_source_independent_of_order(tmp_path):
    _,_,s,_=inputs(tmp_path,True)
    _,_,t,_=inputs(tmp_path,False)
    s['information'].extend(t['information'])
    for _ in range(2):
        paths=list(coverage._slots(s))
        assert {k for _,keys,_ in paths for k in keys}=={means.KEY,'outcomes_with_assignment'}
        for i,(path,keys,_) in enumerate(paths):
            assert path=='information.'+str(i)
            log=s['information'][i]['value']['operator']=='FINITE_SAMPLE'
            assert keys==(['outcomes_with_assignment'] if log else [means.KEY])
        s['information'].reverse()


@pytest.mark.parametrize('fault', [None,'adopted','refused','bare_log','multiple','different_scope',
                                   'different_reference','no_review_link','review_adopts','no_fresh_link'])
def test_linked_sample_updates_only_its_evidence_category(tmp_path,fault):
    case,_,s,a=inputs(tmp_path,True)
    s['targets']=s['targets'][:1]
    i=next(i for i,c in enumerate(s['conditions']) if c['code']=='consistency')
    key=f'conditions.{i}'
    condition=s['conditions'][i]
    refs=deepcopy(s['information'][0]['evidence'])
    facts=dict(stance='AS_WRITTEN',subject='NO_RESULT_LINK',actual='COMPLETE_ASSIGNMENT',
               link_ref='info#L1',outcome_ref='info#L1')
    condition.update(status='UNKNOWN',record_scope=facts,all_assignments=None,evidence=refs)
    a['network_premises'][key]=dict(facts,subject='PAIRED_RECORDS')
    finding(a,key).update(verdict='READING_ERROR',evidence=deepcopy(refs))
    if fault=='adopted':condition['status']='ADOPTED'
    if fault=='refused':condition['status']='NOT_ADOPTED'
    if fault=='bare_log':s['information'][0]['value']['observation']['complete_assignment_recorded']=False
    if fault=='multiple':s['targets'].append(deepcopy(s['targets'][0]))
    if fault=='different_scope':condition['covered_nodes']=condition['covered_nodes'][:1]
    if fault=='different_reference':a['network_premises'][key]['link_ref']='other#L1'
    if fault=='no_review_link':finding(a,key)['evidence']=[]
    if fault=='review_adopts':a['network_premises'][key]['subject']='RESULT'
    a['binding']=reader.binding(case,s)
    old=deepcopy(s)
    plan=coverage.plan(case,reader,s,a)
    assert old==s
    if fault not in (None,'no_fresh_link'):
        assert plan is None
        return
    updated=plan['candidate']
    assert updated['conditions'][i]==dict(condition,record_scope=dict(facts,subject='PAIRED_RECORDS'))
    assert updated['conditions'][i]['status']=='UNKNOWN'
    for row in a['findings']:
        row['verdict']='MATCH'
    if fault=='no_fresh_link':
        a['network_premises'][key]=facts
        with pytest.raises(ValueError,match='REPLY_LINK_REVIEW_REQUIRED'):
            coverage.verify(plan,updated,a)
    else:
        coverage.verify(plan,updated,a)


def period():
    case,_,s,a=source()
    path='material_notes.0'
    ev=s['information']['evidence']
    note=dict(kind='STUDY_CONTEXT',statement='Period scope',evidence=ev)
    s['material_notes']=[note]
    a['findings']=[f for f in a['findings'] if not f['field'].startswith('material_notes.')]
    a['findings'].append(dict(field=path, verdict='READING_ERROR', evidence=ev))
    candidate,moved=roles._move(s,{path:dict(role='NAMED_CONDITION',
                        code='single_period_response',status='ADOPTED')})
    review=deepcopy(a)
    dest=moved[path]
    review['findings'][-1].update(field=dest,verdict='NEEDS_CLARIFICATION',question='Which period?')
    review['network_premises']={dest:'NOT_STATED'}
    return case,(s,a,candidate,review,dict(paths=moved,expected=digest(candidate)),{dest:'UNRESOLVED'})


@pytest.mark.parametrize('fault',['unrelated','refused','missing','assignment','extra','rejected','different','already_clear'])
def test_period_question_only_for_a_single_cited_ambiguity(fault):
    _,args=period()
    s,a,revised,review,change,votes=args
    assert roles.period_question(*args)
    if fault=='unrelated':
        finding(review,'target')['verdict']='READING_ERROR'
    if fault=='refused':
        revised['conditions'][-1]['status']='NOT_ADOPTED'
    if fault=='missing':
        review['findings'][-1]['evidence']=[]
    if fault=='assignment':
        revised['conditions'][-1]['code']='randomization'
    if fault=='extra':
        s['remaining']=[{'status':'ADOPTED'}]
    if fault=='rejected':
        votes[next(iter(votes))]='DESCRIPTION_ONLY'
    if fault=='different':
        revised['conditions'][-1]['statement']='Changed'
    if fault=='already_clear':
        review['network_premises'][next(iter(votes))]='NO_CROSS_PERIOD_EFFECTS'
    change['expected']=digest(revised)
    assert not roles.period_question(*args)


@pytest.mark.parametrize('verdict',['MISSING_IN_SOURCE','READING_OMISSION','NO_CITATION'])
def test_temporal_ambiguity_preserves_original_unapproved_reading(verdict):
    case,args=period()
    s,a=args[:2]
    gaps=roles.period_question(*args)
    def call(req,stage):
        body=json.loads(req['user_prompt'])
        assert body['candidate']==s
        return dict(binding=body['binding'],scientific_approval=False,findings=[
            dict(field=k,cause='MISSING_IN_SOURCE' if verdict=='NO_CITATION' else verdict,
                 question=None if verdict=='READING_OMISSION' else 'Can the prior round affect this one?',
                 evidence=[] if verdict=='NO_CITATION' else s['material_notes'][0]['evidence'],
                 reason='Contract fixture.') for k in gaps])
    r=flow.review_disputed_event(case,dict(draft={},checks=[]),s,a,gaps,call,None,[])
    if verdict!='MISSING_IN_SOURCE':
        assert r is None
        return
    assert r['joint_entry']['state']=='NEEDS_INPUT' and r['joint_entry']['reading']==s
    assert not r.get('proof') and not r.get('condition_review') and not r['backend_called']
