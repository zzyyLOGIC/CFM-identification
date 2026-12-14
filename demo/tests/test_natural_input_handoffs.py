"""Source-to-method regressions, independent of the frozen business questions."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import pytest
from cfm_id import local_bundle_entry as entry,joint_natural_entry as flow
from cfm_id_llm import local_bundle_reading as reader,design_scope_audit
from demo.tests.test_local_bundle_entry import fixture,planned,approved


def sampled(s):
    info=s['information'][0]['value']
    info.update(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',observation=dict(
        complete_assignment_recorded=True,outcomes_with_assignment=True,complete_outcome_recording=True))


def test_finite_records_give_same_functional_without_becoming_population_values(tmp_path):
    c,d,table,s=fixture(tmp_path)
    old=entry.complete(c,planned(c,d,s),approved(planned(c,d,s)))
    sampled(s);p=planned(c,d,s);r=entry.complete(c,p,approved(p))
    assert r['joint_entry']['state']=='BUNDLE_COMPLETE' and flow.replay(c,d,r)
    assert r['joint_entry']['reading']['information'][0]['value']['availability']=='FINITE_SAMPLE'
    for before,after in zip(old['joint_entry']['parts'],r['joint_entry']['parts']):
        assert before['summary']['identified_functional']==after['summary']['identified_functional']
        assert not after['information_basis']['numeric_population_known']
        assert not after['information_basis']['empirical_values_substituted']
    from cfm_id.local_bundle_exchange import operator
    assert all(not q['numeric_value_available'] for q in operator(r)['queries'])
    forged=deepcopy(r);forged['joint_entry']['reading']['information'][0]['value']['observation']['complete_outcome_recording']=False
    assert not flow.replay(c,d,forged)


@pytest.mark.parametrize('field',['complete_assignment_recorded','outcomes_with_assignment','complete_outcome_recording'])
@pytest.mark.parametrize('value',[False,None])
def test_observation_law_needs_recorded_variable_coverage(tmp_path,field,value):
    c,d,table,s=fixture(tmp_path);sampled(s)
    s['information'][0]['value']['observation'][field]=value
    r=planned(c,d,s)
    assert not r['backend_called'] and r['joint_entry']['state']==('NEEDS_INPUT' if value is None else 'UNSUPPORTED')


def test_clarify_unknown_arm_before_observation_execution(tmp_path):
    c,d,table,s=fixture(tmp_path);sampled(s);s['targets'][0]['value']['first']=None
    r=planned(c,d,s)
    assert r['clarification_questions'] and not r['backend_called']
    assert 'targets.0' in r['joint_entry']['missing_fields']


def test_unknown_recorded_treatment_coding_is_not_guessed(tmp_path):
    c,d,table,s=fixture(tmp_path);sampled(s)
    s['information'][0]['value']['observation']['treatment_matches_definition']=None
    r=planned(c,d,s)
    assert r['joint_entry']['state']=='NEEDS_INPUT' and not r['backend_called']
    assert any('处理编码' in q for q in r['clarification_questions'])


def test_policy_observation_law_provenance_survives_replay_and_handoff():
    from demo.tests.test_network_existing_entry import fixture,finish,prepared
    from cfm_id.joint_query_exchange import operator
    c,s=fixture();info=s['information']['value']
    info.update(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',assignment_cells=[],observation=dict(
        complete_assignment_recorded=True,outcomes_with_assignment=True,complete_outcome_recording=True,
        treatment_matches_definition=True))
    r=finish(c,s)
    assert r['independent_replay'] and flow.replay(c,r['draft'],r)
    assert r['joint_entry']['reading']['information']['value']['availability']=='FINITE_SAMPLE'
    assert all(q['numeric_value_available'] is False for q in operator(r)['queries'])
    assert not r['joint_entry']['native_result']['certificate']['information_basis']['numeric_population_known']
    info['observation']['complete_outcome_recording']=False
    blocked=prepared(c,s)
    assert blocked['joint_entry']['reason_code']=='OBSERVATION_SCOPE_NOT_CONNECTED'
    info['observation']['complete_outcome_recording']=None
    assert prepared(c,s)['joint_entry']['state']=='NEEDS_INPUT'


def test_weighted_average_and_outcome_queries_have_separate_bindings(tmp_path):
    from cfm_id.local_bundle_exchange import operator,evaluate
    c,d,table,s=fixture(tmp_path);sampled(s)
    s['targets'][1]=deepcopy(s['targets'][0])
    for i,claim in enumerate(s['targets']):
        t=claim['value'];t.update(weight_basis='PROPORTIONAL_AVERAGE',
            weights={n:str(v) for n,v in zip(t['population'],[70,210])},
            outcome=dict(outcome=['平均用量','每次费用'][i],outcome_kind='continuous',outcome_unit=['升','元'][i],bounds=None))
    s['information'][0]['value']['target_indices']=[0,1]
    p=planned(c,d,s);r=entry.complete(c,p,approved(p));h=operator(r)
    assert flow.replay(c,d,r) and len(h['queries'])==8
    assert not set(h['operator_spec']['outputs'][0]['operands']) & set(h['operator_spec']['outputs'][1]['operands'])
    assert r['joint_entry']['parts'][0]['weight_conversion']['denominator']=='280'
    assert set(r['joint_entry']['parts'][0]['target']['weights'].values())=={'1/4','3/4'}
    assert s['targets'][0]['value']['weights']==dict(zip(table.nodes[:2],['70','210']))
    values={q['id']:('3' if q['own'] else '1') for q in h['queries']}
    assert evaluate(h,values)=={'q1':'2','q2':'2'}
    s['information'][0]['value']['target_indices']=[0]
    p=planned(c,d,s);r=entry.complete(c,p,approved(p))
    assert [x['state'] for x in r['joint_entry']['parts']]==['POINT','UNSUPPORTED']


@pytest.mark.parametrize('text,expected',[
    ('该站独立抽中更换设备的机会。',True),('各单位独立以不同概率参与。',True),
    ('不知道该站是否独立抽中。',False),('并非该站独立抽中，按总名额决定。',False),
    ('该站抽中的机会是一半。',False)])
def test_design_paraphrases_still_respect_negation(text,expected):
    assert design_scope_audit.explicit_independence([dict(quote=text)])==expected


def table_case(tmp_path):
    c,d,table,s=fixture(tmp_path);nodes=s['network']['value']['nodes']
    s['design']['value']['propensities']={n:'1/2' for n in nodes}
    text=','.join([*nodes,'p'])+'\n'+'\n'.join(','.join([*map(str,z),'1/16']) for z in product((0,1),repeat=4))
    c['sources'].append(dict(source_id='table',kind='OTHER',text=text))
    mapping=dict(source_id='table',node_columns={n:n for n in nodes},probability_column='p')
    ev=[dict(source_id='table',quote=text)]
    return c,s,mapping,ev


def test_exact_joint_design_table_reuses_native_probability_checks(tmp_path):
    from cfm_id_llm.design_table_evidence import matches
    c,s,mapping,ev=table_case(tmp_path)
    assert matches(c,s,mapping,ev)
    s['design']['value']['propensities'][s['network']['value']['nodes'][0]]='1/3'
    with pytest.raises(ValueError,match='DIFFERS'):matches(c,s,mapping,ev)


@pytest.mark.parametrize('problem',['omitted','duplicate','negative','not_cited'])
def test_malformed_design_table_never_establishes_a_joint_law(tmp_path,problem):
    from cfm_id_llm.design_table_evidence import matches
    c,s,mapping,ev=table_case(tmp_path);rows=c['sources'][-1]['text'].splitlines()
    if problem=='omitted':rows.pop()
    if problem=='duplicate':rows[-1]=rows[-2]
    if problem=='negative':rows[-1]=rows[-1].replace('1/16','-1/16')
    if problem=='not_cited':ev=[]
    c['sources'][-1]['text']='\n'.join(rows)
    with pytest.raises(ValueError):matches(c,s,mapping,ev)


def test_joint_intervention_preserves_declared_unit_assumption():
    from demo.tests.test_joint_natural_entry import fixture,prepared,finish
    c,s=fixture('DAG_JOINT')
    s['conditions'].append(dict(code='no_between_unit_interference',statement='研究对象之间不互相影响',
        status='ADOPTED',evidence=s['family']['evidence']))
    r=finish(c,s);assert flow.replay(c,r['draft'],r)
    assert 'no_between_unit_interference' in {x['code'] for x in r['condition_review']['items']}
    s['conditions'][-1]['status']='NOT_ADOPTED'
    assert prepared(c,s)['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'


def test_unknown_exposure_does_not_invent_an_asserted_fact():
    from demo.tests.test_joint_natural_entry import fixture
    from cfm_id_llm import joint_reading
    c,s=fixture();s['exposure']=dict(value=dict(grouping='UNKNOWN',core_collaborators=None),evidence=[])
    assert joint_reading.inspect(c,s)['exposure']==s['exposure']
    s['exposure']['value']['grouping']='any_treated_neighbor'
    with pytest.raises(ValueError,match='reading.exposure'):joint_reading.inspect(c,s)


def choice_fixture():
    from demo.tests.test_network_existing_entry import fixture
    c,s=fixture();parts=s['target']['value']['components']
    for row,b in zip(parts,(['1/5','3/5'],['2/5','4/5'])):
        row.update(probability=None,probability_bounds=b)
    s['exact_means']=dict(value=[dict(node=n,assignment=deepcopy(row['assignment']),context=None,value=mean)
        for row,mean in zip(parts,['3/4','1/4']) for n in ('A','B')],evidence=s['information']['evidence'])
    return c,s


def test_choice_probability_range_identifies_components_before_bounding_choices():
    from demo.tests.test_network_existing_entry import finish
    from cfm_id.joint_query_exchange import packet,check_packet
    c,s=choice_fixture();r=finish(c,s);cert=r['joint_entry']['native_result']['certificate']
    assert cert['kind']=='POLICY_CHOICE_RANGE' and (cert['lower'],cert['upper'])==('7/20','11/20')
    assert cert['point_identified_for_each_policy'] and flow.replay(c,r['draft'],r)
    assert all(x['native_outcome']['status']=='POINT' for x in cert['components'])
    p=packet(c,r);assert check_packet(c['case_id'],p)['query_count']==0
    # Changing values or the question's range changes the answer; no case constants.
    s['exact_means']['value'][0]['value']='1/2';r2=finish(c,s)
    assert r2['joint_entry']['native_result']['certificate']['upper']=='19/40'
    forged=deepcopy(r);forged['joint_entry']['native_result']['certificate']['lower']='0'
    assert not flow.replay(c,r['draft'],forged)


@pytest.mark.parametrize('bad',['sample','missing_mean','unsupported_policy','rejected_premise','missing_range'])
def test_choice_range_never_fills_data_support_or_scientific_conditions(bad):
    from demo.tests.test_network_existing_entry import finish,prepared
    c,s=choice_fixture()
    if bad=='sample':
        s['information']['value']['availability']='FINITE_SAMPLE'
        with pytest.raises(ValueError,match='EXACT_MEANS_REQUIRE'):prepared(c,s)
        return
    if bad=='missing_range':
        s['target']['value']['components'][1]['probability_bounds']=None
        with pytest.raises(ValueError,match='PROPORTION_REQUIRED'):prepared(c,s)
        return
    if bad=='missing_mean':s['exact_means']['value'].pop()
    if bad=='unsupported_policy':s['design']['value']=dict(kind='complete_randomization_binary_v1',m=1)
    if bad=='rejected_premise':
        s['conditions'][0]['status']='NOT_ADOPTED'
        assert not prepared(c,s)['backend_called'];return
    r=finish(c,s)
    assert not r['independent_replay'] and r['joint_entry']['state']=='UNSUPPORTED'


def test_iv_explicit_refusal_is_not_obscured_by_sample_data():
    from demo.tests.test_iv_natural_entry import fixture,prepared
    c,s=fixture();s['information']['value']['kind']='FINITE_SAMPLE'
    next(x for x in s['conditions'] if x['code']=='exclusion_restriction')['status']='NOT_ADOPTED'
    r=prepared(c,s)
    assert r['joint_entry']['reason_code']=='IV_PREMISE_NOT_ADOPTED' and not r['backend_called']


def test_audit_and_planner_gaps_are_asked_together_without_executing(tmp_path,monkeypatch):
    import json
    from cfm_id_llm import source_gap_review
    c,d,table,s=fixture(tmp_path);sampled(s)
    s['information'][0]['value']['observation']['treatment_matches_definition']=None
    p=planned(c,d,s);a=deepcopy(p['joint_entry']['audit'])
    row=next(x for x in a['findings'] if x['field']=='design')
    row.update(verdict='NEEDS_CLARIFICATION',reason='抽签方式需要核对',question='怎样抽签？')
    # Isolate question collection; the production source-audit guards are
    # tested separately. No test authorizes a disputed candidate to execute.
    monkeypatch.setattr(reader,'check_audit_current',reader.check_audit)
    seen=[]
    def call(req,stage):
        seen.append(stage)
        if stage=='joint_source_read':return s
        if stage=='joint_source_audit':return a
        assert stage=='joint_audit_question_review'
        body=json.loads(req['user_prompt']);g=body['gaps']
        assert 'design' in g and 'information.0.observation.treatment_matches_definition' in g
        # The outgoing request shares identical full candidates. The binding
        # still covers the expanded evidence, including both proposed gaps.
        expanded=deepcopy(g)
        # Prompt-only hints point to missing subfields. They are not new
        # evidence and the digest must still cover the original planner gaps.
        from cfm_id_llm.observed_records import RECORD_QUESTIONS
        path='information.0.observation.treatment_matches_definition'
        assert expanded[path].pop('outstanding_record_facts') == {
            path: RECORD_QUESTIONS['treatment_matches_definition']}
        for gap in expanded.values():
            if gap.get('candidate') == {'$ref':'#/candidate'}:
                gap['candidate']=body['candidate']
        assert body['binding']==source_gap_review.binding(c,body['candidate'],expanded)
        return dict(binding=body['binding'],scientific_approval=False,
            findings=[dict(field=k,cause='MISSING_IN_SOURCE',reason='原材料缺项',evidence=[],question=k+'请补充。') for k in g])
    out=entry.prepare(c,p,call)
    assert len(out['clarification_questions'])==2 and not out['backend_called']
    assert seen==['joint_source_read','joint_source_audit','joint_audit_question_review']


def test_observed_policy_pending_science_is_not_misreported_as_sample_failure():
    from demo.tests.test_network_existing_entry import fixture,prepared
    c,s=fixture();info=s['information']['value']
    info.update(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',observation=dict(
        complete_assignment_recorded=True,outcomes_with_assignment=True,complete_outcome_recording=True))
    next(x for x in s['conditions'] if x['code']=='randomization')['status']='UNKNOWN'
    r=prepared(c,s);flow.known_information_stop(r)
    assert r['joint_entry']['state']=='NEEDS_INPUT' and r['clarification_questions']
    assert r['joint_entry']['reason_code']!='FINITE_SAMPLE_CONTRACT_NOT_CONNECTED'


@pytest.mark.parametrize('rejected',[False,True])
def test_bounded_result_supplies_finite_means_but_does_not_override_refusal(rejected):
    from demo.tests.test_network_existing_entry import fixture,prepared,finish
    c,s=fixture();condition=next(x for x in s['conditions'] if x['code']=='finite_means')
    condition['status']='NOT_ADOPTED' if rejected else 'UNKNOWN'
    if rejected:
        r=prepared(c,s);assert r['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'
    else:
        r=finish(c,s);assert r['independent_replay'] and flow.replay(c,r['draft'],r)
        assert next(x for x in r['joint_entry']['reading']['conditions'] if x['code']=='finite_means')['status']=='UNKNOWN'
        assert r['joint_entry']['derived_conditions'][0]['rule']=='BOUNDED_OUTCOME_IMPLIES_FINITE_EVENT_MEAN'
