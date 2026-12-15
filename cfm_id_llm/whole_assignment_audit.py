"""Audit the role of links in a complete-plan estimand, independently of timing.

The source reader still records a missing/declined fixed-network premise.
This audit cannot turn that premise on. It checks whether a different theorem
that never conditions on links is relevant to the original question.
"""
import json

from . import joint_reading

KEY = 'whole_assignment_scope'
VERSION = 'whole-assignment-scope/1'
ROLES = {
    'population': ('PRESET_ROSTER', 'The units to average and their weights are set independently of realized links.'),
    'target': ('ENTIRE_ASSIGNMENT', 'Intervene only on complete assignments. Let subsequent interactions occur naturally.'),
    'draw': ('ROSTER_BASED', 'The stated assignment law can be applied using the roster and pre-draw inputs alone.'),
    'outcomes': ('NO_LINK_CONDITIONING', 'The outcome definition, analysis background and reported means do not select, adjust for or fix realized links.'),
}
OBSERVED_ROLES = {
    **ROLES,
    'draw': ('OBSERVED_PLAN_SHARES',
             'The data give the population frequency of each complete arrangement for this '
             'roster, without selecting or stratifying on realized links. The original '
             'decisions can depend on likely outcomes. No randomization is required.'),
}


def roles_for(s):
    return OBSERVED_ROLES if s['family']['value']=='NETWORK_OBSERVATIONAL_POLICY' else ROLES


def requested(s):
    # A link-selected subgroup can already be outside the fixed-policy reader.
    # Audit its roles to explain that boundary, never to promote OTHER.
    if s['family']['value'] not in ('NETWORK_FINITE_POLICY', 'NETWORK_OBSERVATIONAL_POLICY', 'OTHER') or 'target' not in s:
        return False
    observed = roles_for(s) is OBSERVED_ROLES
    if observed and not any(c['code']=='full_vector_exchangeability' and c['status']=='NOT_ADOPTED'
                            for c in s['conditions']):
        return False
    operators = (('OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS',) if observed
                 else ('ASSIGNMENT_NODE_MEANS', 'NODE_FULL_LAW', 'FULL_JOINT_LAW'))
    timing = [c['status'] for c in s['conditions'] if c['code'] == 'fixed_network']
    return (timing in (['UNKNOWN'], ['UNDECIDED'], ['NOT_ADOPTED'])
            and s['target']['value']['quantity'] in ('MEAN', 'DIFFERENCE')
            and s['study']['value']['regime'] == ('OBSERVATIONAL' if observed else 'EXPERIMENTAL')
            and s['information']['value']['operator'] in operators
            and not (s.get('exposure') or {}).get('value')
            and not (s.get('mean_sufficiency_scope') or {}).get('value'))


def augment(request, s):
    if not requested(s):
        return request
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    properties = {key: dict(type='string', enum=[yes, 'USES_LINKS', 'UNCLEAR'], description=meaning)
                  for key, (yes, meaning) in roles_for(s).items()}
    schema['properties'][KEY] = dict(type='object', properties=properties,
                                     additionalProperties=False, required=list(ROLES))
    schema['required'].append(KEY)
    instruction = """
For whole_assignment_scope, check the original question, design and data descriptions.
Use the matching answers only if the sources support those roles. Cite the corresponding
words in the study, target, target_scope_crosscheck, design and information findings.
Use USES_LINKS for a role defined by the realized graph, e.g. a subset of actual
partners, conditioning on link counts, fixing transfers or changing who interacts.
Use UNCLEAR where the role is unresolved. A downstream response to the intervention
can vary naturally without defining the comparison. This does not imply no interference.
Retain the actual fixed_network status, including any explicit refusal. Do not infer
randomization, consistency or extra information from the graph or these labels.
"""
    return dict(request, system_prompt=request['system_prompt'] + instruction,
                user_prompt=json.dumps(body, ensure_ascii=False))


def check(s, audit, roles):
    # Keep historical audits replayable. An absent scope can never activate
    # the new method, including on an old refusal or a restored session.
    if roles is None:
        return audit
    contract = roles_for(s)
    if (not requested(s) or not isinstance(roles, dict) or set(roles) != set(contract)
            or any(roles[k] not in (v[0], 'USES_LINKS', 'UNCLEAR') for k, v in contract.items())):
        raise ValueError('INVALID_WHOLE_ASSIGNMENT_SCOPE')
    return dict(audit, **{KEY: dict(roles)})


def matches(case, s, audit, *, family='NETWORK_FINITE_POLICY'):
    if (s['family']['value'] != family or family not in ('NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY')
            or not requested(s) or audit.get(KEY) != {k: v[0] for k, v in roles_for(s).items()}
            or audit.get('binding') != joint_reading.binding(case, s)
            or audit.get('scientific_approval') is not False):
        return False
    findings = {f['field']: f for f in audit['findings']}
    if any(f['verdict'] != 'MATCH' for f in audit['findings']):
        return False
    for key in ('study', 'design', 'target', 'target_scope_crosscheck', 'information'):
        if not findings.get(key, {}).get('evidence'):
            return False
    return True
