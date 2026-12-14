"""Source meanings shared by network extraction, correction and independent review.

The reader records the source's stance. The reviewer separately names what the
source actually covers. Agreement is necessary, never a scientific approval.
"""
from copy import deepcopy
from dataclasses import dataclass
import json

from .network_evidence import CONSISTENCY, FINITE_MEANS, PERIOD_CODE, PERIOD_RULE


@dataclass(frozen=True)
class Rule:
    assertion: str
    related_only: tuple[str, ...]
    meaning: str


_COMPLETE = Rule(
    'RESTRICTIONS_EXHAUSTIVE', ('BOUNDS_OR_TABLE_ONLY',),
    'The stated model allows only the supplied information, ranges and restrictions. '
    'A known outcome range or coverage of every observed cell alone does not say this. '
    'An equivalent explicit scope statement can both rule out further information '
    'and allow every unspecified mean to vary freely within its stated range. '
    'Require both parts covering every relevant unknown, preserve any joint limits '
    'and cite the declaration. Silence, lack of knowledge alone and partial coverage '
    'do not establish completeness.')

RULES = {
    PERIOD_CODE: Rule('NO_CROSS_PERIOD_EFFECTS', ('PERIOD_LABEL_ONLY',), PERIOD_RULE),
    'randomization': Rule(
        'DRAW_INDEPENDENT_OF_OUTCOMES', ('DRAW_ONLY', 'OWN_PROSPECTS_ONLY'),
        'The actual full draw is independent of how the covered units would fare under '
        'the possible assignments. Ordinary language about drawing without regard to '
        'how any unit would do suffices. Independent draws between units, their odds, '
        'or a proposed policy alone do not. Independence of each draw from just that '
        'unit’s own prospects leaves the other units and arrangements open.'),
    'consistency': Rule('OUTCOME_UNDER_ACTUAL_PLAN', ('ASSIGNMENT_LOG_ONLY',), CONSISTENCY),
    'fixed_network': Rule(
        'FIXED_BEFORE_AND_DURING', ('LINKS_OR_TIMING_ONLY',),
        'The links were in place before assignment and held fixed throughout. '
        'A complete file, a date, or a fixed roster alone does not establish both.'),
    'finite_means': Rule('MEANS_STATED_FINITE', ('OUTCOME_DOMAIN_ONLY',), FINITE_MEANS),
    'full_vector_exchangeability': Rule(
        'COMPARABLE_FULL_PLANS', ('ASSIGNMENT_LAW_ONLY',),
        'The entire actual assignment is independent of potential outcomes given '
        'the specified background. Known probabilities alone do not establish comparability.'),
    'mean_sufficiency': Rule(
        'SAME_STATE_SAME_MEAN', ('GROUPING_ONLY',),
        'Holding own and peer states fixed suffices for the same unit’s mean across '
        'the covered arrangements. Defining a group or reporting its mean alone does not.'),
    'first_stage_exclusion': Rule(
        'NO_SEPARATE_FIRST_STAGE_EFFECT', ('TWO_STAGE_RULE_ONLY',),
        'At the same final allocation, the initial quota plan has no separate effect '
        'on outcomes. A two-stage drawing procedure alone does not assert this.'),
    'selection_on_potential_outcomes_allowed': Rule(
        'SELECTION_EXPLICITLY_ALLOWED', ('OBSERVATIONAL_OR_NO_COMPARABILITY_ONLY',),
        'The model permits dependence of actual assignments on potential outcomes. '
        'Observational data or declining comparability alone do not state this permission.'),
    'complete_bounded_model': _COMPLETE,
    'finite_mean_model_complete': _COMPLETE,
}

FAMILIES = frozenset(('NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY',
                      'NETWORK_OBSERVATIONAL_POLICY', 'NETWORK_JOINT_MEANS'))
VERSION = 'network-premises/1'
KEY = 'network_premises'
_OTHER = {'NOT_STATED': 'UNKNOWN', 'EXPLICITLY_DECLINED': 'NOT_ADOPTED',
          'UNDECIDED': 'UNDECIDED', 'CONFLICT': 'CONTRADICTED'}


