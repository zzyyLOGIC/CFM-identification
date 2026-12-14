"""A bound for a relaxation is not a causal sharpness assertion."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import pytest

from test_joint_natural_entry import fixture,prepared as legacy_prepared
from cfm_id import joint_natural_entry as entry, joint_query_exchange as exchange
from cfm_id import network_mean_outer_entry as outer
from cfm_id_llm.compact_study import digest


def pending(status='UNKNOWN'):
    case,s=fixture()
    c=next(c for c in s['conditions'] if c['code']==outer.CODE)
    c.update(status=status,statement='是否还有限制尚未确定',evidence=[] if status=='UNKNOWN' else c['evidence'])
    return case,s


def prepared(case,s):
    r=legacy_prepared(case,s)
    r['joint_entry'][outer.FLAG]=outer.VERSION
    return entry.plan(case,entry.base(r,case,r['joint_entry']['reading'],r['joint_entry']['audit']))


def finish(case,s):
    r=prepared(case,s);sheet=r['condition_review']
    return entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:'ADOPTED' for x in sheet['items']}))


@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED'])
def test_pending_completeness_reports_outer_interval_only(status):
    case,s=pending(status);before=deepcopy(s);r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert s==before
    assert r['independent_replay'] and entry.replay(case,r['draft'],r)
    assert (c['lower'],c['upper'])==('0','3/5')
    assert c['kind']==outer.KIND and c['sharp'] is False and c['sharp_for_original_model'] is False
    assert c['source_completeness']['status']==status and c['model_completeness_adopted'] is False
    assert c['native_certificate']['sharp'] is True  # Exact only for the explicit LP.
    assert outer.CODE not in r['review_record']['decisions']
    assert r['review_record']['decisions']['bound_scope']=='ADOPTED'
    assert r['joint_entry']['bound_scope']['source_completeness']['status']==status
    assert outer.CODE not in r['joint_entry']['unneeded_unknown_slots']
    p=exchange.packet(case,r);receipt=exchange.check_packet(case['case_id'],p)
    assert p['estimate_handoff']['mode']=='REGISTER_CERTIFIED_FUNCTIONAL'
    assert p['estimate_handoff']['identified_functional']['operation']=='CERTIFIED_OUTER_INTERVAL'
    assert not p['estimate_handoff']['sharp'] and receipt['query_count']==0
    assert receipt['estimator_executed'] is False


def test_adopted_completeness_keeps_original_native_result():
    from test_joint_natural_entry import finish as legacy_finish
    case,s=fixture();new=finish(case,s);old=legacy_finish(case,s)
    assert new['joint_entry']['operation']=='FINITE_MEAN_JOINT'
    assert new['joint_entry']['native_result']==old['joint_entry']['native_result']
    assert 'bound_scope' not in new['review_record']['decisions']
    assert exchange.packet(case,new)['estimate_handoff']['mode']=='EXACT_BOUNDS'


@pytest.mark.parametrize('status',['NOT_ADOPTED','CONTRADICTED'])
def test_explicit_rejection_is_not_reinterpreted_as_unknown(status):
    case,s=pending(status);r=prepared(case,s)
    assert r['joint_entry']['state']=='UNSUPPORTED'
    assert r['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'
    assert not r['backend_called']


@pytest.mark.parametrize('field,status,expected',[
    ('randomization','UNKNOWN','NEEDS_INPUT'),
    ('consistency','NOT_ADOPTED','UNSUPPORTED'),
    ('mean_sufficiency','NOT_ADOPTED','UNSUPPORTED'),
    ('fixed_network','CONTRADICTED','UNSUPPORTED')])
def test_other_necessary_premises_keep_their_gates(field,status,expected):
    case,s=pending();c=next(c for c in s['conditions'] if c['code']==field)
    c['status']=status
    if status=='UNKNOWN':c['evidence']=[]
    r=prepared(case,s)
    assert r['joint_entry']['state']==expected and not r['backend_called']


@pytest.mark.parametrize('status,expected',[('ADOPTED','UNSUPPORTED'),('UNDECIDED','NEEDS_INPUT')])
def test_unexpressed_or_pending_extra_restriction_is_not_dropped(status,expected):
    case,s=pending()
    s['remaining']=[dict(code='joint_law',statement='两个对象的潜在结果还必须相互独立',
        status=status,evidence=s['family']['evidence'])]
    r=prepared(case,s)
    assert r['joint_entry']['state']==expected and not r['backend_called']


def test_every_expressible_constraint_survives_and_zero_target_conflict_stops_delivery():
    case,s=pending();s['constraints'][0]['rhs']='4/5'
    r=finish(case,s);assert r['joint_entry']['native_result']['certificate']['upper']=='2/5'
    s['constraints'].append(dict(description='非目标状态均值超过范围',terms=[dict(node='乙',own=0,exposure=0,coefficient='1')],
        relation='GE',rhs='2',status='ADOPTED',evidence=s['family']['evidence']))
    r=finish(case,s)
    assert r['joint_entry']['state']=='INCOMPATIBLE' and entry.replay(case,r['draft'],r)
    with pytest.raises(ValueError,match='INCOMPATIBLE_MODEL_NOT_ESTIMABLE'):exchange.packet(case,r)


def test_unequal_weights_and_reversed_policy_difference_are_preserved():
    case,s=pending();t=s['network_target']['value']
    t.update(first={'甲':0,'乙':0},second={'甲':1,'乙':1},weights={'甲':'1/4','乙':'3/4'})
    r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    # All-off weighted mean in [0,1]; all-on maximum is .75+.25*.2=.8.
    assert (c['lower'],c['upper'])==('-4/5','1')
    assert c['target']==t and entry.replay(case,r['draft'],r)


@pytest.mark.parametrize('change',['sharp','endpoint','source_status','target','native_certificate','scope'])
def test_outer_claim_tampering_fails_even_with_new_wrapper_hash(change):
    case,s=pending();r=finish(case,s);bad=deepcopy(r);c=bad['joint_entry']['native_result']['certificate']
    if change=='sharp':c['sharp']=True
    elif change=='endpoint':c['upper']='1'
    elif change=='source_status':c['source_completeness']['status']='ADOPTED'
    elif change=='target':c['target']['weights']={'甲':'1','乙':'0'}
    elif change=='native_certificate':c['native_certificate']['upper']='1'
    else:c['bound_scope']='EXACT_IDENTIFIED_SET'
    c.pop('certificate_sha256');c['certificate_sha256']=digest(c)
    bad['proof']['certificate']=deepcopy(c)
    assert not entry.replay(case,bad['draft'],bad)
    with pytest.raises(ValueError,match='JOINT_REPLAY_REQUIRED'):exchange.packet(case,bad)


def test_old_record_without_version_retains_pending_review():
    case,s=pending('UNDECIDED');r=legacy_prepared(case,s);sheet=r['condition_review']
    result=entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:('UNSURE' if x['code']==outer.CODE else 'ADOPTED') for x in sheet['items']}))
    assert result['joint_entry']['operation']=='FINITE_MEAN_JOINT'
    assert not result['backend_called'] and not result['independent_replay']


def test_sample_means_and_unreviewed_bound_scope_still_do_not_execute():
    case,s=pending();s['mean_information']['value']['kind']='FINITE_SAMPLE'
    r=prepared(case,s);assert r['joint_entry']['state']=='NEEDS_INPUT' and not r['backend_called']
    case,s=pending();r=prepared(case,s);sheet=r['condition_review']
    r=entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:('UNSURE' if x['code']=='bound_scope' else 'ADOPTED') for x in sheet['items']}))
    assert not r['backend_called'] and not r['independent_replay']


def test_outer_certificate_formula_and_scope_render_together():
    if not shutil.which('node'):pytest.skip('Node required')
    case,s=pending();r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const app=fs.readFileSync('app.js','utf8'),c=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx={ModelMath:require('./model-math.js'),esc:String};vm.createContext(ctx);
vm.runInContext(app.slice(app.indexOf('function jointCertificateHTML('),app.indexOf('function directAnswerHTML(')),ctx);
const out=ctx.jointCertificateHTML(c);assert.match(out,/<math /);
assert.match(out,/不声称上下界最紧/);assert.doesNotMatch(out,/undefined|katex-error/);
assert.match(ctx.jointCertificateHTML({...c,status:'INCOMPATIBLE'}),/没有共同解/);
'''
    p=subprocess.run(['node','-e',script],input=json.dumps(c),cwd=Path(__file__).resolve().parents[1],
        text=True,encoding='utf8',capture_output=True)
    assert p.returncode==0,p.stderr


def test_finite_model_comparison_does_not_unwrap_the_outer_claim():
    from cfm_id.condition_comparison import ConditionComparison
    from demo.backend.condition_comparisons import normalized_result
    case,s=pending();r=finish(case,s)
    view=ConditionComparison().prepare(normalized_result(r),context={'problem':case})
    assert view['available'] is False and view['targets']==[]
    assert '暂不支持条件对照' in view['message']


def current_audit(result, reading):
    from demo.tests.test_design_scope_audit import audit_fields
    from cfm_id_llm.network_completeness_audit import VERSION
    audit = deepcopy(result['joint_entry']['audit'])
    audit.update(audit_fields(reading))
    evidence = deepcopy(reading['network']['evidence'])
    audit.update(network_completeness_version=VERSION,
        network_completeness=dict(basis='COMPLETE_DECLARED', evidence=evidence,
                                  coverage_statement=evidence[0]['quote']))
    return audit


def test_audited_refusal_stops_before_unrelated_clarification():
    case,s=pending();next(c for c in s['conditions'] if c['code']=='mean_sufficiency')['status']='NOT_ADOPTED'
    a=current_audit(prepared(case,s),s)
    finding=next(x for x in a['findings'] if x['field']=='mean_information')
    finding.update(verdict='NEEDS_CLARIFICATION',reason='这份均值表的汇总方式不明确',question='这些均值如何汇总？')
    calls=[]
    def call(request,stage):
        calls.append(stage)
        if stage=='joint_source_read':return s
        assert stage=='joint_source_audit';return a
    result=entry.prepare(case,dict(draft={},draft_sha256=digest({})),call)
    assert calls==['joint_source_read','joint_source_audit']
    assert result['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'
    assert result['joint_entry']['audited_stopping_conditions'][0]['code']=='mean_sufficiency'
    assert not result['clarification_questions'] and not result['backend_called']
    assert any(x['verdict']=='NEEDS_CLARIFICATION' for x in result['joint_entry']['audit']['findings'])


@pytest.mark.parametrize('field',['family','conditions.3'])
def test_unconfirmed_refusal_or_family_cannot_trigger_audited_stop(field):
    case,s=pending();next(c for c in s['conditions'] if c['code']=='mean_sufficiency')['status']='NOT_ADOPTED'
    r=prepared(case,s)
    next(x for x in r['joint_entry']['audit']['findings'] if x['field']==field)['verdict']='NEEDS_CLARIFICATION'
    assert entry.audited_premise_stop(case,r) is None


def test_audited_extra_restriction_explains_incomplete_model_without_asking():
    case,s=pending('CONTRADICTED')
    s['remaining']=[dict(code='joint_law',statement='两个对象的潜在结果还必须相互独立',
        status='ADOPTED',evidence=s['family']['evidence'])]
    r=prepared(case,s);a=current_audit(r,s)
    calls=[]
    def call(request,stage):
        calls.append(stage)
        if stage=='joint_source_read':return s
        assert stage=='joint_source_audit';return a
    result=entry.prepare(case,dict(draft={},draft_sha256=digest({})),call)
    assert calls==['joint_source_read','joint_source_audit']
    assert result['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    assert '相互独立' in result['joint_entry']['message']
    assert not result['clarification_questions'] and not result['backend_called']
    next(x for x in a['findings'] if x['field']=='remaining.0')['verdict']='NEEDS_CLARIFICATION'
    next(x for x in a['findings'] if x['field']=='conditions.4')['verdict']='NEEDS_CLARIFICATION'
    r['joint_entry']['audit']=a
    assert entry.audited_premise_stop(case,r) is None
