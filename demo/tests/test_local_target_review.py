"""A pending condition for one outcome must not approve or block another."""
from copy import deepcopy
import pytest
from cfm_id import local_bundle_entry as local, joint_natural_entry as flow
from cfm_id import condition_decisions
from cfm_id.local_bundle_exchange import operator
from demo.tests.test_local_bundle_entry import fixture, planned, approved
from demo.tests.test_condition_decisions import pending


def prepared_pair(tmp_path, *, reverse=False):
    case,draft,table,s=fixture(tmp_path)
    for i,claim in enumerate(s['targets']):
        claim['value']['outcome']=dict(outcome='是否成功' if i==0 else '每次成本',
            outcome_kind='binary' if i==0 else 'continuous',outcome_unit='0/1' if i==0 else '元',bounds=None)
    s['information'][0]['value']['target_indices']=[0,1]
    pending(s,['finite_means'])
    if reverse:s['targets'].reverse()
    r=planned(case,draft,s)
    r['joint_entry'].update(condition_confirmation_version=condition_decisions.VERSION,
        condition_scope_version=local.CONDITION_SCOPE_VERSION)
    e=r['joint_entry'];r=local.plan(case,flow.base(r,case,e['reading'],e['audit']))
    return case,r


@pytest.mark.parametrize('decision',['UNSURE','DECLINED'])
@pytest.mark.parametrize('reverse',[False,True])
def test_pending_mean_only_blocks_its_unbounded_outcome(tmp_path,decision,reverse):
    case,p=prepared_pair(tmp_path,reverse=reverse);review=approved(p)
    review['decisions']['finite_means']=decision
    r=local.complete(case,p,review);parts=r['joint_entry']['parts']
    good,bad=(1,0) if reverse else (0,1)
    assert parts[good]['state']=='POINT' and parts[good]['independent_replay']
    assert parts[bad]['state']==('REVIEW_REQUIRED' if decision=='UNSURE' else 'UNSUPPORTED')
    assert 'native_evidence' not in parts[bad]
    assert 'finite_means' not in parts[good]['required_review_codes']
    assert parts[bad]['review_decisions']['finite_means']==decision
    assert r['joint_entry']['reading']==p['joint_entry']['reading']
    assert r['joint_entry']['pending_review']==(decision=='UNSURE')
    assert r['joint_entry']['state']=='BUNDLE_INCOMPLETE' and flow.replay(case,r['draft'],r)
    assert not r['estimation_handoff_allowed']
    with pytest.raises(ValueError,match='ALL_TARGETS_REQUIRED'):operator(r)
    forged=deepcopy(r);forged['joint_entry']['parts'][bad]['state']='POINT'
    assert not flow.replay(case,r['draft'],forged)


def test_later_choice_uses_same_source_and_first_formula(tmp_path):
    case,p=prepared_pair(tmp_path);review=approved(p);review['decisions']['finite_means']='UNSURE'
    partial=local.complete(case,p,review)
    complete=local.complete(case,partial,approved(partial))
    assert complete['joint_entry']['state']=='BUNDLE_COMPLETE'
    assert complete['joint_entry']['parts'][0]['summary']['identified_functional']==partial['joint_entry']['parts'][0]['summary']['identified_functional']
    assert complete['joint_entry']['reading']==partial['joint_entry']['reading']
    assert flow.replay(case,complete['draft'],complete)


@pytest.mark.parametrize('code',['targets','information','consistency','randomization','fixed_network'])
@pytest.mark.parametrize('decision',['DECLINED','UNSURE'])
def test_shared_unconfirmed_requirement_still_blocks_every_question(tmp_path,code,decision):
    case,p=prepared_pair(tmp_path);review=approved(p);review['decisions'][code]=decision
    r=local.complete(case,p,review)
    assert not r['backend_called'] and not r.get('proof')
    assert not any(x['state']=='POINT' for x in r['joint_entry']['parts'])


def test_new_prepare_enables_scoped_review_without_changing_math(tmp_path):
    case,draft,table,s=fixture(tmp_path);legacy=planned(case,draft,s)
    expected=local.complete(case,legacy,approved(legacy))
    modern=deepcopy(legacy);modern['joint_entry']['condition_scope_version']=local.CONDITION_SCOPE_VERSION
    e=modern['joint_entry'];modern=local.plan(case,flow.base(modern,case,e['reading'],e['audit']))
    actual=local.complete(case,modern,approved(modern))
    for a,b in zip(expected['joint_entry']['parts'],actual['joint_entry']['parts']):
        assert a['summary']['identified_functional']==b['summary']['identified_functional']
        assert a['target']==b['target']
    assert flow.replay(case,expected['draft'],expected)
    assert flow.replay(case,actual['draft'],actual)


def test_declining_shared_range_derived_mean_is_not_silently_ignored(tmp_path):
    case,draft,table,s=fixture(tmp_path);s['study']['value']['outcome_kind']='binary'
    pending(s,['finite_means'])
    p=planned(case,draft,s);p['joint_entry'].update(condition_confirmation_version=condition_decisions.VERSION,
        condition_scope_version=local.CONDITION_SCOPE_VERSION)
    e=p['joint_entry'];p=local.plan(case,flow.base(p,case,e['reading'],e['audit']))
    assert not next(x for x in p['condition_review']['items'] if x['code']=='finite_means').get('requires_choice')
    review=approved(p);review['decisions']['finite_means']='DECLINED'
    r=local.complete(case,p,review)
    assert not r['backend_called'] and not r.get('proof')
    assert all(x['state']=='UNSUPPORTED' for x in r['joint_entry']['parts'])
