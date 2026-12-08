"""Source/target binding for explicitly declared directed events.

This audits support and algebra, NOT a native causal identification certificate.
It never passes a surrogate undirected graph to the identification backend.
The caller must retain an independent expected study and record fingerprint.
The reviewed directed entry uses this binding; it cannot grant scientific approval.
"""
from copy import deepcopy
from fractions import Fraction as F
import hashlib
import json
import math

import numpy as np

from .directed_assignment_adapter import decode, count_law, verified_cell

VERSION = 'directed-event-research-handoff/1'
SEMANTICS = 'ORIGINAL_DESIGN_CONDITIONAL_EXPOSURE_MEAN'
CELL_KEYS = ('0:0', '0:1', '1:0', '1:1')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
        ensure_ascii=False, allow_nan=False).encode('utf-8')).hexdigest()


def validate_study(study):
    expected = {'version', 'node_order', 'designs', 'references', 'targets',
                'outcome_definition', 'source_manifest', 'conditions', 'additional_constraints',
                'data_role', 'direction', 'target_semantics'}
    if set(study) != expected or study['version'] != VERSION:
        raise ValueError('STUDY_CONTRACT_MISMATCH')
    if study['data_role'] != 'FINITE_SAMPLE' or study['direction'] != 'NOMINATOR_TO_NOMINEE':
        raise ValueError('SAMPLE_OR_DIRECTION_SEMANTICS_CHANGED')
    if study['target_semantics'] != SEMANTICS or study['additional_constraints']:
        raise ValueError('TARGET_OR_EXTRA_CONSTRAINT_NOT_SUPPORTED')
    nodes = study['node_order']
    if not nodes or any(not isinstance(n, str) or not n for n in nodes) or len(set(nodes)) != len(nodes):
        raise ValueError('INVALID_NODE_IDS')
    designs, by_node = {}, {}
    for context, payload in study['designs'].items():
        if not isinstance(context, str) or not context:
            raise ValueError('INVALID_DESIGN_CONTEXT')
        design = decode(payload)
        if any(type(q) is not int for q in payload['treated_quotas']):
            raise ValueError('INTEGER_QUOTAS_REQUIRED')
        for group in design.groups:
            for node in group:
                if node in by_node:
                    raise ValueError('OVERLAPPING_ASSIGNMENT_CONTEXTS')
                by_node[node] = context
        designs[context] = design
    if set(by_node) != set(nodes) or set(study['references']) != set(nodes):
        raise ValueError('COMPLETE_DESIGN_AND_REFERENCE_ROSTER_REQUIRED')
    for node, refs in study['references'].items():
        if len(set(refs)) != len(refs) or not set(refs) <= set(nodes):
            raise ValueError('UNKNOWN_OR_DUPLICATE_REFERENCE')
        if any(by_node[other] != by_node[node] for other in refs):
            raise ValueError('CROSS_CONTEXT_EVENT_NEEDS_JOINT_ASSIGNMENT_LAW')
    targets = study['targets']
    if not targets or len({t['id'] for t in targets}) != len(targets):
        raise ValueError('TARGETS_REQUIRE_UNIQUE_IDS')
    for target in targets:
        if set(target) != {'id', 'kind', 'members', 'weighting', 'first', 'second'}:
            raise ValueError('TARGET_FIELDS_NOT_SUPPORTED')
        if target['kind'] not in {'OWN_INVITATION', 'ANY_NOMINATED_INVITED'}:
            raise ValueError('TARGET_KIND_NOT_SUPPORTED')
        if target['weighting'] != 'EQUAL_PERSON' or (target['first'], target['second']) != (1, 0):
            raise ValueError('TARGET_WEIGHTS_OR_COMPARISON_NOT_SUPPORTED')
        members = target['members']
        if not members or len(set(members)) != len(members) or not set(members) <= set(nodes):
            raise ValueError('INVALID_EVALUATION_POPULATION')
    if not study['outcome_definition'] or not study['source_manifest'] or not study['conditions']:
        raise ValueError('SOURCE_AND_CONDITION_RECORD_REQUIRED')
    return designs, by_node


def proposed_joint(design, node, references):
    """Existing proposer, preserving self references explicitly."""
    refs = set(references)
    cells = {key: F(0) for key in CELL_KEYS}
    for a in (0, 1):
        law = count_law(design, node, a, refs - {node})
        for count, mass in enumerate(law.conditional_count_mass):
            state = int(count + a * int(node in refs) > 0)
            cells[f'{a}:{state}'] += law.own_probability * mass
    return cells


