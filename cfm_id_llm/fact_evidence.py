"""Evidence shared by the reader, independent reviewer and local checks.

A matched source span can anchor a deterministic check. A label, a system
summary or a second statement in the same file cannot substitute for it.
This layer neither fills in an unknown nor approves a scientific decision.
"""


def agreed_spans(catalog, claim, finding, *other_claims):
    """Only unambiguous original (id, quote) pairs on a positive review."""
    if not finding or finding.get('verdict') != 'MATCH':
        return {}

    def refs(row):
        return {(e['source_id'], e['quote']) for e in row.get('evidence', ())
                if isinstance(e.get('source_id'), str) and isinstance(e.get('quote'), str)
                and e['quote'].strip() and e['quote'] == catalog.get(e['source_id'])}

    common = refs(claim).intersection(refs(finding), *(refs(x) for x in other_claims))
    spans = {}
    for sid, quote in common:
        spans[sid] = quote if sid not in spans else None
    return {sid: quote for sid, quote in spans.items() if quote is not None}


def matched_spans(catalog, reading, audit, field):
    matches = [f for f in audit.get('findings', ()) if f.get('field') == field]
    if len(matches) != 1:
        return {}
    return agreed_spans(catalog, reading[field], matches[0])
