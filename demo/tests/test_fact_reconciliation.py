"""Positive matches require the source, the reader and the reviewer to agree."""
from copy import deepcopy

import pytest
from cfm_id import policy_requirements
from cfm_id_llm import intervention_alignment as actions, network_reply_dependencies as deps
from demo.tests.test_design_scope_audit import _checked_allocation


@pytest.mark.parametrize('chance',['37.5%', '37.5 percent', 'three in eight', '3/8', '0.375'])
def test_parameter_on_draw_is_a_probability_not_a_quota(tmp_path,chance):
    statement = (f'Every service center had an independent {chance} lottery for priority access, '
                 'unrelated to how busy any team would be.')
    assert _checked_allocation(tmp_path,statement)['verdict']=='MATCH'


@pytest.mark.parametrize('statement,change', [
    ('Every office received an independent 3/8 draw.', 'different source'),
    ('Every office received an independent 3/8 draw.', 'different chance'),
    ('Every office received an independent 3/8 draw.', 'independent objection'),
    ('Every office received an independent 3/8 draw.', 'wrong mechanism'),
    ('Every office received an independent 3/8 draw for response time.', None),
    ('Did every office receive an independent 3/8 draw?', None),
    ('Not every office had an independent 3/8 draw.', None),
    ('Every office had an independent 3/8 draw only within each group.', None),
    ('Every office had an independent 40% draw.', None),
    ('Every office had an independent 3/8 draw, but two shared one.', None),
    ('Every result had an independent 3/8 draw.', None),
    ('Every office had an independent 3/8 draw. Every office had an independent 1/4 draw.', None),
])
def test_number_cannot_override_other_evidence(tmp_path,statement,change):
    assert _checked_allocation(tmp_path,statement,change)['verdict']!='MATCH'


def _receipt():
    q='Does getting a vaccination change the reported score?'
    texts={'question#L1':q,'dictionary#L1':'Vaccinated: 0 = no, 1 = yes.',
           'dictionary#L2':'We record actual vaccination.', 'table#L1':'ID,Vaccinated,Score'}
    case=dict(business_question=q,sources=[dict(source_id=k.split('#')[0],text=t)
              for k,t in {'dictionary':'\n'.join(list(texts.values())[1:3]),'table':texts['table#L1']}.items()])
    refs=[dict(source_id=k,quote=t) for k,t in texts.items()]
    reading=dict(study=dict(value=dict(treatment='Vaccinated',
                  binary_coding_complete=dict(treatment=True),binary_coding=dict(treatment='0: not vaccinated; 1: vaccinated')),
                  evidence=refs[1:]), target=dict(value=dict(description=q,kind='ATE',treated=1,reference=0),evidence=refs[:1]))
    review=dict(version=actions.VERSION,requested='getting a vaccination',recorded='Vaccinated',
                record_ref='dictionary#L1',proposed='vaccination',relation='SAME_ACTION',link_ref=None)
    audit={'findings':[dict(field=k,verdict='MATCH',evidence=deepcopy(v['evidence'])) for k,v in reading.items()]}
    reading['family'] = dict(value='BINARY_IV')
    return case,reading,actions.check(case,reading,audit,review,current=True)


def test_nominal_event_is_anchored_by_header_definition_codes_and_receipt():
    case,reading,audit=_receipt()
    assert actions.compare(case,reading,audit)['status']=='ALIGNED'
    for field in ('treatment','target','review','code','label','missing','opposite','negated','proxy'):
        x,s,a=deepcopy((case,reading,audit))
        if field=='treatment':s['study']['value']['treatment']='Invited'
        if field=='target':a['findings'][1]['verdict']='READING_ERROR'
        if field=='review':a[actions.KEY]['relation']='UNRESOLVED'
        if field=='code':s['study']['value']['binary_coding']['treatment']='1: not vaccinated; 0: vaccinated'
        if field=='label':s['study']['evidence'].pop()
        if field=='missing':s['study']['value']['binary_coding_complete']['treatment']=False
        if field=='opposite':x['sources'][0]['text']='Vaccinated: 0 = yes, 1 = no.\nWe record actual vaccination.'
        if field=='negated':x['business_question']='Does not getting a vaccination change the reported score?'
        if field=='proxy':a[actions.KEY]['proposed']='booking a vaccination'
        assert actions.compare(x,s,a)['status']!='ALIGNED',field


