"""Separate marginal allocation chances from the source's joint design rule.

This is an evidence gate, not a design parser or scientific approval. The
explicit-independence check is only a necessary textual safeguard; the normal
source audit still checks meaning, parameters, negation and applicability.
"""
from copy import deepcopy
from fractions import Fraction
import json
import re
from typing import Literal
from pydantic import Field, model_serializer
from .joint_reading import Strict, Citation, resolve_evidence, sources, check_citations
from .fact_evidence import agreed_spans

VERSION = 'network-design-source-audit/1'
QUESTION = '这些对象是各自独立抽签，还是先定总名额、分组抽签，或使用其他规则？请说明实际方式；尚未确定也可以直接说。'
KINDS = {
    'heterogeneous_bernoulli_binary_v1': 'INDEPENDENT_UNITS',
    'complete_randomization_binary_v1': 'FIXED_TOTAL',
    'two_group_fixed_quota_binary_v1': 'GROUP_QUOTAS',
    'multi_group_fixed_quota_binary_v2_5': 'GROUP_QUOTAS',
    'cluster_bernoulli_binary_v2_4': 'CLUSTER_ALLOCATION',
    'two_stage_quota_mixture_binary_v2_7': 'TWO_STAGE',
    'unequal_probability_fixed_quota_binary_v1': 'WEIGHTED_QUOTA',
    'rerandomized_balanced_binary_v1': 'BALANCE_SCREENED',
}


class AssignmentTable(Strict):
    source_id: str
    node_columns: dict[str,str]
    probability_column: str
    row_filter: dict[str,str] | None = Field(default=None,
        description='Optional exact column=value selectors when one source table contains several separately named designs/policies/periods. Select only the original assignment law explicitly identified by the sources; cite the column meaning and selected label. Never select by node-assignment or probability columns. Null for a single law or when no table is used.')

    @model_serializer(mode='wrap')
    def compatible(self,handler):
        value=handler(self)
        if value.get('row_filter') is None:value.pop('row_filter',None)
        return value


class Scope(Strict):
    basis: Literal['EXPLICIT_JOINT_RULE', 'MARGINAL_CHANCES_ONLY', 'REALIZATION_ONLY', 'NOT_STATED', 'CONFLICTING']
    rule: Literal['INDEPENDENT_UNITS', 'FIXED_TOTAL', 'GROUP_QUOTAS', 'CLUSTER_ALLOCATION',
                  'TWO_STAGE', 'WEIGHTED_QUOTA', 'BALANCE_SCREENED', 'OTHER', 'UNKNOWN']
    evidence: list[Citation]
    assignment_table: AssignmentTable | None = None
    missing_parameter: Literal['UNIT_PROBABILITIES', 'TOTAL_QUOTA'] | None = None


class ObservationalScope(Strict):
    """Evidence for an explicit statement that there was no random design."""
    basis: Literal['NONRANDOM_ALLOCATION', 'RANDOMIZED', 'CONFLICTING', 'UNKNOWN']
    evidence: list[Citation]


def _observational_claim(reading):
    # An explicit, cited null can refer to *no lottery*, not a missing
    # parameter of a lottery. Never use this branch for a proposed design.
    return ((reading.get('family') or {}).get('value') == 'NETWORK_OBSERVATIONAL_POLICY'
            and ((reading.get('study') or {}).get('value') or {}).get('regime') == 'OBSERVATIONAL'
            and isinstance(reading.get('design'), dict)
            and reading['design'].get('value') is None)


def applies(reading):
    return isinstance(reading.get('design'), dict)


_DRAW = r"(?:assign(?:ed|ment|ments|ing)?|randomi[sz]\w*|draws?|drawn|drew|Bernoulli|coins?|toss\w*)"
_UNIT = r"(?:each|every|per)\s+([a-z][a-z-]{1,32})\b"
_ALLOCATION_EVENT = r'(?:(?:fair )?coin (?:toss|flip)|(?:random )?(?:draw|assignment))'
_NON_UNIT = frozenset(('outcome', 'result', 'score', 'factor', 'feature', 'covariate',
                       'characteristic', 'chance', 'probability', 'rate', 'forecast'))
