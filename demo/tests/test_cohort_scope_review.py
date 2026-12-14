"""Scope handoff and bounded recovery, not an oracle for source semantics.

Real-source semantic accuracy is checked separately through live browser runs.
"""
from copy import deepcopy
import json
import pytest
from cfm_id import observational_effect_entry as entry,joint_natural_entry as flow
from cfm_id_llm import observational_effect_source as reader,source_gap_review as gaps,source_field_repair as repair
from cfm_id_llm import network_population_contract as cohort,local_bundle_reading as local
from cfm_id_llm.compact_study import digest
from test_observational_effect_entry import fixture,prepared
from test_observational_condition_evidence import mocked_inventory


def test_one_shared_timing_rule_reaches_reader_auditor_and_question_review():
    case,wire=fixture('observed');before=deepcopy(wire);s=reader.inspect(case,wire)
    req=reader.request(case);audit=reader.audit_request(case,s)
    gap=gaps.request(case,s,{'facts.target.population_fixed_before_treatment':{}},reading_contract=reader.contract())
    assert cohort.TIMING_SCOPES in req['system_prompt']
    assert cohort.TIMING_SCOPES in json.loads(audit['user_prompt'])['reading_contract']
    assert cohort.TIMING_SCOPES in gap['system_prompt']
    assert cohort.TIMING_SCOPES in local.Target.model_fields['fixed_before_assignment'].description
    assert reader.fields(case,s)['target_scope_crosscheck']['evaluation_scope']['approval'] is False
    assert wire==before  # Context addition never supplies a value or changes the wire.


def test_unknown_cohort_question_is_located_and_separate_from_consistency():
    case,wire=fixture('observed')
    wire['target']['population_fixed_before_treatment']['value']=None
    wire['assumptions']['consistency']['value']=None
    r=prepared(case,wire);located=entry.gaps(r)
    assert set(located)=={'facts.target.population_fixed_before_treatment','facts.assumptions.consistency'}
    assert located['facts.target.population_fixed_before_treatment']['proposed_questions']==[cohort.QUESTION]
    assert not r['backend_called'] and not r['independent_replay']


@pytest.mark.parametrize('auditor_asks',[False,True])
@pytest.mark.parametrize('cause',['READING_OMISSION','MISSING_IN_SOURCE'])
def test_located_gap_patch_keeps_other_fields_and_full_independent_audit(auditor_asks,cause):
    case,full=fixture('observed');wire=deepcopy(full)
    path='facts.target.population_fixed_before_treatment';wire['target']['population_fixed_before_treatment']['value']=None
    current=deepcopy(wire);calls=[]
    def call(req,stage):
        nonlocal current
        calls.append(stage);body=json.loads(req['user_prompt'])
        if stage=='joint_source_read':return deepcopy(wire)
        if stage=='joint_source_read_retry1':
            assert list(body['output_schema']['properties']['updates']['properties'])==['target.population_fixed_before_treatment']
            current['target']['population_fixed_before_treatment']=deepcopy(full['target']['population_fixed_before_treatment'])
            return dict(binding=body['repair_binding'],updates={'target.population_fixed_before_treatment':current['target']['population_fixed_before_treatment']})
        if 'condition_semantics' in stage:return mocked_inventory(case,current)
        s=reader.inspect(case,current)
        if 'source_audit' in stage:
            rows=[]
            for k,v in reader.fields(case,s).items():
                ask=auditor_asks and current['target']['population_fixed_before_treatment']['value'] is None and k==path
                rows.append(dict(field=k,verdict='NEEDS_CLARIFICATION' if ask else 'MATCH',evidence=v.get('evidence',[]),
                    reason='mock source finding for recovery control-flow test',question=cohort.QUESTION if ask else None))
            return dict(binding=reader.binding(case,s),scientific_approval=False,findings=rows)
        assert stage in ('joint_gap_review','joint_audit_question_review')
        assert list(body['gaps'])==[path]
        evidence=reader.fields(case,reader.inspect(case,full))[path]['evidence'] if cause=='READING_OMISSION' else []
        # The transport may share an identical full reading by reference. Verify
        # the digest independently against the expanded input before echoing it.
        expanded = deepcopy(body['gaps'])
        if expanded[path].get('candidate') == {'$ref':'#/candidate'}:
            assert '[gap-input/2]' in req['system_prompt']
            expanded[path]['candidate'] = body['candidate']
        assert body['binding'] == gaps.binding(case, body['candidate'], expanded)
        return dict(binding=body['binding'],scientific_approval=False,
            findings=[dict(field=path,cause=cause,evidence=evidence,reason='mock gap classification, no scientific approval',
                question=None if cause=='READING_OMISSION' else cohort.QUESTION)])
    report=dict(draft={},draft_sha256=digest({}),checks=[])
    out=entry.prepare(case,report,call)
    assert not out['backend_called'] and not out['independent_replay']
    if cause=='READING_OMISSION':
        assert out['joint_entry']['state']=='REVIEW_REQUIRED'
        patch=out['joint_entry']['attempts'][-1]['field_repair']
        assert patch['paths']==['target.population_fixed_before_treatment'] and patch['independent_full_audit']
        assert 'joint_source_audit_retry1' in calls and 'joint_condition_semantics_retry1' in calls
        expected=deepcopy(wire);expected['target']['population_fixed_before_treatment']=deepcopy(full['target']['population_fixed_before_treatment'])
        assert current==expected
    else:
        assert out['joint_entry']['state']=='NEEDS_INPUT' and out['clarification_questions']==[cohort.QUESTION]
        assert 'joint_source_read_retry1' not in calls and current==wire