def test_abbreviated_citation_cannot_hide_a_qualifier_or_a_negation():
    from cfm_id_llm.fact_evidence import agreed_spans
    src = {'m#L1':'Not every team received an independent draw.'}
    partial = dict(evidence=[dict(source_id='m#L1', quote='every team received an independent draw.')])
    assert not agreed_spans(src, partial, dict(partial, verdict='MATCH'))
    text='Does getting a vaccination appointment change uptake?'
    import re
    assert not actions._complete_event(text,re.search('getting a vaccination',text))


def test_unresolved_review_can_explain_a_common_discrepancy_only():
    case, reading, audit = _receipt()
    case['sources'][0]['text']='Data only record booking a visit. No visits were observed.'
    review = audit[actions.KEY]
    review.update(recorded='booking a visit',relation='DIFFERENT',link_ref='dictionary#L1')
    claim = dict(source_id='dictionary#L1',quote=case['sources'][0]['text'])
    reading['target']['evidence'].append(claim)
    audit['findings'][1]['evidence'].append(claim)
    audit['findings'].extend([dict(field='target_scope_crosscheck',verdict='MATCH',evidence=[claim]),
                             dict(field='information',verdict='READING_ERROR',evidence=[])])
    cases = [deepcopy(dict(reading=reading,audit=audit)) for _ in range(2)]
    saved = deepcopy(cases)
    assert actions.discrepancy_notice(case,cases)['source_id']=='dictionary#L1'
    assert cases==saved
    assert not actions.discrepancy_notice(case,cases[:1])
    cases[0]['audit'][actions.KEY]['relation']='UNRESOLVED'
    assert not actions.discrepancy_notice(case,cases)


def _pairing():
    ev=dict(source_id='study#L8',quote='Two sets of records')
    facts=dict(stance='AS_WRITTEN',subject='NO_RESULT_LINK',actual='UNSPECIFIED',
               link_ref=ev['source_id'],outcome_ref=ev['source_id'])
    obs=dict(complete_assignment_recorded=True,treatment_matches_definition=True,
             complete_outcome_recording=True,outcomes_with_assignment=None)
    sample=dict(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',same_scope=True,
                outcome_nodes=['left','right'],observation=obs)
    return dict(conditions=[dict(code='consistency',status='UNKNOWN',record_scope=facts,evidence=[ev])],
                targets=[{}],network=dict(value=dict(nodes=['left','right'])),
                information=[dict(value=dict(operator='NODE_ARM_MEANS')),dict(value=sample,evidence=[ev])])


def test_source_join_is_a_fact_not_permission():
    s=_pairing()
    original=deepcopy(s)
    assert list(deps.open_pairing(s))==['information.1.observation']
    assert s==original
    for status in ('ADOPTED','NOT_ADOPTED','UNDECIDED','CONTRADICTED'):
        s=_pairing()
        s['conditions'][0]['status']=status
        assert not deps.open_pairing(s)
    for flag in (True,False):
        s=_pairing()
        s['information'][1]['value']['observation']['outcomes_with_assignment']=flag
        assert not deps.open_pairing(s)
    s=_pairing()
    s['information'][1]['evidence']=[]
    assert not deps.open_pairing(s)
    s=_pairing()
    s['information'][1]['value']['same_scope']=False
    assert not deps.open_pairing(s)


def test_empty_selection_slot_is_equivalent_to_absence_only_for_binary_outer_bound():
    from cfm_id import network_mean_outer_entry as outer
    code='selection_on_potential_outcomes_allowed'
    empty=dict(code=code,status='UNKNOWN',evidence=[])
    s=dict(family=dict(value='NETWORK_OBSERVATIONAL_POLICY'),exact_means=dict(value=True),
           study=dict(value=dict(outcome_kind='binary')),
           conditions=[dict(code='complete_bounded_model',status='UNKNOWN')])
    e={outer.FLAG:outer.VERSION,outer.OBSERVED_FLAG:outer.OBSERVED_REVIEW,
       'audit':dict(network_premises={'conditions.1':'OBSERVATIONAL_OR_NO_COMPARABILITY_ONLY'},
                    findings=[dict(field='conditions.1',verdict='MATCH')])}
    required=policy_requirements._selection_required
    assert not required(s,e)
    s['conditions'].append(empty)
    assert not required(s,e)
    for status in ('NOT_ADOPTED','CONTRADICTED','ADOPTED','UNDECIDED'):
        other=deepcopy(s)
        other['conditions'][1]['status']=status
        assert required(other,e)
    for outcome in ('continuous','count'):
        other=deepcopy(s)
        other['study']['value']['outcome_kind']=outcome
        assert required(other,e)
    assert required(s,{**e, outer.FLAG:None})
    e['audit']['findings'][0]['verdict']='READING_ERROR'
    assert required(s,e)