# Both arguments of an independence statement must be allocation events.
# Parse the owner and the event separately. A different owner's *result*,
# a different unit of assignment or a different event cannot fill this slot.
_OWNER = r'[a-z][a-z-]+(?: [a-z][a-z-]+){0,2}'
_EVENT = rf'(?:{_ALLOCATION_EVENT}|(?:random )?lottery)'
_OWNED_EVENT = re.compile(
    rf"(?:each|every) (?P<owner>{_OWNER})'s (?P<event>{_EVENT})"
    rf"|(?:the )?(?P<what>{_EVENT}) (?:for|of) (?:each|every) (?P<unit>{_OWNER})")


def _plural(phrase):
    if re.search('[^aeiou]y$', phrase):
        return phrase[:-1]+'ies'
    return phrase+('es' if phrase.endswith(('s', 'x', 'z', 'ch', 'sh')) else 's')


def _same_event_across_units(subject, complement):
    """Require matching unit and event on both sides of a universal statement."""
    match = _OWNED_EVENT.fullmatch(subject)
    if not match:
        return False
    unit = match['owner'] or match['unit']
    event = match['event'] or match['what']
    if _NON_UNIT.intersection(unit.split()):
        return False
    plural_owner, plural_event = _plural(unit), _plural(event)
    # Require the other assignments collectively. A single pair, a
    # qualification or an exception cannot establish the whole rule.
    return bool(re.fullmatch(
        rf"(?:(?:all )?(?:the )?other {plural_owner}' {plural_event}"
        rf"|(?:the )?{plural_event} (?:of|for) (?:all )?(?:the )?other {plural_owner})", complement))


_PER_UNIT_ALLOCATION = re.compile(
    rf'(?:each|every) (?:(?:{_ALLOCATION_EVENT})(?: is| was)?|'
    rf'(?P<unit>[a-z][a-z-]+) (?:gets|got|has|had|receives|received|is given|was given) '
    rf'(?:(?:its|their) own |a |an ){_ALLOCATION_EVENT}(?: (?:is|was))?)')
_DENIAL = re.compile(
    r"\b(?:not|never|neither|whether|unclear|unknown|unsure|doubt\w*|uncertain|"
    r"cannot|can['’]t|could|would|may|might|if|no|without|unconfirmed|didn['’]t)\b", re.I)
# A lottery can be a single pooled draw. Only count this spelling when
# independence applies to separate per-unit lotteries, never to their odds.
_SEPARATE_LOTTERIES = re.compile(
    r'\b(?:each|every) [a-z][a-z-]*(?: [a-z][a-z-]*){0,2} '
    r'(?:has|had|gets|got|runs|ran|holds|held|enters|entered|receives|received) '
    r'(?:(?:its|their) own |an )independent (?:random )?lottery'
    r'(?=$|,| (?:each|every|on|at|for|to|with|daily|weekly|monthly|per)\b)|'
    r'\blotteries (?:are|were) (?:mutually )?independent (?:of|from) (?:each other|one another)\b')
_RECIPROCAL = re.compile(
    r'(?:all )?(?:the |these |our )?(?P<event>(?:random |treatment )?assignments|'
    r'(?:random )?draws|(?:coin )?(?:flips|tosses)|coins|lotteries) (?:are|were) '
    r'(?:mutually )?independent,? (?P<both>both )?(?:of|from) (?:each other|one another)'
    r'(?:,? (?:and|as well as) (?:of|from) (?P<object>[a-z][a-z \x27-]*))?')
_LIMIT = re.compile(r'\b(?:unless|but|except|only|provided|conditional|quota|within|'
                    r'subject|however|dependent|correlated|constrained|linked|pooled|shared)\b')


def _per_unit_coin(previous):
    """Resolve a physical coin to an allocation event in the same citation."""
    clause = ' '.join(previous.split())
    if _LIMIT.search(clause) or _DENIAL.search(clause.replace(' whether ', ' ', 1)):
        return False
    match = re.fullmatch(
        r'(?:a|one) (?:fair )?coin(?: (?:toss|flip))? (?:at|for|in) (?:each|every) '
        r'(?P<unit>[a-z-]+(?: [a-z-]+){0,2}) (?:decides?|decided|determines?|determined|'
        r'is used to decide|was used to decide) (?:whether|which|who) [a-z \x27-]+', clause)
    return bool(match and not _NON_UNIT.intersection(match['unit'].split()))


