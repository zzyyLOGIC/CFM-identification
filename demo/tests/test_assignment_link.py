"""A lottery may concern assignment even when receipt is measured perfectly."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, recorded_treatment as actions


def claims(policy=False):
    text=['Each team was drawn independently.', 'Used means the shift actually ran the new process.']
    case=dict(business_question='What happens if a team uses the process?',response_language='en',
              sources=[dict(source_id='plan',kind='OTHER',text='\n'.join(text))])
    a,b=[dict(source_id='plan#L'+str(i),quote=t) for i,t in enumerate(text,1)]
    record=dict(matches=True,recorded=True)
    info=dict(value=dict(availability='FINITE_SAMPLE',same_scope=True,
                         observation=dict(treatment_record=record,treatment_matches_definition=True)),
              evidence=[b])
    reading=dict(family=dict(value='NETWORK_FINITE_POLICY' if policy else 'NETWORK_LOCAL_BUNDLE'),
                 study=dict(value=dict(treatment='Process in use'),evidence=[b]),
                 design=dict(value=dict(probability='2/7'),evidence=[a]),
                 information=info if policy else [info])
    path='information' if policy else 'information.0'
    audit=dict(design_scope=dict(basis='EXPLICIT_JOINT_RULE',evidence=[a]),
               information_scopes=[dict(field=path,nature='FINITE_SAMPLE',statistic='RECORDS',evidence=[b],
                                        treatment_record=dict(matches=True,recorded=True))],
               findings=[dict(field=path,verdict='MATCH',evidence=[b]),
                         dict(field='study',verdict='MATCH',evidence=[b]),
                         dict(field='design',verdict='READING_ERROR',evidence=[a,b]),
                         dict(field='coverage',verdict='NEEDS_CLARIFICATION',evidence=[a,b],
                              question='Did all and only selected teams use the process?')])
    return case,reading,audit


@pytest.mark.parametrize('policy',[False,True])
@pytest.mark.parametrize('status',['MISSING_IN_SOURCE','READING_OMISSION','INCOMPLETE_CITATION','STALE'])
def test_assignment_link_can_only_ask_on_independent_evidence(policy,status):
    c,s,a=claims(policy)
    original=deepcopy((c,s,a))
    gaps=actions.assignment_gap(c,s,a)
    q=a['findings'][-1]['question']
    def call(req,stage):
        assert stage=='joint_audit_question_review'
        body=json.loads(req['user_prompt'])
        assert body['candidate']==s
        ev=gaps['design']['candidate']['evidence']
        return dict(binding='wrong' if status=='STALE' else body['binding'],scientific_approval=False,
                    findings=[dict(field='design',reason='Original design versus recorded action',
                          cause='READING_OMISSION' if status=='READING_OMISSION' else 'MISSING_IN_SOURCE',
                          question=None if status=='READING_OMISSION' else q,
                          evidence=ev[:1] if status=='INCOMPLETE_CITATION' else ev)])
    result=flow.review_disputed_event(c,dict(draft={},checks=[]),s,a,gaps,call,None,[])
    assert original==(c,s,a)
    if status in ('READING_OMISSION','INCOMPLETE_CITATION'):
        assert result is None
        return
    assert not result.get('proof') and not result['backend_called'] and not result.get('condition_review')
    if status=='STALE':
        assert result['joint_entry']['state']=='READING_RECHECK_REQUIRED'
    else:
        assert result['clarification_questions']==[q]
        assert result['joint_entry']['state']=='NEEDS_INPUT'


def test_question_can_be_attached_to_the_design_or_cross_check():
    c,s,a=claims()
    design,coverage=a['findings'][-2:]
    design.update(verdict='NEEDS_CLARIFICATION',question=coverage['question'])
    coverage.update(verdict='READING_ERROR',question=None)
    gap=actions.assignment_gap(c,s,a)['design']
    assert gap['proposed_questions']==[design['question']]
    assert gap['candidate']['assignment_refs']==['plan#L1']
    assert [v['source_id'] for v in gap['candidate']['evidence']]==['plan#L1','plan#L2']


@pytest.mark.parametrize('fault',['mismatch','bad_ref','no_law','other_problem','another_file','missing',
                                  'reader_mismatch','missing_file','other_scope','unknown_scope','summary'])
def test_distinct_and_unverified_records_remain_on_normal_review_path(fault):
    c,s,a=claims()
    if fault=='mismatch':a['information_scopes'][0]['treatment_record']['matches']=False
    if fault=='bad_ref':s['design']['evidence']=[dict(source_id='plan#L1',quote='shortened')]
    if fault=='no_law':a['design_scope']['basis']='UNKNOWN'
    if fault=='other_problem':a['findings'][0]['verdict']='READING_ERROR'
    if fault=='another_file':a['findings'][-1]['evidence']=s['design']['evidence']
    if fault=='missing':a['information_scopes']=[]
    if fault=='reader_mismatch':s['information'][0]['value']['observation']['treatment_record']['matches']=False
    if fault=='missing_file':s['information'].append(deepcopy(s['information'][0]))
    if fault=='other_scope':s['information'][0]['value']['same_scope']=False
    if fault=='unknown_scope':a['information_scopes'][0]['nature']='UNKNOWN'
    if fault=='summary':a['information_scopes'][0]['statistic']='MEANS'
    assert actions.assignment_gap(c,s,a) is None
