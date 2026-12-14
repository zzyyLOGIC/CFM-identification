"""Network reading facts. Resolve mechanical consequences, never scientific consent."""
from copy import deepcopy
from fractions import Fraction


def canonical_target(target):
    """Only convert an expressly proportional average. Never infer it from a sum."""
    result = deepcopy(target)
    weights = target.get('weights')
    if target.get('weight_basis') != 'PROPORTIONAL_AVERAGE' or not weights:
        return result, None
    values = {n: Fraction(v) for n, v in weights.items()}
    total = sum(values.values(), Fraction(0))
    if any(v < 0 for v in values.values()) or total <= 0:
        raise ValueError('LOCAL_INVALID_PROPORTIONAL_AVERAGE')
    result['weights'] = {n: str(v / total) for n, v in values.items()}
    return result, dict(rule='DECLARED_PROPORTIONAL_WEIGHTED_AVERAGE',
                        source_weights=deepcopy(weights), denominator=str(total),
                        weights=deepcopy(result['weights']))


CONSISTENCY = (
    'Check whether the source defines each recorded outcome as the result under the complete '
    'arrangement actually used for that observation. This correspondence can be stated in '
    'ordinary language, including in the definition of the score. It does not require the '
    'term potential outcome, outcomes under unobserved arrangements, or absence of spillovers. '
    'Check the same units, period and treatment version. A codebook, compliance, logging '
    'outcomes alongside assignments, or linking two files alone leaves this UNKNOWN. '
    'Retain refusals, uncertainty and conflicting versions. Never extend a limited scope.'
)
FINITE_MEANS = (
    'Where study or outcome_bounds carries the outcome domain, finite_means records a separate '
    'source assertion only. With just a binary or bounded outcome definition keep UNKNOWN here, '
    'cite the domain in its own field. The program checks its coverage and derives finiteness. '
    'Do not request a separate declaration for an adequate domain. Preserve express refusals '
    'and doubts. A sample range is not a domain. This does not establish model completeness.'
)
FRAME_RULE = (
    'Within a stated study model, a population explicitly used both as the frame for drawing '
    'assignments and as the same full evaluation set across those draws is fixed by construction. '
    'Cite both roles. A file, a fixed network, observing all rows once or saying "all" alone '
    'does not establish this. Check the weight rule separately. Keep unknowns and conflicts.'
)

# The period in the source is the index of one allocation, never a
# restriction on the distribution of the outcomes within that allocation.
PERIOD_CODE = 'single_period_response'
PERIOD_RULE = (
    'Use single_period_response only for an explicit no-carryover statement in a '
    'single-round study. If outcomes close each round and the source explicitly rules '
    'out carryover into the following round, preserve exactly that horizon in the '
    'statement. Never extend it to a longer horizon. The target, design and '
    'all reported means must refer to a single allocation per round, with the same unit '
    'of time. Keep this premise in conditions with the source and scope for confirmation. '
    'Omit this optional slot when absent. A per-period rate alone is insufficient. '
    'This premise places no restrictions on effects between units within a round. '
    'Never use it to absorb cross-unit exclusions, independence of outcomes over time, '
    'time-invariant means, equality, order, bounds, or any other restriction. Keep each '
    'such claim, dynamic histories, conflicting scopes or incomplete coverage of '
    'the requested period in remaining. '
    'Check both omission and duplication independently against the original sources.'
)


def timing_schema():
    """Only for new source responses. Audits and saved claims use the canonical boolean."""
    return dict(type='object', additionalProperties=False, required=['population', 'weights'],
                description=FRAME_RULE + ' Include the basis for each answer in target evidence.',
                properties=dict(
                    population=dict(type='string', enum=[
                        'PRESET', 'INVARIANT_DRAW_FRAME', 'DEPENDS_ON_REALIZATION', 'UNKNOWN'],
                        description='Use UNKNOWN when only links or weights have stated timing. '
                                    'PRESET requires an explicit pretreatment roster or selection rule. '
                                    'INVARIANT_DRAW_FRAME requires both roles above. Use DEPENDS_ON_REALIZATION '
                                    'for selection by actual assignments, responses or results.'),
                    weights=dict(type='string', enum=[
                        'EQUAL', 'PRESET', 'DEPENDS_ON_REALIZATION', 'UNKNOWN'],
                        description='EQUAL for an explicit equal-weight rule. PRESET for other explicitly '
                                    'predetermined weights. Use UNKNOWN for absent or unclear timing.')))