def _coordinated_draws(text, previous=''):
    """The first complement must say *which draws* are independent.

    In 'draws were independent of one another and of what demand would be',
    the modal qualifies demand only. Never strip a modal from the actual
    assignment rule, or accept independence from outcomes on its own.
    """
    text = ' '.join(text.split())
    # A plural, unqualified assertion about the draws may be followed
    # by a separate predicate about outcomes. A modal in its embedded
    # question does not qualify the first predicate. Do not strip a
    # condition, a negation, or the complement in "independent of ...".
    pair = re.fullmatch(
        r'(?P<main>.+?)(?:,? and (?:have|had) nothing to do with|'
        r',? and (?:are|were) unrelated to|, unrelated to) '
        r'(?P<rest>(?:how|what|which) [a-z \x27-]+)', text)
    if pair:
        main = pair['main']
        if not re.fullmatch(
                r'(?:(?:all )?(?:the |these |our )?)(?:(?:random |treatment )?assignments|'
                r'(?:random )?draws|(?:coin )?(?:flips|tosses)) (?:are|were) '
                r'(?:mutually )?independent'
                r'(?:,? and (?:each|every) [a-z-]+ (?:has|had) (?:the same|an equal) '
                r'(?:chance|probability))?|'
                r'(?:each|every)(?: [a-z-]+)? (?:gets|got|has|had|receives|received) '
                r'(?:(?:its|their) own |an )independent ' + _ALLOCATION_EVENT +
                r'(?: for [a-z -]+)?', main) or _DENIAL.search(main):
            return False
        rest = pair['rest']
        if _LIMIT.search(rest):
            return False
        rest = re.sub(r'\b((?:how|what|which) [a-z \x27-]+?)would\b', r'\1', rest, count=1)
        return not _DENIAL.search(rest)
    match = _RECIPROCAL.fullmatch(text)
    if not match:
        return False
    if match['event']=='coins' and not _per_unit_coin(previous):
        return False
    obj = match['object']
    if not obj:
        return not match['both']
    if _LIMIT.search(obj):
        return False
    if obj.startswith(('how ', 'what ', 'which ')):
        obj = re.sub(r'\bwould\b', '', obj, count=1)
    return not _DENIAL.search(obj)


