"""Source and replay tests. All review records here are synthetic fixtures."""
from copy import deepcopy
from fractions import Fraction as F
import pytest

from cfm_id import joint_natural_entry as flow, responsive_policy_bounds as response
from cfm_id.entry_diagnostics import summarize
from cfm_id.joint_query_exchange import packet, check_packet
from cfm_id.condition_comparison import _entries
from cfm_id_llm import network_existing_reading as reader
from cfm_id_llm import information_scope_audit
from cfm_id_llm.compact_study import digest
from cfm_id import network_existing_entry
from demo.tests.test_network_existing_entry import fixture
from demo.tests.joint_fixtures import audit_fields, complete_network_audit


def prepared(case,s,*,current=False):
    s=reader.inspect(case,s)
    ev=s['network']['evidence']
    a=dict(binding=reader.binding(case,s),scientific_approval=False,findings=[
        dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),reason='test fixture',question=None)
        for k,v in reader.fields(s).items()])
    a.update(audit_fields(s),**complete_network_audit(ev,ev[0]['quote']))
    sampled=s['information']['value']['availability']=='FINITE_SAMPLE'
    a.update(information_scope_version=information_scope_audit.VERSION,
        information_scopes=[dict(field='information',nature='FINITE_SAMPLE' if sampled else 'POPULATION',
            statistic='RECORDS' if sampled else 'MEANS',results='SEPARATE_OUTCOMES',
            treatments='FULL_ASSIGNMENT',outcome_nodes=s['information']['value']['outcome_nodes'],evidence=ev)])
    audit=reader.check_audit_current(case,s,a)
    r=dict(version='test',draft={},draft_sha256=digest({}),checks=[])
    if current:
        r=flow.current_protocol(r)
    return network_existing_entry.plan(case,flow.base(r,case,s,audit))


def finish(case,s):
    r=prepared(case,s)
    sheet=r['condition_review']
    return flow.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:'ADOPTED' for x in sheet['items']}))


def example(n=3, shares=('1/3','2/3'), weights=None):
    case,s=fixture()
    text='Fixture. The network is complete. Draw one branch uniformly. Overall plan shares and all assignment means are given.'
    case['sources'][0]['text']=text
    ev=s['family']['evidence']
    ev[0]['quote']=text
    for row in s['conditions']:row['statement']=text
    def claim(v):
        return dict(value=v,evidence=deepcopy(ev))
    nodes=[f'branch-{2*i+1}' for i in range(n)]
    plans=[{unit:int(unit==chosen) for unit in nodes} for chosen in nodes[:len(shares)]]
    s['network']=claim(dict(nodes=nodes,edges=[list(v) for v in zip(nodes,nodes[1:])],
                            complete=True,undirected=True))
    s['design']=claim(dict(kind='complete_randomization_binary_v1',m=1))
    s['information']['value'].update(outcome_nodes=nodes,assignment_cells=deepcopy(plans))
    s['target']=claim(dict(description='Average readiness under the queue-based rule',
        quantity='MEAN',weights=dict(zip(nodes,weights or [str(F(1,n))]*n)),
        components=[dict(assignment=deepcopy(a),probability=p) for a,p in zip(plans,shares)],
        distribution_complete=True,draw_rule=claim('RESPONSIVE'),
        responsive_shares=claim('POLICY_MARGINALS')))
    s['exact_means']=claim([dict(node=node,assignment=deepcopy(z),context=None,
        value=str(F(i+j+1,n+len(plans)))) for j,z in enumerate(plans) for i,node in enumerate(nodes)])
    return case,s


def expected(s):
    t=s['target']['value']
    marginal=lambda a:next(F(c['probability']) for c in t['components'] if c['assignment']==a)
    terms=[(F(t['weights'][r['node']]),marginal(r['assignment']),F(r['value'])) for r in s['exact_means']['value']]
    return (sum(w*max(0,m+p-1) for w,p,m in terms),sum(w*min(m,p) for w,p,m in terms))


@pytest.mark.parametrize('n,shares,weights',[
    (3,('1/3','2/3'),None),(5,('0.4','0.6'),('0','1/4','1/4','1/3','1/6')),
    (4,('1/7','3/7','3/7'),None),(7,('1/10','1/10','3/10','1/2'),None)])
