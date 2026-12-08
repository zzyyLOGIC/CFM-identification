"""Translate audited relations on ORIGINAL potential means, without new math.

Population averaging, nodewise conditions and stratum-specific conditions are
different linear functionals. This adapter never replaces one by another.
"""
from copy import deepcopy
from fractions import Fraction as F
import re
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources
from cfm_id_llm.observational_effect_source import refs
from cfm_id_llm.observational_mean_relations import MeanRelation
from .mean_restriction_edits import compile_deviation, replay_compilation, tolerance


def _proportion_unit(value):
    """Recognize an explicit dimensionless label, without rescaling its value.

    The source reviewer still checks the numerical conversion. In particular,
    a percentage-point label is not treated as a proportion by this adapter.
    Preserve the original declaration, including its label, in every receipt.
    """
    text=(value or '').strip().lower()
    if re.search(r'%|％|百分|percent|basis\s*points?',text):return False
    names={'比例','概率','1','proportion','probability','dimensionless','unitless','无量纲'}
    if text in names:return True
    suffix=re.search(r'[（(]\s*([^()（）]+?)\s*[）)]\s*$',text)
    if suffix:return suffix.group(1).strip() in names
    return (text.endswith(('比例','概率')) and
        not re.search(r'(?:不是|并非|非)(?:比例|概率)$',text))


def bind(case, facts, *, unit=None):
    relations=facts.get('mean_relations',[])
    if len({r['id'] for r in relations})!=len(relations):
        raise ValueError('MEAN_RELATION_IDS_REPEATED')
    catalog=sources(case)
    locations={v['source_id']:v for v in refs(case)['aliases'].values()}
    output=[]
    for raw in relations:
        r=MeanRelation.model_validate(raw).model_dump(mode='json')
        if r['adoption']=='NOT_ADOPTED':continue
        if r['adoption']=='UNDECIDED':raise ValueError('MEAN_RELATION_ADOPTION_UNDECIDED')
        if r['role'] not in ('RESEARCH_ASSUMPTION','POPULATION_INFORMATION'):
            raise ValueError('MEAN_RELATION_ROLE_UNCLEAR')
        if r['quantity']!='POTENTIAL_MEANS' or r['relation'] not in ('EQ','LE','GE','ABS_LE'):
            raise ValueError('MEAN_RELATION_QUANTITY_NOT_SUPPORTED')
        if r['rhs'] is None:raise ValueError('MEAN_RELATION_VALUE_MISSING')
        if len({t['side'] for t in r['terms']})!=len(r['terms']):
            raise ValueError('MEAN_RELATION_SIDE_REPEATED')
        scope=r['scope'];nodes=scope['nodes']
        if not nodes or len(nodes)!=len(set(nodes)) or not set(nodes)<=set(facts['target']['population']):
            raise ValueError('MEAN_RELATION_OUTSIDE_ORIGINAL_POPULATION')
        if scope['node_aggregation'] not in ('EQUAL_MEAN','EACH') or scope['stratum_aggregation'] not in ('POPULATION_MEAN','EACH','SPECIFIC'):
            raise ValueError('MEAN_RELATION_SCOPE_UNCLEAR')
        if scope['stratum_aggregation']=='EACH' and scope['node_aggregation']!='EACH':
            raise ValueError('MEAN_RELATION_COMMON_STRATUM_AVERAGE_NOT_SUPPORTED')
        if (scope['stratum_aggregation']=='SPECIFIC') != (scope['stratum'] is not None):
            raise ValueError('MEAN_RELATION_STRATUM_MISSING_OR_EXTRA')
        supplied=(r['unit'] or '').strip()
        if facts['study']['outcome_kind']=='BINARY':
            if not _proportion_unit(supplied):
                raise ValueError('MEAN_RELATION_UNIT_UNCLEAR')
        elif not unit or supplied!=unit.strip():raise ValueError('MEAN_RELATION_UNIT_CHANGED')
        evidence=[]
        if not r['source_ids'] or len(set(r['source_ids']))!=len(r['source_ids']):
            raise ValueError('MEAN_RELATION_SOURCE_REQUIRED')
        for key in r['source_ids']:
            if key not in locations:raise ValueError('MEAN_RELATION_SOURCE_REQUIRED')
            loc=locations[key];sid='question' if loc['doc_id']=='__question__' else loc['doc_id']
            quote=loc['text'].replace('\r\n','\n').replace('\r','\n')
            if sid not in catalog or quote not in catalog[sid]:raise ValueError('MEAN_RELATION_SOURCE_CHANGED')
            evidence.append(dict(source_id=sid,quote=quote))
        output.append(dict(declaration=r,evidence=evidence,source_sha256=digest(case)))
    return output


