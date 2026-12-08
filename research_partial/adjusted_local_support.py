"""Probability/target receipts for existing adjusted bounds, without POINT.

Reuse native source declarations, exposure algebra and probability helpers.
No causal license or exchangeability admission is constructed here. Scientific
decisions still pass the source-bound review in direct_observed_bounds.
"""
from fractions import Fraction as F
from cfm_id import observational_methods as methods
from cfm_id import research_spec_observational_adapters as attributes
from cfm_id_llm.compact_study import digest
from cfm_id_llm.network_extended_reading import ObservationalEffectsReading
from .adjusted_local_bounds import SUFFICIENCY


def target_support(facts, source_index, method):
    from cfm_id.network_design_adapter import exposure_payload
    from pfn_pipeline.identification_policy_r2 import declare_policy_signature
    from pfn_pipeline.identification_observational_effects import _canonical_terms
    from pfn_pipeline.identification_observational_r3 import _validated_exposure_signature
    from pfn_pipeline.identification_observational_factorized_a4 import _primary_support, MAX_REFERENCE_DEGREE
    from pfn_pipeline.identification_observational_nodewise_adjustment import (
        _neighbors, _exposure_refs, _local_masses, _profile_local, _profile_treatment_components)
    from pfn_pipeline.identification_a4_shadow import _sha
    c=ObservationalEffectsReading.model_validate(facts); info=c.information[source_index]
    q=attributes.from_effect_reading(c,info)
    suff=getattr(c.assumptions,SUFFICIENCY)
    if (suff.value is not True or suff.scope!='ALL_BINARY_ASSIGNMENTS'
            or not set(c.target.population)<=set(suff.covered_nodes or ())):
        raise ValueError('ORIGINAL_EXPOSURE_SUFFICIENCY_SCOPE_REQUIRED')
    st=attributes.effect_native_study(q,network_id='source_network_'+digest(c.study.model_dump()),
        edges=c.study.edges,protocol_provenance='Original audited source: '+','.join(c.regime.source_ids),
        network_provenance='Original audited source: '+','.join(c.study.source_ids),
        graph_timing_claim='DECLARED_PRETREATMENT_FIXED')
    sig=declare_policy_signature(st,**exposure_payload(c.exposure))
    terms=attributes.ordered_effect_terms(q,st); used={t.coordinates for t in terms}
    exp=_validated_exposure_signature(st,sig,{t.node_id for t in terms})
    pos={n:i for i,n in enumerate(st.node_order)}; refs=_exposure_refs(st,sig)
    def reachable(n,s):
        degree=len(refs[n])
        if degree>MAX_REFERENCE_DEGREE:raise ValueError('ADJUSTED_SUPPORT_RESOURCE_GUARD')
        # The declared label set can include unattainable labels (e.g. ANY=1
        # for an isolate). Check the mapping, independently of the actual law.
        return s in {exp.classify(k,degree) for k in range(degree+1)}
    if any(not reachable(t.node_id,t.exposure_state) for t in terms):
        raise ValueError('ORIGINAL_TARGET_EXPOSURE_STRUCTURALLY_IMPOSSIBLE')
    from cfm_id_llm.partial_assignment_information import declared as partial_assignment
    if partial_assignment(info):
        from .partial_assignment_support import support
        return support(c,info,q,st,sig,terms,exp,refs,pos,reachable)
    from cfm_id_llm.observational_mean_coverage import partial_means_have_complete_law
    partial_means=partial_means_have_complete_law(info)
    unobserved=[];unavailable=[]
    kwargs=dict(source_id='source_'+digest(info.model_dump()),provenance='Original audited population information',
        admission='ADMITTED',availability=info.availability)
    # ADMITTED here is only the supplied probability-information declaration;
    # no scientific assumption or POINT license is created from it.
    if method==methods.STRATIFIED_EFFECT:
        from pfn_pipeline.identification_observational_exposure_adjustment import declare_stratified_observational_arm_population_v27p2
        src=declare_stratified_observational_arm_population_v27p2(st,sig,**kwargs,
            adjustment_variable=q.averaging.variable,
            strata=tuple((x.label,x.mass,x.probabilities) for x in info.strata),
            covered_cells=tuple((x.stratum,x.node,x.own,x.exposure) for x in info.covered_cells))
        for b,n,a,s in src.covered_cells:
            if not reachable(n,s):
                raise ValueError('A4_STRATIFIED_UNDEFINED_EXPOSURE_CELL')
        from functools import lru_cache
        strata={b.label:b for b in src.strata}
        @lru_cache(None)
        def probability(label,n,a,s):
            probs=tuple(map(F,strata[label].treatment_one_probabilities))
            return _primary_support(probs,probs[pos[n]],a,tuple(pos[j] for j in refs[n]),exp).get(s,F(0))
        if any(probability(*cell)==0 for cell in src.covered_cells):
            raise ValueError('CONDITIONAL_MEAN_DECLARED_ON_ZERO_SUPPORT')
        needed={(b.label,*arm) for b in src.strata for arm in used if probability(b.label,*arm)>0}
        if not needed<=set(src.covered_cells) and not partial_means:raise ValueError('A4_STRATIFIED_CONDITIONAL_MEANS_MISSING')
        for b,n,a,s in sorted(needed-set(src.covered_cells)):
            unavailable.append(dict(node=n,own=a,exposure=s,stratum=dict(label=b),
                population_mass=str(strata[b].mass),event_probability=str(probability(b,n,a,s))))
        support=[]
        for b in src.strata:
            row=[]
            for t in terms:
                n,a,s=t.coordinates
                if len(refs[n])>MAX_REFERENCE_DEGREE:raise ValueError('STRATIFIED_SUPPORT_RESOURCE_GUARD')
                p=probability(b.label,n,a,s)
                if p==0:unobserved.append(dict(node=n,own=a,exposure=s,stratum=dict(label=b.label),population_mass=b.mass))
                row.append(str(p))
            support.append([b.label,row])
        fp=_sha(dict(version='R3_ADJUSTED_EXPOSURE_POTENTIAL_OUTCOME_TARGET_V1',
            scope=st.shared_scope_digest,signature=sig.signature_fingerprint,
            adjustment_variable=src.adjustment_variable,stratum_distribution=tuple((s.label,s.mass) for s in src.strata),
            terms=[t.json_payload() for t in terms]))
        table=dict(support_by_stratum=support)
    elif method==methods.NODEWISE_EFFECT:
        from pfn_pipeline.identification_observational_nodewise_adjustment import declare_nodewise_local_arm_population_v28 as declare
        profiles=tuple((x.label,x.mass,x.features,x.probabilities) for x in info.profiles)
        if info.operator=='NODEWISE_MIXTURE_ARM_LAW':
            from pfn_pipeline.identification_observational_nodewise_mixture_a4 import declare_nodewise_correlated_arm_population_v28p2 as declare
            profiles=tuple((x.label,x.mass,x.features,tuple((v.weight,v.probabilities) for v in x.mixture_components)) for x in info.profiles)
        src=declare(st,sig,**kwargs,feature_name=q.averaging.variable,profiles=profiles,
            covered_cells=tuple((x.node,x.own_feature,x.neighbor_feature_count,x.own,x.exposure) for x in info.covered_cells))
        neighbors=_neighbors(st)
        masses=_local_masses(st,src,neighbors,pos,{t.node_id for t in terms}|{x[0] for x in src.covered_cells})
        for n,x,k,a,s in src.covered_cells:
            if k>len(neighbors[n]) or not reachable(n,s):
                raise ValueError('A4_NODEWISE_UNDEFINED_COVARIATE_OR_EXPOSURE_CELL')
            if (x,k) not in masses[n]:raise ValueError('A4_NODEWISE_NONPOPULATION_COVARIATE_CELL')
        from functools import lru_cache
        @lru_cache(None)
        def joint_probability(n,a,s):
            if max(len(refs[n]),len(neighbors[n]))>MAX_REFERENCE_DEGREE:
                raise ValueError('NODEWISE_LOCAL_SUPPORT_RESOURCE_GUARD')
            joint={key:F(0) for key in masses[n]}
            for profile in src.profiles:
                key=_profile_local(st,profile,neighbors,pos,n)
                for weight,probs in _profile_treatment_components(profile):
                    event=_primary_support(probs,probs[pos[n]],a,tuple(pos[j] for j in refs[n]),exp).get(s,F(0))
                    joint[key]+=F(profile.mass)*weight*event
            return joint
        if any(joint_probability(n,a,s)[(x,k)]==0 for n,x,k,a,s in src.covered_cells):
            raise ValueError('CONDITIONAL_MEAN_DECLARED_ON_ZERO_SUPPORT')
        needed={(n,x,k,a,s) for n,a,s in used for x,k in masses[n] if joint_probability(n,a,s)[(x,k)]>0}
        if not needed<=set(src.covered_cells) and not partial_means:raise ValueError('A4_NODEWISE_CONDITIONAL_MEANS_MISSING')
        for n,x,k,a,s in sorted(needed-set(src.covered_cells)):
            unavailable.append(dict(node=n,own=a,exposure=s,stratum=dict(own_feature=x,neighbor_feature_count=k),
                population_mass=str(masses[n][(x,k)]),event_probability=str(joint_probability(n,a,s)[(x,k)]/masses[n][(x,k)])))
        support=[]
        for t in terms:
            n,a,s=t.coordinates; joint=joint_probability(n,a,s)
            rows=[]
            for (x,k),mass in sorted(masses[n].items()):
                if joint[(x,k)]==0:unobserved.append(dict(node=n,own=a,exposure=s,
                    stratum=dict(own_feature=x,neighbor_feature_count=k),population_mass=str(mass)))
                rows.append([x,k,str(mass),str(joint[(x,k)]/mass)])
            support.append([n,a,s,rows])
        fp=_sha(dict(version='R3_NODEWISE_EXPOSURE_POTENTIAL_OUTCOME_TARGET_V1',
            scope=st.shared_scope_digest,signature=sig.signature_fingerprint,
            covariate_schema=src.covariate_schema_fingerprint,target_population=src.target_population_fingerprint,
            terms=[t.json_payload() for t in terms]))
        table=dict(support_by_term=support)
    else:raise ValueError('ADJUSTED_METHOD_REQUIRED')
    receipt=dict(version='adjusted-local-target-support/1',terms=[t.json_payload() for t in terms],**table,
        target_fingerprint=fp,target=attributes.effect_coordinates(q,exposure_kind=c.exposure.kind),
        information_sha256=digest(info.model_dump()),exchangeability_used=False,point_identification_claimed=False)
    if unobserved:receipt['unobserved_target_cells']=unobserved
    if unavailable:receipt['unavailable_positive_mean_cells']=unavailable
    return receipt
