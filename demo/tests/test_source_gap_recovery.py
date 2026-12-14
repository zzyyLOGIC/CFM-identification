from copy import deepcopy
import json
import pytest
from cfm_id import joint_natural_entry as entry
from cfm_id_llm import joint_reading as reader,source_gap_review as gaps
from test_joint_natural_entry import fixture,prepared as historical_prepared


def prepared(case,reading):
    from demo.tests.test_design_scope_audit import audit_fields
    from cfm_id_llm.network_completeness_audit import VERSION
    report=historical_prepared(case,reading)
    report['joint_entry']['audit'].update(audit_fields(reading))
    evidence=reading['network']['evidence']
    report['joint_entry']['audit'].update(network_completeness_version=VERSION,
        network_completeness=dict(basis='COMPLETE_DECLARED',evidence=deepcopy(evidence),
            coverage_statement=evidence[0]['quote']))
    return report


def gap_answer(case,candidate,questions,cause):
    return dict(binding=gaps.binding(case,candidate,questions),scientific_approval=False,
        findings=[dict(field=k,cause=cause,evidence=candidate['family']['evidence'],
            reason='Compare the actual supplied source, not an empty field.',
            question=None if cause in ('READING_OMISSION','INFORMATION_NOT_SUPPORTED') else '材料是否给出所有安排下的均值上下限？') for k in questions])


def test_gap_request_explicit_json_and_shared_field_meaning():
    case,s=fixture();req=gaps.request(case,s,{'design':{}},reading_contract='design is the historical assignment law, not future policy')
    assert 'JSON' in req['system_prompt']
    assert json.loads(req['user_prompt'])['reading_contract']=='design is the historical assignment law, not future policy'


def test_only_identical_readings_share_a_reference_and_validation_stays_bound():
    case, reading = fixture()
    proposed = dict(coverage=dict(candidate=reading), information=dict(candidate=deepcopy(reading)),
                    design=dict(candidate=reading['design']), extra=dict(candidate=dict(reading, remaining=None)))
    initial = deepcopy((case, reading, proposed))
    request = gaps.request(case, reading, proposed)
    body = json.loads(request['user_prompt'])
    assert '[gap-input/2]' in request['system_prompt']
    assert body['binding'] == gaps.binding(case, reading, proposed)
    for key in ('coverage', 'information'):
        assert body['gaps'][key]['candidate'] == {'$ref': '#/candidate'}
        body['gaps'][key]['candidate'] = body['candidate']
    assert body['gaps'] == proposed and (case, reading, proposed) == initial
    response = gap_answer(case, reading, proposed, 'READING_OMISSION')
    assert len(gaps.check(case, reading, proposed, response)['findings']) == len(proposed)
    with pytest.raises(ValueError, match='SOURCE_GAP_REVIEW_STALE'):
        gaps.check(case, reading, dict(proposed, extra={}), response)
    with pytest.raises(ValueError, match='SOURCE_GAP_REVIEW_COVERAGE'):
        gaps.check(case, reading, proposed, dict(response, findings=response['findings'][:-1]))


def test_wire_does_not_alias_unknown_false_zero_or_literal_reference():
    reading = dict(text='study scope ' * 80, verified=False)
    for value in (None, 0, True, 'false'):
        issues = {'coverage': dict(candidate=dict(reading, verified=value))}
        assert gaps._wire_gaps(reading, issues) == (issues, '')
    literal = {'coverage': dict(candidate=reading), 'value': dict(candidate={'$ref': '#/candidate'})}
    assert gaps._wire_gaps(reading, literal) == (literal, '')
    small = {'value': dict(candidate={'x': 1})}
    assert gaps._wire_gaps({'x': 1}, small) == (small, '')


def test_gap_reference_cannot_override_rejection_or_approve_science():
    case, reading = fixture()
    proposed = dict(remaining=dict(candidate=reading, declaration_stop=True, reason_code='EXTRA_RESTRICTION'))
    body = json.loads(gaps.request(case, reading, proposed)['user_prompt'])
    assert body['gaps']['remaining']['declaration_stop'] is True
    response = gap_answer(case, reading, proposed, 'DECLARATION_CONFIRMED')
    row = response['findings'][0]
    with pytest.raises(ValueError, match='UNSUPPORTED_INFORMATION_MUST_NOT_REPEAT_QUESTION'):
        gaps.check(case, reading, proposed, response)
    row['question'] = None
    assert gaps.check(case, reading, proposed, response)['scientific_approval'] is False
    with pytest.raises(ValueError):
        gaps.check(case, reading, proposed, dict(response, scientific_approval=True))
    row['evidence'] = []
    with pytest.raises(ValueError, match='SOURCE_GAP_EVIDENCE_REQUIRED'):
        gaps.check(case, reading, proposed, response)


