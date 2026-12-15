"""Consistency-only bounded outcome policies -> existing exact mean LP engines.

For each unit i and full assignment z, consistency gives
E[Y_i(z)] = p(z) m_i(z) + (1-p(z)) u_i(z),
where m_i(z) is the observed conditional mean when p(z)>0 and u_i(z)
is the residual mean when p(z)<1. Both lie in the unit's declared range
[L_i, U_i]. Binary outcomes retain the default range [0,1].

No exchangeability, exposure sufficiency, or sample-to-population
substitution is used. Under conditional-mean information alone and the
explicitly complete model, residual means vary independently. Thus the
box is an exact projection, including repeated policies after their
coefficients are combined. Extra adopted restrictions must be rejected
first.
"""
from copy import deepcopy
from fractions import Fraction as F
from math import ceil, floor
from cfm_id_bridge.scientific_binding import sha
from cfm_id_llm import network_existing_reading as reader
from cfm_id_llm.joint_reading import sources
from cfm_id_llm.compact_study import digest
from . import joint_natural_entry as workflow, symbolic_mean_joint, finite_mean_joint
from . import network_mean_outer_entry as outer
from .symbolic_mean_contract import evaluate_affine
from .finite_mean_joint_contract import rational

OPERATION='NETWORK_OBSERVATIONAL_BOUNDS'


def affine(constant='0',coefficients=None):
    return dict(constant=str(constant),coefficients=coefficients or {})


class RangeProblem(ValueError):
    """An unresolved source fact or a conflict between proposed restrictions."""
    def __init__(self, message, code='NETWORK_INFORMATION_REQUIRED'):
        super().__init__(message)
        self.code = code


def outcome_ranges(s, catalog):
    study = s['study']['value']
    nodes = s['network']['value']['nodes']
    weights = s['target']['value']['weights']
    claim = (s.get('outcome_bounds') or {}).get('value') or {}
    originals = claim.get('ranges', [])
    replies = s.get('researcher_supplied_outcome_bounds', [])
    kind = study['outcome_kind']
    binary = kind == 'binary'
    bounds = {n:(F(0), F(1)) for n in nodes} if binary else {}
    # Units and period labels come from the source audit. Never infer a numeric
    # conversion from similar-looking units, or transfer last period's cap.
    target_unit = (study.get('outcome_unit') or '').strip()
    period = study['period'].strip()
    factors = {}
    for conversion in s.get('outcome_unit_conversions', []):
        item = conversion['value']
        pair = (item['from_unit'].strip(), item['to_unit'].strip())
        factor = F(item['factor'])
        if factor <= 0 or (pair in factors and factor != factors[pair]) or (pair[0]==pair[1] and factor!=1):
            raise RangeProblem('计量单位的换算比例冲突，请核对原始单位与目标单位。','OUTCOME_BOUNDS_CONFLICT')
        factors[pair] = factor

    for row in [*originals, *replies]:
        node = row['node']
        label = node if node is not None else '全部站点'
        if node is not None and node not in nodes:
            raise RangeProblem('请核对范围所指的站点：'+node)
        if 'range_basis' in row:
            if row['range_basis'] == 'SAMPLE_EXTREMA':
                continue
            if row['range_basis'] != 'DECLARED_SUPPORT':
                raise RangeProblem(label+'的上下限是样本极值，还是对所有相关班次均适用的范围？')
        else:
            ref = row.get('reply_source_id') or ''
            origin = ref.split('#L')[0]
            if ref not in catalog or (origin != 'question' and not origin.startswith('user_reply_')):
                raise RangeProblem('请研究者提供或确认'+label+'补充范围的原文及适用时期。')
        row_period = (row.get('period') or '').strip()
        if not row_period:
            raise RangeProblem(label+'的结果范围是否适用于目标时期“'+period+'”？')
        if row_period != period:
            continue
        if row['assignment_scope'] != 'ALL_ASSIGNMENTS':
            raise RangeProblem(label+'的范围能否用于目标时期所有相关完整排班？请说明适用范围。')
        unit = (row.get('unit') or '').strip()
        if not target_unit or not unit:
            raise RangeProblem('请说明'+label+'的范围单位和目标结果的计量单位。')
        factor = F(1) if unit==target_unit else factors.get((unit,target_unit))
        if factor is None:
            raise RangeProblem(label+'的范围单位为“'+unit+'”，目标单位为“'+target_unit+'”。请给出换算关系或目标单位下的适用范围。')
        if row['lower'] is None or row['upper'] is None:
            raise RangeProblem('请补充'+label+'的适用下限和上限。')
        lo, hi = F(row['lower'])*factor, F(row['upper'])*factor
        if lo > hi:
            raise RangeProblem(label+'的下限高于上限，请核对。','OBSERVATIONAL_OUTCOME_RANGE_REVERSED:'+label)
        if kind == 'count':
            lo, hi = max(0, ceil(lo)), floor(hi)
        elif binary:
            lo, hi = max(0, ceil(lo)), min(1, floor(hi))
        for name in ([node] if node is not None else nodes):
            previous = bounds.get(name)
            left, right = (lo, hi) if previous is None else (max(lo,previous[0]), min(hi,previous[1]))
            if left > right:
                raise RangeProblem(name+'的各项范围同时适用时没有可取的结果，请核对或明确修订范围。','OUTCOME_BOUNDS_CONFLICT')
            bounds[name] = (F(left), F(right))
    missing = [n for n in nodes if F(weights[n])>0 and n not in bounds]
    if missing:
        raise RangeProblem('请补充'+ '、'.join(missing)+'在“'+period+'”所有相关完整排班下的适用范围与单位。')
    return bounds


