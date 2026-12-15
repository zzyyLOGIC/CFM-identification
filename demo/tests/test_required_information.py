"""The same source can support different claims. Keep the original audit gates."""
from copy import deepcopy
import json
import pytest
from cfm_id import iv_natural_entry as iv, joint_natural_entry as workflow
from cfm_id import source_condition_choices as choices
from cfm_id_llm import network_existing_reading as network, iv_source_reading as reader
from cfm_id_llm.compact_study import digest
from cfm_id_llm.observed_records import SampleObservation
from demo.tests.test_iv_natural_entry import fixture as iv_fixture, action_audit
from demo.tests.test_network_existing_entry import fixture as policy_fixture, finish
from demo.tests.test_local_bundle_entry import approved


def iv_study(kind='LATE'):
    case,raw=iv_fixture(kind)
    raw['study']['value'].update(outcome_event_code=1,
        binary_coding_complete=dict(instrument=True,treatment=True,outcome=True))
    inventory=next(c for c in raw['conditions'] if c['code']=='complete_model')
    inventory.update(status='UNKNOWN',statement='',evidence=[])
    return case,raw


def review_iv(case, raw, version=choices.IV_POINT_VERSION):
    s=reader.inspect_current(case, raw)
    audit=dict(binding=reader.binding(case,s),scientific_approval=False,
        findings=[dict(field=k,verdict='MATCH',reason='synthetic source check',
                       question=None,evidence=v.get('evidence',[])) for k,v in reader.fields(s).items()])
    reader.check_audit(case,s,audit)
    report=dict(draft={},draft_sha256=digest({}),checks=[],joint_entry={choices.FLAG:version})
    return iv.plan(case,workflow.base(report,case,s,audit))


def test_late_exact_inventory_remains_unknown_through_review_and_replay():
    c,s=iv_study()
    p=review_iv(c,s)
    assert 'complete_model' not in {i['code'] for i in p['condition_review']['items']}
    assert not p['backend_called'] and not p.get('proof')
    result=iv.complete(c,p,approved(p))
    assert result['proof']['certificate']['answer']['value']=='1/2'
    assert workflow.replay(c,{},result)
    assert next(x for x in result['joint_entry']['reading']['conditions']
                if x['code']=='complete_model')['status']=='UNKNOWN'
    bad=deepcopy(result)
    bad['joint_entry'][choices.FLAG]=choices.VERSION
    assert not workflow.replay(c,{},bad)
    d=approved(p)
    d['decisions']['exclusion_restriction']='DECLINED'
    refused=iv.complete(c,p,d)
    assert not refused.get('proof') and not refused['backend_called']


@pytest.mark.parametrize('scope',['legacy','sample','ATE','explicit_doubt'])
def test_inventory_decision_preserved_outside_silent_exact_point(scope):
    c,s=iv_study('ATE' if scope=='ATE' else 'LATE')
    if scope=='sample':
        s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],jointly_observed=True)
    if scope=='explicit_doubt':
        next(x for x in s['conditions'] if x['code']=='complete_model').update(
            status='UNDECIDED',evidence=s['study']['evidence'],statement='Unresolved restrictions.')
    p=review_iv(c,s,choices.VERSION if scope=='legacy' else choices.IV_POINT_VERSION)
    assert any(i['code']=='complete_model' and i.get('requires_choice') for i in p['condition_review']['items'])
    assert not p.get('proof')


@pytest.mark.parametrize('status',['UNKNOWN','ADOPTED','CONTRADICTED'])
def test_iv_extras_are_not_silently_omitted(status):
    c,s=iv_study()
    s['remaining']=[dict(code='additional_rule',statement='Other constraint',status=status,
                         evidence=s['study']['evidence'])]
    p=review_iv(c,s)
    assert p['joint_entry']['state'] in ('UNSUPPORTED','NEEDS_INPUT')
    assert not p.get('proof')