def _key(cell):
    t=cell['term'];return (t['node_id'],t['own_treatment'],t['exposure_state'],digest(cell['stratum']))


def project(case,facts,cells,problem,queries,*,lower,upper,identified_means=False,mean_tolerance=None):
    """Use mu=p*m+(1-p)*u with u in [L,U]; preserve all relation rows."""
    raw_range=facts.get('outcome_definition_range') or {}
    bound=bind(case,facts,unit=raw_range.get('unit'))
    delta=None if mean_tolerance is None else tolerance(mean_tolerance,maximum=str(F(upper)-F(lower)))
    if delta is not None and identified_means:raise ValueError('ONE_MEAN_IDENTITY_MODE_REQUIRED')
    if not bound and not identified_means and delta is None:return None
    target=facts['target'];arms={k:(target[k]['own'],target[k]['exposure']) for k in ('first','second')}
    if arms['first']==arms['second']:raise ValueError('MEAN_RELATION_DISTINCT_ORIGINAL_ARMS_REQUIRED')
    qmap={(q['node'],q['own'],q['exposure'],digest(q['stratum'])):q['id'] for q in queries}
    p=deepcopy(problem);p.update(outcome_domain='REAL',coordinates=[],constraints=[],target={},target_offset=dict(constant='0',coefficients={}))
    mapped=[];deviations=[]
    for c in cells:
        from .adjusted_local_bounds import known_mean_weight
        t=c['term'];pr=known_mean_weight(c);cid='mu_'+str(len(mapped)+1)
        if identified_means or delta is not None:
            # Identified-means mode requires the original POINT proof.
            # A hypothetical gap may instead keep partial probabilities;
            # supplied reference means and possible support remain mandatory.
            possible=c.get('probability_upper',c.get('probability'))
            if (possible is None or F(possible)<=0 or c.get('observed_mean_available') is False
                    or (identified_means and (c.get('probability') is None or F(c['probability'])<=0))):
                raise ValueError('IDENTIFIED_MEAN_REQUIRES_POSITIVE_OBSERVED_SUPPORT')
            if identified_means or delta=='0':pr=F(1)
        side=next((k.upper() for k,v in arms.items() if v==(t['own_treatment'],t['exposure_state'])),None)
        if side is None:raise ValueError('MEAN_RELATION_TARGET_ARM_CHANGED')
        coeff={qmap[_key(c)]:str(pr)} if pr else {}
        p['coordinates'].append(dict(id=cid,description=t['node_id']+' '+str(c['stratum'])+' '+side+' 潜在总体均值',
            lower=dict(constant=str((1-pr)*F(lower)),coefficients=coeff),
            upper=dict(constant=str((1-pr)*F(upper)),coefficients=deepcopy(coeff)),known=None,
            source_ids=list(problem['sources'])))
        p['target'][cid]=str(F(t['coefficient'])*F(c['mass']))
        mapped.append(dict(id=cid,side=side,**deepcopy(c)))
        if delta is not None:
            # Exact substitution into the existing consistency identity:
            # mu=p*m+(1-p)*u and |u-m|<=delta imply
            # |mu-m|<=(1-p)*delta. For partial probabilities use the certified
            # lower bound l only for an outer relaxation (1-l)*delta;
            # the shared envelope retains p rather than imputing p=l.
            probability=known_mean_weight(c);scaled=str((1-probability)*F(delta))
            rows=[dict(coefficients={cid:'1'},relation='EQ',rhs=dict(constant='0',coefficients={qmap[_key(c)]:'1'}))]
            compiled=compile_deviation(rows,scaled)
            if not replay_compilation(rows,scaled,compiled):raise ValueError('MEAN_SELECTION_SUBSTITUTION_FAILED')
            # At zero, the coordinate bounds already equal m; at p=1 the
            # consistency identity does too. Avoid duplicate tautologies.
            active=0<F(delta)<F(upper)-F(lower) and probability<1
            ids=[]
            if active:
                for j,row in enumerate(compiled['generated_rows']):
                    rid='selection_mean_gap_'+str(len(mapped))+'_'+str(j+1);ids.append(rid)
                    p['constraints'].append(dict(id=rid,**row,adoption='ADOPTED',
                        source_ids=list(dict.fromkeys(['hypothesis/local_selection_mean_deviation',*problem['sources']]))))
            deviations.append(dict(coordinate=cid,parameter=qmap[_key(c)],event_probability=str(probability),
                tolerance=delta,total_mean_tolerance=scaled,compilation=compiled,constraint_ids=ids))
            if c.get('probability') is None:
                deviations[-1].update(event_probability=None,probability_lower=c['probability_lower'],
                    probability_upper=c['probability_upper'],bound_uses_probability_lower_only=True)
    receipts=[]
    for item in bound:
        r=item['declaration'];scope=r['scope'];nodes=scope['nodes']
        ngroups=[nodes] if scope['node_aggregation']=='EQUAL_MEAN' else [[n] for n in nodes]
        rows=[]
        for group in ngroups:
            selected=[c for c in mapped if c['term']['node_id'] in group]
            strata=[None]
            if scope['stratum_aggregation']=='EACH':
                strata=list({digest(c['stratum']):c['stratum'] for c in selected}.values())
            elif scope['stratum_aggregation']=='SPECIFIC':
                raw=scope['stratum'];s={k:v for k,v in raw.items() if v is not None}
                if set(s) not in ({'label'},{'own_feature','neighbor_feature_count'}):
                    raise ValueError('MEAN_RELATION_STRATUM_UNCLEAR')
                strata=[s]
            for stratum in strata:
                coefficients={}
                for term in r['terms']:
                    for node in group:
                        used=[c for c in selected if c['term']['node_id']==node and c['side']==term['side'] and (stratum is None or c['stratum']==stratum)]
                        if not used:raise ValueError('MEAN_RELATION_STRATUM_NOT_IN_ORIGINAL_TARGET')
                        if stratum is None and sum((F(c['mass']) for c in used),F(0))!=1:
                            raise ValueError('MEAN_RELATION_POPULATION_MASS_CHANGED')
                        for c in used:
                            weight=F(c['mass']) if stratum is None else F(1)
                            if scope['node_aggregation']=='EQUAL_MEAN':weight/=len(group)
                            coefficients[c['id']]=str(F(term['coefficient'])*weight)
                row=dict(coefficients=coefficients,relation=r['relation'],rhs=dict(constant=r['rhs'],coefficients={}))
                if r['relation']=='ABS_LE':
                    rows.extend([dict(row,relation='LE'),dict(coefficients={k:str(-F(v)) for k,v in coefficients.items()},relation='LE',rhs=deepcopy(row['rhs']))])
                else:rows.append(row)
        compiled=compile_deviation(rows,'0')
        if not replay_compilation(rows,'0',compiled):raise ValueError('MEAN_RELATION_COMPILATION_FAILED')
        ids=list(dict.fromkeys(e['source_id'] for e in item['evidence']))
        p['constraints'] += [dict(id=r['id']+'_'+str(j+1),**row,adoption='ADOPTED',source_ids=ids) for j,row in enumerate(compiled['generated_rows'])]
        receipts.append(dict(**item,rows=rows,compilation=compiled))
    # A wider box is sufficient to prove contradictory declared conditions.
    # A feasible wider box does NOT prove feasibility at particular data means.
    box=deepcopy(p);box['parameters']=[]
    if delta is not None:
        # This wider box tests ONLY the declared mean relations. Data-linked
        # deviations must remain in p, not refer to removed parameters here.
        selection_ids={key for d in deviations for key in d['constraint_ids']}
        box['constraints']=[r for r in box['constraints'] if r['id'] not in selection_ids]
    for c in box['coordinates']:
        c.update(lower=dict(constant=lower,coefficients={}),upper=dict(constant=upper,coefficients={}))
    result=dict(problem=p,feasibility_box=box,receipt=dict(version='adjusted-mean-relations/1',
        relations=receipts,potential_means=mapped,original_target=deepcopy(target),
        original_information_sha256=digest(facts['information']),
        scientific_approval=False,sharp_for_original_model=False,
        interpretation='Constraints apply to precisely the declared node and stratum averages. Bounds remain conditional on compatible population information.'))
    if delta is not None:
        result['receipt']['selection_mean_deviation']=dict(version='selection-mean-substitution/1',
            tolerance=delta,identity='mu=p*m+(1-p)*u; abs(u-m)<=delta implies abs(mu-m)<=(1-p)*delta',
            cells=deviations,zero_recovers_mean_formula_only=True)
        if any(c.get('probability') is None for c in cells):
            result['receipt']['selection_mean_deviation']['partial_probability_relaxation']='p>=l implies abs(mu-m)<=(1-l)*delta; l is a bound, not an imputed probability; shared p remains in the separate envelope'
    return result
