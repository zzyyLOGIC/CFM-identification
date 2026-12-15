from copy import deepcopy
import json
import pytest
from cfm_id_llm import design_scope_audit as scope, local_bundle_reading as reader
from demo.tests.test_local_bundle_entry import fixture


from demo.tests.joint_fixtures import audit_fields


@pytest.mark.parametrize('process,evidence,prior,expected', [
    ('NONRANDOM_ALLOCATION',True,'MATCH','MATCH'),
    ('NONRANDOM_ALLOCATION',True,'READING_ERROR','READING_ERROR'),
    ('NONRANDOM_ALLOCATION',False,'MATCH','READING_ERROR'),
    ('UNKNOWN',True,'MATCH','READING_ERROR'),
    ('RANDOMIZED',True,'MATCH','READING_ERROR'),
    ('CONFLICTING',True,'MATCH','READING_ERROR'),
])
def test_nonrandom_assignment_with_null_design_needs_independent_support(process,evidence,prior,expected):
    from demo.tests.policy_fixtures import fixture as study
    from cfm_id_llm import network_existing_reading as policy
    case,s=study(observational=True)
    ev=s['family']['evidence']
    s['design']=dict(value=None,evidence=ev)
    s=policy.inspect(case,s)
    prompt=policy.audit_request(case,s)
    schema=json.loads(prompt['user_prompt'])['output_schema']
    assert 'design_scope' in schema['required'] and 'design' in policy.fields(s)
    assert 'missing_parameter' not in schema['properties']['design_scope']['properties']
    raw=dict(basis=process,evidence=ev if evidence else [])
    original=dict(findings=[dict(field='design',verdict=prior,evidence=ev,question=None)])
    checked=scope.check(case,s,deepcopy(original),scope.VERSION,raw,current=True)
    assert checked['findings'][0]['verdict']==expected
    assert s['design']['value'] is None
    with pytest.raises(ValueError,match='DESIGN_SCOPE_AUDIT_REQUIRED'):
        scope.check(case,s,deepcopy(original),None,None,current=True)
    with pytest.raises(ValueError):
        scope.check(case,s,deepcopy(original),scope.VERSION,dict(raw,evidence=[dict(source_id='invented')]),current=True)


@pytest.mark.parametrize('kind',['trial','regime-conflict','proposed-design'])
def test_nonrandom_receipt_never_authorizes_a_lottery(kind):
    from demo.tests.policy_fixtures import fixture as study
    case,s=study(observational=kind!='trial')
    ev=s['family']['evidence']
    s['design']=dict(value=None,evidence=ev)
    if kind=='regime-conflict':
        s['study']['value']['regime']='EXPERIMENTAL'
    if kind=='proposed-design':
        s['design']=study()[1]['design']
    audit=dict(findings=[dict(field='design',verdict='MATCH',evidence=ev,question=None)])
    with pytest.raises(ValueError):
        scope.check(case,s,audit,scope.VERSION,dict(basis='NONRANDOM_ALLOCATION',evidence=ev),current=True)


@pytest.mark.parametrize('text',[
    '每家有一半机会使用，每家分别抽签。',
    '这次四家恰好选中两家。',
    '完整分配与各家的潜在结果独立。',
    '各站不是独立抽签，先选一个总名额。',
    '尚未确定各站是否独立抽签。',
    'Assignments are not independent.',
    '不假设各家独立抽签。',
    '没有说明各站独立分配。',
    '没有采用分别独立抽签的方案。',
    '尚未决定这十个对象是否分别独立抽签。',
    'We do not know whether stores are assigned independently.',
    '未采用独立抽签，统一选定三家。',
    '独立抽签吗？',
    '能否让这些对象独立抽签还未决定。',
])
def test_marginal_realization_and_randomization_do_not_declare_independence(text):
    assert not scope.explicit_independence([dict(quote=text)])


@pytest.mark.parametrize('text',[
    '每个网点在6月前独立抽签，各有1/2概率。',
    '各店的抽签相互独立，概率不一定相同。',
    '独立伯努利分配。',
    '十二家单位分别独立抽签。',
    '九个社区各自独立掷硬币决定分配。',
    'Each store is assigned independently.',
    '各家独立掷公平硬币决定是否启用，四家的硬币相互独立。',
    '还没确定是否明天开通，各站的抽签相互独立。',
    '六个对象独立抽签启用服务。',
    'A、B、C独立抽签，机会分别是0.2、0.4、0.6。',
    '20个学校独立地抽签。',
])
def test_explicit_joint_rule_anchor(text):
    assert scope.explicit_independence([dict(quote=text)])


