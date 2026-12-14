const assert = require('node:assert/strict');
const test = require('node:test');
const {compare, html} = require('../answer-difference.js');

function binaryIv() {
  const target = {kind:'ATE', treated:1, reference:0};
  const certificate = {kind:'BINARY_IV_SOURCE', target,
    native:{certificate_replayed:true},answer:{status:'PARTIAL',value:['-1/5','2/5']}};
  return {draft:{target:{quantity:'difference',scope:'whole'},status:'PARTIAL',value:[-0.2,0.4]},
    independent_replay:true, joint_entry:{operation:'BINARY_IV_SOURCE',
      reading:{family:{value:'BINARY_IV'},target:{value:target}},state:'PARTIAL',completed:true,
      native_result:{state:'PARTIAL',independent_replay:true,certificate}}};
}

test('compare reported IV endpoints only for the corresponding verified population',()=>{
  const r=binaryIv();
  assert.equal(compare(r).kind,'equal');
  r.draft.value.reverse();
  assert.equal(compare(r).kind,'numbers');
  r.draft.target.scope='compliers';
  assert.equal(compare(r),null);
  r.draft.target.scope='whole';
  r.joint_entry.native_result.certificate.native.certificate_replayed=false;
  assert.equal(compare(r),null);
});

test('a declined IV premise never verifies a model interval',()=>{
  const r=binaryIv();
  Object.assign(r.joint_entry,{completed:false,state:'UNSUPPORTED',reason_code:'IV_PREMISE_NOT_ADOPTED',native_result:null});
  r.independent_replay=false;
  assert.equal(compare(r).kind,'stopped');
  assert.equal(compare(r).checked,undefined);
  r.joint_entry.reason_code='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED';
  assert.equal(compare(r),null);
});

function report() {
  return {
    draft: {answers: [{status:'POINT', value:'0.2'}]},
    independent_replay:true,
    joint_entry: {
      reading:{family:{value:'NETWORK_FINITE_POLICY'}},
      state:'POINT', completed:true,
      native_result:{state:'POINT', independent_replay:true, population_evaluation:{
        state:'EVALUATED_POPULATION_FUNCTIONAL', result:'1/5'}}
    }
  };
}
const view = data => html(data, (zh, en) => en, v => String(v).replaceAll('<', '&lt;'));

test('a pre-clarification number is not a second verified answer', () => {
  for (const code of ['0','1']) {
    const r=binaryIv();
    r.coding_update={reading:{event_code:code}};
    r.draft.value=[-0.9,0.8];
    const original=JSON.stringify(r);
    assert.match(view(r),/Outcome code unknown/);
    assert.doesNotMatch(view(r),/-0\.9/);
    assert.match(view(r),/\[-1\/5, 2\/5\]/);
    r.independent_replay=false;
    assert.doesNotMatch(view(r),/\[-1\/5, 2\/5\]/);
    r.independent_replay=true;
    assert.equal(JSON.stringify(r),original);
  }
});

test('a pending research choice cannot validate a draft or produce a math result', () => {
  for (const r of [binaryIv(),report()]) {
    r.independent_replay=false;
    Object.assign(r.joint_entry,{completed:false,state:'REVIEW_REQUIRED',native_result:null});
    assert.equal(compare(r),null);
    r.condition_review={items:[{requires_choice:true}]};
    assert.equal(compare(r).kind,'review');
    assert.equal(compare(r).checked,undefined);
    assert.match(view(r),/Assumptions pending/);
    assert.doesNotMatch(view(r),/Both give|Same identification/);
  }
});

test('a link-defined group remains unverified even when the model gave a point', () => {
  const r = report();
  r.independent_replay = false;
  r.joint_entry = {state: 'UNSUPPORTED', reading: {family: {value: 'OTHER'}},
                   reason_code: 'WHOLE_PLAN_LINK_DEPENDENT_SCOPE'};
  assert.equal(compare(r).kind, 'scope');
  assert.match(view(r), /Point identified.*Unverified/);
  assert.doesNotMatch(view(r), /assumption was declined/);
  r.joint_entry.reason_code = 'OTHER';
  assert.equal(compare(r), null);
});

test('a preliminary assignment check never turns a refusal into a verified answer', () => {
  const r = report();
  r.independent_replay = false;
  const e = r.joint_entry = {
    state:'UNSUPPORTED', completed:false, reason_code:'REQUIRED_PREMISE_NOT_ADOPTED',
    reading:{family:{value:'NETWORK_FINITE_POLICY'}}, audit:{binding:'study-A'},
    network_checks:{version:'network-input-checks/1', source_binding:'study-A',
      diagnostic_only:true, outcome_count:7, kind:'FULL_PLAN_DESIGN',
      plans:[{draw_probability:'2/9', in_source:true}]}
  };
  assert.equal(compare(r).kind, 'stopped');
  assert.match(view(r), /2\/9.*7 units.*remains unverified/);
  e.network_checks.plans[0].in_source = false;
  assert.match(view(r), /does not cover/);
  e.network_checks.plans[0].draw_probability = '0';
  assert.match(view(r), /rules out/);
  e.audit.binding = 'study-B';
  assert.doesNotMatch(view(r), /rules out|fixed before the draw/);
});

