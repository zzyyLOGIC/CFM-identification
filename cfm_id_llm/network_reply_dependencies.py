"""Rebuild consequences of a local reply from the facts it actually changes.

The only writable inputs are facts authorized by the prior open questions.
Projection runs before independent audit and again from the two endpoints
on replay. No scientific decision or existing arm list is writable here.
"""
from copy import deepcopy

from . import local_mean_scope as means, record_scope
from .compact_study import digest


def _pending_means(prior):
    for i,claim in enumerate(prior['information']):
        info=claim['value']
        if means.eligible(info) and not info['arm_cells']:
            yield i,claim


def offered_references(prior):
    """Only original evidence can define coverage when the missing fact is a draw."""
    options={}
    for i,claim in _pending_means(prior):
        refs={e['source_id'] for e in claim['evidence'] if '#L' in e['source_id']}
        if refs and not claim['value'].get(means.KEY):
            options[f'information.{i}']=sorted(refs)
    return options


def select_references(prior, revised, refs):
    if not refs:
        return
    available=offered_references(prior)
    if prior['design']['value'] is not None or not revised['design']['value']:
        raise ValueError('COVERAGE_REQUIRES_MISSING_DESIGN')
    for path, ref in refs.items():
        if ref not in available.get(path,()):
            raise ValueError('MEAN_COVERAGE_REQUIRES_ORIGINAL_CITATION')
        revised['information'][int(path.split('.')[1])]['value'][means.KEY]=ref


def _record_target(prior):
    """Locate a single join between a recorded outcome and a pending premise."""
    samples = [i for i, c in enumerate(prior['information']) if c['value']['operator'] == 'FINITE_SAMPLE']
    indices = [i for i, c in enumerate(prior['conditions']) if c['code'] == 'consistency']
    if len(samples) != 1 or len(indices) != 1:
        return None
    sample, index = samples[0], indices[0]
    info = prior['information'][sample]['value']
    c = prior['conditions'][index]
    facts = c.get('record_scope') or {}
    if (c['status'] != 'UNKNOWN' or c.get('all_assignments') is not None
            or c.get('local_scope') or c.get('target_indices')
            or (c.get('covered_nodes') and set(c['covered_nodes']) != set(info.get('outcome_nodes') or ()))
            or facts.get('stance') != 'AS_WRITTEN' or not facts.get('outcome_ref')
            or facts.get('actual') not in ('UNSPECIFIED', 'COMPLETE_ASSIGNMENT')
            or facts.get('subject') not in ('UNSPECIFIED', 'NO_RESULT_LINK')):
        return None
    return sample, index


def open_pairing(reading):
    """Ask about the same join a reply can resolve, not about unrelated logs.

    Population means do not establish that two actual files were paired.
    Conversely, an unneeded sample must not block a separate calculation.
    """
    target = _record_target(reading)
    if target is None:
        return {}
    sample, index = target
    claim = reading['information'][sample]
    info = claim['value']
    obs = info.get('observation') or {}
    premise = reading['conditions'][index]
    facts = premise['record_scope']
    ref = facts['outcome_ref']
    if (facts['actual'] != 'UNSPECIFIED' or facts['subject'] != 'NO_RESULT_LINK'
            or not any(e.get('source_id') == ref and e in claim.get('evidence', ())
                       for e in premise.get('evidence', ()))
            or info.get('availability') != 'FINITE_SAMPLE' or info.get('same_scope') is not True
            or len(reading['targets']) != 1 or info.get('target_indices') not in (None, [0])
            or set(info.get('outcome_nodes') or ()) != set(reading['network']['value']['nodes'])
            or obs.get('outcomes_with_assignment', False) is not None
            or any(obs.get(k) is not True for k in ('complete_assignment_recorded',
                       'complete_outcome_recording', 'treatment_matches_definition'))):
        return {}
    return {f'information.{sample}.observation': '每条结果都能和同一轮所有对象的实际安排对应起来吗？'}