def verified_joint(design, node, references):
    """Reuse the Core's independent integer-count verifier, not the proposer.

    The existing verifiers use the reference count or explicit reference_nodes.
    No NetworkExposureSpec or fictitious edges are supplied. This is only the
    existing support verifier; the formal identification gate is NOT called.
    """
    refs = frozenset(references)
    cells = {key: F(0) for key in CELL_KEYS}
    for a in (0, 1):
        for s in (0, 1):
            probability = verified_cell(design, node, a, s, refs - {node})
            state = 1 if a and node in refs else s
            cells[f'{a}:{state}'] += probability
    return cells


def _terms(target, tables):
    """Total expectation expansion over positive-support (own, peer) cells."""
    terms = []
    weight = F(1, len(target['members']))
    index = 0 if target['kind'] == 'OWN_INVITATION' else 1
    for node in target['members']:
        table = tables[node]
        for event, sign in ((1, 1), (0, -1)):
            marginal = sum((p for key, p in table.items() if int(key.split(':')[index]) == event), F(0))
            if marginal <= 0:
                raise ValueError('ZERO_EVENT_SUPPORT: ' + target['id'])
            for key in CELL_KEYS:
                if table[key] > 0 and int(key.split(':')[index]) == event:
                    terms.append(dict(node=node, cell=key,
                        coefficient=str(weight * sign * table[key] / marginal)))
    return terms


def make_package(study, records_sha256):
    designs, contexts = validate_study(study)
    nodes = [n for n in study['node_order'] if any(n in t['members'] for t in study['targets'])]
    tables = {n: proposed_joint(designs[contexts[n]], n, study['references'][n]) for n in nodes}
    if any(sum(row.values()) != 1 or any(p < 0 for p in row.values()) for row in tables.values()):
        raise ValueError('INVALID_JOINT_LAW')
    package = dict(version=VERSION, kind='SUPPORT_AND_MEAN_OPERATOR_AUDIT', study=deepcopy(study),
        study_sha256=digest(study), records_sha256=records_sha256,
        joint_support={n: {k: str(p) for k, p in row.items()} for n, row in tables.items()},
        target_terms={t['id']: _terms(t, tables) for t in study['targets']},
        native_identification_certificate=False, scientific_approval=False,
        public_pipeline_handoff=False, pfn_executed=False)
    package['binding'] = digest(package)
    return package


def verify_package(package, expected_study, expected_records_sha256):
    """Requires an external source anchor; recomputing a package hash isn't proof."""
    expected_keys = {'version', 'kind', 'study', 'study_sha256', 'records_sha256', 'joint_support',
        'target_terms', 'native_identification_certificate', 'scientific_approval',
        'public_pipeline_handoff', 'pfn_executed', 'binding'}
    if set(package) != expected_keys or package['version'] != VERSION:
        raise ValueError('PACKAGE_CONTRACT_MISMATCH')
    if package['kind'] != 'SUPPORT_AND_MEAN_OPERATOR_AUDIT' or any(package[k] is not False
        for k in ('native_identification_certificate', 'scientific_approval', 'public_pipeline_handoff', 'pfn_executed')):
        raise ValueError('RESEARCH_AUDIT_CANNOT_APPROVE_CAUSAL_RELEASE')
    if package['binding'] != digest({k: v for k, v in package.items() if k != 'binding'}):
        raise ValueError('PACKAGE_CHANGED')
    if package['study'] != expected_study or package['study_sha256'] != digest(expected_study):
        raise ValueError('SOURCE_TARGET_BINDING_CHANGED')
    if package['records_sha256'] != expected_records_sha256:
        raise ValueError('SOURCE_RECORDS_CHANGED')
    designs, contexts = validate_study(expected_study)
    required = set().union(*(set(t['members']) for t in expected_study['targets']))
    if set(package['joint_support']) != required or set(package['target_terms']) != {t['id'] for t in expected_study['targets']}:
        raise ValueError('TARGET_COVERAGE_CHANGED')
    tables = {}
    for node in required:
        table = verified_joint(designs[contexts[node]], node, expected_study['references'][node])
        supplied = package['joint_support'][node]
        if set(supplied) != set(CELL_KEYS) or any(F(supplied[k]) != table[k] for k in CELL_KEYS):
            raise ValueError('INDEPENDENT_SUPPORT_REPLAY_FAILED')
        if sum(table.values()) != 1 or any(p < 0 for p in table.values()):
            raise ValueError('INVALID_VERIFIED_SUPPORT')
        tables[node] = table
    # Verify the coefficient identity independently, without calling _terms.
    for target in expected_study['targets']:
        seen = set()
        own_target = target['kind'] == 'OWN_INVITATION'
        for term in package['target_terms'][target['id']]:
            if set(term) != {'node', 'cell', 'coefficient'}:
                raise ValueError('MEAN_TERM_FIELDS_CHANGED')
            n, key = term['node'], term['cell']
            if n not in target['members'] or key not in CELL_KEYS or (n, key) in seen:
                raise ValueError('MEAN_TERM_COVERAGE_CHANGED')
            seen.add((n, key))
            a, s = map(int, key.split(':'))
            event = a if own_target else s
            joint = tables[n][key]
            marginal = (sum((tables[n][f'{a}:{v}'] for v in (0, 1)), F(0)) if own_target
                        else sum((tables[n][f'{v}:{s}'] for v in (0, 1)), F(0)))
            if joint <= 0 or marginal <= 0:
                raise ValueError('ZERO_SUPPORT_MEAN_TERM')
            signed = F(1 if event else -1, len(target['members']))
            if F(term['coefficient']) * marginal != signed * joint:
                raise ValueError('MEAN_OPERATOR_REPLAY_FAILED')
        expected_cells = {(n, k) for n in target['members'] for k in CELL_KEYS if tables[n][k] > 0}
        if seen != expected_cells:
            raise ValueError('POSITIVE_SUPPORT_MEAN_TERM_MISSING')
        for n in target['members']:
            index = 0 if own_target else 1
            if any(sum((p for k, p in tables[n].items() if int(k.split(':')[index]) == event), F(0)) <= 0
                   for event in (0, 1)):
                raise ValueError('ZERO_EVENT_SUPPORT')
    return dict(passed=True, scope='EXACT_SUPPORT_AND_TOTAL_EXPECTATION_ONLY',
        evaluated_nodes=len(required), mean_terms=sum(map(len, package['target_terms'].values())),
        native_support_verifier_used=True, native_identification_certificate=False)


