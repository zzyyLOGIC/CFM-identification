"""Check the action in the original question against the measured and proposed actions.

The specialist reader owns the field, coding and proposed target. A separate
reviewer points into those texts and the ORIGINAL question. Neither the model
answer nor agreement between two paraphrases establishes a measurement link.
"""
import json
import re
from typing import Literal

from pydantic import Field

from . import joint_reading as source


KEY = 'intervention_review'
VERSION = 'intervention-review/1'


class Review(source.Strict):
    version: Literal['intervention-review/1']
    requested: str | None = Field(description=(
        'Copy just the action verb or action name from the original question, before any reply. '
        'Keep its exact spelling and tense. Do not substitute the name in the table.'))
    recorded: str | None = Field(description=(
        'Copy the event actually recorded as treatment, from its source. Prefer a verb or a '
        'descriptive field name. For a product name or an opaque code use the verb defining it.'))
    record_ref: str | None = Field(description='Source line containing the recorded action.')
    proposed: str | None = Field(description=(
        'Copy the action in the proposed comparison from target.value.description. '
        'Use the actual comparison, not a reference to an alternative in a caveat.'))
    relation: Literal['SAME_ACTION', 'EXPLICIT_DEFINITION', 'UNRESOLVED', 'DIFFERENT']
    link_ref: str | None = Field(description=(
        'Original line defining the equivalence, clarifying the requested comparison, '
        'or establishing the difference. Null for SAME_ACTION or UNRESOLVED.'))


def augment(request, reading):
    if reading['family']['value'] != 'BINARY_IV':
        return request
    body = json.loads(request['user_prompt'])
    output = body['output_schema']
    output['properties'][KEY] = dict(Review.model_json_schema(), description=(
        'Check the intervention separately from the outcome and the offer. Compare the '
        'original question with the measured event before looking at the proposed target. '
        'For each action quote only the distinguishing word, including any essential particle. '
        'A shared object, context, instrument or result is insufficient. Use null if absent. '
        'SAME_ACTION means the same act at the same stage. EXPLICIT_DEFINITION requires '
        'an express definition in the material or a reply specifying the intended action. '
        'DIFFERENT requires evidence the requested act is distinct and not measured by that field. '
        'Otherwise use UNRESOLVED. A faithful report of a gap can MATCH. An invented equivalence '
        'or substitution is a reading error. Preserve unrelated objections.'))
    output['required'].append(KEY)
    return dict(request, user_prompt=json.dumps(body, ensure_ascii=False))


def _contains(text, word):
    if not word or word != word.strip():
        return False
    # A substring inside a different field or verb cannot act as a citation.
    return bool(re.search(r'(?<![A-Za-z0-9_])' + re.escape(word) + r'(?![A-Za-z0-9_])', text, re.I))


def _forms(word):
    """Conservative word forms, with no business vocabulary or synonym table."""
    w = word.casefold()
    forms = {w}
    if not re.fullmatch('[a-z]{3,}', w):
        return forms
    for ending in ('ing', 'ed', 's'):
        if w.endswith(ending) and len(w) >= len(ending) + 2:
            stem = w[:-len(ending)]
            if len(stem) >= 3:
                forms.add(stem)
            if ending != 's':
                forms.add(stem + 'e')
                if stem[-1] == stem[-2]:
                    forms.add(stem[:-1])
    if w.endswith(('ied','ies')):
        forms.add(w[:-3] + 'y')
    if w.endswith('ation') and len(w)>7:
        forms.update((w[:-5],w[:-3]+'e'))
    return forms


def _same(x, y):
    if not x or not y:
        return False
    a, b = x.casefold().split(), y.casefold().split()
    if not a or not b:
        return False
    return (len(a) == len(b) and a[1:] == b[1:] and bool(_forms(a[0]) & _forms(b[0])))


def _mentions(text, word):
    if not word:
        return False
    terms = re.findall(r'[A-Za-z]+',text)
    width = len(word.split())
    return _contains(text,word) or any(_same(' '.join(terms[i:i+width]),word)
                                      for i in range(len(terms)-width+1))