class MissingCitation(ValueError):
    """A format retry may supply evidence, not clear existing objections."""

    def __init__(self, path, audit):
        super().__init__('NETWORK_PREMISE_CITATION_REQUIRED: ' + path)
        self.binding = audit['binding']
        self.objections = {f['field']: deepcopy(f) for f in audit['findings']
                           if f['verdict'] != 'MATCH'}

    def retain_objections(self, replacement):
        # The original findings have already passed the ordinary field,
        # binding and citation checks. Check the combined response again.
        if not self.objections or not isinstance(replacement, dict):
            return replacement
        if replacement.get('binding') != self.binding:
            raise ValueError('JOINT_AUDIT_STALE')
        if not isinstance(replacement.get('findings'), list) or not all(
                isinstance(f, dict) and isinstance(f.get('field'), str)
                for f in replacement['findings']):
            raise ValueError('NETWORK_PREMISE_RETRY_FINDINGS_INVALID')
        result = deepcopy(replacement)
        for finding in result.get('findings', []):
            prior = self.objections.get(finding.get('field'))
            if prior and (finding.get('verdict') == 'MATCH' or
                          (prior['verdict'] == 'READING_ERROR' and
                           finding.get('verdict') == 'NEEDS_CLARIFICATION')):
                finding.update(prior)
        return result


def _claims(reading):
    if (reading.get('family') or {}).get('value') not in FAMILIES:
        return {}
    return {f'conditions.{i}': c for i, c in enumerate(reading['conditions'])
            if c['code'] in RULES}


def _choices(code):
    rule = RULES[code]
    return {rule.assertion: 'ADOPTED', **dict.fromkeys(rule.related_only, 'UNKNOWN'), **_OTHER}


def augment(request, reading):
    claims = _claims(reading)
    if not claims:
        return request
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    # Keys are audit field paths, not condition codes. A condition can apply
    # differently to two populations in the very same study.
    schema['properties'][KEY] = dict(
        type='object', additionalProperties=False,
        description=(
            'Independently classify each source statement from the originals, including replies. '
            'Use the exact scope of this field. For every MATCH except NOT_STATED, include at '
            'least one supporting source line in the evidence of that same finding. This also '
            'applies when the candidate is UNKNOWN and you found only a related fact. Cite '
            'the original fact there even if another finding already cites it. '
            'Choose the substantive assertion only if the source adopts it. A related fact '
            'alone leaves the premise UNKNOWN. NOT_STATED covers silence. Explicit refusal, '
            'uncertainty and conflict take precedence over related facts. Never infer adoption '
            'from the candidate, a design parameter, a method requirement or the model answer. '
            'A faithful UNKNOWN can MATCH. Separately check the quoted words and scope.'),
        required=['version', *claims],
        properties={'version': dict(type='string', const=VERSION), **{
            path: dict(type='string', title=row['code'], enum=list(_choices(row['code'])),
                       description=RULES[row['code']].meaning)
            for path, row in claims.items()}})
    schema['required'].append(KEY)
    return dict(request, user_prompt=json.dumps(body, ensure_ascii=False))


def check(reading, audit, receipt, *, current):
    claims = _claims(reading)
    # This new interpretation has no pre-classification legacy form.
    if receipt is None and any(c['code']==PERIOD_CODE for c in claims.values()):
        raise ValueError('PERIOD_SCOPE_AUDIT_REQUIRED')
    if receipt is None and (not current or not claims):
        return audit  # Previously bound audits have no extra source classification.
    if not claims or not isinstance(receipt, dict) or receipt.get('version') != VERSION:
        raise ValueError('NETWORK_PREMISE_AUDIT_REQUIRED')
    if set(receipt) != {'version', *claims}:
        raise ValueError('NETWORK_PREMISE_AUDIT_COVERAGE')
    findings = {f['field']: f for f in audit['findings']}
    for path, row in claims.items():
        basis = receipt[path]
        choices = _choices(row['code'])
        if not isinstance(basis, str) or basis not in choices or path not in findings:
            raise ValueError('NETWORK_PREMISE_BASIS_INVALID: ' + path)
        finding = findings[path]
        if finding['verdict'] != 'MATCH':
            continue
        # Never turn a disagreement into approval, or ask the user to resolve
        # the model's inconsistency. The existing bounded field repair handles it.
        if choices[basis] != row['status']:
            finding.update(verdict='READING_ERROR', question=None, reason=(
                f"Source basis {basis} conflicts with {row['code']}={row['status']}. "
                "Recheck the original statement and its scope. " + RULES[row['code']].meaning))
        elif basis != 'NOT_STATED' and not finding['evidence']:
            raise MissingCitation(path, audit)
        elif row['code']==PERIOD_CODE and basis=='NO_CROSS_PERIOD_EFFECTS':
            from .source_role_repair import cites
            if not cites(row,finding):
                raise MissingCitation(path, audit)
    return dict(audit, network_premises=receipt)
