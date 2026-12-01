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


def project(s,catalog,bounds_by_node):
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
    if len(parameters)>8 or len(coordinates)>12:raise ValueError('BOUNDS_SYMBOLIC_PROJECTION_LIMIT')
    problem=dict(version='symbolic-mean-joint-1',model='FINITE_MEANS_AFFINE_PARAMETERS',outcome_domain=outcome_domain,
        context=st['fixed_background']+'；时期：'+st['period'],target_description=t['description'],target=target,
        target_offset=affine(str(constant),offset),parameters=parameters,coordinates=coordinates,constraints=[],
        sources={k:catalog[k] for k in source_ids},information='POPULATION_MEANS',model_complete=True,unresolved=[],additional_restrictions=[])
    if not parameters:
        problem.update(version='finite-mean-joint-1',model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',target_offset=str(constant))
        problem.pop('parameters')
        for c in problem['coordinates']:
            for k in ('lower','upper','known'):
                if c[k] is not None:c[k]=c[k]['constant']
    legacy = outcome_domain=='BINARY' and not ((bounds_claim or {}).get('value') or {}).get('ranges') and not s.get('researcher_supplied_outcome_bounds')
    projection=dict(version='observational-binary-consistency-projection/1' if legacy else 'observational-bounded-consistency-projection/2',reading_sha256=digest(s),
        parameter_queries=bindings,residual_means=residuals,problem_sha256=sha(problem),
        identity='E[Y_i(z)|W]=p(z|W)*E[Y_i^obs|A=z,W]+(1-p(z|W))*E[Y_i(z)|A!=z,W]',
        scope=('binary outcomes; only node conditional means; explicitly complete model; no additional adopted restrictions' if legacy else
               'node conditional means; complete bounded model; common period and outcome scale; intersection of declared outcome supports'))
    return problem,projection


def plan_validated(case,r):
    e=r['joint_entry'];s=e['reading']
    catalog=sources(case)
    try:
        supports=outcome_ranges(s,catalog)
        p,projection=project(s,catalog,supports)
    except RangeProblem as exc:
        e['missing_fields'] = ['outcome_bounds']
        return workflow.stop(r,'NEEDS_INPUT',exc.code,str(exc),[str(exc)])
    except (ValueError, ZeroDivisionError) as exc:
        return workflow.stop(r,'UNSUPPORTED',str(exc),'完整材料已保留，当前观察性界限转换不能继续：'+str(exc))
    native=symbolic_mean_joint if p['version']=='symbolic-mean-joint-1' else finite_mean_joint
    ready=native.prepare(p)
    e.update(operation=OPERATION,problem=p,projection=projection)
    if ready['state']!='REVIEW_REQUIRED':return workflow.stop(r,ready['state'],ready['reason_code'],'本题尚未通过界限输入检查。')
    cs={x['code']:x for x in s['conditions']}
    from .network_existing_entry import NAMES
    items=[dict(code='target',label='本次完整政策比较',quote=s['target']['value']['description']),
           dict(code='information',label='观测条件均值与完整安排概率',quote='；'.join(x['quote'] for x in s['information']['evidence']))]
    def range_text(row):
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
    items.extend(dict(code=k,label=NAMES[k],quote=cs[k]['statement']) for k in e['required_conditions'])
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
               problem_sha256=sha(p),draft_sha256=r['draft_sha256'])
    sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
    return workflow.stop(r,'REVIEW_REQUIRED',None,'不把排班视为随机；按已核验的结果范围、总体信息和完整模型核验上下界。')


def complete(case,report,review):
    from .network_existing_entry import plan
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('BOUNDS_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading']);a=reader.check_audit(case,s,e['audit'])
    if any(x['verdict']!='MATCH' for x in a['findings']):raise ValueError('BOUNDS_SOURCE_NOT_REVIEWED')
    r=plan(case,workflow.base(report,case,s,a));fresh=r['joint_entry']
    if (fresh.get('operation')!=OPERATION or r.get('condition_review')!=report.get('condition_review')
        or fresh.get('problem')!=e.get('problem') or fresh.get('projection')!=e.get('projection')):
        raise ValueError('BOUNDS_PROJECTION_OR_REVIEW_CHANGED')
    if workflow.record_review_decisions(r,review):return r
    p=fresh['problem'];native=symbolic_mean_joint if p['version']=='symbolic-mean-joint-1' else finite_mean_joint
    legacy=fresh['projection']['version']=='observational-binary-consistency-projection/1'
    result=native.submit(p,dict(version=p['version'],problem_sha256=sha(p),authority=review['authority'],
        reviewer='homepage researcher',evidence=('Audited observational conditional means, binary complete model and explicit scientific review' if legacy else
            'Audited observational conditional means, declared outcome bounds, complete bounded model and explicit scientific review'),
        decisions={k:'ACCEPTED' for k in native.DECISIONS}))
    for key in ('attempts','audit_repairs','reading_repairs','gap_reviews'):
        if key in e:fresh[key]=deepcopy(e[key])
    fresh.update(native_result=result,completed=True,state=result['state'],reason_code=result.get('reason_code'),
        message='已按原文条件生成观察性政策界限，证书独立核验通过。' if result['independent_replay'] else '界限未通过核验，已保留停止原因。')
    r.update(review_record=deepcopy(review),independent_replay=result['independent_replay'],backend_called=result['backend_called'],
        decision='CONDITIONAL_RESULT' if result['independent_replay'] else 'WITHHELD')
    if result['independent_replay']:r['proof']=dict(method=OPERATION,binder=workflow.VERSION,certificate=result['certificate'],
        source_binding=reader.binding(case,s),review_binding=review['binding'],projection=fresh['projection'])
    return r
