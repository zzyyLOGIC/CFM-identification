"""One source-basis check for independent audits. No approval or inference here."""
from copy import deepcopy
from dataclasses import dataclass
import json


ACTUAL_OUTCOME = (
    'Check what the source says the outcome represents. A definition may cover '
    'one result or expressly include all recorded results. A general description '
    'of a record does not by itself link its outcome to the actual arrangement. It must '
    'tie the response to what actually happened for those units, times and versions. '
    'Ordinary language suffices. Do not require the term potential outcome or a '
    'statement about unobserved alternatives. A log of assignments, linking files, '
    'recording two columns together, or coding labels alone leaves this UNKNOWN. '
    'Retain refusals, uncertainty, conflicts and scope limits.')


@dataclass(frozen=True)
class Rule:
    assertion: str
    related_only: tuple[str, ...]
    meaning: str
    require_source_spans: bool = False
    check_disputed_adoption: bool = False

    def choices(self):
        return {self.assertion: 'ADOPTED', **dict.fromkeys(self.related_only, 'UNKNOWN'), **_OTHER}


_OTHER = {'NOT_STATED': 'UNKNOWN', 'EXPLICITLY_DECLINED': 'NOT_ADOPTED',
          'UNDECIDED': 'UNDECIDED', 'CONFLICT': 'CONTRADICTED'}


class MissingCitation(ValueError):
    """A format retry may supply evidence, not clear existing objections."""

    def __init__(self, path, audit, prefix='NETWORK_PREMISE'):
        super().__init__(prefix + '_CITATION_REQUIRED: ' + path)
        self.prefix = prefix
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
            raise ValueError(self.prefix + '_RETRY_FINDINGS_INVALID')
        result = deepcopy(replacement)
        for finding in result.get('findings', []):
            prior = self.objections.get(finding.get('field'))
            if prior and (finding.get('verdict') == 'MATCH' or
                          (prior['verdict'] == 'READING_ERROR' and
                           finding.get('verdict') == 'NEEDS_CLARIFICATION')):
                finding.update(prior)
        return result



@dataclass(frozen=True)
class BasisChecks:
    key: str
    version: str
    prefix: str
    families: frozenset[str]
    rules: dict[str, Rule]

    @staticmethod
    def basis(row, value, finding):
        if 'record_scope' not in row:
            return value
        from .record_scope import assess
        return assess(row['code'], value, finding['evidence'])[0]

    def _review_schema(self, row):
        if 'record_scope' in row:
            from .record_scope import schema
            return schema(row['code'])
        rule = self.rules[row['code']]
        return dict(type='string', title=row['code'], enum=list(rule.choices()), description=rule.meaning)

    def _claims(self, reading):
        if (reading.get('family') or {}).get('value') not in self.families:
            return {}
        return {f'conditions.{i}': c for i, c in enumerate(reading['conditions'])
                if c['code'] in self.rules}

    def disputed_adoption(self, reading, audit):
        """Locate a cited, scope-specific overclaim. Never change a verdict.

        The evidence describes a related fact, but the reading promoted it to
        a scientific premise. Asking the same reader to rephrase the premise
        cannot settle this. Other substantive errors need the normal repair.
        """
        receipt = audit.get(self.key) or {}
        if receipt.get('version') != self.version:
            return {}
        claims = self._claims(reading)
        gaps = {}
        for finding in audit['findings']:
            path = finding['field']
            if finding['verdict'] == 'MATCH':
                continue
            if finding['verdict'] != 'READING_ERROR':
                return {}
            if path == 'coverage':
                continue
            row = claims.get(path)
            if not row or row['status'] != 'ADOPTED' or not row['evidence'] or not finding['evidence']:
                return {}
            rule = self.rules[row['code']]
            basis = self.basis(row, receipt.get(path), finding)
            if not rule.check_disputed_adoption or basis not in rule.related_only:
                return {}
            gaps[path] = dict(candidate=row, reason_code='PREMISE_EVIDENCE_DISPUTED',
                meaning=rule.meaning, reviewer_basis_not_evidence=basis,
                instruction='Check the original wording and scope. If the source settles this '
                    'point, report READING_OMISSION with the exact evidence and no question. '
                    'Only if the interpretation is missing or genuinely ambiguous, ask about '
                    'that interpretation alone. Do not request codes, data, or a restatement '
                    'of what was logged. Do not assume agreement.')
        return gaps

    def augment(self, request, reading):
        claims = self._claims(reading)
        if not claims:
            return request
        body = json.loads(request['user_prompt'])
        schema = body['output_schema']
        # Keys are audit field paths, not condition codes. A condition can apply
        # differently to two populations in the very same study.
        schema['properties'][self.key] = dict(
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
            properties={'version': dict(type='string', const=self.version), **{
                path: self._review_schema(row)
                for path, row in claims.items()}})
        schema['required'].append(self.key)
        return dict(request, user_prompt=json.dumps(body, ensure_ascii=False))

    def check(self, reading, audit, receipt, *, current):
        claims = self._claims(reading)
        if receipt is None and (not current or not claims) and not any(
                'record_scope' in row for row in claims.values()):
            return audit  # Previously bound audits have no extra source classification.
        if not claims or not isinstance(receipt, dict) or receipt.get('version') != self.version:
            raise ValueError(self.prefix + '_AUDIT_REQUIRED')
        if set(receipt) != {'version', *claims}:
            raise ValueError(self.prefix + '_AUDIT_COVERAGE')
        findings = {f['field']: f for f in audit['findings']}
        for path, row in claims.items():
            choices = self.rules[row['code']].choices()
            if path not in findings:
                raise ValueError(self.prefix + '_BASIS_INVALID: ' + path)
            finding = findings[path]
            try:
                basis = self.basis(row, receipt[path], finding)
            except ValueError as exc:
                # The review envelope, findings, source spans and binding were
                # checked already. A malformed component must not erase a veto.
                if 'record_scope' in row:
                    raise MissingCitation(path, audit, self.prefix + '_RECORD_SCOPE') from exc
                raise
            if not isinstance(basis, str) or basis not in choices:
                raise ValueError(self.prefix + '_BASIS_INVALID: ' + path)
            if finding['verdict'] != 'MATCH':
                continue
            # The caller can investigate a disagreement, never approve it.
            if choices[basis] != row['status']:
                finding.update(verdict='READING_ERROR', question=None, reason=(
                    f"Source basis {basis} conflicts with {row['code']}={row['status']}. "
                    "Recheck the original statement and its scope. " + self.rules[row['code']].meaning))
            elif basis != 'NOT_STATED' and not finding['evidence']:
                raise MissingCitation(path, audit, self.prefix)
            elif (self.rules[row['code']].require_source_spans or 'record_scope' in row) and (
                    basis == self.rules[row['code']].assertion):
                from .source_role_repair import cites
                if not cites(row,finding):
                    raise MissingCitation(path, audit, self.prefix)
        return {**audit, self.key: receipt}