def _object_phrases(text, verb, field, *, allow_modifier):
    """Only collect local verb + object phrases. Never join words across clauses."""
    # Keep modifiers so a different product in the proposed target cannot
    # match just because both names have the same final word.
    modifier = r'(?:(?!not\b|or\b|and\b|no\b)[a-z]+(?:-[a-z]+)?[ \t]+)?' if allow_modifier else ''
    pattern = (r'\b([a-z]+)[ \t]+(?:(?:a|an|the|my|our|their|your)[ \t]+)?('
               + modifier + re.escape(field) + r')\b')
    phrases = set()
    for match in re.finditer(r'(?=' + pattern + ')', text, re.I):
        if not _same(match[1],verb):
            continue
        if re.search(r"\b(?:not|never|without)\s+$|n['’]t\s+$",text[:match.start()],re.I):
            continue
        phrases.add(' '.join(match[2].casefold().split()))
    return phrases


def _object_first_match(review, question, description, field, coding):
    """Recognize 'object + action' only with an independently anchored verb and object."""
    if review.relation!='SAME_ACTION' or not re.fullmatch('[a-zA-Z]+(?: [a-zA-Z]+)*',field):
        return False
    prefix, sep, verb = review.recorded.rpartition(' ')
    if not sep or prefix.casefold()!=field.casefold() or not re.fullmatch('[a-zA-Z]{3,}',verb):
        return False
    if not (_same(review.requested,verb) and _same(review.proposed,verb)):
        return False
    if not _object_phrases(coding,verb,field,allow_modifier=False):
        return False
    original = _object_phrases(question,verb,field,allow_modifier=True)
    target = _object_phrases(description,verb,field,allow_modifier=True)
    return len(original)==1 and original==target


_PASSIVE = re.compile(
    r'\b(?:(?:get|gets|got|getting|have|has|had|having) )?'
    r'(?:the|their|his|her|our|its|my|your|a|an) '
    r'(?P<object>[a-z-]+(?: [a-z-]+)??) (?:(?:was|were|is|are|been|being) )?'
    r'(?P<verb>[a-z]{3,}ed)\b', re.I)


def _noun(text):
    """Keep the entire object, including qualifiers. Allow regular plurals."""
    head, sep, word=text.casefold().rpartition(' ')
    if word.endswith('s') and not word.endswith(('ss','us','is')) and len(word)>3:
        word=word[:-1]
    return head+sep+word


