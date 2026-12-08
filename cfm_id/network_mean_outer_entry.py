"""Report the existing finite-mean relaxation without claiming causal sharpness.

The projected LP is a fully specified mathematical problem. Completeness of
that LP is distinct from a researcher's assertion that the causal model has no
other restrictions. Unknown causal completeness does not authorize the latter.
All adopted source restrictions must still pass the original planner.
"""
from copy import deepcopy
from cfm_id_llm.compact_study import digest

VERSION='network-mean-bound-scope/1'
FLAG='network_mean_bound_scope_version'
OPERATION='NETWORK_MEAN_OUTER'
KIND='NETWORK_MEAN_OUTER_BOUND'
CODE='finite_mean_model_complete'


def selected(entry,reading):
    if entry.get(FLAG)!=VERSION or reading['family']['value']!='NETWORK_JOINT_MEANS':return False
    records=[c for c in reading['conditions'] if c['code']==CODE]
    return len(records)==1 and records[0]['status'] in ('UNKNOWN','UNDECIDED')


def scope(reading):
    record=next(c for c in reading['conditions'] if c['code']==CODE)
    if record['status'] not in ('UNKNOWN','UNDECIDED'):raise ValueError('OUTER_BOUND_SCOPE_NOT_PENDING')
    return dict(version=VERSION,source_completeness=deepcopy(record),
        model_completeness_adopted=False,sharp_for_original_model=False,
        bound_scope='OUTER_BOUND_FOR_RETAINED_CAUSAL_MODEL',
        implication='Every causal model satisfying the retained premises obeys the projected mean constraints; the converse is not claimed.')


def review_item():
    return dict(code='bound_scope',label='先计算现有条件能保证的范围',
        quote='使用全部已列出的均值、范围和已采用限制计算界限；不确认模型除此之外没有限制，也不声称界限最紧。')


def wrap(native,reading,problem,projection):
    """Keep the original LP certificate intact, bind a weaker outer claim."""
    if not native.get('independent_replay'):return native
    c=native['certificate'];declaration=scope(reading)
    if c['version']!='finite-mean-joint-1' or c['status'] not in ('POINT','PARTIAL','INCOMPATIBLE'):
        raise ValueError('EXACT_FINITE_MEAN_CERTIFICATE_REQUIRED')
    cert=dict(kind=KIND,version=VERSION,status=c['status'],
        lower=c.get('lower'),upper=c.get('upper'),sharp=False,
        target=deepcopy(reading['network_target']['value']),
        reading_sha256=digest(reading),problem_sha256=digest(problem),projection_sha256=digest(projection),
        **{k:deepcopy(v) for k,v in declaration.items() if k!='version'},
        native_certificate=deepcopy(c))
    cert['certificate_sha256']=digest(cert)
    return dict(native,certificate=cert)
