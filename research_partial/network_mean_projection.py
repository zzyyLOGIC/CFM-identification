"""Source-scoped network mean equalities on existing consistency projections.

Only marginal MEAN sufficiency is substituted. Potential-outcome equality,
exchangeability and arbitrary cross-node restrictions are not inferred.
All observed assignments in a retained target class contribute information.
"""
from copy import deepcopy
from fractions import Fraction as F
from types import SimpleNamespace
from cfm_id.observational_policy_bounds import affine
from .full_assignment_mean_projection import project
from cfm_id.dag_backdoor_contract import fail
from cfm_id_llm.compact_study import digest
from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec
from .mean_restriction_edits import all_pair_equalities, compile_deviation, replay_compilation, tolerance


def build(s,catalog,*,retain_mean_sufficiency=False,mean_tolerance=None,range_binding=None):
    catalog=dict(catalog)
    lower,upper=('0','1') if range_binding is None else (range_binding['declaration'][k] for k in ('lower','upper'))
    width=F(upper)-F(lower)
    delta=None if mean_tolerance is None else F(tolerance(mean_tolerance,maximum=str(width)))
    if delta is not None and (not retain_mean_sufficiency or not 0<=delta<=width):
        raise ValueError('SCOPED_BOUNDED_MEAN_DEVIATION_REQUIRED')
    kind=s['study']['value']['outcome_kind']
    if kind not in ('binary','continuous') or (kind=='continuous')!=(range_binding is not None):
        raise ValueError('ORIGINAL_OUTCOME_RANGE_REQUIRED')
    net=s['network']['value'];nodes=net['nodes'];positions={n:i for i,n in enumerate(nodes)}
    target=s['target']['value'];info=s['information']['value'];study=s['study']['value']
    key=lambda z:tuple(z[n] for n in nodes)
    masses={key(row['assignment']):F(row['probability']) for row in info['assignment_masses']}
    if len(masses)!=len(info['assignment_masses']) or sum(masses.values(),F(0))!=1 or any(p<0 for p in masses.values()):
        raise ValueError('EXACT_ASSIGNMENT_LAW_REQUIRED')
    scope=None;exposure=None;refs={}
    if retain_mean_sufficiency:
        scope=deepcopy(s['mean_sufficiency_scope']['value'])
        if scope['scope'] not in ('ALL_BINARY_ASSIGNMENTS','LISTED_ASSIGNMENTS') or not set(scope['covered_nodes'])<=set(nodes):
            raise ValueError('MEAN_SCOPE_NOT_ESTABLISHED')
        exposure=ExposureSpec(**s['exposure']['value'])
        network=SimpleNamespace(node_ids=nodes,undirected_edges=net['edges'])
        for n in nodes:
            ref=exposure.reference_nodes(network,n)
            refs[n]=ref if ref is not None else {b if a==n else a for a,b in net['edges'] if n in (a,b)}
    listed={key(z) for z in scope['assignments']} if scope else set()
    def group(n,z):
        if scope and n in scope['covered_nodes'] and (scope['scope']=='ALL_BINARY_ASSIGNMENTS' or z in listed):
            peers=refs[n];state=exposure.classify(sum(z[positions[x]] for x in peers),len(peers))
            return (n,'signature',z[positions[n]],state)
        return (n,'assignment',*z)
    def coordinate_group(n,z):
        # Positive deviation does NOT make the means equal. In particular,
        # opposite target terms in one signature must no longer cancel.
        return (n,'assignment',*z) if delta else group(n,z)
    policies={}
    for sign,side in ((1,target['components']),(-1,target.get('reference_components') or [])):
        for row in side:
            z=key(row['assignment']);policies[z]=policies.get(z,F(0))+sign*F(row['probability'] or '1')
    terms={};members={}
    for n in nodes:
        w=F(target['weights'][n])
        if not w:continue
        for z,c in policies.items():
            if not c:continue
            g=coordinate_group(n,z);terms[g]=terms.get(g,F(0))+w*c
            members.setdefault(g,[]).append(dict(assignment=list(z),coefficient=str(w*c)))
    cancelled=[dict(group=list(g),terms=members[g]) for g,c in terms.items() if not c]
    terms={g:c for g,c in terms.items() if c}
    if delta is not None and 0<delta<width:
        relevant={group(g[0],tuple(g[2:])) for g in terms}
        # Include all observed means in a relevant original class, even when
        # they have zero objective weight. Do not require unobserved means:
        # any omitted member can be extended within this class's [min,max].
        for n in nodes:
            for z,prob in masses.items():
                if prob and group(n,z) in relevant:
                    g=coordinate_group(n,z);terms.setdefault(g,F(0));members.setdefault(g,[])
        if len(terms)>4096:fail('RESOURCE_LIMIT','COMPOSITION_INPUT_LIMIT')
    source_ids=list(dict.fromkeys(e['source_id'] for name in ('study','network','target','information','exposure','mean_sufficiency_scope')
        if s.get(name) for e in s[name]['evidence']))
    source_ids+= [e['source_id'] for c in s.get('conditions',[]) if c['code']=='mean_sufficiency' and retain_mean_sufficiency for e in c['evidence']]
    source_ids=list(dict.fromkeys(source_ids))
    if range_binding is not None:
        import json
        sid='hypothesis/confirmed_outcome_definition'
        if sid in catalog:raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
        catalog[sid]='User-confirmed original outcome definition; not machine-approved semantics: '+json.dumps(range_binding,ensure_ascii=False,sort_keys=True)
        source_ids.append(sid)
    params=[];coordinates=[];constraints=[];objective={};queries=[];groups=[];atomic=[]
    for g,coefficient in terms.items():
        n=g[0];cid='mu_'+str(len(coordinates)+1)
        coordinates.append(dict(id=cid,description=n+'的原政策均值'+str(g[1:]),lower=affine(lower),upper=affine(upper),known=None,source_ids=source_ids))
        objective[cid]=str(coefficient);observed=[]
        for z,prob in masses.items():
            if not prob or coordinate_group(n,z)!=g:continue
            if n not in info['outcome_nodes']:raise ValueError('MEAN_GROUP_CONDITIONAL_INFORMATION_MISSING')
            atom=deepcopy(s)
            atom['target']['value']=dict(description='原目标的单对象完整安排均值分解',quantity='MEAN',
                components=[dict(assignment=dict(zip(nodes,z)),probability=None)],reference_components=None,
                weights={v:'1' if v==n else '0' for v in nodes},distribution_complete=None)
            atom_catalog={k:v for k,v in catalog.items() if k!='hypothesis/confirmed_outcome_definition'} if range_binding else catalog
            p,receipt=project(atom,atom_catalog,range_binding=range_binding)
            if p['version']!='symbolic-mean-joint-1':raise ValueError('OBSERVED_ATOM_MUST_HAVE_MEAN_PARAMETER')
            rename={v['id']:'m_'+str(len(params)+i+1) for i,v in enumerate(p['parameters'])}
            params.extend({**v,'id':rename[v['id']]} for v in p['parameters'])
            bounds=[]
            for side in ('lower','upper'):
                b=deepcopy(p['target_offset'])
                for coordinate in p['coordinates']:
                    weight=F(p['target'].get(coordinate['id'],'0'))
                    if weight<0:raise ValueError('NONNEGATIVE_ATOMIC_MEAN_REQUIRED')
                    v=coordinate[side];b['constant']=str(F(b['constant'])+weight*F(v['constant']))
                    for k,value in v['coefficients'].items():b['coefficients'][k]=str(F(b['coefficients'].get(k,'0'))+weight*F(value))
                b['coefficients']={rename[k]:v for k,v in b['coefficients'].items()}
                constraints.append(dict(id=side+'_'+str(len(constraints)+1),coefficients={cid:'1'},
                    relation='GE' if side=='lower' else 'LE',rhs=b,adoption='ADOPTED',source_ids=source_ids))
                bounds.append(b)
            observed.append(dict(assignment=list(z),probability=str(prob),parameters=list(rename.values()),bounds=bounds))
            queries.extend({**v,'id':rename[v['id']]} for v in receipt['parameter_queries'])
            atomic.append(dict(unit=n,assignment=list(z),problem=p,projection=receipt))
        groups.append(dict(coordinate=cid,unit=n,group=list(g),target_terms=members[g],coefficient=str(coefficient),observed=observed))
    deviation=None;deviation_source=None
    if delta is not None:
        sid='comparison/mean_sufficiency_deviation'
        if sid in catalog:raise ValueError('COMPARISON_SOURCE_COLLISION')
        deviation_source=(sid,'User-selected hypothetical pairwise marginal-mean deviation <= '+str(delta)+
            ' within the original node/assignment scope and exposure class. This replaces the exact mean equality; '
            'it is not a quotation, empirical estimate or scientific approval.')
        linked={};generated=[];relations=[]
        if 0<delta<width:
            for g in groups:
                cls=group(g['unit'],tuple(g['group'][2:]))
                if cls[1]=='signature':linked.setdefault(cls,[]).append(g['coordinate'])
            if len(constraints)+sum(len(v)*(len(v)-1) for v in linked.values())>4096:
                fail('RESOURCE_LIMIT','COMPOSITION_INPUT_LIMIT')
            for cls,ids in linked.items():
                relations.extend(dict(r,rhs=affine(r['rhs'])) for r in all_pair_equalities(ids))
        compilation=compile_deviation(relations,str(delta))
        if not replay_compilation(relations,str(delta),compilation):
            raise ValueError('均值条件的转换记录未通过核对。')
        for restriction in compilation['generated_rows']:
            row=dict(id='deviation_'+str(len(generated)+1),**restriction,
                adoption='ADOPTED',source_ids=[sid,*source_ids])
            constraints.append(row);generated.append(deepcopy(row))
        deviation=dict(tolerance=str(delta),scope=deepcopy(scope),pairing='ALL_PAIRS_WITHIN_ORIGINAL_CLASS',
            groups=[dict(original_class=list(k),coordinates=v) for k,v in linked.items()],
            generated_rows=generated,source_id=sid,compilation=compilation,
            exact_original_equality=delta==0,vacuous_under_binary_range=delta==1,
            omitted_unobserved_extension='A missing member of the same class can be assigned any value between its retained minimum and maximum; no cross-class restrictions are inferred.')
        if range_binding is not None:
            deviation.pop('vacuous_under_binary_range')
            deviation.update(unit=range_binding['declaration']['unit'],vacuous_under_declared_range=delta==width)
    if not coordinates:
        coordinates=[dict(id='zero',description='净目标已精确抵消',lower=affine(),upper=affine(),known=affine(),source_ids=source_ids)]
        objective={'zero':'0'}
    p=dict(version='symbolic-mean-joint-1',model='FINITE_MEANS_AFFINE_PARAMETERS',outcome_domain='REAL' if range_binding else 'BINARY',
        context=study['fixed_background']+'；时期：'+study['period'],target_description=target['description'],
        target=objective,target_offset=affine(),parameters=params,coordinates=coordinates,constraints=constraints,
        sources={k:catalog[k] for k in source_ids},information='POPULATION_MEANS',model_complete=True,
        unresolved=[],additional_restrictions=[])
    if deviation_source:p['sources'][deviation_source[0]]=deviation_source[1]
    if not params:
        p.update(version='finite-mean-joint-1',model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',target_offset='0');p.pop('parameters')
        for c in p['coordinates']:
            for k in ('lower','upper','known'):
                if c[k] is not None:c[k]=c[k]['constant']
        for c in p['constraints']:c['rhs']=c['rhs']['constant']
    projection=dict(version='network-marginal-mean-projection/1',reading_sha256=digest(s),
        retained_mean_scope=scope,exposure=deepcopy(s.get('exposure')) if scope else None,
        groups=groups,cancelled_groups=cancelled,parameter_queries=queries,atomic_consistency_projections=atomic,
        interpretation='Common coordinates encode only explicitly scoped marginal-mean equalities. Other targets remain separate; this is a causal-model outer relaxation, not new scientific approval.')
    if range_binding is not None:projection['outcome_range']=deepcopy(range_binding)
    if deviation is not None:
        projection['mean_deviation']=deviation
        projection['interpretation']='Only the selected exact marginal-mean relation is replaced by its source-scoped pairwise deviation. Other restrictions, data and the original target are retained; this remains a causal-model outer bound.'
    return p,projection