def _paired_record(prior, revised, ids, timing):
    """A same-round join supplies evidence, never authority to adopt a premise."""
    if timing not in ('RECORDED','NOT_UPDATED') or len(prior['information'])!=len(revised['information']):
        return None
    target = _record_target(prior)
    if target is None:
        return None
    sample, index = target
    previous=prior['information'][sample]
    was=previous['value']
    claim=revised['information'][sample]
    info=claim['value']
    old_obs=was.get('observation') or {}
    obs=info.get('observation') or {}
    if (info['operator']!='FINITE_SAMPLE' or info.get('availability')!='FINITE_SAMPLE'
            or info['same_scope'] is not True or was['same_scope'] is not True
            or obs.get('outcomes_with_assignment') is not True
            or obs.get('complete_assignment_recorded') is not True
            or obs.get('treatment_matches_definition') is not True
            or obs.get('complete_outcome_recording') is not True
            or set(info['outcome_nodes'])!=set(prior['network']['value']['nodes'])
            or len(prior['targets'])!=1 or info.get('target_indices') not in (None,[0])):
        return None
    c=prior['conditions'][index]
    facts=c.get('record_scope') or {}
    if c.get('covered_nodes') and set(c['covered_nodes']) != set(info['outcome_nodes']):
        return None
    row=deepcopy(c)
    if timing=='RECORDED':
        refs=[e for e in claim['evidence'] if e['source_id'].split('#L')[0] in ids]
        if len(refs)!=1 or 'outcomes_with_assignment' not in old_obs or old_obs['outcomes_with_assignment'] is not None:
            return None
        row['evidence'].append(deepcopy(refs[0]))
        row['statement']=refs[0]['quote']
        row['record_scope'].update(actual='COMPLETE_ASSIGNMENT',link_ref=refs[0]['source_id'])
    else:
        # Older drafts used NO_RESULT_LINK for both ordinary action logs
        # and already paired measurements. Reclassify only if the untouched
        # sample and condition cite the same explicit complete arrangement.
        if (previous!=claim or facts['subject']!='NO_RESULT_LINK'
                or facts['actual']!='COMPLETE_ASSIGNMENT' or not facts.get('link_ref')
                or not any(e['source_id']==facts['link_ref'] and e in c['evidence']
                           for e in claim['evidence'])):
            return None
    row['record_scope']['subject']='PAIRED_RECORDS'
    _, status=record_scope.assess(row['code'],row['record_scope'],row['evidence'])
    if status!=c['status']:
        raise ValueError('REPLY_CHANGED_PREMISE')
    return index,row


def pairing_from_review(candidate, audit):
    """Apply the same record-to-condition dependency during initial review.

    Only the evidence category may change. The original, independently
    located objection must agree with the derivation, including both refs.
    """
    if (candidate.get('family') or {}).get('value') != 'NETWORK_LOCAL_BUNDLE':
        return None
    paired = _paired_record(candidate, candidate, (), 'NOT_UPDATED')
    if not paired:
        return None
    index, row = paired
    path = f'conditions.{index}'
    fact = row['record_scope']
    if (audit.get('network_premises') or {}).get(path) != fact:
        return None
    finding = next((f for f in audit['findings'] if f['field']==path), None)
    if (not finding or finding['verdict'] != 'READING_ERROR'
            or not {fact['link_ref'],fact['outcome_ref']} <= {e['source_id'] for e in finding['evidence']}):
        return None
    return index, row


def project(prior, revised, ids, timing):
    """Use only the old condition and the newly validated measurement fields."""
    paired=_paired_record(prior,revised,ids,timing)
    if paired:
        index,row=paired
        revised['conditions'][index]=row
    return revised


def changes(prior, revised, filled, ids, timing):
    """Return a direct-only view, plus reversible deltas for derived fields."""
    direct=deepcopy(revised)
    derived=[]
    if 'design' in filled and 'information' not in filled:
        for i,claim in _pending_means(prior):
            now=revised['information'][i]
            if not now['value'].get(means.KEY):
                continue
            original=claim['value'].get(means.KEY)
            path=f'information.{i}'
            expected=deepcopy(claim)
            if original is None:
                ref=now['value'][means.KEY]
                if ref not in offered_references(prior).get(path,()):
                    raise ValueError('MEAN_COVERAGE_REQUIRES_ORIGINAL_CITATION')
                expected['value'][means.KEY]=ref
            view=dict(revised,information=[expected])
            means.expand(view)
            if digest(expected)!=digest(now):
                raise ValueError('REPLY_CHANGED_MEAN_SOURCE')
            derived.append(dict(path=['information',i],before=deepcopy(claim)))
            direct['information'][i]=deepcopy(claim)
    # Historical receipts may predate the distinction for unchanged records.
    # In that case the old row must stay byte-for-byte unchanged.
    paired=(None if timing=='NOT_UPDATED' and prior['conditions']==direct['conditions']
            else _paired_record(prior,direct,ids,timing))
    if paired:
        index,row=paired
        if digest(revised['conditions'][index])!=digest(row):
            raise ValueError('REPLY_CHANGED_CONSISTENCY_SCOPE')
        old=deepcopy(prior['conditions'][index])
        derived.append(dict(path=['conditions',index],before=old))
        direct['conditions'][index]=old
    return direct,derived


def review_fields(changes):
    return ['.'.join(map(str,c['path'])) for c in changes
            if len(c['path'])==2 and c['path'][0] in ('conditions','information')]


def verify(fields, reading, audit):
    findings={f['field']:f for f in audit['findings']}
    for path in fields:
        row=findings.get(path,{})
        if row.get('verdict')!='MATCH':
            raise ValueError('DEPENDENT_FIELD_NOT_VERIFIED')
        if path.startswith('conditions.'):
            facts=reading['conditions'][int(path.split('.')[1])]['record_scope']
            if ((audit.get('network_premises') or {}).get(path)!=facts
                    or facts['link_ref'] not in {e['source_id'] for e in row['evidence']}):
                raise ValueError('REPLY_LINK_REVIEW_REQUIRED')
        elif (audit.get(means.REVIEW) or {}).get(path)!='ALL_ATTAINABLE':
            raise ValueError('ATTAINABLE_MEANS_AUDIT_REQUIRED')