test('links alone never supply the missing draw probability', () => {
  const r = report();
  r.independent_replay = false;
  const e = r.joint_entry = {
    state:'NEEDS_INPUT', reason_code:'SOURCE_AMBIGUITY',
    reading:{family:{value:'NETWORK_LOCAL_BUNDLE'}}, audit:{binding:'study-A'},
    network_checks:{version:'network-input-checks/1', source_binding:'study-A',
      diagnostic_only:true, outcome_count:6, kind:'LOCAL_STRUCTURE',
      missing_parameter:'UNIT_PROBABILITIES', unreachable:[]}
  };
  assert.equal(compare(r).kind, 'waiting');
  assert.match(view(r), /all 6 units/);
  e.network_checks.unreachable = ['A','C'];
  assert.match(view(r), /2 of 6 units/);
  assert.doesNotMatch(view(r), /all 6 units/);
});

test('compare exact values, retain both spellings, do not compare formula text', () => {
  const r = report();
  for (const spelling of ['0.2000',0.2,'2/10','20%']) {
    r.draft.answers[0].value = spelling;
    assert.equal(compare(r).kind,'equal');
    assert.ok(view(r).includes(String(spelling)));
  }
  r.draft.answers[0].value = '0.20000000000000000000001';
  assert.equal(compare(r).kind,'numbers');
  r.draft.answers[0].value = '1/5<script>alert(1)</script>';
  assert.doesNotMatch(view(r), /<script>/);
  assert.equal(compare(r).kind,'calculated');
  r.draft.answers[0].value = null;
  r.draft.answers[0].functional = '0.2';
  r.joint_entry.native_result.population_evaluation.state = 'INCOMPLETE';
  assert.equal(compare(r).kind,'type');
  assert.match(view(r), /equivalence has not been checked/);
});

test('a general negative claim about point identification can agree with bounds', () => {
  const r = report(), a = r.draft.answers[0], e = r.joint_entry;
  e.state = e.native_result.state = 'PARTIAL';
  e.native_result.certificate = {status:'PARTIAL', lower:'-1/4', upper:'3/4', sharp:false};
  assert.equal(compare(r).kind,'different');
  a.status = 'NOT_POINT';
  assert.equal(compare(r).kind,'bounded');
  a.status = 'PARTIAL';
  a.value = ['-25%','75%'];
  const initial = JSON.stringify(r);
  assert.equal(compare(r).kind,'equal');
  assert.match(view(r), /wider/);
  assert.match(view(r), /Outer bounds/);
  assert.match(view(r), /The endpoints match/);
  assert.doesNotMatch(view(r), /Both give the same range/);
  assert.equal(JSON.stringify(r),initial);
  a.value = [-0.25,0.76];
  assert.equal(compare(r).kind,'numbers');
});

test('no comparison by position or promotion of a stale or unverified number', () => {
  for (const mutate of [
    r=>{r.independent_replay=false;},
    r=>{r.joint_entry.native_result.independent_replay=false;},
    r=>{r.joint_entry.completed=false;},
    r=>{r.joint_entry.reading.family.value='DAG_GENERAL';},
    r=>{r.draft.answers.push({status:'POINT'});},
    r=>{r.joint_entry.parts=[{},{}];}
  ]) {
    const r = report();
    mutate(r);
    assert.equal(view(r),'');
  }
  const r=report();
  r.network_update={};
  assert.equal(compare(r).kind,'updated');
  assert.doesNotMatch(view(r),/same value/);
});

test('different assumptions are not a nonidentification proof', () => {
  const r=report(), e=r.joint_entry;
  e.completed=false;
  e.state='NEEDS_INPUT';
  assert.equal(compare(r).kind,'waiting');
  r.clarification_questions=['What is the chance of selection? <img>'];
  assert.match(view(r),/chance of selection\? &lt;img>/);
  e.state='UNSUPPORTED';
  e.reason_code='REQUIRED_PREMISE_NOT_ADOPTED';
  r.draft.answers[0].status='NOT_POINT';
  assert.equal(compare(r).kind,'stopped');
  assert.doesNotMatch(view(r),/1\/5|chance of selection/);
});

test('show a design discrepancy even if numerical answers happen to agree', () => {
  const r=report();
  r.draft.network_facts={assignment:{value:{kind:'fixed',quota:2}}};
  r.joint_entry.reading.design={value:{kind:'complete_randomization_binary_v1',m:3}};
  assert.deepEqual(compare(r).detail,['quota','2','3']);
  assert.match(view(r), /Model 2, study 3/);
  assert.doesNotMatch(view(r),/same value/);
  r.draft.network_facts.assignment.value={kind:'independent', probabilities:{x:'0.5',y:'50%'}};
  r.joint_entry.reading.design.value={kind:'heterogeneous_bernoulli_binary_v1',propensities:{x:'1/2',y:'1/2'}};
  assert.equal(compare(r).detail,null);
  r.joint_entry.reading.design.value.propensities.y='1/3';
  assert.deepEqual(compare(r).detail,['chances',1]);
});

test('reversed contrasts are reported only for compatible state definitions', () => {
  const r=report(), e=r.joint_entry;
  r.draft.answers[0].value=null;
  r.draft.network_facts={exposure:{value:{kind:'count'}},contrast:{value:{left:[1,2],right:[0,2]}}};
  e.operation='NETWORK_LOCAL_BUNDLE';
  e.state='BUNDLE_COMPLETE';
  e.parts=[{state:'POINT',independent_replay:true}];
  e.reading.exposure={value:{grouping:'exact_treated_neighbor_count'}};
  e.reading.targets=[{value:{kind:'CONTRAST',first:{own:0,exposure:2},second:{own:1,exposure:2}}}];
  assert.equal(compare(r).arms,'reverse');
  assert.match(view(r),/opposite orders/);
  r.draft.network_facts.exposure.value.kind='any';
  assert.equal(compare(r).arms,null);
  e.parts[0].independent_replay=false;
  assert.equal(compare(r),null);
});