def execute_reference(package, expected_study, records):
    checked = verify_package(package, expected_study, digest(records))
    if set(records) != set(expected_study['node_order']):
        raise ValueError('COMPLETE_RECORD_ROSTER_REQUIRED')
    for row in records.values():
        if set(row) != {'invited', 'outcome'} or type(row['invited']) is not int or row['invited'] not in (0, 1):
            raise ValueError('INVALID_INVITATION_RECORD')
        if isinstance(row['outcome'], bool) or not math.isfinite(row['outcome']):
            raise ValueError('FINITE_OBSERVED_OUTCOME_REQUIRED')
    for payload in expected_study['designs'].values():
        for group, quota in zip(payload['groups'], payload['treated_quotas']):
            if sum(records[n]['invited'] for n in group) != quota:
                raise ValueError('REALIZED_ASSIGNMENT_VIOLATES_DESIGN')
    # Keep identification and input checks usable without the team estimator.
    try:
        from pfn_pipeline._internal.estimation.baselines.auxiliary_adjustment.estimators import estimate_ht_hajek
    except ModuleNotFoundError as exc:
        raise ValueError('EXTERNAL_ESTIMATOR_REQUIRED') from exc
    cell = {n: f"{records[n]['invited']}:{int(any(records[j]['invited'] for j in refs))}"
            for n, refs in expected_study['references'].items()}
    results = {}
    for target in expected_study['targets']:
        members = target['members']
        index = 0 if target['kind'] == 'OWN_INVITATION' else 1
        y = np.array([records[n]['outcome'] for n in members], dtype=float)
        indicator = np.array([int(cell[n].split(':')[index]) == 1 for n in members])
        p1 = np.array([float(sum((F(p) for k, p in package['joint_support'][n].items()
                                 if int(k.split(':')[index]) == 1), F(0))) for n in members])
        numerical = estimate_ht_hajek(outcomes=y, indicator_a=indicator, indicator_b=~indicator,
                                      propensity_a=p1, propensity_b=1-p1)
        expanded = sum(float(F(term['coefficient']) / F(package['joint_support'][term['node']][term['cell']]))
                       * records[term['node']]['outcome'] for term in package['target_terms'][target['id']]
                       if cell[term['node']] == term['cell'])
        if not numerical['HT'].supported or not math.isclose(expanded, numerical['HT'].estimate, abs_tol=1e-12, rel_tol=1e-12):
            raise ValueError('BOUND_ESTIMATION_OPERATOR_MISMATCH')
        results[target['id']] = dict(population=len(members), ht=numerical['HT'].estimate,
            expanded_cell_ht=expanded, hajek=numerical['Haj'].estimate if numerical['Haj'].supported else None)
    return dict(binding=package['binding'], replay=checked, estimates=results,
        role='LOCAL_NUMERICAL_REPLICATION', public_pipeline_handoff=False,
        native_identification_certificate=False, scientific_approval=False, pfn_executed=False)