def test_false_match_with_marginal_only_quote_cannot_approve_design(tmp_path):
    from demo.tests.test_information_scope_audit import source_audit
    case,d,t,s=fixture(tmp_path)
    law=next(x for x in case['sources'] if x['source_id']=='law')
    law['text']='每家分别抽签，各有1/3机会。完整安排独立于潜在结果。'
    s['design']['evidence']=[dict(source_id='law',quote=law['text'])]
    s=reader.inspect(case,s); a=source_audit(case,s)
    checked=reader.check_audit_current(case,s,a)
    finding=next(f for f in checked['findings'] if f['field']=='design')
    assert finding['verdict']=='READING_ERROR' and finding['question'] is None
    # A source auditor that acknowledges the missing joint rule asks one concrete question.
    a['design_scope'].update(basis='MARGINAL_CHANCES_ONLY',rule='UNKNOWN')
    checked=reader.check_audit_current(case,s,a)
    finding=next(f for f in checked['findings'] if f['field']=='design')
    assert finding['verdict']=='NEEDS_CLARIFICATION' and finding['question']==scope.QUESTION
    assert s['design']['value']['kind']=='heterogeneous_bernoulli_binary_v1'  # Never edit model facts to pass.


def test_design_contract_current_required_historical_preserved_and_shared(tmp_path):
    from demo.tests.test_information_scope_audit import source_audit
    from cfm_id_llm import joint_reading,network_existing_reading
    c,d,t,s=fixture(tmp_path);s=reader.inspect(c,s);a=source_audit(c,s)
    a.pop('design_scope');a.pop('design_scope_version')
    assert reader.check_audit(c,s,a)
    with pytest.raises(ValueError,match='DESIGN_SCOPE_AUDIT_REQUIRED'):reader.check_audit_current(c,s,a)
    for module in (reader,joint_reading):
        request=joint_reading.audit_request(c,s,field_catalog=reader.fields(s)) if module is joint_reading else module.audit_request(c,s)
        assert 'design_scope' in json.loads(request['user_prompt'])['output_schema']['required']
    from demo.tests.test_network_existing_entry import fixture as policy_fixture
    c,s=policy_fixture()
    request=network_existing_reading.audit_request(c,s)
    assert 'design_scope' in json.loads(request['user_prompt'])['output_schema']['required']


def test_explicit_source_rule_different_from_candidate_and_prior_error_preserved(tmp_path):
    from demo.tests.test_information_scope_audit import source_audit
    c,d,t,s=fixture(tmp_path);s=reader.inspect(c,s);a=source_audit(c,s)
    a['design_scope']['rule']='FIXED_TOTAL'
    assert next(x for x in reader.check_audit_current(c,s,a)['findings'] if x['field']=='design')['verdict']=='READING_ERROR'
    f=next(x for x in a['findings'] if x['field']=='design');f.update(verdict='READING_ERROR',reason='Another source mismatch')
    assert next(x for x in reader.check_audit_current(c,s,a)['findings'] if x['field']=='design')['reason']=='Another source mismatch'


def test_fixed_quota_does_not_require_or_infer_independence(tmp_path):
    from demo.tests.test_information_scope_audit import source_audit
    c,d,t,s=fixture(tmp_path)
    law=next(x for x in c['sources'] if x['source_id']=='law')
    law['text']='四站每次等概率抽取恰好两站，不是各站独立抽签。'
    s['design']=dict(value=dict(kind='complete_randomization_binary_v1',m=2),
        evidence=[dict(source_id='law',quote=law['text'])])
    s=reader.inspect(c,s);a=source_audit(c,s)
    for event in a['local_target_events']:
        event.update(remaining_basis='UNRESOLVED', remaining_evidence=event['evidence'])
    assert next(x for x in reader.check_audit_current(c,s,a)['findings'] if x['field']=='design')['verdict']=='MATCH'
    assert a['design_scope']['rule']=='FIXED_TOTAL'


