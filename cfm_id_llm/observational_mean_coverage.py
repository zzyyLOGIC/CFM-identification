"""Expand an explicitly sourced ALL-positive conditional-mean scope.

This is an input adapter, not causal identification or an admission. It reuses
the native law validators and exact exposure probabilities; all source and
scientific reviews still occur afterwards. Historical explicit rows are intact.
"""
from fractions import Fraction as F
from .compact_study import digest

VERSION='observational-mean-coverage/1'


def _cells(c,info):
    from cfm_id.research_spec_coordinates import StudyCoordinates,native_study
    from cfm_id.network_design_adapter import exposure_payload
    from cfm_id.network_extended_dispatch import _information_shape
    from pfn_pipeline.identification_policy_r2 import declare_policy_signature
    from pfn_pipeline.identification_observational_r3 import _validated_exposure_signature
    from pfn_pipeline.identification_observational_factorized_a4 import _primary_support,MAX_REFERENCE_DEGREE
    from pfn_pipeline.identification_observational_nodewise_adjustment import (
        _neighbors,_exposure_refs,_profile_local,_profile_treatment_components,MAX_COVERED_CELLS)

    if c.study.graph_kind!='SIMPLE_UNDIRECTED' or c.study.edge_list_complete is not True:
        raise ValueError('MEAN_COVERAGE_COMPLETE_NETWORK_REQUIRED')
    if info.availability!='SYMBOLIC_POPULATION_OPERATOR' or info.complete_law_and_mean_scope.value is not True:
        raise ValueError('MEAN_COVERAGE_EXPLICIT_POPULATION_LAW_SCOPE_REQUIRED')
    if not info.outcome_nodes:
        raise ValueError('MEAN_COVERAGE_OUTCOME_NODES_REQUIRED')
    _information_shape(info,c.study.nodes)
    s=c.study
    coords=StudyCoordinates(tuple(s.nodes),s.treatment,s.outcome,s.outcome_kind.lower(),s.context)
    st=native_study(coords,network_id='coverage_'+digest(s.model_dump()),edges=s.edges,
        observation_regime='observational',assignment_design=None,
        protocol_provenance='Unapproved source law; no causal admission',
        network_provenance='Unapproved source graph',graph_timing_claim='DECLARED_PRETREATMENT_FIXED')
    sig=declare_policy_signature(st,**exposure_payload(c.exposure))
    exp=_validated_exposure_signature(st,sig,set(info.outcome_nodes))
    neighbors=_neighbors(st);refs=_exposure_refs(st,sig);pos={n:i for i,n in enumerate(st.node_order)}
    if any(max(len(refs[n]),len(neighbors[n]))>MAX_REFERENCE_DEGREE for n in info.outcome_nodes):
        raise ValueError('MEAN_COVERAGE_RESOURCE_GUARD')
    kwargs=dict(source_id='coverage_'+digest(info.model_dump()),provenance='Unapproved mean-coverage declaration',
        admission='PROPOSED',availability=info.availability)
    # A row is a distribution component with fixed adjustment coordinates.
    # All component masses are positive, so their support union is exact.
    rows=[]
    if info.operator=='FACTORIZED_ARM_LAW':
        from pfn_pipeline.identification_observational_factorized_a4 import declare_observational_factorized_arm_population_v27p1 as declare
        src=declare(st,sig,**kwargs,treatment_one_probabilities=info.probabilities,covered_arms=())
        rows=[(None,((F(1),tuple(map(F,src.treatment_one_probabilities))),))]
    elif info.operator=='MIXTURE_ARM_LAW':
        from pfn_pipeline.identification_observational_mixture_a4 import declare_observational_mixture_arm_population_v28p1 as declare
        src=declare(st,sig,**kwargs,components=tuple((x.weight,tuple(x.probabilities[n] for n in st.node_order)) for x in info.mixture_components),covered_arms=())
        rows=[(None,tuple((F(w),tuple(map(F,p))) for w,p in src.components))]
    elif info.operator=='STRATIFIED_ARM_LAW':
        from pfn_pipeline.identification_observational_exposure_adjustment import declare_stratified_observational_arm_population_v27p2 as declare
        src=declare(st,sig,**kwargs,adjustment_variable=info.adjustment_variable,
            strata=tuple((x.label,x.mass,x.probabilities) for x in info.strata),covered_cells=())
        rows=[(x.label,((F(1),tuple(map(F,x.treatment_one_probabilities))),)) for x in src.strata]
    elif info.operator in ('NODEWISE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'):
        from pfn_pipeline.identification_observational_nodewise_adjustment import declare_nodewise_local_arm_population_v28 as declare
        profiles=tuple((x.label,x.mass,x.features,x.probabilities) for x in info.profiles)
        if info.operator=='NODEWISE_MIXTURE_ARM_LAW':
            from pfn_pipeline.identification_observational_nodewise_mixture_a4 import declare_nodewise_correlated_arm_population_v28p2 as declare
            profiles=tuple((x.label,x.mass,x.features,tuple((v.weight,v.probabilities) for v in x.mixture_components)) for x in info.profiles)
        src=declare(st,sig,**kwargs,feature_name=info.adjustment_variable,profiles=profiles,covered_cells=())
        rows=[(p,_profile_treatment_components(p)) for p in src.profiles]
    else:raise ValueError('MEAN_COVERAGE_OPERATOR_NOT_CONNECTED')
    found={}
    for n in st.node_order:
        if n not in info.outcome_nodes:continue
        for coordinate,components in rows:
            extra={}
            if info.operator=='STRATIFIED_ARM_LAW':extra['stratum']=coordinate
            elif info.operator.startswith('NODEWISE'):
                x,k=_profile_local(st,coordinate,neighbors,pos,n)
                extra.update(own_feature=x,neighbor_feature_count=k)
            for a in (0,1):
                for weight,probs in components:
                    if weight<=0:raise ValueError('MEAN_COVERAGE_NONPOSITIVE_COMPONENT')
                    for exposure,p in _primary_support(probs,probs[pos[n]],a,tuple(pos[j] for j in refs[n]),exp).items():
                        if p<=0:continue
                        cell=dict(node=n,own=a,exposure=exposure,**extra)
                        found[(pos[n],str(extra.get('stratum','')),extra.get('own_feature',-1),extra.get('neighbor_feature_count',-1),a,exposure)]=cell
                        if len(found)>MAX_COVERED_CELLS:raise ValueError('MEAN_COVERAGE_CELL_LIMIT')
    return [found[k] for k in sorted(found)]