def test_unlocated_gap_does_not_guess_a_patch_or_supply_true():
    case,wire=fixture('observed')
    findings=[dict(field='facts',cause='READING_OMISSION',evidence=[],reason='unlocated mismatch')]
    before=deepcopy(wire)
    assert repair.gap_request(case,reader,wire,findings) is None
    assert wire==before


def test_declined_pretreatment_population_still_blocks_execution():
    case,wire=fixture('observed');wire['target']['population_fixed_before_treatment']['value']=False
    r=prepared(case,wire)
    assert r['joint_entry']['state']=='UNSUPPORTED'
    assert r['joint_entry']['reason_code'].startswith('DECLARED_MODEL_EXCLUDES:')
    assert not r['backend_called'] and not r['independent_replay']


@pytest.mark.parametrize('cohort_unknown',[False,True])
@pytest.mark.parametrize('note',[
    'The evaluation selection rule has not been explained.',
    'Two source documents disagree about the outcome period.',
])
def test_sample_source_note_is_reviewed_without_inventing_numeric_law_requirement(cohort_unknown,note):
    from test_symbolic_sample_contracts import obs_sample
    from cfm_id import observational_sample_contract as sample
    case,wire=obs_sample()
    if cohort_unknown:wire['target']['population_fixed_before_treatment']['value']=None
    wire['unresolved']=[dict(source_ids=wire['study']['source_ids'],text=note)]
    r=prepared(case,wire);e=r['joint_entry'];f=e['reading']['facts'];p=e['existing_plan']
    assert f['unresolved']==wire['unresolved'] or f['unresolved'][0]['text']==note
    assert sample.compatible_information(f,p) and not sample.eligible(f,p)
    with pytest.raises(ValueError,match='NOT_ADMITTED'):sample.certificate(f,p)
    assert not r['backend_called'] and not r['independent_replay']
    assert not e.get('input_limitations') and 'condition_review' not in r
    if cohort_unknown:
        assert e['state']=='NEEDS_INPUT' and r['clarification_questions']==[cohort.QUESTION]
        assert set(entry.gaps(r))=={'facts.target.population_fixed_before_treatment'}
    else:
        assert e['reason_code']=='INDEPENDENT_READING_NOTE_REVIEW_REQUIRED'
        assert set(entry.gaps(r))=={'facts.unresolved'}