@pytest.mark.parametrize('quote,expected', [
    ('We used a random draw for each school. Each had a 25% chance, independently of the other schools.', True),
    ('We drew for every hospital. Each had a 60% chance, independently of the other hospitals.', True),
    ('We made a draw per site, independently of the other sites.', True),
    ('The assignments were independent of each other.', True),
    ('The coin flips were independent of each other and of how sales would change.', True),
    ('Draws are independent of one another as well as of prior demand.', True),
    ('All assignments were independent from one another and from staffing.', True),
    ('The assignments would be independent of each other and of demand.', False),
    ('The draws were not independent of each other and of demand.', False),
    ('The draws were independent of each other and of demand only within sites.', False),
    ('The assignments were independent of each other and of demand unless quotas applied.', False),
    ('The draws were independent of demand and of what sales would be.', False),
    ('The draws were independent of each other and of demand?', False),
    ('Scores were independent of each other and of assignments.', False),
    ('Each clinic got its own fair coin toss, independent of all the others.', True),
    ('Every school received a random draw, independent of the others.', True),
    ('Each assignment was independent of all the others.', True),
    ('Each office was given a coin flip, independent of all other offices.', True),
    ('Each unit had a 50% chance, independent of all the others.', False),
    ('Each outcome had a random draw, independent of the others.', False),
    ('Each site had a draw, independent of all the others’ outcomes.', False),
    ('Each site had a draw and a rating, independent of the others.', False),
    ('Each site had a draw, not independent of the others.', False),
    ('Was each site given a draw, independent of all the others?', False),
    ('They were assigned independently of one another.', True),
    ('Each had a 25% chance. The choice was up to managers.', False),
    ('The assignments were independent of the potential outcomes.', False),
    ('We made a draw per site, independently of the other sites’ results.', False),
    ('We drew for each site. Each had a 10% chance, independently of the other factors.', False),
    ('Each site was assigned independently of the managers.', False),
    ('A random draw for each site. Each had a chance, not independently of the other sites.', False),
    ('We made a draw for each site. Did each get a chance, independently of the other sites?', False),
    ('Were sites assigned independently?', False),
    ('The chance was 0.25, but the number of slots was fixed.', False),
])
def test_independence_referent_and_punctuation(quote, expected):
    assert scope.explicit_independence([dict(quote=quote)]) is expected


@pytest.mark.parametrize('unit, plural', [
    ('factory', 'factories'), ('clinic', 'clinics'), ('branch', 'branches'),
    ('service desk', 'service desks'), ('district', 'districts')])
@pytest.mark.parametrize('event, events', [
    ('draw', 'draws'), ('assignment', 'assignments'), ('lottery', 'lotteries'),
    ('coin toss', 'coin tosses'), ('coin flip', 'coin flips')])
def test_cross_unit_independence_requires_the_same_allocation_on_both_sides(unit, plural, event, events):
    def check(text):
        return scope.explicit_independence([dict(quote=text)])
    left = f"Each {unit}'s {event}"
    right = f"the other {plural}' {events}"
    assert check(f"{left} is independent of {right}.")
    assert check(f"Every {unit}’s {event} was independent from all other {plural}’ {events}.")
    assert check(f"The {event} for each {unit} is independent of the {events} for all other {plural}.")
    for wrong in (f"the other {plural}' outcomes", f"other {plural}' probabilities",
                  f"the other providers' {events}", f"one other {unit}'s {event}",
                  f"the other {plural}' {events} within a region"):
        assert not check(f"{left} is independent of {wrong}.")
    assert not check(f"{left} is not independent of {right}.")
    assert not check(f"{left} is independent of {right}?")
    assert not check(f"We might decide that {left} is independent of {right}.")
    assert not check(f"Each {unit}'s revenue is independent of {right}.")
    assert not check(f"Each score's {event} is independent of the other scores' {events}.")


def _checked_allocation(tmp_path, statement, change=None, treatment="priority access", outcome="response time"):
    from demo.tests.test_information_scope_audit import source_audit
    case, _, table, reading = fixture(tmp_path)
    law = next(x for x in case['sources'] if x['source_id'] == 'law')
    law['text'] = statement
    reading['design']['evidence'] = [dict(source_id='law', quote=statement)]
    reading['design']['value']['propensities'] = dict.fromkeys(table.nodes, '3/8')
    reading['study']['value'].update(treatment=treatment, outcome=outcome)
    if change == 'different chance':
        reading['design']['value']['propensities'][table.nodes[0]] = '1/2'
    reading = reader.inspect(case, reading)
    audit = source_audit(case, reading)
    f = next(x for x in audit['findings'] if x['field'] == 'design')
    if change == 'different source':
        f['evidence'] = reading['study']['evidence']
    elif change == 'independent objection':
        f.update(verdict='READING_ERROR', reason='Does not represent recorded treatment')
    elif change == 'missing rule':
        audit['design_scope'].update(basis='MARGINAL_CHANCES_ONLY', rule='UNKNOWN')
    elif change == 'wrong mechanism':
        audit['design_scope'].update(rule='FIXED_TOTAL')
    answer = reader.check_audit_current(case, reading, audit)
    return next(x for x in answer['findings'] if x['field'] == 'design')


