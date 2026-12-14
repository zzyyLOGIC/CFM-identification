"""Check a cited exact design table against an existing design evaluator.

No model-supplied probabilities, empirical frequencies or marginal products
are used as the table. The independent audit establishes its source meaning.
"""
from fractions import Fraction as F


def matches(case,reading,mapping,evidence):
    from cfm_id.network_target_scope import table_rows
    from pfn_pipeline.network_inquiry_shadow import _make_design
    from pfn_pipeline._internal.identification.randomized_arm_family import AssignmentSpec
    from pfn_pipeline._internal.identification.schemas import NetworkExposureSpec
    sid=mapping['source_id'].split('#L')[0]
    if sid not in {e['source_id'].split('#L')[0] for e in evidence}:
        raise ValueError('DESIGN_TABLE_NOT_CITED')
    source=next((x for x in case['sources'] if x['source_id']==sid),None)
    if not source:raise ValueError('DESIGN_TABLE_SOURCE_REQUIRED')
    nodes=reading['network']['value']['nodes'];columns=mapping['node_columns']
    if not 1<=len(nodes)<=12 or set(columns)!=set(nodes) or len(set(columns.values()))!=len(nodes):
        raise ValueError('DESIGN_TABLE_NODE_MAPPING')
    rows=table_rows(source['text'])
    if len(rows)<2 or len(rows)>4097:raise ValueError('DESIGN_TABLE_ROW_LIMIT')
    header,*body=rows;prob=mapping['probability_column']
    if len(set(header))!=len(header) or not set(columns.values())|{prob}<=set(header) or prob in columns.values():
        raise ValueError('DESIGN_TABLE_COLUMNS')
    selector=mapping.get('row_filter')
    if selector is not None:
        if (not isinstance(selector,dict) or not selector
                or not set(selector)<=set(header)
                or set(selector)&(set(columns.values())|{prob})
                or any(not isinstance(v,str) or not v.strip() for v in selector.values())):
            raise ValueError('DESIGN_TABLE_ROW_FILTER')
    law=AssignmentSpec(_make_design(reading['design']['value']))
    net=NetworkExposureSpec(network_id='source-design-table',node_ids=nodes,undirected_edges=[])
    seen=set();total=F(0)
    for row in body:
        if len(row)!=len(header):raise ValueError('DESIGN_TABLE_ROW_SHAPE')
        item=dict(zip(header,row))
        if selector is not None and any(item[k].strip()!=v.strip() for k,v in selector.items()):continue
        bits=tuple(item[columns[n]].strip() for n in nodes)
        if any(b not in ('0','1') for b in bits) or bits in seen:raise ValueError('DESIGN_TABLE_ASSIGNMENTS')
        seen.add(bits);p=F(item[prob].strip())
        if p<0 or p!=law.full_assignment_probability(net,dict(zip(nodes,map(int,bits)))):
            raise ValueError('DESIGN_TABLE_DIFFERS_FROM_CANDIDATE')
        total+=p
    if total!=1:raise ValueError('DESIGN_TABLE_NOT_COMPLETE_NORMALIZED_LAW')
    return True