def has_text_evidence(claim, file_ids=()):
    excluded = {'uploaded_network', *file_ids}
    return any(isinstance(e, dict) and isinstance(e.get('source_id'), str)
               and e['source_id'].strip() and e['source_id'].split('#L')[0] not in excluded
               for e in claim.get('evidence') or ())


def _distinct(values):
    return (isinstance(values, list) and bool(values)
            and all(isinstance(v, str) and v for v in values) and len(set(values)) == len(values))


def resolve_timing(claim, nodes):
    """Return the joint implication of two sourced rules, before independent source audit."""
    target = claim['value']
    facts = target['fixed_before_assignment']
    schema = timing_schema()['properties']
    if set(facts) != set(schema) or any(facts[k] not in v['enum'] for k, v in schema.items()):
        raise ValueError('LOCAL_TARGET_TIMING_FACTS_INVALID')
    if 'DEPENDS_ON_REALIZATION' in facts.values():
        return False
    if 'UNKNOWN' in facts.values() or not has_text_evidence(claim):
        return None
    pop, weights = target.get('population'), target.get('weights')
    if not _distinct(nodes) or not _distinct(pop) or not set(pop).issubset(nodes):
        return None
    if facts['population'] == 'INVARIANT_DRAW_FRAME' and set(pop) != set(nodes):
        raise ValueError('LOCAL_TARGET_FRAME_NOT_FULL')
    if not isinstance(weights, dict) or set(weights) != set(pop):
        return None
    if facts['weights'] == 'EQUAL':
        if not all(isinstance(w, str) for w in weights.values()):
            raise ValueError('LOCAL_TARGET_WEIGHT_FORMAT')
        try:
            values = {Fraction(w) for w in weights.values()}
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError('LOCAL_TARGET_WEIGHT_FORMAT') from exc
        if values != {Fraction(1, len(pop))} or target.get('weight_basis') == 'PROPORTIONAL_AVERAGE':
            raise ValueError('LOCAL_TARGET_EQUAL_WEIGHT_MISMATCH')
    return True


ALL_NODES = 'ALL_FILE_NODES'
EQUAL = 'EQUAL_OVER_POPULATION'


def expand_target(claim, nodes, file_ids):
    """Expand explicit operators only. Never infer population, weights or a premise from a file."""
    target = claim['value']
    if not has_text_evidence(claim, file_ids):
        raise ValueError('TARGET_SELECTION_SOURCE_REQUIRED')
    if target.get('population') == ALL_NODES:
        target['population'] = list(nodes)
    if target.get('weights') == EQUAL:
        pop = target.get('population', list(nodes))
        if not _distinct(pop) or not set(pop).issubset(nodes):
            raise ValueError('EQUAL_WEIGHT_POPULATION_REQUIRED')
        if target.get('weight_basis') == 'PROPORTIONAL_AVERAGE':
            raise ValueError('EQUAL_WEIGHT_BASIS_CONFLICT')
        target['weights'] = dict.fromkeys(pop, str(Fraction(1, len(pop))))