def _passive_match(review, question, target, study, evidence, catalog):
    """Test the same (action, object) in three roles, never just a shared verb.

    Both verb-first and nominal readings must be anchored by the cited
    header and source. No synonym substitution, event recoding or approval.
    """
    field=study['treatment'].casefold()
    if (review.relation!='SAME_ACTION' or not re.fullmatch('[a-z]{3,}ed',field)
            or not study.get('binary_coding_complete',{}).get('treatment')):
        return False
    requested=_PASSIVE.fullmatch(review.requested)
    if not requested or requested['verb'].casefold()!=field:
        return False
    obj=_noun(requested['object'])
    if re.search(r'\b(?:no|not|never|or|and|without|before|after|only)\b',obj):
        return False
    proposed=review.proposed.casefold()
    if proposed!=review.requested.casefold() and not re.fullmatch(
            r'(?:(?:are|is|was|were|being) )?'+field,proposed):
        return False
    for text,span in ((question,review.requested),(target,proposed)):
        objects=set()
        for match in _PASSIVE.finditer(text):
            if match['verb'].casefold()!=field:
                continue
            if re.search(r"(?:\b(?:not|never|without|before|after|avoid|avoids|refuse|refuses)|n['’]t)\s+$",
                         text[:match.start()],re.I):
                return False
            if _contains(match[0],span):
                objects.add(_noun(match['object']))
        if objects!={obj}:
            return False
    docs=[catalog.get(item['source_id'],'') for item in evidence
          if item['source_id'].split('#')[0]!='question']
    if not any(re.search(r'(?:^|[,\t])\s*"?'+field+r'"?\s*(?:[,\t]|$)',doc,re.I) for doc in docs):
        return False
    # The normalized description and code dictionary may both have been
    # generated by the reader. Independently require the object + action
    # in the study evidence, beyond the one-word column label.
    action='(?:'+'|'.join(map(re.escape,sorted(_forms(field))))+')'
    name=r'\b'+re.escape(obj)+r's? (?:(?:was|were|is|are|being) )?'+action+r'\b'
    if not any(re.search(name, doc, re.I) for doc in docs):
        return False
    # A positive coding entry must describe precisely the requested act.
    # In a nominal expression the review may quote only the governing verb.
    coding=study['binary_coding']['treatment'].casefold()
    positive=[m[1] for part in re.split(r'[;\n]',coding)
              if (m:=re.fullmatch(r'\s*[01]\s*[:=]\s*([a-z -]+)\.?\s*',part))
              and not re.search(r'\b(?:no|never|not|without)\b',m[1])]
    if len(positive)!=1:
        return False
    phrase=positive[0].strip()
    measured=review.recorded.casefold()
    if measured==field and phrase.endswith(' '+field):
        return _noun(phrase[:-(len(field)+1)])==obj
    nominal=re.fullmatch(r'([a-z]+) (?:the |a |an )?([a-z-]+(?: [a-z-]+)?) ([a-z]+)',phrase)
    if (not nominal or _noun(nominal[2])!=obj or not _same(nominal[3],field)
            or not _same(nominal[1],measured)):
        return False
    name=nominal[2]+' '+nominal[3]
    line=catalog.get(review.record_ref,'')
    return (_contains(line,name) and _contains(line,measured)
            and any(re.search(r'\b'+re.escape(measured)+r' (?:of )?(?:the |a |an )?'
                              +re.escape(name)+r'\b',doc,re.I) for doc in docs))


def _definition(text, asked, measured, reply):
    """Co-occurrence, including a negated definition, is not a measurement link."""
    for sentence in re.split(r'[.!?;\n。！？；]',text):
        if not _mentions(sentence,measured):
            continue
        if re.search(r"\b(?:not|never|different|distinct|unlike|separate|only records|records only)\b"
                     r"|n['’]t\b|并非|不等于|不是|仅记录|只记录|不同",sentence,re.I):
            # A stated contrast can name the reference arm ("X versus not X").
            arm = re.split(r'\b(?:vs|versus|compared (?:with|to)|rather than)\b',sentence,flags=re.I)
            if len(arm)!=2 or not all(_mentions(part,measured) for part in arm):
                continue
            sentence=arm[0]
        if not _mentions(sentence,asked) and not reply:
            continue
        if re.search(r'\b(?:means?|refers? to|defined as|stands? for|counts? as|same as|by definition)\b'
                     r'|指的是|就是|是指|定义为|等同于|表示',sentence,re.I):
            return True
        if reply and re.search(r'\b(?:compare|comparing|want|interested in|study|measure)\b|比较|想问|研究',sentence,re.I):
            return True
    return False


def check(case, reading, audit, raw, *, current):
    if raw is None and (not current or reading['family']['value'] != 'BINARY_IV'):
        return audit  # Replay older review bindings without rewriting them.
    if raw is None or reading['family']['value'] != 'BINARY_IV':
        raise ValueError('INTERVENTION_REVIEW_REQUIRED')
    row = Review.model_validate(raw, strict=True)
    catalog = source.sources(case)
    if row.requested is not None and not _contains(case['business_question'], row.requested):
        raise ValueError('INTERVENTION_QUESTION_QUOTE: copy the action from the original question')
    if row.proposed is not None and not _contains(reading['target']['value']['description'], row.proposed):
        raise ValueError('INTERVENTION_TARGET_QUOTE: copy the action from target.value.description')
    if ((row.recorded is None) != (row.record_ref is None)
            or row.recorded is not None and not _contains(catalog.get(row.record_ref, ''), row.recorded)):
        raise ValueError('INTERVENTION_RECORD_QUOTE: cite the original recorded action and its line')
    if row.link_ref is not None and not catalog.get(row.link_ref, '').strip():
        raise ValueError('INTERVENTION_LINK_CITATION')
    return {**audit, KEY:row.model_dump()}