def _english_draw_anchor(quote):
    """Keep a comma-attached modifier with its draw, but check what it refers to."""
    previous = ''
    for sentence in re.split(r"(?<!\d)\.|\.(?!\d)|[;\n。；!]", quote.lower()):
        text = sentence.strip()
        prior, previous = previous, text
        if _coordinated_draws(text, prior):
            return True
        # Independence of physical objects is not an allocation rule.
        # Do not let an unbound or qualified assertion take the fallback.
        if re.match(r'^(?:all )?(?:the |these |our )?coins (?:are|were)\b', text):
            continue
        if not re.search(r'\bindependent(?:ly)?\b', text) or '?' in text or _DENIAL.search(text):
            continue
        # A failed reciprocal test must not fall through to the unqualified
        # verb shortcut, e.g. "independent, both of demand and of staffing".
        if re.search(r'\bindependent(?:ly)?(?:,\s*|\s+both\s+)(?:both )?(?:of|from)\b', text):
            continue
        pair = re.fullmatch(r'(.+?) (?:is|was) (?:mutually )?independent (?:of|from) (.+)',
                            ' '.join(text.replace('’', "'").split()))
        if pair and _same_event_across_units(*pair.groups()):
            return True
        if (_SEPARATE_LOTTERIES.search(text)
                and not re.search(r'\b(?:except|unless|but|only|within|subject|however|quota|conditional|'
                                  r'provided|linked|pooled|correlated|shared|dependent)\b', text)):
            return True
        # Independence from outcomes, staff or other covariates does not
        # specify independence across draws. The complement must name the
        # units from a per-unit allocation clause or refer to one another.
        qualified = re.search(r'\bindependent(?:ly)?\s+(?:of|from)\s+(.*)$', text)
        if qualified:
            part = text[:qualified.start()].rstrip(' ,')
            other = qualified[1].strip()
            unit_scope = part
            if re.match(r'^each\s+(?:had|has|gets|got|was|is)\b', part):
                if not re.search(r'\b'+_DRAW+r'\b', prior, re.I) or _DENIAL.search(prior):
                    continue
                unit_scope = prior
            if not re.search(r'\b'+_DRAW+r'\b', part, re.I) and not (
                    re.search(r'\b(?:each|every)\b', part) and re.search(r'\b(?:chance|probability)\b', part)
                    and re.search(r'\b'+_DRAW+r'\b', unit_scope, re.I)):
                continue
            if other in ('each other', 'one another'):
                return True
            # A pronoun can denote the other draws only when its immediate
            # antecedent is a single, unambiguous per-unit allocation event.
            # A chance per unit or independence from outcomes does not suffice.
            if re.fullmatch(r'(?:all )?(?:the )?others', other):
                event = _PER_UNIT_ALLOCATION.fullmatch(' '.join(part.split()))
                if event and event['unit'] not in _NON_UNIT:
                    return True
            for noun in re.findall(r'\b'+_UNIT, unit_scope):
                if noun in _NON_UNIT:
                    continue
                plural = _plural(noun)
                if other.removeprefix('all ') in ('the other '+plural, 'other '+plural):
                    return True
            continue
        # No object of "independent" given. Require an actual allocation verb
        # or noun in the same clause. A marginal chance alone is never enough.
        for clause in text.split(','):
            if re.search(r'\bindependent(?:ly)?\b[^.;\n]{0,32}\b'+_DRAW+r'\b', clause, re.I) or \
                    re.search(r'\b'+_DRAW+r'\b[^.;\n]{0,32}\bindependent(?:ly)?\b', clause, re.I):
                return True
    return False



# Ordinary business writing also states an independent allocation by saying
# who receives an intervention and with what chance. This additional spelling
# needs corroboration in the *same* source fragment and exact design values.
_CARDINALS = {word: value for value, word in enumerate((
    'one two three four five six seven eight nine ten eleven twelve thirteen fourteen '
    'fifteen sixteen seventeen eighteen nineteen twenty').split(), 1)}
_CARDINALS.update(thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90)
_COUNT = r'(?:[1-9]\d{0,5}|' + '|'.join(_CARDINALS) + r')'
_RATIO_SEP = r'(?:\s*/\s*|\s+(?:in|out of)\s+|-in-|-out-of-)'
_NUMBER = (rf'(?P<p>\d{{1,3}}(?:\.\d+)?\s*(?:%|percent)|0\.\d+|'
           rf'{_COUNT}{_RATIO_SEP}{_COUNT})')
_RATE = _NUMBER + r'\s+(?:chance|probability)\b'
_RATE_MARKER = re.compile(r'(?<![\w/.-])' + _RATE, re.I)
_CHANCE = r'(?:with|at)\s+(?:an?\s+)?' + _RATE


def _exact_chance(phrase):
    """Decode only an explicit probability in a matched allocation clause.

    Never convert a sample count, a quota, or odds into a per-unit chance.
    Keep the original evidence intact and compare rationals without rounding.
    """
    phrase = phrase.lower()
    if phrase.endswith(('%', 'percent')):
        return Fraction(phrase.removesuffix('%').removesuffix('percent').strip()) / 100
    if phrase.startswith('0.'):
        return Fraction(phrase)
    num, den = re.split(_RATIO_SEP, phrase)
    return Fraction(int(_CARDINALS.get(num, num)), int(_CARDINALS.get(den, den)))


