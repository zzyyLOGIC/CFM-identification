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
POLICY_CODE='complete_bounded_model'
# This capability travels with the read so archived symbolic results replay
# under the projection in force when their review sheet was issued.
OBSERVED_FLAG='observed_mean_binding_version'
OBSERVED_VERSION='observed-mean-binding/1'
OBSERVED_REVIEW='observed-mean-binding/2'

# Each route keeps its original target and its own audited scope statement.
# This map is used only *after* the route has checked all other restrictions.
_FIELDS={
    'NETWORK_JOINT_MEANS': (CODE,'network_target'),
    'NETWORK_FINITE_POLICY': (POLICY_CODE,'target'),
    'NETWORK_OBSERVATIONAL_POLICY': (POLICY_CODE,'target'),
}


def _pending(reading):
    fields=_FIELDS.get(reading['family']['value'])
    if not fields:return None
    records=[c for c in reading['conditions'] if c['code']==fields[0]]
    if len(records)==1 and records[0]['status'] in ('UNKNOWN','UNDECIDED'):
        return records[0]
    return None


def selected(entry,reading):
    if reading['family']['value']=='NETWORK_OBSERVATIONAL_POLICY' and not bind_observed(entry,reading):
        return False
    return entry.get(FLAG)==VERSION and _pending(reading) is not None


def bind_observed(entry,reading):
    return (entry.get(OBSERVED_FLAG) in (OBSERVED_VERSION,OBSERVED_REVIEW)
            and reading['family']['value']=='NETWORK_OBSERVATIONAL_POLICY'
            and bool((reading.get('exact_means') or {}).get('value')))


def scope(reading):
    record=_pending(reading)
    if record is None:raise ValueError('OUTER_BOUND_SCOPE_NOT_PENDING')
    return dict(version=VERSION,source_completeness=deepcopy(record),
        model_completeness_adopted=False,sharp_for_original_model=False,
        bound_scope='OUTER_BOUND_FOR_RETAINED_CAUSAL_MODEL',
        implication='Every causal model satisfying the retained premises obeys the projected mean constraints; the converse is not claimed.')


def review_item():
    return dict(code='bound_scope',label='先计算现有条件能保证的范围',
        quote='使用全部已列出的均值、范围和已采用限制计算界限；不确认模型除此之外没有限制，也不声称界限最紧。')


def policy_item(english):
    return dict(code='bound_scope',
        label='What the range tells you' if english else '本次能确定的范围',
        quote=('Use the stated conditions to check a range. Other restrictions could narrow it. '
               'Confirming here leaves that question open.' if english else
               '按已列条件核验一个保守范围。其他限制可能让范围更窄，确认后仍保留这一点为未知。'))


def check_policy_review(entry,review):
    """A decision to report an outer range never supplies model completeness."""
    reading=entry['reading']
    decisions=review['decisions']
    if selected(entry,reading):
        if (entry.get('bound_scope')!=scope(reading) or POLICY_CODE in decisions
                or decisions.get('bound_scope')!='ADOPTED'):
            raise ValueError('POLICY_OUTER_SCOPE_NOT_REVIEWED')
        return True
    if (entry.get('bound_scope') is not None or 'bound_scope' in decisions
            or decisions.get(POLICY_CODE)!='ADOPTED'
            or not any(c['code']==POLICY_CODE and c['status']=='ADOPTED' for c in reading['conditions'])):
        raise ValueError('POLICY_CLOSURE_NOT_REVIEWED')
    return False


def wrap(native,reading,problem,projection):
    """Keep the original LP certificate intact, bind a weaker outer claim."""
    if not native.get('independent_replay'):return native
    c=native['certificate'];declaration=scope(reading)
    if c['version']!='finite-mean-joint-1' or c['status'] not in ('POINT','PARTIAL','INCOMPATIBLE'):
        raise ValueError('EXACT_FINITE_MEAN_CERTIFICATE_REQUIRED')
    cert=dict(kind=KIND,version=VERSION,status=c['status'],
        lower=c.get('lower'),upper=c.get('upper'),sharp=False,
        target=deepcopy(reading[_FIELDS[reading['family']['value']][1]]['value']),
        reading_sha256=digest(reading),problem_sha256=digest(problem),projection_sha256=digest(projection),
        **{k:deepcopy(v) for k,v in declaration.items() if k!='version'},
        native_certificate=deepcopy(c))
    cert['certificate_sha256']=digest(cert)
    return dict(native,certificate=cert)