def context_only_objection(reading, audit):
    """An ancillary omission can only shorten a refusal, never enable a result.

    Require joint citations to the measurement and the stated discrepancy.
    If even one objection touches their sources, keep normal full review.
    """
    review = audit.get(KEY) or {}
    if review.get('relation') != 'DIFFERENT' or not all(
            review.get(k) for k in ('recorded','requested','proposed','record_ref','link_ref')):
        return False
    rows = {row['field']: row for row in audit['findings']}
    objections = {k:f['verdict'] for k,f in rows.items() if f['verdict']!='MATCH'}
    if objections != {'coverage':'READING_ERROR'}:
        return False

    def refs(row):
        return {item['source_id'] for item in row.get('evidence',[]) if item.get('quote')}

    background = refs(rows['coverage'])
    if not background or not background <= refs(reading['study']) & refs(rows.get('study',{})):
        return False
    proof = {review['link_ref'],review['record_ref']}
    if any(ref.split('#L')[0]=='question' for ref in proof):
        return False
    for key in ('target','information','target_scope_crosscheck'):
        source = reading['target' if key=='target_scope_crosscheck' else key]
        original, checked = refs(source),refs(rows.get(key,{}))
        if not proof <= original & checked or background & (original | checked):
            return False
    return True


def unavailable_measurement(case, reading, audit):
    """A corroborated, unusable proxy can explain a stop despite a premise dispute.

    The action comparison, the file and its unavailability must be independently
    located in the same original sources. No inference from column names alone.
    A usable law, an unresolved measurement or another data objection vetoes it.
    """
    from .fact_evidence import matched_spans, agreed_spans
    review = audit.get(KEY) or {}
    info = reading['information']['value']
    study = reading['study']['value']
    if (review.get('relation') != 'DIFFERENT' or info.get('kind') != 'OTHER'
            or info.get('cells') != [] or info.get('complete') is not False
            or study.get('binary_coding_complete', {}).get('treatment') is not False
            or not _same(review.get('requested'), review.get('proposed'))
            or not review.get('recorded') or _same(review['requested'], review['recorded'])):
        return False
    rows = {f['field']: f for f in audit['findings']}
    disputed = [f for f in rows.values() if f['verdict'] != 'MATCH']
    if any(f['verdict'] != 'READING_ERROR' or not (
            f['field'] == 'coverage' or f['field'].startswith('conditions.')) for f in disputed):
        return False
    # An unrelated coverage finding could be another usable source.
    def refs(row):
        return {v['source_id'] for v in row.get('evidence', ()) if v.get('quote')}
    if rows.get('coverage', {}).get('verdict') != 'MATCH':
        covered = refs(rows.get('coverage', {}))
        objections = set().union(*(refs(f) for f in disputed if f['field'].startswith('conditions.')))
        if not covered or not covered <= objections:
            return False
    catalog = source.sources(case)
    question = agreed_spans(catalog, reading['target'], rows.get('target_scope_crosscheck'))
    target = matched_spans(catalog, reading, audit, 'target')
    measured = matched_spans(catalog, reading, audit, 'information')
    context = matched_spans(catalog, reading, audit, 'study')
    link, record = review.get('link_ref'), review.get('record_ref')
    if not all(ref and ref.split('#')[0] != 'question' for ref in (link, record)):
        return False
    return (link in target and link in question and link in measured
            and record in measured and record in context
            and _contains(measured[record], review['recorded'])
            and any(sid.split('#')[0] == 'question' and sid in question
                    and _contains(text, review['requested']) for sid, text in target.items()))