def test_shared_choice_marginals_weights_and_receipt(n,shares,weights):
    case,s=example(n,shares,weights)
    lo,hi=expected(s)
    r=finish(case,s);e=r['joint_entry'];c=e['native_result']['certificate']
    assert e['operation']==response.OPERATION and e['state']=='PARTIAL'
    assert (F(c['lower']),F(c['upper']))==(lo,hi) and not c['sharp']
    assert c['native_certificate']['sharp'] is True
    assert flow.replay(case,r['draft'],r)
    assert not _entries(dict(state=e['state'],direct_verification=r,independent_replay=True))
    assert summarize(r)['method']['id']==response.OPERATION
    p=packet(case,r);h=p['estimate_handoff']
    assert h['target']==e['reading']['target']['value']
    assert not h['sharp'] and not h['queries']
    assert h['identified_functional']['operation']=='CERTIFIED_OUTER_INTERVAL'
    assert check_packet(case['case_id'],p)['query_count']==0


@pytest.mark.parametrize('fixed',[True,False])
@pytest.mark.parametrize('reverse',[True,False])
def test_difference_keeps_order_and_prespecified_comparator(fixed,reverse):
    case,s=example()
    lo,hi=expected(s)
    t=s['target']['value'];side='reference_' if reverse else ''
    base='' if reverse else 'reference_'
    if reverse:
        t['reference_components']=t.pop('components')
        t['reference_draw_rule']=t.pop('draw_rule')
    t['quantity']='DIFFERENCE'
    t[base+'components']=deepcopy(t[side+'components'])
    if fixed:
        t[base+'components']=t[base+'components'][:1]
        t[base+'components'][0]['probability']=None
    else:
        t[base+'draw_rule']=dict(value='PRESPECIFIED_RANDOM',evidence=s['family']['evidence'])
    ref=sum(F(z['probability'] or 1)*F(m['value'])*F(t['weights'][m['node']])
            for z in t[base+'components'] for m in s['exact_means']['value'] if z['assignment']==m['assignment'])
    r=finish(case,s);c=r['proof']['certificate']
    assert (F(c['lower']),F(c['upper']))==((ref-hi,ref-lo)if reverse else (lo-ref,hi-ref))
    assert flow.replay(case,r['draft'],r)


def test_declared_continuous_domain_and_point_collapse():
    case,s=example()
    lo,hi=expected(s)
    st=s['study']['value'];st.update(outcome_kind='continuous',outcome_unit='hours')
    s['outcome_bounds']=dict(value=dict(ranges=[dict(node=None,lower='-1',upper='4',unit='hours',
        range_basis='DECLARED_SUPPORT',period=st['period'],assignment_scope='ALL_ASSIGNMENTS')]),
        evidence=s['study']['evidence'])
    for row in s['exact_means']['value']:
        row['value']=str(5*F(row['value'])-1)
    r=finish(case,s);c=r['proof']['certificate']
    assert (F(c['lower']),F(c['upper']))==(5*lo-1,5*hi-1)
    case,s=example()
    for row in s['exact_means']['value']:row['value']='1'
    r=finish(case,s);c=r['proof']['certificate']
    assert c['status']=='POINT' and c['lower']==c['upper']=='1'
    assert flow.replay(case,r['draft'],r)


@pytest.mark.parametrize('fault',['unknown','sample_shares','no_share','incomplete','sample_means',
    'no_mean','no_support','order','refusal','domain','two_adaptive','bad_menu','sufficiency','unclear'])
