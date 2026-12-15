"""Resolve symbolic coverage without treating reachable events as observed means."""
import json

KEY = 'all_attainable_ref'
REVIEW = 'attainable_mean_coverage'
RULE = ('Only when the original population source explicitly covers EVERY attainable '
        'own and exposure combination for the listed units, cite that fragment in '
        'all_attainable_ref and leave arm_cells empty. The program expands this '
        'index after the draw is known. A complete log, possible events, marginal '
        'means or data for selected combinations do not assert this coverage. '
        'For a list, supply only its actual cells and omit this reference.')


def eligible(info):
    return (info['operator']=='NODE_ARM_MEANS' and info['same_scope'] is True
            and info['availability']=='SYMBOLIC_POPULATION_OPERATOR'
            and bool(info['outcome_nodes']) and not info.get('observation'))


def expand(s):
    """Resolve each explicitly cited index. Unknown designs leave it symbolic."""
    for claim in s['information']:
        info=claim['value']
        ref=info.get(KEY)
        if ref is None:
            info.pop(KEY,None)
            continue
        if (not eligible(info) or not ref or '#L' not in ref
                or ref not in {e['source_id'] for e in claim['evidence']}):
            raise ValueError('ATTAINABLE_MEANS_SOURCE_REQUIRED')
        from cfm_id.network_requirement_checks import attainable_cells
        cells=attainable_cells(s,info['outcome_nodes']) if s['design']['value'] is not None else []
        if info['arm_cells'] and info['arm_cells']!=cells:
            raise ValueError('ATTAINABLE_MEANS_CELLS_CHANGED')
        info['arm_cells']=cells


def references(s):
    return {f'information.{i}':c['value'][KEY] for i,c in enumerate(s['information']) if c['value'].get(KEY)}


def augment(request, s):
    fields=references(s)
    if not fields:
        return request
    body=json.loads(request['user_prompt'])
    # Keep one reversible representation of the study. The reader supplies
    # the scope claim, the support engine supplies its index. Audit both
    # without presenting the computed rows as rows copied from a document.
    generated={}
    for path in fields:
        i=int(path.split('.')[1])
        cells=s['information'][i]['value']['arm_cells']
        if not cells:
            continue
        generated[path]=cells
        for claim in (body['fields'][path],body['fields']['coverage']['candidate']['information'][i]):
            if claim['value']['arm_cells']!=cells or claim['value'][KEY]!=fields[path]:
                raise ValueError('ATTAINABLE_MEANS_AUDIT_INPUT_CHANGED')
            claim['value']['arm_cells']=[]
    if generated:
        body['computed_support_by_field']=generated
    schema=body['output_schema']
    schema['properties'][REVIEW]=dict(type='object',additionalProperties=False,
        required=list(fields),properties={k:dict(type='string',enum=['ALL_ATTAINABLE','LIMITED','UNCLEAR'])
                                          for k in fields})
    schema['required'].append(REVIEW)
    return dict(request,user_prompt=json.dumps(body,ensure_ascii=False),
        system_prompt=request['system_prompt']+'\nFor attainable_mean_coverage verify the cited '
        'population claim independently. ALL_ATTAINABLE requires explicit coverage of every '
        'reachable arm for each listed unit. Cite that fragment in the information finding and '
        'its scope. The program enumerates indices only when the design is known. Positive '
        'probability alone never supplies a mean. Flag limited or unclear claims. '
        'If present, computed_support_by_field contains the program-generated indices '
        'for each cited rule, separately from the source-side empty list. Check the '
        'rule, its scope and the computed indices. Flag any disagreement.')


def check(s, audit, review):
    refs=references(s)
    if not refs and review is None:
        return audit
    if not refs or not isinstance(review,dict) or set(review)!=set(refs):
        raise ValueError('ATTAINABLE_MEANS_AUDIT_REQUIRED')
    findings={f['field']:f for f in audit['findings']}
    scopes={f['field']:f for f in audit.get('information_scopes',[])}
    for field,ref in refs.items():
        scope=scopes.get(field,{})
        finding=findings[field]
        info=s['information'][int(field.split('.')[1])]['value']
        if review[field] not in ('ALL_ATTAINABLE','LIMITED','UNCLEAR'):
            raise ValueError('INVALID_ATTAINABLE_MEANS_SCOPE')
        if finding['verdict']!='MATCH':
            continue  # Preserve the actual adverse finding for the repair path.
        if (review[field]!='ALL_ATTAINABLE' or scope.get('nature')!='POPULATION'
                or scope.get('statistic')!='MEANS' or scope.get('treatments')!='OWN_AND_EXPOSURE'
                or set(scope.get('outcome_nodes') or ())!=set(info['outcome_nodes'])
                or any(ref not in {c['source_id'] for c in row.get('evidence',())}
                       for row in (scope,finding))):
            raise ValueError('ATTAINABLE_MEANS_COVERAGE_UNVERIFIED')
    return dict(audit, **{REVIEW:dict(review)})