def discrepancy_notice(case, attempts):
    """Explain an unresolved read without deciding which disputed table is correct.

    Every independent check must locate the same discrepancy in the same
    source and agree on the question. This never changes the failed verdict.
    """
    from .fact_evidence import matched_spans
    if len(attempts) < 2:
        return None
    catalog = source.sources(case)
    keys = set()
    for attempt in attempts:
        reading, audit = attempt.get('reading') or {}, attempt.get('audit') or {}
        review = audit.get(KEY) or {}
        if (review.get('relation') != 'DIFFERENT'
                or not all(review.get(key) for key in ('link_ref','record_ref','requested','recorded','proposed'))):
            return None
        ref = review['link_ref']
        spans = matched_spans(catalog, reading, audit, 'target')
        if (ref.split('#')[0] == 'question' or ref not in spans
                or review['record_ref'].split('#')[0] == 'question'
                or _same(review['requested'], review['recorded'])
                or _same(review['proposed'], review['recorded'])
                or not any(sid.split('#')[0] == 'question' and _contains(text,review['requested'])
                           for sid,text in spans.items())
                or not _contains(catalog.get(review['record_ref'], ''),review['recorded'])
                or not any(f['field']=='target_scope_crosscheck' and f['verdict']=='MATCH' and
                           any(e['source_id']==ref and e['quote']==spans[ref] for e in f['evidence'])
                           for f in audit['findings'])):
            return None
        keys.add((ref, review['requested'], review['proposed']))
    if len(keys) != 1:
        return None
    ref, requested, _ = keys.pop()
    recorded = attempts[-1]['audit'][KEY]['recorded']
    if any(len(label) > 90 or '\n' in label for label in (requested, recorded)):
        return None
    reason = (f'You asked about “{requested}”. The reviews point to a different recorded action '
              f'“{recorded}”. The table could not be verified for this comparison.'
              if case.get('response_language') == 'en' else
              f'你问的是“{requested}”。复核指向另一项记录“{recorded}”。目前无法核实这张表能否用于本次比较。')
    return dict(kind='MODEL_SOURCE_MISMATCH',field='target',reason=reason,source_id=ref)


_RECEIPT = re.compile(
    r'(?:get|gets|got|getting|receive|receives|received|receiving) (?:a|an|the) '
    r'(?P<event>[a-z]{3,}ation)', re.I)


def _event_codes(text, field):
    """Check both signs. Never derive the coding from outcomes or from a header."""
    bit = r'([01])\s*(?::|=|\bfor\b|\bmeans\b|\bif\b)\s*'
    label = r'(yes|no|(?:not )?' + re.escape(field) + r')'
    match = re.fullmatch(bit+label+r'\s*(?:[,;]\s*(?:and )?|\band\s+)'+bit+label,
                         text.casefold().strip(' .'))
    if not match:
        return False
    codes = {match[1]: match[2], match[3]: match[4]}
    return codes in ({'1':'yes', '0':'no'}, {'1':field, '0':'not '+field})


def _complete_event(text, match):
    # The event cannot just modify a longer noun phrase, such as an
    # appointment. Only accept a closed phrase or an explicit clause break.
    if re.search(r"(?:\b(?:not|never|without|before|after|to|might|could|would)|n['’]t)\s*$",
                 text[:match.start()], re.I):
        return False
    suffix = text[match.end():]
    return bool(re.match(r'\s*(?:$|[,.;?!)]|(?:when|only|if|who|which|while|compared|'
                         r'versus|affect|affects|change|changes|alter|alters|is|was|does|did)\b)',
                         suffix, re.I))


