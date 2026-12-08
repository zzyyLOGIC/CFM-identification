"""Match independent scientific statements without merging different objects."""


def nodes(statement, universe):
    scope=statement.get('scope_nodes')
    if scope is None:return None
    if scope=='ALL_STUDY_NODES':return set(universe)
    if not scope or len(scope)!=len(set(scope)) or not set(scope)<=set(universe):
        raise ValueError('CONDITION_EVIDENCE_INVALID_OBJECT_SCOPE')
    return set(scope)


def validate_rows(rows, universe):
    scopes=[nodes(row,universe) for row in rows]
    if len(rows)>1 and (any(s is None for s in scopes) or
            any(a & b for i,a in enumerate(scopes) for b in scopes[i+1:])):
        raise ValueError('CONDITION_EVIDENCE_OVERLAPPING_CURRENT_STATEMENTS')


def select(rows, candidate, universe, *, default_objects=None):
    """Return only a statement covering the candidate's exact declared objects.

    A missing or mixed-status scope never grants an adopted assumption. Other
    disjoint statements remain in the original inventory and source review.
    """
    validate_rows(rows,universe)
    if not rows:return None
    if len(rows)==1 and nodes(rows[0],universe) is None:return rows[0]
    requested=set(candidate.get('covered_nodes') or default_objects or universe)
    relevant=[r for r in rows if nodes(r,universe) & requested]
    if not relevant or set().union(*(nodes(r,universe) for r in relevant)) & requested != requested:
        return None
    statuses={r['status'] for r in relevant}
    if len(statuses)!=1:return None
    return dict(relevant[0],evidence=[e for r in relevant for e in r['evidence']])


def refused_target_scope(facts,receipt):
    """A known refusal is a route boundary, not an unanswered user question."""
    if receipt.get('schema_version',1)<3:return []
    if facts['target']['averaging'] not in ('SHARED_PRETREATMENT_STRATUM','OWN_AND_NEIGHBOR_BINARY_FEATURE'):return []
    target=set(facts['target']['population'] or facts['study']['nodes']);denied=set()
    for statement in receipt['statements']:
        if (statement['kind'],statement['conditioning'],statement['status'])==('RESULT_SUFFICIENCY','NONE','NOT_ADOPTED'):
            scope=nodes(statement,facts['study']['nodes'])
            if scope is not None:denied.update(scope & target)
    return sorted(denied)
