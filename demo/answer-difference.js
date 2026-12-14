// Read-only comparison of a model draft with an independently replayed result.
// Never infer a number from prose, an estimator output or the model's formula.
const AnswerDifference = (() => {
  'use strict';

  function rational(input) {
    if (typeof input !== 'string' && typeof input !== 'number') return null;
    if (typeof input === 'number' && Math.abs(input) > Number.MAX_SAFE_INTEGER) return null;
    const s = String(input).trim();
    if (!s || s.length > 96) return null;
    const m = /^([+-]?)(\d+)(?:\.(\d+)|\/([1-9]\d*))?(%)?$/.exec(s);
    if (!m) return null;
    let n = BigInt(m[2] + (m[3] || '')) * (m[1] === '-' ? -1n : 1n);
    let d = BigInt(m[4] || '1' + '0'.repeat((m[3] || '').length)) * (m[5] ? 100n : 1n);
    let a = n < 0 ? -n : n, b = d;
    while (b) [a, b] = [b, a % b];
    return d === a ? String(n / a) : String(n / a) + '/' + String(d / a);
  }

  function value(status, raw) {
    if (status === 'POINT') return rational(raw);
    if (status !== 'PARTIAL') return null;
    const pair = Array.isArray(raw) ? raw : [raw?.lower, raw?.upper];
    if (pair.length !== 2) return null;
    const ends = pair.map(rational);
    return ends.includes(null) ? null : '[' + ends.join(', ') + ']';
  }

  function differenceInArms(facts, reading) {
    const arms = facts?.contrast?.value, list = reading?.targets;
    if (!arms || !Array.isArray(list) || list.length !== 1 ||
        facts.exposure?.value?.kind !== 'count' ||
        reading.exposure?.value?.grouping !== 'exact_treated_neighbor_count') return null;
    const target = list[0]?.value;
    if (target?.kind !== 'CONTRAST' || !target.first || !target.second ||
        ![arms.left, arms.right].every(v => Array.isArray(v) && v.length === 2 && v.every(Number.isInteger))) return null;
    const same = (arr, state) => arr[0] === state.own && arr[1] === state.exposure;
    if (same(arms.left, target.first) && same(arms.right, target.second)) return null;
    return same(arms.left, target.second) && same(arms.right, target.first) ? 'reverse' : 'states';
  }

  function verified(entry, replay) {
    if (replay !== true || entry.completed !== true || entry.native_result?.independent_replay !== true) return null;
    const native = entry.native_result;
    if (entry.operation === 'NETWORK_LOCAL_BUNDLE') {
      const parts = entry.parts;
      if (entry.state !== 'BUNDLE_COMPLETE' || !Array.isArray(parts) || parts.length !== 1 ||
          parts[0]?.state !== 'POINT' || parts[0]?.independent_replay !== true) return null;
      return {status: 'POINT', number: null};
    }
    if (entry.state !== native.state) return null;
    if (entry.operation === 'BINARY_IV_SOURCE') {
      const c = native.certificate;
      if (c?.kind !== entry.operation || c.answer?.status !== entry.state ||
          c.native?.certificate_replayed !== true || !['POINT','PARTIAL'].includes(entry.state)) return null;
      return {status:entry.state, number:value(entry.state, c.answer.value)};
    }
    if (entry.state === 'POINT') {
      const ev = native.population_evaluation;
      return {status: 'POINT', number: ev?.state === 'EVALUATED_POPULATION_FUNCTIONAL' ? value('POINT', ev.result) : null};
    }
    const c = native.certificate;
    if (entry.state === 'PARTIAL' && c?.status === 'PARTIAL') {
      return {status: 'PARTIAL', number: value('PARTIAL', c), outer: c.sharp === false};
    }
    return null;
  }

  // Compare only explicit, like-for-like fields. Do not pair several queries by position.
  function designDifference(draft, reading) {
    const given = draft?.assignment?.value, read = reading?.design?.value;
    if (!given || !read) return null;
    if (given.kind === 'fixed' && read.kind === 'complete_randomization_binary_v1') {
      const a = rational(given.quota), b = rational(read.m);
      return a && b && a !== b ? ['quota', a, b] : null;
    }
    if (given.kind !== 'independent' || read.kind !== 'heterogeneous_bernoulli_binary_v1') return null;
    const a = given.probabilities, b = read.propensities;
    if (!a || !b || Array.isArray(a) || Array.isArray(b) ||
        typeof a !== 'object' || typeof b !== 'object') return null;
    const ids = Object.keys(a);
    if (!ids.length || ids.length !== Object.keys(b).length ||
        !ids.every(k => Object.hasOwn(b, k) && rational(a[k]) && rational(b[k]))) return null;
    const unequal = ids.filter(k => rational(a[k]) !== rational(b[k]));
    if (!unequal.length) return null;
    const uniform = v => new Set(ids.map(k => rational(v[k]))).size === 1;
    return uniform(a) && uniform(b) ? ['chance', rational(a[ids[0]]), rational(b[ids[0]])]
      : ['chances', unequal.length];
  }

  function compare(report) {
    const entry = report?.joint_entry;
    const linkLimit = entry?.reason_code === 'WHOLE_PLAN_LINK_DEPENDENT_SCOPE' &&
      entry.state === 'UNSUPPORTED' && !entry.completed && !report.independent_replay;
    const iv = entry?.operation === 'BINARY_IV_SOURCE' && entry.reading?.family?.value === 'BINARY_IV';
    if (!entry || !(iv || linkLimit || entry.reading?.family?.value?.startsWith?.('NETWORK_'))) return null;
    const draft = report.draft?.answer ?? report.draft;
    const answers = iv && draft?.status && !draft.answers ? [draft] :
      Array.isArray(draft) ? draft : draft?.answers || draft?.network_facts?.answers;
    if (!Array.isArray(answers) || answers.length !== 1 || (entry.parts?.length || 0) > 1) return null;
    const a = answers[0];
    if (!['POINT','PARTIAL','NEEDS_INPUT','NO_USEFUL_ID','NOT_IDENTIFIED','NOT_COVERED',
          'NOT_POINT','INCOMPATIBLE','UNDEFINED'].includes(a?.status)) return null;
    const model = {status: a.status, number: value(a.status, a.value)};
    if (model.number) {
      const pair = Array.isArray(a.value) ? a.value : [a.value?.lower, a.value?.upper];
      model.display = a.status === 'POINT' ? String(a.value) : '[' + pair.join(', ') + ']';
    }
    if (linkLimit) return {kind: 'scope', model};
    if (iv && entry.reason_code === 'IV_PREMISE_NOT_ADOPTED' && entry.state === 'UNSUPPORTED' &&
        !entry.completed && !report.independent_replay) return {kind:'stopped', model};
    const checked = verified(entry, report.independent_replay);
    if (report.network_update || report.coding_update) {
      return {kind: 'updated', model, checked, pending: entry.state === 'REVIEW_REQUIRED'};
    }
    if (!checked) {
      if (entry.completed === true) return null;
      if (entry.state === 'REVIEW_REQUIRED' && !report.independent_replay &&
          report.condition_review?.items?.some(item => item.requires_choice === true)) {
        return {kind:'review', model, pending:true};
      }
      if (['REQUIRED_PREMISE_NOT_ADOPTED','REVIEW_PREMISE_DECLINED'].includes(entry.reason_code)) return {kind: 'stopped', model};
      if (entry.state === 'NEEDS_INPUT') return {kind: 'waiting', model};
      if (entry.state === 'BUNDLE_INCOMPLETE') return {kind: 'incomplete', model};
      return null;
    }
    if (iv) {
      // A matching endpoint does not establish that two populations,
      // intervention directions or proofs agree.
      const target = entry.native_result.certificate.target;
      const scope = {ATE:'whole', LATE:'compliers'}[target?.kind];
      if (!scope || a.target?.quantity !== 'difference' || a.target.scope !== scope ||
          target.kind !== entry.reading.target?.value?.kind) return null;
      return {kind:model.status !== checked.status ? 'different' :
        model.number && checked.number ? (model.number === checked.number ? 'equal' : 'numbers') :
        checked.number ? 'calculated' : 'type', model, checked, endpointsOnly:true};
    }
    const detail = designDifference(draft.network_facts, entry.reading);
    const arms = differenceInArms(draft.network_facts, entry.reading);
    let kind = 'type';
    if (model.status === 'NOT_POINT' && checked.status === 'PARTIAL') kind = 'bounded';
    else if (model.status !== checked.status) kind = 'different';
    else if (model.number && checked.number) kind = model.number === checked.number ? 'equal' : 'numbers';
    else if (checked.number) kind = 'calculated';
    else if (model.number) kind = 'unverified';
    return {kind, model, checked, detail, arms};
  }

  // These notes never enter verified() or supply a mathematical answer.
  function inputNote(entry, kind, t) {
    const check = entry?.network_checks;
    if (check?.version !== 'network-input-checks/1' || check.diagnostic_only !== true ||
        !check.source_binding || check.source_binding !== entry.audit?.binding ||
        !Number.isSafeInteger(check.outcome_count) || check.outcome_count < 1) return null;
    const n = check.outcome_count;
    if (kind === 'waiting' && check.kind === 'LOCAL_STRUCTURE' &&
        check.missing_parameter === 'UNIT_PROBABILITIES' && Array.isArray(check.unreachable)) {
      const count = check.unreachable.length;
      if (count) return {
        heading: t('所问的同伴状态有些无法出现', 'Some requested peer states are impossible'),
        text: t('按关系表，有 '+count+' 个对象无法出现所问的同伴状态。补充分配概率也无法改变这一点。',
                'The links rule out a requested peer state for '+count+' of '+n+' units. Selection probabilities cannot change that.')
      };
      return {
        heading: t('还需核对抽签概率', 'The draw probabilities are still needed'),
        text: t('从关系表看，'+n+' 个对象都有可能出现所问的同伴状态。还需核对抽签规则是否允许这些情况。',
                'The links allow the requested peer states for all '+n+' units. We still need to check whether the draw can produce them.')
      };
    }
    if (kind !== 'stopped' || check.kind !== 'FULL_PLAN_DESIGN' ||
        entry.reason_code !== 'REQUIRED_PREMISE_NOT_ADOPTED' ||
        !Array.isArray(check.plans) || !check.plans.length) return null;
    const plans = check.plans;
    if (!plans.every(p => typeof p?.in_source === 'boolean' &&
        typeof p.draw_probability === 'string' && /^(?:0|1|[1-9]\d*\/[1-9]\d*)$/.test(p.draw_probability))) return null;
    let text;
    if (plans.some(p => p.draw_probability === '0')) {
      text = t('原抽签规则无法产生其中至少一种安排。','The original draw rules out at least one requested assignment.');
    } else if (plans.some(p => !p.in_source)) {
      text = t('原抽签允许这些安排，但资料没有覆盖每种安排下所需的平均结果。',
               'The draw allows the requested assignments. The source does not cover all the required means.');
    } else {
      const same = plans.every(p => p.draw_probability === plans[0].draw_probability);
      const chance = plans[0].draw_probability;
      text = (same ? t('所问的每种安排被抽中的概率都是 '+chance+'。', 'Each requested assignment has probability '+chance+' in the original draw.')
                   : t('原抽签允许所问的每种安排。','The original draw allows each requested assignment.')) +
             t('资料覆盖 '+n+' 个对象在这些安排下的平均结果。', ' The study covers mean outcomes for '+n+' units under each one.');
    }
    return {
      heading: t('这条核验方法要求事前固定的关系网', 'This method requires a network fixed before the draw'),
      text: text + t(' 本次未采用这条假设，因果结论尚未核验。',
                     ' The study does not adopt this assumption. The causal claim remains unverified.')
    };
  }

  function html(report, t, escape) {
    const diff = compare(report);
    if (!diff) return '';
    const {kind, model, checked, detail, arms} = diff;
    // A number from before the event was defined has no verified direction.
    // Keep the full draft in its disclosure, separate from the current result.
    const clarifiedCode = kind === 'updated' && report.coding_update?.reading?.event_code;
    const mapped = ['0','1'].includes(clarifiedCode);
    const label = {
      POINT: t('可点识别', 'Point identified'), PARTIAL: t('部分识别', 'Partially identified'),
      NOT_POINT: t('不能点识别', 'Not point identified'), UNDEFINED: t('目标未定义', 'Undefined target'),
      INCOMPATIBLE: t('条件冲突', 'Incompatible conditions'),
      NEEDS_INPUT: t('需要补充信息', 'More information needed'), NO_USEFUL_ID: t('没有有效界限', 'No informative bounds'),
      NOT_IDENTIFIED: t('不可识别', 'Not identified'), NOT_COVERED: t('方法未覆盖', 'Outside scope')
    };
    const heading = {
      updated: t('补充材料后的进展', 'After your clarification'),
      review: t('模型已作答，研究条件仍待确认', 'The model answered. Assumptions still need review.'),
      incomplete: t('数学库未能核验这个问题', 'The math check could not verify this target'),
      stopped: report.joint_entry.reason_code === 'IV_PREMISE_NOT_ADOPTED'
        ? t('工具变量法的必要前提未满足', 'A required condition for the IV method is not met')
        : t('有必要前提未采用，核验已停止', 'A required assumption was declined'),
      scope: t('这个问题用到了实际形成的关系', 'This question depends on the observed links'),
      waiting: ['POINT','PARTIAL'].includes(model.status)
        ? t('模型已给出结论，数学库还需要信息', 'The model answered. Verification is pending.')
        : t('还需补充信息才能核验', 'More information needed for verification'),
      different: model.status === 'POINT' && checked?.status === 'PARTIAL'
        ? t('模型给出一个值，数学库只能确定范围', 'The model gives a point. The math check supports a range.')
        : t('两边的识别结论不同', 'Different identification conclusions'),
      bounded: t('数学库进一步给出了范围', 'The math check also gives bounds'),
      numbers: t('识别类型相同，数值不同', 'Same identification type, different numbers'),
      equal: checked?.outer ? t('两边的上下限数值相同', 'The endpoints match')
        : checked?.status === 'PARTIAL' ? t('两边给出的范围一致', 'Both give the same range')
        : t('两边给出的数值一致', 'Both give the same value'),
      type: t('识别类型一致', 'Same identification type'),
      calculated: t('数学库给出了具体数值', 'The math check gives a numerical result'),
      unverified: t('模型给出的数值尚未核验', 'The model’s number is unverified')
    };
    const notes = [];
    if (diff.endpointsOnly) notes.push(t('这里只对照结论类型和数值，请同时核对比较方向和前提。',
      'This compares the reported results. Check the direction and assumptions in each answer.'));
    const questions = report.clarification_questions;
    const note = inputNote(report.joint_entry, kind, t);
    if (note) notes.push(note.text);
    if (!note && kind === 'waiting' && Array.isArray(questions) && questions.length === 1 &&
        typeof questions[0] === 'string' && questions[0].length <= 220) notes.push(questions[0]);
    if (!note && kind === 'stopped') notes.push(t('这条方法已停止，能否识别仍待判断。','Whether the target is identifiable remains open.'));
    if (arms === 'reverse') notes.push(t('两个方案的相减顺序相反。', 'The two scenarios are subtracted in opposite orders.'));
    if (arms === 'states') notes.push(t('两边比较的本人或同伴状态不同。', 'The treatment or peer states being compared differ.'));
    if (detail) {
      const [field, a, b] = detail;
      if (field === 'chances') notes.push(t(a+' 个对象的分配概率不同。','Assignment probabilities differ for '+a+' units.'));
      else notes.push((field === 'quota' ? t('抽签名额', 'Places in the draw') : t('入选概率', 'Chance of selection')) +
        t(' · 模型 '+a+'，研究材料 '+b+'。', ' · Model '+a+', study '+b+'.'));
    }
    if (mapped) notes.push(t('补答明确了所问事件对应的编码。初答保存在下方。',
      'Your reply defined which code counts as the event. The original answer is available below.'));
    else if (kind === 'updated') notes.push(t('模型初答只使用了原材料。', 'The initial answer used the original materials only.'));
    if (kind === 'type' && checked?.status === 'POINT') notes.push(t('仅比较识别类型，未判断两个公式是否等价。', 'Formula equivalence has not been checked.'));
    if (checked?.outer) notes.push(t('数学库给出的是保守范围，实际范围可能更窄。', 'The verified range could be wider than necessary.'));
    const describe = part => escape(part.outer ? t('保守范围','Outer bounds') : label[part.status]) +
      (part.number ? ' <span class="answer-number">'+escape(part.display || part.number)+'</span>' : '');
    const name = checked ? describe(checked) : kind === 'stopped' ? t('已停止','Stopped') :
      diff.pending ? t('待确认研究条件', 'Assumptions pending') :
      kind === 'waiting' ? t('待补充','More information needed') : t('尚未核验','Unverified');
    const prior = mapped ? t('结果编码未明确','Outcome code unknown') : describe(model);
    const rows = '<dl><div><dt>'+(kind === 'updated'?t('补答前的直答','Before clarification'):t('模型直答','Model answer'))+'</dt><dd>'+prior+'</dd></div>'+
      '<div><dt>'+t('数学库核验','Math check')+'</dt><dd>'+name+'</dd></div></dl>';
    const flag = detail || arms || ['different','numbers','unverified','stopped','incomplete','scope'].includes(kind);
    const title = (detail || arms) && ['type','equal'].includes(kind)
      ? t('两边采用的研究设置不同','The study settings differ') : note?.heading || heading[kind];
    return '<section class="answer-difference'+(flag?' has-difference':'')+'" data-comparison="'+kind+'"><h3>'+
      escape(title)+ '</h3>'+rows+notes.map(s=>'<p>'+escape(s)+'</p>').join('')+'</section>';
  }
  return {compare, html};
})();
if (typeof module !== 'undefined') module.exports = AnswerDifference;
