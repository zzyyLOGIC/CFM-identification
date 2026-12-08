"""Bind real strata to existing fixed-quota kernels, without dummy strata.

The single-stratum envelope records the roster which the Core's complete
randomization design (m only) does not carry. Two/many strata retain native JSON.
No probability formula or independent counting verifier is implemented here.
"""
from dataclasses import dataclass
from fractions import Fraction as F

from pfn_pipeline._internal.identification.schemas import (
    CompleteRandomizationDesignV1, TwoGroupFixedQuotaDesignV1,
    MultiGroupFixedQuotaDesignV25,
)
from pfn_pipeline._internal.identification.randomized_arm_family.assignment import (
    NeighborCountLaw, complete_conditional_count_distribution,
    group_conditional_count_distribution, multi_group_conditional_count_law, _convolve,
)
from pfn_pipeline._internal.identification.randomized_network_arm import (
    _verify_joint_support_independently, _verify_two_group_joint_support_independently,
    _verify_multi_group_joint_support_independently,
)

SINGLE='directed_complete_context_v1'


@dataclass(frozen=True)
class CompleteContext:
    groups: tuple
    treated_quotas: tuple
    native: CompleteRandomizationDesignV1


def decode(payload):
    if not isinstance(payload,dict):raise ValueError('FIXED_QUOTA_CONTEXT_OBJECT_REQUIRED')
    if payload.get('kind')==SINGLE:
        if set(payload)!={'kind','groups','treated_quotas'}:
            raise ValueError('COMPLETE_CONTEXT_FIELDS_INVALID')
        groups=payload['groups'];quotas=payload['treated_quotas']
        if not isinstance(groups,(list,tuple)) or len(groups)!=1 or not isinstance(quotas,(list,tuple)) or len(quotas)!=1:
            raise ValueError('COMPLETE_CONTEXT_REQUIRES_ONE_REAL_STRATUM')
        nodes=groups[0]
        if (not isinstance(nodes,(list,tuple)) or not nodes or any(not isinstance(n,str) or not n.strip() for n in nodes)
                or len(set(nodes))!=len(nodes)):
            raise ValueError('COMPLETE_CONTEXT_ROSTER_INVALID')
        native=CompleteRandomizationDesignV1(m=quotas[0])
        if native.m>len(nodes):raise ValueError('COMPLETE_CONTEXT_QUOTA_EXCEEDS_ROSTER')
        return CompleteContext((tuple(nodes),),(native.m,),native)
    if payload.get('kind')=='two_group_fixed_quota_binary_v1':
        return TwoGroupFixedQuotaDesignV1.model_validate(payload)
    return MultiGroupFixedQuotaDesignV25.model_validate(payload)


def encode(groups,quotas):
    if len(groups)==1:
        value=dict(kind=SINGLE,groups=[list(groups[0])],treated_quotas=list(quotas))
        decode(value)
        return value
    cls=TwoGroupFixedQuotaDesignV1 if len(groups)==2 else MultiGroupFixedQuotaDesignV25
    return cls(groups=tuple(map(tuple,groups)),treated_quotas=tuple(quotas)).model_dump(mode='json')


def count_law(design,node,a,refs):
    if isinstance(design,MultiGroupFixedQuotaDesignV25):
        return multi_group_conditional_count_law(design,node,a,refs)
    own_idx=next(j for j,g in enumerate(design.groups) if node in g)
    size=len(design.groups[own_idx]);quota=design.treated_quotas[own_idx]
    own=F(quota if a else size-quota,size);degree=len(refs)
    if isinstance(design,CompleteContext):
        masses=complete_conditional_count_distribution(size,quota,degree,a)
    elif not own:
        masses=(F(0),)*(degree+1)
    else:
        laws=[group_conditional_count_distribution(len(g),q,len(refs.intersection(g)),j==own_idx,a)
              for j,(g,q) in enumerate(zip(design.groups,design.treated_quotas))]
        masses=_convolve(tuple(laws[0]),laws[1])
    return NeighborCountLaw(own,tuple(masses),degree)


def verified_cell(design,node,a,s,refs):
    if isinstance(design,CompleteContext):
        return _verify_joint_support_independently(len(design.groups[0]),design.native.m,len(refs),a,s,
                                                  grouping='any_treated_neighbor')
    verifier=(_verify_two_group_joint_support_independently if isinstance(design,TwoGroupFixedQuotaDesignV1)
              else _verify_multi_group_joint_support_independently)
    return verifier(None,design,node,a,s,grouping='any_treated_neighbor',reference_nodes=frozenset(refs))