def test_iv_coded_table_still_needs_event_mapping():
    c,s=iv_study()
    s['study']['value']['binary_coding_complete']['outcome']=False
    s['study']['value']['outcome_event_code']=None
    p=review_iv(c,s)
    assert p['joint_entry']['state']=='NEEDS_INPUT' and 'study' in p['joint_entry']['missing_fields']
    assert not p.get('proof')


@pytest.mark.parametrize('observational',[False,True])
def test_reported_probability_does_not_require_or_invent_record_encoding(observational):
    c,s=policy_fixture(observational)
    c['sources'][0]['text']+=' 表中直接给出每一安排下按期送达的总体概率。'
    s['study']['value'].update(outcome='按期送达',outcome_kind='unknown')
    s['reported_event']=dict(value='按期送达',evidence=[dict(source_id='s',quote='表中直接给出每一安排下按期送达的总体概率。')])
    old=deepcopy(s)
    v=network.inspect(c,s)
    assert s==old and network.inspect(c,v)==v
    assert v['study']['value']['outcome']=='按期送达' and v['study']['value']['outcome_kind']=='binary'
    assert 'reported_event' in network.fields(v)
    result=finish(c,s)
    assert result['joint_entry']['state']=='POINT' and workflow.replay(c,{},result)
    result['joint_entry']['reading']['reported_event']['value']='未按期送达'
    assert not workflow.replay(c,{},result)
    s['information']['value'].update(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE')
    with pytest.raises(ValueError,match='DIRECT_PROBABILITY'):
        network.inspect(c,s)
    s=old
    s['reported_event']['value']='未按期送达'
    with pytest.raises(ValueError,match='SOURCE_PHRASE'):
        network.inspect(c,s)


@pytest.mark.parametrize('logged,match,expected',[(None,True,None),(True,None,None),(True,True,True),
                                                  (False,True,False),(True,False,False)])
def test_treatment_codebook_and_record_availability_are_distinct(logged,match,expected):
    o=SampleObservation(complete_assignment_recorded=None,outcomes_with_assignment=None,
        complete_outcome_recording=True,treatment_matches_definition=dict(recorded=logged,matches=match))
    assert o.treatment_matches_definition is expected
    assert o.outcomes_with_assignment is None and o.complete_assignment_recorded is None


def test_iv_basis_is_an_independent_objection_not_an_approval():
    case, raw = iv_study()
    s = reader.inspect(case, raw)
    initial = review_iv(case, s)['joint_entry']['audit']
    path = next(k for k,v in reader.fields(s).items() if v.get('code')=='consistency_and_binary_outcome')
    original = deepcopy(initial)
    request = json.loads(reader.audit_request(case,s)['user_prompt'])
    assert 'iv_premises' in request['output_schema']['required']
    assert 'network_premises' not in request['output_schema']['required']
    assert reader.check_audit(case,s,initial)==original
    with pytest.raises(ValueError,match='IV_PREMISE_AUDIT_REQUIRED'):
        reader.check_audit_current(case,s,initial)

    def assess(basis):
        receipt = {'version':'iv-premises/1',path:basis}
        reviewed = reader.check_audit_current(case,s,dict(initial,iv_premises=receipt,intervention_review=action_audit()))
        return next(f for f in reviewed['findings'] if f['field']==path)['verdict']

    for basis in ('BINARY_ONLY','ACTUAL_VALUES_LOGGED_ONLY','OUTCOME_DOMAIN_UNSPECIFIED',
                  'NOT_STATED','CONFLICT','EXPLICITLY_DECLINED','UNDECIDED'):
        assert assess(basis)=='READING_ERROR'
    assert assess('BINARY_OUTCOME_UNDER_ACTUAL_VALUES')=='MATCH'
    assert initial==original
    next(f for f in initial['findings'] if f['field']==path)['verdict']='READING_ERROR'
    assert assess('BINARY_OUTCOME_UNDER_ACTUAL_VALUES')=='READING_ERROR'


def test_accepted_iv_record_needs_its_original_spans_and_does_not_bind_an_event_code():
    case, raw = iv_study()
    raw['study']['value']['binary_coding_complete']['outcome']=False
    raw['study']['value']['outcome_event_code']=None
    s=reader.inspect_current(case,raw)
    a=review_iv(case,s)['joint_entry']['audit']
    k=next(k for k,v in reader.fields(s).items() if v.get('code')=='consistency_and_binary_outcome')
    a['iv_premises']={'version':'iv-premises/1',k:'BINARY_OUTCOME_UNDER_ACTUAL_VALUES'}
    a['intervention_review']=action_audit()
    assert reader.check_audit_current(case,s,a)['iv_premises']==a['iv_premises']
    assert s['study']['value']['outcome_event_code'] is None
    finding=next(f for f in a['findings'] if f['field']==k)
    finding['evidence']=[dict(finding['evidence'][0],quote=finding['evidence'][0]['quote'][:2])]
    with pytest.raises(ValueError,match='IV_PREMISE_CITATION_REQUIRED'):
        reader.check_audit_current(case,s,a)


@pytest.mark.parametrize('route',['local','policy'])
def test_new_observation_cannot_use_a_legacy_missing_measurement_field(route,tmp_path):
    from cfm_id_llm import local_bundle_reading as local
    from cfm_id.local_observation_contract import observed_operator
    from demo.tests.test_local_bundle_entry import fixture
    if route=='local':
        case,_,_,raw=fixture(tmp_path)
        source=local
        info=raw['information'][0]['value']
    else:
        case,raw=policy_fixture(False)
        source=network
        info=raw['information']['value']
    info.update(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE',same_scope=True,
                observation=dict(complete_assignment_recorded=True,outcomes_with_assignment=True,
                                 complete_outcome_recording=True))
    prior=deepcopy(raw)
    def value(data):
        return (data[0] if isinstance(data,list) else data)['value']
    old=value(source.inspect(case,raw)['information'])
    assert 'treatment_matches_definition' not in old['observation']
    current=value(source.inspect_current(case,raw)['information'])
    assert current['observation']['treatment_matches_definition'] is None
    assert observed_operator(current) is None and prior==raw
    schema=json.loads(source.request(case)['user_prompt'])['output_schema']
    assert 'treatment_matches_definition' in schema['$defs']['SampleObservation']['required']
    for logged,matched in [(None,True),(True,None),(False,True),(True,True)]:
        info['observation']['treatment_matches_definition']=dict(recorded=logged,matches=matched)
        new=value(source.inspect_current(case,raw)['information'])
        assert (observed_operator(new)=='NODE_FULL_LAW')==(logged is True and matched is True)


def test_only_grounded_record_scope_disagreements_get_a_gap_check():
    from cfm_id_llm import network_premises
    for basis,code,related in [(reader.PREMISE_CHECKS,'consistency_and_binary_outcome','BINARY_ONLY'),
                               (network_premises.PREMISE_CHECKS,'consistency','ASSIGNMENT_LOG_ONLY')]:
        for family in basis.families:
            ev=[dict(source_id='a',quote='record')]
            row=dict(code=code,status='ADOPTED',evidence=ev)
            data=dict(family={'value':family},conditions=[row])
            a={basis.key:{'version':basis.version,'conditions.0':related},
               'findings':[dict(field='conditions.0',verdict='READING_ERROR',evidence=ev)]}
            assert set(basis.disputed_adoption(data,a))=={'conditions.0'}
            for status in ('NOT_ADOPTED','UNKNOWN','UNDECIDED','CONTRADICTED'):
                row['status']=status
                assert not basis.disputed_adoption(data,a)
            row['status']='ADOPTED'
            a['findings'].append(dict(field='target',verdict='READING_ERROR',evidence=ev))
            assert not basis.disputed_adoption(data,a)