_EACH = r'(?:each|every)\s+[a-z][a-z-]*(?:\s+[a-z][a-z-]*){0,2}'
_ITEM = r'(?:[a-z][a-z-]*\s+){0,6}[a-z][a-z-]*'
_ALLOCATIONS = tuple(re.compile(pattern, re.I) for pattern in (
    # Subject followed by the allocation, or probability followed by the allocation.
    rf'\b{_EACH}\s+(?:will\s+)?independently\s+(?:gets?|got|receives?|received)\s+(?P<item>{_ITEM})\s+{_CHANCE}',
    rf'\b(?:{_EACH}|each)\s+(?:independently\s+(?:has|had)\s+an?'
    rf'|(?:has|had)\s+an?\s+independent)\s+{_RATE}\s+of\s+(?:getting|receiving)\s+(?P<item>{_ITEM})',
    # An externally controlled activation at each unit.
    rf'\b(?:activat(?:e|es|ed)|enabl(?:e|es|ed)|(?:switch(?:es|ed)?|turn(?:s|ed)?)\s+on)'
    rf'\s+(?P<item>{_ITEM})\s+independently\s+(?:at|for|in)\s+{_EACH}\s+{_CHANCE}',
    rf'\b(?:switch(?:es|ed)?|turn(?:s|ed)?)\s+(?P<item>{_ITEM})\s+on'
    rf'\s+independently\s+(?:at|for|in)\s+{_EACH}\s+{_CHANCE}',
))
_UNSETTLED = re.compile(
    r"\b(?:might|may|if|possibly|hypothetical|suppose|assuming|assume|example|proposed|instead|"
    r"except|unless|uncertain|unlikely|incorrect|false|denied|denies|misleading|incorrectly|hypothesi[sz]e|reject\w*|"
    r"quota|capacity|together|shared|correlated|jointly|dependent|cluster\w*|stratifi\w*)\b"
    r"|n['’]t\b|\bindependent(?:ly)?\s+(?:of|from)\b", re.I)


# A number qualifying an *allocation event* is a parameter of that
# event. Check it against the entire design, even if a less specific
# independence anchor would otherwise succeed.
_RATED_EVENT = rf'independent\s+{_NUMBER}\s+{_EVENT}\b'
_EVENT_CLAIM = re.compile(
    rf'(?P<owner>{_EACH})\s+(?:gets|got|has|had|receives|received|is given|was given) '
    rf'(?:(?:its|their) own |an ){_RATED_EVENT}(?: for (?P<item>{_ITEM}))?'
    r'(?:, unrelated to (?P<outcome>(?:whether|how|what|which) [a-z \x27-]+))?', re.I)


def _agrees_with_draw(reading, text, chance):
    event = _EVENT_CLAIM.fullmatch(text)
    if (not event or _LIMIT.search(text.lower()) or _UNSETTLED.search(text)
            or _NON_UNIT.intersection(event['owner'].lower().split())):
        return False
    # An embedded question about potential outcomes is not uncertainty
    # about the lottery. Do not strip a qualification on the draw itself.
    main = text.split(',', 1)[0]
    tail = (event['outcome'] or '').lower().removeprefix('whether ')
    if _DENIAL.search(main) or _DENIAL.search(re.sub(r'\bwould\b', '', tail, count=1)):
        return False
    if event['item']:
        study = reading['study']['value']
        words = set(event['item'].lower().split()) - {'a', 'an', 'the'}
        if (not words or not words.issubset(re.findall(r'[a-z-]+', study['treatment'].lower()))
                or words.intersection(re.findall(r'[a-z-]+', study['outcome'].lower()))):
            return False
    try:
        return 0 < chance < 1 and _exact_chance(event['p']) == chance
    except (ValueError, ZeroDivisionError):
        return False


