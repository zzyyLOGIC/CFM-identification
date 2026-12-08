"""Validate source-bound outcome domains without treating them as effect laws.

A point functional remains the same on a nonempty restricted outcome domain.
This adapter does not transfer a nonidentification witness or a sharp bound to
that domain. Exact supplied means must also respect it. Sample extrema provide
no potential-outcome restriction. All source claims remain in the audit binding.
"""
from fractions import Fraction as F


def validate(reading):
    st=reading['study']['value']; nodes=set(reading['network']['value']['nodes'])
    rows=((reading.get('outcome_bounds') or {}).get('value') or {}).get('ranges',[])
    ranges={}
    if reading.get('researcher_supplied_outcome_bounds'):
        raise ValueError('POINT_RESEARCHER_RANGE_REQUIRES_SOURCE_DOMAIN_READING')
    for row in rows:
        if row['range_basis']=='SAMPLE_EXTREMA':continue
        if row['range_basis']!='DECLARED_SUPPORT' or row['assignment_scope']!='ALL_ASSIGNMENTS':
            raise ValueError('POINT_OUTCOME_DOMAIN_SCOPE_UNRESOLVED')
        if row.get('period') not in (None,st['period']):raise ValueError('POINT_OUTCOME_DOMAIN_PERIOD_MISMATCH')
        if row.get('unit') and st.get('outcome_unit') and row['unit']!=st['outcome_unit']:
            raise ValueError('POINT_OUTCOME_DOMAIN_UNIT_MISMATCH')
        selected=nodes if row['node'] is None else {row['node']}
        if not selected<=nodes:raise ValueError('POINT_OUTCOME_DOMAIN_UNKNOWN_NODE')
        lo=F(row['lower']) if row['lower'] is not None else None
        hi=F(row['upper']) if row['upper'] is not None else None
        for n in selected:
            oldlo,oldhi=ranges.get(n,(None,None))
            low=max(x for x in (oldlo,lo) if x is not None) if oldlo is not None or lo is not None else None
            high=min(x for x in (oldhi,hi) if x is not None) if oldhi is not None or hi is not None else None
            if low is not None and high is not None and low>high:raise ValueError('POINT_OUTCOME_DOMAIN_EMPTY')
            if st['outcome_kind']=='binary' and not any((low is None or low<=x) and (high is None or x<=high) for x in (0,1)):
                raise ValueError('POINT_BINARY_OUTCOME_DOMAIN_EMPTY')
            if st['outcome_kind']=='count' and high is not None:
                import math
                if math.floor(high)<max(0,math.ceil(low) if low is not None else 0):raise ValueError('POINT_COUNT_OUTCOME_DOMAIN_EMPTY')
            ranges[n]=(low,high)
    return ranges


def check_mean(value,node,reading):
    low,high=validate(reading).get(node,(None,None));v=F(value)
    if reading['study']['value']['outcome_kind']=='binary':
        allowed=[F(x) for x in (0,1) if (low is None or low<=x) and (high is None or x<=high)]
        low,high=min(allowed),max(allowed)
    elif reading['study']['value']['outcome_kind']=='count':
        import math
        low=max(0,math.ceil(low)) if low is not None else 0
        high=math.floor(high) if high is not None else None
    if (low is not None and v<low) or (high is not None and v>high):
        raise ValueError('POPULATION_MEAN_OUTSIDE_DECLARED_OUTCOME_DOMAIN')