def test_measurement_scope_follows_the_reader_through_audit_and_gap(tmp_path):
    from cfm_id_llm import network_existing_reading, local_bundle_reading
    from cfm_id_llm.observed_records import MEASUREMENT_GUIDANCE, SampleObservation
    from demo.tests.test_local_bundle_entry import fixture as bundle
    from demo.tests.test_network_existing_entry import fixture as network

    case, _, _, source = bundle(tmp_path)
    for module, (case, source) in [(local_bundle_reading, (case, source)), (network_existing_reading, network())]:
        first = module.request(case)
        inspected = module.inspect(case, source)
        audit = module.audit_request(case, inspected)
        contract = json.loads(audit['user_prompt'])['reading_contract']
        gap = gaps.request(case, inspected, {'coverage': dict(candidate=inspected)}, reading_contract=contract)
        assert first['system_prompt'].count(MEASUREMENT_GUIDANCE) == 1
        assert contract.count(MEASUREMENT_GUIDANCE) == 1
        assert json.loads(gap['user_prompt'])['reading_contract'] == contract
        assert 'same-round assignment' in contract
        assert 'Selective recording' in contract
    assert MEASUREMENT_GUIDANCE not in reader.request(fixture()[0])['system_prompt']
    values = dict(complete_assignment_recorded=None, outcomes_with_assignment=False, complete_outcome_recording=True)
    assert SampleObservation.model_validate(values).model_dump(exclude_unset=True) == values


def test_omitted_bounds_reread_without_asking_user_or_patching_values():
    case,full=fixture();bad=deepcopy(full);bad['bounds']['value'].update(by_node={},all_assignments=None)
    calls=[]
    def call(request,stage):
        calls.append(stage)
        if stage=='joint_source_read':return bad
        if stage=='joint_source_read_retry1':
            body=json.loads(request['user_prompt'])
            assert body['output_schema']['properties']['updates']['required']==['bounds']
            assert body['previous_candidate_not_evidence']==bad
            return full
        if stage.startswith('joint_source_audit'):
            return prepared(case,full if 'retry' in stage else bad)['joint_entry']['audit']
        assert stage=='joint_gap_review'
        body=json.loads(request['user_prompt'])
        return gap_answer(case,body['candidate'],body['gaps'],'READING_OMISSION')
    report=prepared(case,full)
    out=entry.prepare(case,report,call)
    assert out['joint_entry']['state']=='REVIEW_REQUIRED'
    assert out['clarification_questions']==[] and not out['backend_called']
    assert len(out['joint_entry']['attempts'])==2 and len(out['joint_entry']['gap_reviews'])==1
    assert out['joint_entry']['reading']['bounds']['value']['by_node']==full['bounds']['value']['by_node']


@pytest.mark.parametrize('cause',['MISSING_IN_SOURCE','EXPLICIT_UNKNOWN'])
def test_true_source_gap_asks_only_specific_reviewed_question(cause):
    case,s=fixture();s['bounds']['value'].update(by_node={},all_assignments=None)
    report=prepared(case,s)
    def call(request,stage):
        if stage=='joint_source_read':return s
        if stage=='joint_source_audit':return report['joint_entry']['audit']
        body=json.loads(request['user_prompt']);return gap_answer(case,body['candidate'],body['gaps'],cause)
    out=entry.prepare(case,report,call)
    assert out['joint_entry']['input_diagnostics'][0]['cause']==cause
    assert out['clarification_questions']==['材料是否给出所有安排下的均值上下限？']
    assert not out['backend_called']


def test_source_type_already_known_is_not_a_repeated_question():
    case,s=fixture();s['bounds']['value'].update(by_node={},all_assignments=None);report=prepared(case,s)
    def call(request,stage):
        if stage=='joint_source_read':return s
        if stage=='joint_source_audit':return report['joint_entry']['audit']
        body=json.loads(request['user_prompt']);return gap_answer(case,body['candidate'],body['gaps'],'INFORMATION_NOT_SUPPORTED')
    out=entry.prepare(case,report,call)
    assert out['joint_entry']['state']=='UNSUPPORTED' and not out['clarification_questions']
    assert not out['backend_called']
    assert 'Compare the actual supplied source' in out['joint_entry']['message']
    assert '不是该因果问题不可识别的证明' in out['joint_entry']['message']


def test_persistent_omission_stops_after_one_reread_without_user_question():
    case,s=fixture();s['bounds']['value'].update(by_node={},all_assignments=None);report=prepared(case,s);stages=[]
    def call(request,stage):
        stages.append(stage)
        if 'source_read' in stage:return s
        if 'source_audit' in stage:return report['joint_entry']['audit']
        body=json.loads(request['user_prompt']);return gap_answer(case,body['candidate'],body['gaps'],'READING_OMISSION')
    out=entry.prepare(case,report,call)
    assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED'
    assert not out['clarification_questions'] and not out['backend_called']
    assert sum('source_read' in x for x in stages)==2


def test_gap_audit_rejects_stale_and_user_question_for_model_omission():
    case,s=fixture();q={'bounds':dict(candidate=s['bounds'])};r=gap_answer(case,s,q,'READING_OMISSION')
    r['binding']='stale'
    with pytest.raises(ValueError,match='STALE'):gaps.check(case,s,q,r)
    r=gap_answer(case,s,q,'READING_OMISSION');r['findings'][0]['question']='请补已经写过的内容'
    with pytest.raises(ValueError,match='MUST_NOT_ASK'):gaps.check(case,s,q,r)