class MissingObservedMeans(ValueError):
    """A named table was supplied but does not cover the required queries."""
    def __init__(self, queries):
        super().__init__('OBSERVED_MEAN_VALUES_REQUIRED')
        self.queries=queries

    def question(self, nodes, english):
        def describe(query):
            z=query['assignment']
            if len(set(z))==1:
                plan=f'all units at {z[0]}' if english else f'所有对象均为 {z[0]}'
            else:
                # Name the smaller group. Avoid dumping large plans into a prompt.
                bit=min((1,0),key=z.count)
                group=[str(n) for n,b in zip(nodes,z) if b==bit]
                if len(group)>5:
                    return str(query['unit'])
                names=', '.join(group)
                plan=(f'only {names} at {bit}' if english else f'仅 {names} 为 {bit}')
            return f"{query['unit']} ({plan})"
        examples='; '.join(describe(q) for q in self.queries[:3])
        more=len(self.queries)-3
        if more>0:
            examples+=f' and {more} more' if english else f' 等，合计 {len(self.queries)} 项'
        if english:
            return f'What population averages should the table report for {examples}?'
        return f'请补充表中缺少的总体均值。{examples} 对应的均值是多少？'


def project(s,catalog,bounds_by_node,*,bind_exact=False,require_values=False):
    """Project the conditional and counterfactual means using the same checked support."""
    st=s['study']['value'];net=s['network']['value'];t=s['target']['value'];info=s['information']['value']
    nodes=net['nodes'];key=lambda z:tuple(z[n] for n in nodes)
    outcome_domain = 'BINARY' if st['outcome_kind']=='binary' else 'REAL'
    masses={key(row['assignment']):F(row['probability']) for row in info['assignment_masses']}
    if len(masses)!=len(info['assignment_masses']):raise ValueError('DUPLICATE_OBSERVATIONAL_ASSIGNMENT')
    policies={}
    for sign,side in [(1,t['components']),(-1,t.get('reference_components') or [])]:
        for row in side:
            z=key(row['assignment']);policies[z]=policies.get(z,F(0))+sign*F(row['probability'] or '1')
    policies={z:c for z,c in policies.items() if c}
    evidence_blocks = [s['study'], s['target'], s['information']]
    bounds_claim = s.get('outcome_bounds')
    if bounds_claim and bounds_claim.get('value') is not None:
        evidence_blocks.append(bounds_claim)
    evidence_blocks.extend(s.get('outcome_unit_conversions', []))
    source_ids = list(dict.fromkeys(
        e['source_id']
        for block in evidence_blocks
        for e in block['evidence']
    ))
    for row in s.get('researcher_supplied_outcome_bounds', []):
        ref = row['reply_source_id']
        if ref not in source_ids:
            source_ids.append(ref)
    coordinates=[];parameters=[];target={};offset={};bindings=[];residuals=[]
    constant = F(0)
    for node in nodes:
        w=F(t['weights'][node])
        if not w:continue
        lower, upper = bounds_by_node[node]
        for z,coef in policies.items():
            coef*=w;p=masses.get(z,F(0))
            if lower == upper:
                constant += coef*lower
                continue
            if p:
                if node not in info['outcome_nodes']:raise ValueError('BOUNDS_CONDITIONAL_MEAN_NOT_COVERED')
                pid='m_'+str(len(parameters)+1)
                description=node+'在完整名单('+','.join(map(str,z))+')下的观测条件总体均值'
                parameters.append(dict(id=pid,description=description,lower=str(lower),upper=str(upper),source_ids=source_ids))
                offset[pid]=str(coef*p)
                bindings.append(dict(id=pid,unit=node,assignment=list(z),probability=str(p)))
            if p<1:
                cid='u_'+str(len(coordinates)+1)
                coordinates.append(dict(id=cid,description=node+'在实际名单不同于('+','.join(map(str,z))+')时，该政策下的潜在平均结果',
                    lower=affine(str(lower)),upper=affine(str(upper)),known=None,source_ids=source_ids))
                target[cid]=str(coef*(1-p));residuals.append(dict(id=cid,unit=node,assignment=list(z),probability=str(p),coefficient=str(coef)))
    if not coordinates:
        coordinates=[dict(id='zero',description='表达常数目标的辅助零坐标',lower=affine(),upper=affine(),known=affine(),source_ids=source_ids)]
        target={'zero':'0'}
    problem=dict(version='symbolic-mean-joint-1',model='FINITE_MEANS_AFFINE_PARAMETERS',outcome_domain=outcome_domain,
        context=st['fixed_background']+'；时期：'+st['period'],target_description=t['description'],target=target,
        target_offset=affine(str(constant),offset),parameters=parameters,coordinates=coordinates,constraints=[],
        sources={k:catalog[k] for k in source_ids},information='POPULATION_MEANS',model_complete=True,unresolved=[],additional_restrictions=[])
    # Only the offset depends on observed means. Bind them before selecting
    # the solver. A supplied number takes no symbolic parameter slot.
    values=_observed_values(s,bounds_by_node,bindings) if bind_exact else None
    if values is not None or not parameters:
        # A missing row cannot help if even the complete numeric table
        # would exceed the native problem size.
        limit=finite_mean_joint.JointMeanProblem.model_json_schema()['properties']['coordinates']['maxItems']
        if len(coordinates)>limit:
            raise ValueError('BOUNDS_NUMERIC_PROJECTION_LIMIT')
    if values is not None and len(values)!=len(bindings):
        if require_values:
            raise MissingObservedMeans([q for q in bindings if q['id'] not in values])
        # Archived symbolic problems retained the whole function of the means.
        values=None
    source_hash=sha(problem) if parameters and values is not None else None
    if values is None and (len(parameters)>8 or len(coordinates)>12):
        raise ValueError('BOUNDS_SYMBOLIC_PROJECTION_LIMIT')
    if not parameters or values is not None:
        offset_value=evaluate_affine(problem['target_offset'],values or {})
        problem.update(version=finite_mean_joint.VERSION,model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',target_offset=str(offset_value))
        problem.pop('parameters')
        for c in problem['coordinates']:
            for k in ('lower','upper','known'):
                if c[k] is not None:
                    if c[k]['coefficients']:raise ValueError('PARAMETER_DEPENDENT_SUPPORT_NOT_CONNECTED')
                    c[k]=c[k]['constant']
    legacy = outcome_domain=='BINARY' and not ((bounds_claim or {}).get('value') or {}).get('ranges') and not s.get('researcher_supplied_outcome_bounds')
    projection=dict(version='observational-binary-consistency-projection/1' if legacy else 'observational-bounded-consistency-projection/2',reading_sha256=digest(s),
        parameter_queries=bindings,residual_means=residuals,problem_sha256=sha(problem),
        identity='E[Y_i(z)|W]=p(z|W)*E[Y_i^obs|A=z,W]+(1-p(z|W))*E[Y_i(z)|A!=z,W]',
        scope=('binary outcomes; only node conditional means; explicitly complete model; no additional adopted restrictions' if legacy else
               'node conditional means; complete bounded model; common period and outcome scale; intersection of declared outcome supports'))
    if values is not None:
        projection.update(version=outer.OBSERVED_VERSION,base_projection=projection['version'],
            node_order=nodes,parameter_values=values,source_problem_sha256=source_hash or sha(problem),
            scope='OBSERVED_CONDITIONAL_MEANS_AND_DECLARED_SUPPORT')
    return problem,projection


def _observed_values(s, supports, bindings):
    """Instantiate the solver's own parameter queries, never a row-order join.

    Project first: shared plans can cancel, zero-probability plans have no
    observed mean, and zero-weight units do not need a parameter. Still
    check every supplied value, even one disappearing from the contrast.
    """
    nodes=s['network']['value']['nodes']
    info=s['information']['value']
    if (info['availability']!='SYMBOLIC_POPULATION_OPERATOR'
            or info['operator']!='OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS'
            or info['same_scope'] is not True or info['complete'] is not True):
        raise ValueError('OBSERVED_MEANS_REQUIRE_MATCHED_POPULATION_SCOPE')
    def key(a):
        return tuple(a[n] for n in nodes)
    positive={key(c['assignment']) for c in info['assignment_masses'] if F(c['probability'])>0}
    table={}
    for row in s['exact_means']['value']:
        n,z=row['node'],key(row['assignment'])
        if (n,z) in table or row.get('context') is not None or z not in positive or n not in info['outcome_nodes']:
            raise ValueError('INVALID_OBSERVED_MEAN_BINDING')
        value=rational(row['value'])
        if ((s['study']['value']['outcome_kind']=='count' and value<0)
                or (n in supports and not supports[n][0]<=value<=supports[n][1])):
            raise ValueError('OBSERVED_MEAN_OUTSIDE_DECLARED_DOMAIN')
        table[n,z]=row['value']
    values={}
    for query in bindings:
        source=(query['unit'],tuple(query['assignment']))
        if source in table:
            values[query['id']]=table[source]
    return values


def plan_validated(case,r):
    e=r['joint_entry'];s=e['reading']
    catalog=sources(case)
    english=case.get('response_language')=='en'
    unified=(e.get(outer.OBSERVED_FLAG)==outer.OBSERVED_REVIEW and workflow.condition_decisions.enabled(e))
    enclosing=outer.selected(e,s)
    try:
        supports=outcome_ranges(s,catalog)
        p,projection=project(s,catalog,supports,bind_exact=outer.bind_observed(e,s),
            require_values=enclosing or e.get(outer.OBSERVED_FLAG)==outer.OBSERVED_REVIEW)
    except MissingObservedMeans as exc:
        e['missing_fields']=['exact_means']
        question=exc.question(s['network']['value']['nodes'],english)
        return workflow.stop(r,'NEEDS_INPUT',str(exc),question,[question])
    except RangeProblem as exc:
        e['missing_fields'] = ['outcome_bounds']
        return workflow.stop(r,'NEEDS_INPUT',exc.code,str(exc),[str(exc)])
    except (ValueError, ZeroDivisionError) as exc:
        return workflow.stop(r,'UNSUPPORTED',str(exc),'完整材料已保留，当前观察性界限转换不能继续：'+str(exc))
    native=symbolic_mean_joint if p['version']=='symbolic-mean-joint-1' else finite_mean_joint
    ready=native.prepare(p)
    e.update(operation=OPERATION,problem=p,projection=projection)
    if ready['state']!='REVIEW_REQUIRED':return workflow.stop(r,ready['state'],ready['reason_code'],'本题尚未通过界限输入检查。')
    if enclosing:
        e['bound_scope']=outer.scope(s)
    cs={x['code']:x for x in s['conditions']}
    from .network_existing_entry import NAMES
    items=[dict(code='target',label='本次完整政策比较',quote=s['target']['value']['description']),
           dict(code='information',label='观测条件均值与完整安排概率',quote='；'.join(x['quote'] for x in s['information']['evidence']))]
    if 'fixed_network' not in e['required_conditions']:
        from . import policy_requirements, whole_assignment
        method=policy_requirements.resolve(case,e)
        if not method.observational_bounds or method.uses_links:
            raise ValueError('OBSERVED_PLAN_SCOPE_NOT_VERIFIED')
        items.insert(1,whole_assignment.review_item(english,observational=True))
    def range_text(row):
        if english and unified:
            station=row['node'] or 'All units'
            return f"{station} · [{row['lower']}, {row['upper']}] {row['unit']} ({row['period']}, all relevant plans)"
        station = row['node'] if row['node'] is not None else '全站共用'
        return f"{station}：[{row['lower']},{row['upper']}] {row['unit']}（{row['period']}，所有相关完整排班）"
    study=s['study']['value']
    claim=(s.get('outcome_bounds') or {}).get('value') or {}
    declared=[row for row in claim.get('ranges', []) if row['range_basis']=='DECLARED_SUPPORT'
              and (row.get('period') or '').strip()==study['period'].strip()]
    supplements=[row for row in s.get('researcher_supplied_outcome_bounds', []) if
                 (row.get('period') or '').strip()==study['period'].strip()]
    if declared:
        items.append(dict(code='outcome_bounds',label='各站产量范围与单位',quote='；'.join(map(range_text,declared))))
    if supplements:
        items.append(dict(code='researcher_supplied_outcome_bounds',label='研究者补充的产量范围（须单独确认）',
                          quote='；'.join(range_text(row)+'，依据：'+catalog[row['reply_source_id']] for row in supplements)))
    conversions=s.get('outcome_unit_conversions', [])
    if conversions:
        items.append(dict(code='outcome_unit_conversions',label='范围换算到目标结果的计量单位',
                          quote='；'.join(f"1 {c['value']['from_unit']} = {c['value']['factor']} {c['value']['to_unit']}" for c in conversions)))
    if projection['version']==outer.OBSERVED_VERSION:
        items.append(dict(code='exact_means',label='Population means' if english else '条件总体均值',
            quote='；'.join(i['quote'] for i in s['exact_means']['evidence'])))
    if enclosing:
        items.append(outer.policy_item(english))
    for k in e['required_conditions']:
        quote=cs[k]['statement']
        if (projection['version']==outer.OBSERVED_VERSION and k=='finite_means'
                and any(c['code']==k for c in e.get('derived_conditions',[]))):
            quote=('The stated outcome limits imply finite averages.' if english else '结果有明确的上下限，因此平均值有限。')
        items.append(dict(code=k,label=NAMES[k],quote=quote))
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
               problem_sha256=sha(p),draft_sha256=r['draft_sha256'])
    if enclosing:sheet['bound_scope_sha256']=digest(e['bound_scope'])
    if unified:
        # Keep new bounds from a reply separate from confirming the original
        # material. The user can also decline or defer any other row.
        sheet['decision_format']=workflow.condition_decisions.VERSION
        for item in items:
            if item['code']=='researcher_supplied_outcome_bounds':
                item['requires_choice']=True
        if english:
            labels={'target':'Policy comparison','information':'Observed plans and their frequencies',
                    'outcome_bounds':'Outcome limits','exact_means':'Average outcomes by plan',
                    'researcher_supplied_outcome_bounds':'Additional outcome limits',
                    'outcome_unit_conversions':'Unit conversions',
                    'selection_on_potential_outcomes_allowed':'Assignment may depend on likely outcomes',
                    'complete_bounded_model':'The study lists all restrictions'}
            for item in items:
                item['label']=labels.get(item['code'],item['label'])
    sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
    if enclosing:
        return workflow.stop(r,'REVIEW_REQUIRED',None,
            'Check the observed averages and outcome limits. Other restrictions may narrow this range.'
            if english else '请核对条件均值和结果范围。其他限制可能使本次范围更窄。')
    return workflow.stop(r,'REVIEW_REQUIRED',None,'不把排班视为随机；按已核验的结果范围、总体信息和完整模型核验上下界。')