def _nominal_receipt(case, reading, audit, review, catalog):
    """Bind a received event to a coded participle, never to a proxy.

    The noun and column must share the complete verb stem. A partial
    object, a suggested synonym or a generic "received" field won't do.
    """
    from .fact_evidence import matched_spans
    study = reading['study']['value']
    field = study['treatment'].casefold()
    event = _RECEIPT.fullmatch(review.requested)
    if (not event or review.relation != 'SAME_ACTION'
            or field != review.recorded.casefold() or not re.fullmatch('[a-z]{3,}ed', field)
            or not (study.get('binary_coding_complete') or {}).get('treatment')
            or not _same(event['event'], field)):
        return False
    noun = event['event'].casefold()
    if review.proposed.casefold() not in (review.requested.casefold(), noun, field):
        return False
    docs = matched_spans(catalog, reading, audit, 'study')
    target = matched_spans(catalog, reading, audit, 'target')
    line = docs.get(review.record_ref, '')
    if not _contains(line, field) or not any(
            _contains(text, review.requested) for sid, text in target.items()
            if sid.split('#')[0] == 'question'):
        return False
    # Check the original data header, the positive meaning and the event
    # independently of the reader's description. Require an affirmative
    # receipt, not a plan, qualification or invitation to receive it.
    if not any(re.search(r'(?:^|[,\t])\s*"?'+re.escape(field)+r'"?\s*(?:[,\t]|$)', text, re.I)
               for text in docs.values()):
        return False
    descriptions = [text for sid, text in docs.items() if sid.split('#')[0] != 'question']
    actual = re.compile(r'\b(?:actual|received|underwent|got|undergo|completed) '
                        r'(?:(?:a|an|the) )?'+re.escape(noun)+r'\b', re.I)
    if not any(_complete_event(text,m) for text in descriptions for m in actual.finditer(text)):
        return False
    for text, phrase in ((case['business_question'], review.requested),
                         (reading['target']['value']['description'], review.proposed)):
        matches = list(re.finditer(r'\b'+re.escape(phrase)+r'\b', text, re.I))
        if not matches or not all(_complete_event(text,m) for m in matches):
            return False
    definitions = re.findall(r'\b'+field+r'\s*(?:\b(?:is|are|was|were)\b|[:(])'
                             r'\s*([^.)\n]+)', line, re.I)
    return (len(definitions) == 1 and _event_codes(definitions[0], field)
            and _event_codes(study['binary_coding']['treatment'], field))


def compare(case, reading, audit):
    """Only lower confidence. No match here can supersede any adverse finding."""
    if KEY not in audit:
        return None
    review = Review.model_validate(audit[KEY], strict=True)
    study, target = reading['study']['value'], reading['target']['value']
    field = study['treatment']
    coding = study['binary_coding'].get('treatment', '')
    asked, measured, proposed = review.requested, review.recorded, review.proposed
    catalog = source.sources(case)
    link = catalog.get(review.link_ref, '')
    current_reply = bool(review.link_ref and review.link_ref.split('#L')[0].startswith('user_reply_'))
    action = dict(requested=asked, recorded=measured, proposed=proposed,
                  calculation=dict(field=field, coding=coding, first=target['treated'],
                                   second=target['reference'], population=target['kind']))
    if review.relation == 'DIFFERENT':
        return dict(action, status='DIFFERENT' if link else 'UNRESOLVED')
    if review.relation == 'UNRESOLVED':
        return dict(action, status='UNRESOLVED')
    if not (asked and measured and proposed):
        return dict(action, status='UNRESOLVED')
    if _nominal_receipt(case, reading, audit, review, catalog):
        return dict(action, status='ALIGNED', basis='SAME_CODED_EVENT')
    if _object_first_match(review,case['business_question'],target['description'],field,coding):
        return dict(action,status='ALIGNED',basis='SAME_VERB_AND_FIELD_OBJECT')
    if _passive_match(review,case['business_question'],target['description'],study,
                      reading['study'].get('evidence',()),catalog):
        return dict(action,status='ALIGNED',basis='SAME_RECORDED_ACTION_AND_OBJECT')
    field_matches = _mentions(field, measured) or _mentions(coding, measured)
    if not field_matches:
        return dict(action, status='UNVERIFIED_FIELD')
    if review.relation == 'EXPLICIT_DEFINITION':
        # A definition must connect the two terms. A reply may instead select
        # the measured action itself, without equating two different actions.
        explicit = _definition(link,asked,measured,current_reply)
        aligned = explicit and (_same(proposed, measured) or (
            _same(proposed, asked) and _mentions(link, asked)))
    else:
        aligned = _same(asked, measured) and _same(proposed, measured)
    return dict(action, status='ALIGNED' if aligned else 'UNRESOLVED')