def expand_declared_coverage(c):
    from .network_extended_reading import ConditionalCell
    facts=c.model_dump();receipts=[]
    for index,info in enumerate(c.information):
        declaration=getattr(info,'all_positive_mean_cells',None)
        if declaration is None or declaration.value is not True:continue
        if info.covered_cells:
            raise ValueError('MEAN_COVERAGE_USE_DECLARATION_OR_EXPLICIT_ROWS: all_positive_mean_cells=true时covered_cells应为空，由程序展开；部分表格应保留原行而不声明全部覆盖。')
        cells=[ConditionalCell(**x).model_dump() for x in _cells(c,info)]
        facts['information'][index]['covered_cells']=cells
        receipts.append(dict(version=VERSION,information_index=index,
            input_sha256=digest(dict(study=c.study.model_dump(),exposure=c.exposure.model_dump(),information=info.model_dump())),
            declaration_source_ids=list(declaration.source_ids),cells_sha256=digest(cells),cell_count=len(cells),
            scientific_admission=False))
    return facts,receipts
def partial_means_have_complete_law(info):
    """Explicit partial-mean scope; never infer a law from marginal records.

    Coordinate expansion and this declaration serve different purposes. This
    one permits a bounds adapter to retain missing means as unknowns. It must
    never admit those cells to a native POINT source.
    """
    if hasattr(info,'model_dump'):info=info.model_dump(mode='json')
    law=info.get('assignment_law_complete') or {}
    combined=info.get('complete_law_and_mean_scope') or {}
    all_means=info.get('all_positive_mean_cells') or {}
    return (info.get('operator') in {'STRATIFIED_ARM_LAW','NODEWISE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'}
        and info.get('availability')=='SYMBOLIC_POPULATION_OPERATOR'
        and law.get('value') is True and bool(law.get('source_ids'))
        and combined.get('value') is False and bool(combined.get('source_ids'))
        and all_means.get('value') is not True)