def _corroborated_allocation(case, reading, scope, finding):
    """Never infer an assignment law from a marginal or from model text."""

    design = reading['design']
    value = design.get('value') or {}
    if (finding['verdict'] != 'MATCH'
            or value.get('kind') != 'heterogeneous_bernoulli_binary_v1'):
        return False
    nodes = ((reading.get('network') or {}).get('value') or {}).get('nodes', [])
    props = value.get('propensities') or {}
    if not nodes or set(props) != set(nodes):
        return False
    try:
        probabilities = {Fraction(str(v)) for v in props.values()}
    except (ValueError, ZeroDivisionError):
        return False
    if len(probabilities) != 1:
        return False
    # An independent audit and the reader must cite the same original
    # sentence's source. A statement written by either model cannot qualify.
    spans = agreed_spans(sources(case), design, finding, scope)
    decorated = [' '.join(sentence.split()) for evidence in scope['evidence']
                 for sentence in re.split(r'(?<!\d)\.|\.(?!\d)|[;\n。；!]', evidence['quote'])
                 if re.search(_RATED_EVENT, sentence, re.I)]
    if decorated:
        return (all(spans.get(e['source_id']) == e['quote'] for e in scope['evidence']
                    if re.search(_RATED_EVENT, e['quote'], re.I))
                and all(_agrees_with_draw(reading, text, next(iter(probabilities))) for text in decorated))
    study = ((reading.get('study') or {}).get('value') or {})
    treatment = (study.get('treatment') or '').lower()
    labels = set(re.findall(r'[a-z-]+', treatment))
    outcomes = set(re.findall(r'[a-z-]+', (study.get('outcome') or '').lower()))
    for evidence in scope['evidence']:
        if spans.get(evidence['source_id']) != evidence['quote']:
            continue
        for sentence in re.split(r'(?<!\d)\.|\.(?!\d)|[;\n。；!]', evidence['quote']):
            text = ' '.join(sentence.split())
            if '?' in text or _DENIAL.search(text) or _UNSETTLED.search(text):
                continue
            markers = list(_RATE_MARKER.finditer(text))
            if len(markers) != 1:
                continue
            # Also reject a second percent figure without a noun of its own.
            if re.search(r'%|\bpercent\b', text[:markers[0].start()] + ' ' + text[markers[0].end():], re.I):
                continue
            for pattern in _ALLOCATIONS:
                match = pattern.search(text)
                if match and match.end() == len(text) and match.span('p') == markers[0].span('p'):
                    item = set(match['item'].lower().split()) - {'a', 'an', 'the'}
                    if not item or item & outcomes or not item.issubset(labels):
                        continue
                    chance = _exact_chance(match['p'])
                    if 0 < chance < 1 and probabilities == {chance}:
                        return True
    return False


def explicit_independence(evidence):
    """Conservative evidence anchor; a marginal chance or Y⊥T is not enough.

    Unknown paraphrases require a fresh source review, never automatic approval.
    Matching an anchor alone is deliberately insufficient for admission.
    """
    for item in evidence:
        if _english_draw_anchor(item['quote']):
            return True
        for clause in re.split(r'[。，,；;\n!?！？]', item['quote']):
            if re.search(r'(?:并非|不(?:是|能|会|认为|假设|采用|保证)?|没有(?:说明|采用|假定)|未(?:说明|确定|采用|决定|核实)|尚未确定|不知道|是否|能否)[^。，,；;\n]{0,20}独立|独立[^。，,；;\n]{0,20}吗\s*$|\b(?:not|whether|unclear|unknown|unsure)\b[^.;,\n]{0,32}\bindependent', clause, re.I):
                continue
            patterns = (
                # The verb phrase itself states a joint draw rule. A numeric
                # or named plural subject need not contain 每/各/分别. This
                # remains only an anchor: the separate source audit still
                # checks whether the randomized units are people or clusters.
                r'独立(?:地)?(?:抽签|抛硬币|掷硬币)',
                r'(?:分别|各自|逐一)独立(?:地)?(?:抽签|随机|分配|抛|掷|决定|生成)',
                r'(?:每|各)[^。；;\n]{0,32}独立(?:地)?(?:抽签|随机|分配|抛|掷|决定|生成)',
                r'(?:每|各|该)[^。；;\n]{0,24}独立(?:地)?(?:抽中|抽取|抽出|以[^。；;\n]{0,16}(?:概率|机会))',
                r'(?:抽签|分配|处理状态|硬币)[^。；;\n]{0,20}(?:相互|互相|彼此)独立',
                r'(?:相互|互相|彼此)独立[^。；;\n]{0,12}(?:抽签|分配|处理|硬币)',
                r'独立[^。；;\n]{0,12}(?:伯努利|Bernoulli)',
                r'"kind"\s*:\s*"heterogeneous_bernoulli_binary_v1"',
            )
            if any(re.search(p, clause, re.I) for p in patterns):
                return True
    return False