def complete(case,report,review):
    from .network_existing_entry import plan
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('BOUNDS_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading'])
    check=reader.check_audit_current if outer.bind_observed(e,s) else reader.check_audit
    a=check(case,s,e['audit'])
    if any(x['verdict']!='MATCH' for x in a['findings']):raise ValueError('BOUNDS_SOURCE_NOT_REVIEWED')
    r=plan(case,workflow.base(report,case,s,a));fresh=r['joint_entry']
    if (fresh.get('operation')!=OPERATION or not r.get('condition_review')
        or fresh.get('bound_scope')!=e.get('bound_scope') or r.get('condition_review')!=report.get('condition_review')
        or fresh.get('problem')!=e.get('problem') or fresh.get('projection')!=e.get('projection')):
        raise ValueError('BOUNDS_PROJECTION_OR_REVIEW_CHANGED')
    if workflow.record_review_decisions(r,review):return r
    p=fresh['problem'];native=symbolic_mean_joint if p['version']=='symbolic-mean-joint-1' else finite_mean_joint
    legacy=fresh['projection']['version']=='observational-binary-consistency-projection/1'
    enclosing=outer.check_policy_review(fresh,review)
    if enclosing:
        evidence=('Complete projected mean problem only. Original model completeness remains open. '
                  'Outer bounds under the reviewed observed means and outcome limits. '+review['binding'])
    else:
        evidence=('Audited observational conditional means, binary complete model and explicit scientific review' if legacy else
            'Audited observational conditional means, declared outcome bounds, complete bounded model and explicit scientific review')
    result=native.submit(p,dict(version=p['version'],problem_sha256=sha(p),authority=review['authority'],
        reviewer='homepage researcher',evidence=evidence,
        decisions={k:'ACCEPTED' for k in native.DECISIONS}))
    if enclosing:
        result=outer.wrap(result,s,p,fresh['projection'])
    for key in ('attempts','audit_repairs','reading_repairs','gap_reviews'):
        if key in e:fresh[key]=deepcopy(e[key])
    fresh.update(native_result=result,completed=True,state=result['state'],reason_code=result.get('reason_code'),
        message='已按原文条件生成观察性政策界限，证书独立核验通过。' if result['independent_replay'] else '界限未通过核验，已保留停止原因。')
    if enclosing and result['independent_replay']:
        fresh['message']=('These bounds use the observed plan shares, outcome averages and limits. Other restrictions could narrow the range.'
            if case.get('response_language')=='en' else '已按实际安排占比、条件均值和结果范围核验保守界限。其他限制可能使范围更窄。')
    r.update(review_record=deepcopy(review),independent_replay=result['independent_replay'],backend_called=result['backend_called'],
        decision='CONDITIONAL_RESULT' if result['independent_replay'] else 'WITHHELD')
    if result['independent_replay']:r['proof']=dict(method=OPERATION,binder=workflow.VERSION,certificate=result['certificate'],
        source_binding=reader.binding(case,s),review_binding=review['binding'],projection=fresh['projection'])
    return r