def test_block_unlicensed_inputs(fault):
    case,s=example()
    t=s['target']['value']
    if fault=='unknown':t['responsive_shares']['value']='UNKNOWN'
    if fault=='sample_shares':t['responsive_shares']['value']='SAMPLE_FREQUENCIES'
    if fault=='no_share':t['components'][0]['probability']=None
    if fault=='incomplete':t['distribution_complete']=False
    if fault=='sample_means':
        s.pop('exact_means');s['information']['value'].update(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE')
    if fault=='no_mean':s['exact_means']['value'].pop()
    if fault=='no_support':s['design']['value']['m']=2
    if fault=='order':
        s['remaining']=[dict(code='extra',statement='The first plan is always at least as good.',
                             status='ADOPTED',evidence=s['family']['evidence'])]
    if fault=='refusal':s['conditions'][0]['status']='NOT_ADOPTED'
    if fault=='domain':s['study']['value']['outcome_kind']='continuous'
    if fault=='two_adaptive':
        t.update(quantity='DIFFERENCE',reference_draw_rule=t['draw_rule'],reference_components=t['components'])
    if fault=='bad_menu':t['components'][1]['assignment']=deepcopy(t['components'][0]['assignment'])
    if fault=='sufficiency':s['conditions'].append(dict(code='mean_sufficiency',status='ADOPTED',
        evidence=s['family']['evidence'],statement='Outcomes follow local exposure means.'))
    if fault=='unclear':t['draw_rule']['value']='UNRESOLVED';t.pop('responsive_shares')
    r=prepared(case,s)
    assert not r.get('condition_review') and not r['backend_called']
    if fault in ('unknown','no_share','incomplete','unclear'):assert r['clarification_questions']
    if fault in ('sample_shares','order','refusal'):assert not r['clarification_questions']


def test_sample_frequencies_already_rule_out_calculation_even_when_scope_is_unknown():
    case,s=example()
    s['information']['value']['same_scope']=None
    r=deepcopy(s)
    r['target']['value']['responsive_shares']['value']='SAMPLE_FREQUENCIES'
    for row in r['target']['value']['components']:row['probability']=None
    stop=prepared(case,r)
    assert stop['joint_entry']['reason_code']=='RESPONSIVE_SAMPLE_SHARES_ONLY'
    assert not stop['backend_called'] and not stop.get('condition_review')
    # The strict validator still forbids substituting these exact means.
    # The web planner now diagnoses missing scope before substitution.
    from cfm_id.network_policy_population import validate
    with pytest.raises(ValueError,match='EXACT_MEANS_REQUIRE_MATCHED_POPULATION_SOURCE'):
        validate(s)
    gap=prepared(case,s)
    assert gap['joint_entry']['reason_code']=='TARGET_DATA_SCOPE_REQUIRED'
    assert not gap['backend_called'] and not gap.get('condition_review')
    assert set(network_existing_entry.gaps(gap))=={'information'}


@pytest.mark.parametrize('tamper',['source','share','scope','projection','label','outer','inner','review'])
def test_replay_reconstructs_both_the_source_and_the_outer_claim(tamper):
    case,s=example()
    r=deepcopy(finish(case,s));e=r['joint_entry'];c=e['native_result']['certificate']
    if tamper=='source':case['business_question']+=' Changed.'
    if tamper=='share':e['reading']['target']['value']['components'][0]['probability']='1/2'
    if tamper=='scope':e['reading']['target']['value']['responsive_shares']['value']='SAMPLE_FREQUENCIES'
    if tamper=='projection':e['projection']['shares'][0]='1/5'
    if tamper=='label':c['sharp']=True
    if tamper=='outer':c['lower']='0'
    if tamper=='inner':c['native_certificate']['upper_dual']={}
    if tamper=='review':r['review_record']['decisions']['bound_scope']='DECLINED'
    assert not flow.replay(case,r['draft'],r)
    with pytest.raises(ValueError):packet(case,r)


@pytest.mark.parametrize('fields',[('network_completeness_version','network_completeness'),
    ('information_scope_version','information_scopes'),('design_scope_version','design_scope'),
    ('network_premises',)])
def test_no_legacy_audit_for_new_route(fields):
    case,s=example()
    r=finish(case,s)
    for k in fields:del r['joint_entry']['audit'][k]
    assert not flow.replay(case,r['draft'],r)
    with pytest.raises(ValueError):flow.complete(case,r,r['review_record'])


def test_bound_scope_decline_and_missing_citation():
    case,s=example()
    r=prepared(case,s);sheet=r['condition_review']
    decisions={x['code']:'ADOPTED' for x in sheet['items']}
    decisions['bound_scope']='DECLINED'
    review=dict(authority='SYNTHETIC_TEST',binding=sheet['binding'],decisions=decisions)
    rejected=flow.complete(case,r,review)
    assert not rejected['backend_called'] and rejected['joint_entry']['reason_code']=='REVIEW_PREMISE_DECLINED'
    s['target']['value']['responsive_shares']['evidence']=[]
    with pytest.raises(ValueError,match='EVIDENCE_REQUIRED'):reader.inspect(case,s)