_PARAMETER_GAPS = {
    'UNIT_PROBABILITIES': ('INDEPENDENT_UNITS', 'What chance did each unit have in the draw?'),
    'TOTAL_QUOTA': ('FIXED_TOTAL', 'How many units were selected in each draw?'),
}


def augment(request, reading):
    if not applies(reading):
        return request
    request = deepcopy(request)
    body = json.loads(request['user_prompt']); schema = body['output_schema']
    if _observational_claim(reading):
        item = ObservationalScope.model_json_schema()
        item.pop('$defs', None)  # Use the source-bound citation definition.
        item['description'] = (
            'Independently verify the historical allocation process. Cite the source. '
            'NONRANDOM_ALLOCATION requires an actual nonrandom choice or rule. '
            'How many units received treatment and their frequencies do not establish '
            'a lottery. A future policy does not describe historical assignment. '
            'Use RANDOMIZED for a documented draw, CONFLICTING for incompatible claims, '
            'and UNKNOWN if the actual process is unclear.')
        schema['properties'].update(design_scope_version={'type': 'string', 'const': VERSION},
                                    design_scope=item)
        schema['required'] += ['design_scope_version', 'design_scope']
        return dict(request, user_prompt=json.dumps(body, ensure_ascii=False))
    item = Scope.model_json_schema(); definitions=item.pop('$defs', {})
    if reading['design'].get('value') is None:
        item.setdefault('required', []).append('missing_parameter')
        item['properties']['missing_parameter']['description'] = (
            'Read all original sources. For an explicit design with a genuinely missing number, '
            'record UNIT_PROBABILITIES for independent draws or TOTAL_QUOTA for a fixed total. '
            'Keep that known rule and cite it. A null complete design is faithful in this case. '
            'Otherwise use null. If the source supplies the number but the reading omits it, '
            'report READING_ERROR. A complete probability table may supply the design.')
    else:
        item['properties'].pop('missing_parameter')
    schema.setdefault('$defs',{}).update({k:v for k,v in definitions.items() if k!='Citation'})
    schema['properties'].update(design_scope_version={'type': 'string', 'const': VERSION}, design_scope=item)
    schema['required'] += ['design_scope_version', 'design_scope']
    request['system_prompt'] += '''
另按schema输出design_scope_version和design_scope，独立判断原文怎样生成整份处理名单。
“每家一半机会/分别抽签”只给边际机会，不足以推出各家独立；本轮恰好一半启用只是实现值，不证明固定名额。随机安排与潜在结果独立也不等于对象间的抽签彼此独立。
basis=EXPLICIT_JOINT_RULE仅限原文明确说了联合规则（独立、固定名额、分组、两阶段、平衡筛选等）；只给各家机会用MARGINAL_CHANCES_ONLY，只给实际名单用REALIZATION_ONLY，没说用NOT_STATED，矛盾用CONFLICTING。rule保留原文机制，未明确用UNKNOWN；不要从候选design.kind倒填。
INDEPENDENT_UNITS必须引用明确说明对象各自独立分配的原句，不能仅引用概率或潜在结果随机化。固定名额不能从已实现人数推测。各项参数仍由原逐字段审核检查。缺联合规则只问实际怎样抽签，用户不必说出设计英文名。
另一种充分的设计依据是原材料明确给出的完整安排概率表。它列出整份名单的精确设计概率，程序可以逐行核对与候选设计是否相同，无需用户另外宣称因子分解。此时basis=EXPLICIT_JOINT_RULE，assignment_table填写来源及对象列、概率列的对应，evidence引用表及其含义，rule为与该表精确等价的候选机制。仅边际概率、实际次数、样本频率或未来政策选择概率均不能充当此表；没有此表时assignment_table=null。不能仅因缺少“独立”二字就否定一个已经完整给出的联合设计。
原文已经完整说明抽签机制时，可直接引用该机制，不必额外填写assignment_table。不要因文件含有probability列就把未来政策表当作原抽签设计。若一表包含多套规律且原文明确指出哪组是本次原抽签，使用row_filter按原分组列和值精确选择，并引用这层对应；不允许把多套规律相加、归一化或根据候选挑概率行。选出的一组仍须包含完整、归一且与候选设计逐项相等的联合律。分组含义不清时，不能猜选。
'''
    request['user_prompt'] = json.dumps(body, ensure_ascii=False)
    return request