@pytest.mark.parametrize('statement', [
    'Every clinic independently receives priority access with a 37.5% chance.',
    'Each counter independently had a 37.5 percent probability of getting priority access.',
    'Each customer has an independent 37.5% chance of receiving priority access.',
    'We enabled priority access independently for every department with a 37.5% probability.',
    'The app turns priority access on independently at each office with a 37.5% chance.',
    'They switched on priority access independently in every division with a 37.5% chance.',
])
def test_per_unit_allocation_with_explicit_probability(tmp_path, statement):
    assert _checked_allocation(tmp_path, statement)['verdict'] == 'MATCH'


@pytest.mark.parametrize('chance', [
    'three in eight', '3 in 8', 'three out of eight', '3-out-of-8',
    '3/8', '6 / 16', 'three-in-eight', '0.375',
])
def test_equal_rational_allocation_chances_have_the_same_source_check(tmp_path, chance):
    text = f'Every day, each counter independently has a {chance} chance of receiving priority access.'
    assert _checked_allocation(tmp_path, text)['verdict'] == 'MATCH'


@pytest.mark.parametrize('statement', [
    'Each counter had a three in eight chance of getting priority access.',
    'Every counter independently had a one in eight chance of getting priority access.',
    'Each counter independently has a three in eight chance of getting a new client.',
    'Each counter independently had a 3/0 chance of receiving priority access.',
    'Each office independently gets priority access with a 0.3751 probability.',
    'We cannot say each office independently had a 3/8 chance of getting priority access.',
    'Each office has a 3/8 chance of getting priority access, independent of sales.',
    'Each counter independently has a three in eight chance of getting priority access within a quota.',
    'With a 2/3 chance of opening, each counter independently has a 3/8 chance of getting priority access.',
    'We gave three out of eight counters priority access.',
    'Each counter independently had a roughly 3/8 chance of getting priority access.',
])
def test_a_ratio_is_not_evidence_for_the_wrong_allocation(tmp_path, statement):
    assert _checked_allocation(tmp_path, statement)['verdict'] == 'READING_ERROR'


@pytest.mark.parametrize('statement', [
    'Each clinic receives priority access with a 37.5% chance.',
    'Every clinic independently reports priority access with a 37.5% chance.',
    'Each office independently gets a bonus with a 37.5% chance.',
    'Each office independently gets standard access with a 37.5% chance.',
    'If each office independently gets priority access with a 37.5% chance.',
    'Each office independently gets priority access with a 75% chance.',
    'Each office independently gets priority access.',
    'Every office gets priority access independently of its revenue with a 37.5% chance.',
    'It is unclear whether every office independently gets priority access with a 37.5% chance.',
    'It is not true that each office independently gets priority access with a 37.5% chance.',
    'Only if each office independently gets priority access with a 37.5% chance.',
    'Each office independently gets priority access with a 37.5% chance?',
    'Within a fixed quota each office independently gets priority access with a 37.5% chance.',
    'Each office independently gets priority access with a 37.5% chance subject to available places.',
    'Managers independently chose priority access for each office with a 37.5% chance.',
    'Each office has a 37.5% chance. Staff calculated the cost independently.',
])
def test_business_wording_cannot_replace_an_explicit_joint_rule(tmp_path, statement):
    assert _checked_allocation(tmp_path, statement)['verdict'] == 'READING_ERROR'


@pytest.mark.parametrize('fault', [
    'different chance', 'different source', 'independent objection', 'missing rule', 'wrong mechanism',
])
@pytest.mark.parametrize('chance', ['37.5%', 'three in eight', '3/8'])
def test_new_wording_still_requires_a_matching_full_audit(tmp_path, fault, chance):
    text = f'Each counter independently gets priority access with a {chance} chance.'
    observed = _checked_allocation(tmp_path, text, fault)
    assert observed['verdict'] == ('NEEDS_CLARIFICATION' if fault == 'missing rule' else 'READING_ERROR')
    if fault == 'independent objection':
        assert observed['reason'] == 'Does not represent recorded treatment'


def test_probability_describing_outcome_is_not_assignment_evidence(tmp_path):
    text = 'Every clinic independently gets a response with a 37.5% chance.'
    assert _checked_allocation(tmp_path, text, treatment='response service')['verdict'] == 'READING_ERROR'