def offer_repeated_fields(schema, *, include_information=True):
    """Compact notation for *declared* repetitions. A file supplies no scientific claim."""
    defs = schema.get('$defs', {})
    info = defs.get('Information', {}).get('properties', {})
    design = defs.get('HeterogeneousBernoulliDesignV1', {}).get('properties', {})
    offers = []
    condition = defs.get('ScopedCondition', {}).get('properties', {})
    if 'covered_nodes' in condition:
        covered = condition['covered_nodes']
        condition['covered_nodes'] = dict(anyOf=[covered, dict(type='string', const=ALL_NODES)],
            description=covered.get('description', '') + ' ALL_FILE_NODES is shorthand only '
            'for a statement explicitly covering the full roster. Cite that declaration '
            'in the study text or network_description. A generated file summary '
            'alone cannot establish a premise, even with an explicit list. '
            'The question, roster or evaluation weights cannot establish this scope.')
        offers.append('condition_scope')
    if 'propensities' in design:
        design['propensities'] = dict(anyOf=[design['propensities'], dict(type='string')],
            description='A single rational string only for an explicitly common probability '
                        'for every unit in independent draws. Otherwise give the full map. '
                        'If a probability is unknown keep the complete design null.')
        offers.append('propensities')
    if include_information and 'arm_cells' in info and 'outcome_nodes' in info and 'Cell' in defs:
        cells = info['arm_cells']
        coords = defs['Cell']['properties']
        item = dict(type='object', additionalProperties=False, required=['own','exposure'],
                    properties={key: coords[key] for key in ('own','exposure')})
        repeated = dict(type='object', additionalProperties=False, required=['each_outcome_node'],
                        properties=dict(each_outcome_node=dict(type='array', minItems=1, items=item)))
        info['arm_cells'] = dict(anyOf=[cells, repeated],
            description=cells.get('description','') + ' For identical NODE_ARM_MEANS coverage '
            'at every listed outcome node, give each_outcome_node with the shared list of '
            'own/exposure pairs ONCE. Do not create missing pairs or supply numerical values.')
        info['outcome_nodes'] = dict(anyOf=[info['outcome_nodes'],dict(type='string', const=ALL_NODES)],
            description='Use ALL_FILE_NODES only for explicit coverage of every file node by this '
                        'information source. Scope of the question alone is insufficient.')
        offers.append('information')
    return offers


def repeated_fields(answer, offers):
    if 'condition_scope' in offers and isinstance(answer.get('conditions'), list):
        for claim in answer['conditions']:
            if isinstance(claim, dict) and claim.get('covered_nodes') == ALL_NODES:
                yield 'condition_scope', claim
    design = answer.get('design')
    if 'propensities' in offers and isinstance(design, dict):
        value = design.get('value')
        if isinstance(value, dict) and isinstance(value.get('propensities'), str):
            yield 'propensities', design
    if 'information' in offers and isinstance(answer.get('information'), list):
        for claim in answer['information']:
            value = claim.get('value') if isinstance(claim, dict) else None
            if isinstance(value, dict) and (value.get('outcome_nodes') == ALL_NODES
                                            or isinstance(value.get('arm_cells'), dict)):
                yield 'information', claim


def expand_repeated(kind, claim, nodes, file_ids):
    """Only duplicate explicit coordinates. Never compute a mean or infer support here."""
    if not has_text_evidence(claim, file_ids):
        raise ValueError('REPEATED_FIELD_SOURCE_REQUIRED')
    if kind == 'condition_scope':
        if claim.get('covered_nodes') != ALL_NODES or not _distinct(list(nodes)):
            raise ValueError('CONDITION_NODE_SCOPE_INVALID')
        # Only expand the expressly requested file reference. The stance,
        # application to other assignments and evidence are reviewed as given.
        claim['covered_nodes'] = list(nodes)
        return
    value = claim['value']
    if kind == 'propensities':
        if value.get('kind') != 'heterogeneous_bernoulli_binary_v1':
            raise ValueError('COMMON_PROBABILITY_DESIGN_MISMATCH')
        value['propensities'] = dict.fromkeys(nodes, value['propensities'])
        return
    if value.get('outcome_nodes') == ALL_NODES:
        value['outcome_nodes'] = list(nodes)
    cells = value.get('arm_cells')
    if not isinstance(cells, dict):
        return
    scope = value.get('outcome_nodes')
    pairs = cells.get('each_outcome_node')
    if (value.get('operator') != 'NODE_ARM_MEANS'
            or value.get('availability') != 'SYMBOLIC_POPULATION_OPERATOR'
            or set(cells) != {'each_outcome_node'} or not isinstance(pairs, list) or not pairs
            or not _distinct(scope) or not set(scope).issubset(nodes)):
        raise ValueError('COMMON_CELL_COVERAGE_INVALID')
    if (any(not isinstance(p, dict) or set(p) != {'own','exposure'}
            or type(p['own']) is not int or p['own'] not in (0, 1)
            or type(p['exposure']) is not int or p['exposure'] < 0 for p in pairs)
            or len({(p['own'],p['exposure']) for p in pairs}) != len(pairs)):
        raise ValueError('COMMON_CELL_COORDINATES_INVALID')
    value['arm_cells'] = [dict(node=node, **p) for node in scope for p in pairs]