def check(case, reading, audit, version, raw, *, current=False):
    if version is None and raw is None and not current:
        return audit  # Historical audit remains governed by its original contract.
    if not applies(reading):
        if version is not None or raw is not None:
            raise ValueError('UNEXPECTED_DESIGN_SCOPE_AUDIT')
        return audit
    if version != VERSION:
        raise ValueError('DESIGN_SCOPE_AUDIT_REQUIRED')
    if _observational_claim(reading):
        scope = ObservationalScope.model_validate(raw).model_dump(mode='json')
        scope['evidence'] = resolve_evidence(case, scope['evidence'])
        check_citations(scope['evidence'], sources(case))
        finding = next(f for f in audit['findings'] if f['field']=='design')
        if finding['verdict']=='MATCH' and (
                scope['basis']!='NONRANDOM_ALLOCATION' or not scope['evidence']):
            finding.update(verdict='READING_ERROR', question=None, evidence=scope['evidence'],
                           reason='The sources must establish the nonrandom assignment process. '
                                  'Recheck the study regime without inferring a lottery from quotas or rates.')
        audit.update(design_scope_version=VERSION, design_scope=scope)
        return audit
    scope = Scope.model_validate(raw).model_dump(mode='json')
    if 'assignment_table' not in raw:scope.pop('assignment_table',None)
    if 'missing_parameter' not in raw:scope.pop('missing_parameter',None)
    scope['evidence'] = resolve_evidence(case, scope['evidence'])
    check_citations(scope['evidence'], sources(case))
    finding = next(f for f in audit['findings'] if f['field'] == 'design')
    value = reading['design'].get('value')
    gap = _PARAMETER_GAPS.get(scope.get('missing_parameter'))
    if gap and (value is not None or scope['basis'] != 'EXPLICIT_JOINT_RULE'
                or gap[0] != scope['rule'] or scope.get('assignment_table')):
        raise ValueError('DESIGN_PARAMETER_GAP_CONFLICT')
    error = None
    table_ok=False
    if scope.get('assignment_table'):
        try:
            from .design_table_evidence import matches
            table_ok=matches(case,reading,scope['assignment_table'],scope['evidence'])
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            error='完整安排概率表未通过逐行核对：'+str(exc)
    if scope['basis'] == 'EXPLICIT_JOINT_RULE':
        if error:pass
        elif not scope['evidence']:
            error = '联合抽签规则缺少原文依据。'
        elif (scope['rule'] == 'INDEPENDENT_UNITS' and not table_ok
              and (any(re.search(_RATED_EVENT, e['quote'], re.I) for e in scope['evidence'])
                   or not explicit_independence(scope['evidence']))
              and not _corroborated_allocation(case, reading, scope, finding)):
            error = '所引原文未明确对象间独立抽签；各自概率或与潜在结果独立不能替代。重新核对联合规则，不从候选倒填。'
        elif gap:
            # A partial description is not a runnable design. The source
            # gap reviewer must independently rule out an omitted number.
            if finding['verdict'] == 'MATCH':
                finding.update(verdict='NEEDS_CLARIFICATION', question=gap[1],
                               reason='The rule is stated, but its numerical parameter is missing.',
                               evidence=scope['evidence'])
        elif not value or KINDS.get(value['kind']) != scope['rule']:
            error = '候选分配机制与原文联合规则分解不同。'
    elif scope['rule'] != 'UNKNOWN':
        error = '联合规则未明确时不能填写已确定的联合机制。'
    if finding['verdict'] == 'MATCH':
        if error:
            finding.update(verdict='READING_ERROR', reason=error, question=None, evidence=scope['evidence'])
        elif scope['basis'] != 'EXPLICIT_JOINT_RULE':
            finding.update(verdict='NEEDS_CLARIFICATION', question=QUESTION,
                reason='原文尚未给出明确且一致的联合抽签规则，不能从边际机会或实际人数推断。', evidence=scope['evidence'])
    audit.update(design_scope_version=VERSION, design_scope=scope)
    return audit
