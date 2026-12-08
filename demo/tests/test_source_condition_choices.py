"""Source remains unknown; only an explicit bound decision admits execution."""
from copy import deepcopy
import json
import shutil
import subprocess
from pathlib import Path
import pytest
from cfm_id import joint_natural_entry as flow, source_condition_choices as choices
from cfm_id import iv_natural_entry as iv_entry, observational_effect_entry as obs_entry
from test_symbolic_sample_contracts import iv_sample, obs_sample, iv_prepare, obs_prepare


def prepared(route):
    if route=='iv':
        case,s=iv_sample()
        for c in s['conditions']:
            if c['code'] in ('exclusion_restriction','positive_first_stage'):
                c.update(status='UNKNOWN',statement='',evidence=[])
        old=iv_prepare(case,s);entry=iv_entry
    else:
        case,s=obs_sample()
        s['assumptions']['consistency'].update(value=None,source_ids=[])
        s['sample_arm_support']=None
        old=obs_prepare(case,s);entry=obs_entry
    old['joint_entry'][choices.FLAG]=choices.VERSION
    e=old['joint_entry']
    r=entry.plan(case,flow.base(old,case,e['reading'],e['audit']))
    return case,r,entry


def decision(r,value='ADOPTED'):
    return dict(binding=r['condition_review']['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:value for x in r['condition_review']['items']})


@pytest.mark.parametrize('route',['iv','obs'])
def test_explicit_choice_resumes_without_replacing_original_source(route):
    case,r,entry=prepared(route)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not r['clarification_questions'] and not r['backend_called']
    pending={x['code'] for x in r['condition_review']['items'] if x.get('requires_choice')}
    assert pending==({'exclusion_restriction','positive_first_stage'} if route=='iv' else {'consistency','sample_arm_support'})
    before=deepcopy(r['joint_entry']['reading'])
    review=decision(r);code=sorted(pending)[0];review['decisions'][code]='UNSURE'
    paused=entry.complete(case,r,review)
    assert paused['joint_entry']['state']=='REVIEW_REQUIRED' and not paused['backend_called']
    assert paused['review_record']['decisions'][code]=='UNSURE'
    resumed=entry.complete(case,paused,decision(paused))
    assert resumed['joint_entry']['state']=='POINT' and resumed['independent_replay']
    assert resumed['joint_entry']['reading']==before
    assert resumed['joint_entry']['research_choice_receipt']['origin']=='EXPLICIT_USER_REVIEW'
    assert flow.replay(case,resumed['draft'],resumed)
    altered=deepcopy(resumed);altered['review_record']['decisions'][code]='DECLINED'
    assert not flow.replay(case,altered['draft'],altered)
    altered=deepcopy(resumed);altered['joint_entry']['research_choice_receipt']['choices'].pop(code)
    assert not flow.replay(case,altered['draft'],altered)
    rejected=decision(r);rejected['decisions'][code]='DECLINED'
    stopped=entry.complete(case,r,rejected)
    assert stopped['joint_entry']['completed'] and stopped['joint_entry']['state']=='UNSUPPORTED'
    assert not stopped['backend_called'] and not stopped['estimation_handoff_allowed']


@pytest.mark.parametrize('route',['iv','obs'])
def test_missing_fact_still_requires_answer(route):
    case,r,entry=prepared(route);s=deepcopy(r['joint_entry']['reading'])
    if route=='iv':
        s['information']['value']['jointly_observed']=None
        old=iv_prepare(case,s)
    else:
        wire=s['wire'];wire['information'][0]['sample_scope']['jointly_observed']=None
        old=obs_prepare(case,wire)
    old['joint_entry'][choices.FLAG]=choices.VERSION;e=old['joint_entry']
    out=entry.plan(case,flow.base(old,case,e['reading'],e['audit']))
    assert out['joint_entry']['state']=='NEEDS_INPUT'
    assert out['clarification_questions'] and not out['backend_called']


def test_observational_narrow_scope_cannot_be_expanded_by_a_choice():
    case,r,entry=prepared('obs');f=deepcopy(r['joint_entry']['reading']['facts']);p=r['joint_entry']['existing_plan']
    f['target']['population']=['a','b']
    f['sample_arm_support']=dict(value=None,covered_nodes=['a'],covers_both_requested_arms=True,source_ids=[])
    f['assumptions']['consistency'].update(covered_nodes=['a'])
    _,_,pending=choices.observational_input(r['joint_entry'],f,p)
    assert not pending


@pytest.mark.parametrize('route',['iv','obs'])
def test_result_renderer_shows_explicit_choices_and_preserves_original_status(route):
    if not shutil.which('node'):pytest.skip('Node required')
    case,r,entry=prepared(route);done=entry.complete(case,r,decision(r))
    script=r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const app=fs.readFileSync('app.js','utf8'),report=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx={ModelMath:require('./model-math.js'),esc:x=>String(x).replaceAll('<','&lt;')};vm.createContext(ctx);
vm.runInContext(app.slice(app.indexOf('function jointCertificateHTML('),app.indexOf('function renderRun(')),ctx);
const html=ctx.directAnswerHTML(report);
for(const item of report.condition_review.items.filter(x=>x.requires_choice)){
 assert.ok(html.includes(item.label),item.code);assert.ok(html.includes(item.explanation),item.code);
}
assert.ok(html.includes('本次确认采用'));assert.ok(html.includes('<math '));
assert.ok(!html.includes('0 个对象'));assert.ok(!html.includes('undefined'));
"""
    proc=subprocess.run(['node','-e',script],input=json.dumps(done,ensure_ascii=False),
        cwd=Path(__file__).resolve().parents[1],text=True,encoding='utf8',capture_output=True)
    assert proc.returncode==0,proc.stderr


@pytest.mark.parametrize('route',['iv','obs'])
def test_clarification_handoff_is_only_context_not_approval(route):
    from cfm_id_llm.network_source_route import continuation
    case,r,entry=prepared(route)
    r['clarification_questions']=['这些变量是否在同一批对象上共同记录？']
    later=deepcopy(case);later['sources'].append(dict(source_id='reply',kind='OTHER',text='是同一批对象。'))
    h=continuation(later,case,r)
    assert h and not h['scientific_approval']
    assert h['reply_source_ids']==['reply']
    changed=deepcopy(later);changed['business_question']='Another target'
    assert continuation(changed,case,r) is None
