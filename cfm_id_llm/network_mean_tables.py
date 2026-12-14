"""Copy exact network means from a cited table, before normal validation and audit.

The reader must identify the columns and the source of the population claim.
Neither file names nor column names confer population or causal semantics.
"""
import re

from .shared_materials import cited_table


def offer(body, fields, nodes, resolve):
    """Offer a lossless alternative only on the two supported list fields."""
    if 'exact_means' in fields:
        field, width = 'exact_means', len(nodes) + 2
    elif 'mean_information' in fields:
        field, width = 'mean_information', 4
    else:
        return None
    tables = {}
    for sid, name in body.get('source_descriptions', {}).items():
        if not isinstance(name, str) or not name.lower().endswith(('.csv', '.tsv', '.xlsx')):
            continue
        table = cited_table(body['source_catalog'], sid)
        if table and len(table[0]) == width:
            tables[sid] = table
    # Multiple sources, extra context columns and incomplete sheets use the
    # full contract, so the new operator cannot silently choose a subset.
    if len(tables) != 1:
        return None
    sid, (header, records) = next(iter(tables.items()))
    container = resolve(fields[field])['properties']
    key = 'value'
    column = dict(type='string', enum=header)
    mapping = dict(from_table=dict(const=sid), node=column, value=column)
    if field == 'mean_information':
        container = resolve(container[key])['properties']
        key = 'values'
        mapping.update(own=column, exposure=column)
    else:
        mapping['assignment'] = dict(type='object', propertyNames=dict(enum=list(nodes)),
                                     minProperties=len(nodes), additionalProperties=column)
    reference = dict(type='object', additionalProperties=False,
                     required=list(mapping), properties=mapping)
    container[key] = {'anyOf': [reference, container[key]]}
    body['mean_table_binding'] = dict(
        source_id=sid, header_source_id=sid+'#L2', columns=header, rows=len(records),
        field='exact_means.value' if field == 'exact_means' else 'mean_information.value.values',
        instruction=(
            'When the study explicitly supplies exact population means in this one table, prefer '
            'the from_table object instead of transcribing numeric rows. Cite the header and the '
            'separate statement establishing what the values mean. Map every column once by exact '
            'name. For a complete plan, assignment maps each roster ID to its binary flag column. '
            'For a local mean, own and exposure name the two state columns. All rows will be read '
            'and reviewed. Never use this for sample averages, raw outcomes, converted units, '
            'strata, a subset of rows or partial tables with further values in other sources.'))
    # Only a separate text fragment can support the claim about what a row
    # means. A roster, graph or second table header cannot do that by itself.
    prose = {fragment for fragment in body['source_catalog'] if '#L' in fragment
             and fragment.split('#L')[0] not in {sid, 'uploaded_network', 'shared_edges', 'shared_roster'}
             and not body['source_catalog'].get(fragment.split('#L')[0], '').startswith('工作表 ')}
    return field, sid, header, records, prose


def reference(answer, binding):
    if not binding:
        return None
    field = binding[0]
    claim = answer.get(field)
    value = claim.get('value') if isinstance(claim, dict) else None
    if field == 'mean_information' and isinstance(value, dict):
        value = value.get('values')
    return value if isinstance(value, dict) and 'from_table' in value else None


def expand(answer, binding, nodes):
    """Replace only the explicit reference. Preserve all other facts and decisions."""
    field, sid, header, records, prose = binding
    claim = answer[field]
    spec = reference(answer, binding)
    full = field == 'exact_means'
    keys = {'from_table', 'node', 'value'} | ({'assignment'} if full else {'own', 'exposure'})
    if set(spec) != keys or spec['from_table'] != sid:
        raise ValueError('MEAN_TABLE_REFERENCE_MISMATCH')
    if full:
        assignment = spec['assignment']
        if not isinstance(assignment, dict) or set(assignment) != set(nodes):
            raise ValueError('MEAN_TABLE_ASSIGNMENT_COLUMNS_REQUIRED')
        average = answer.get('averaging')
        if average is not None and (not isinstance(average, dict) or average.get('value') is not None):
            raise ValueError('MEAN_TABLE_CONTEXT_REQUIRED')
        states = [assignment[k] for k in nodes]
    else:
        info = claim['value']
        if info.get('kind') != 'POPULATION_MEANS_ONLY' or info.get('sample_size') is not None:
            raise ValueError('MEAN_TABLE_POPULATION_CLAIM_REQUIRED')
        states = [spec['own'], spec['exposure']]
    columns = [spec['node'], spec['value'], *states]
    if not all(isinstance(c, str) for c in columns) or sorted(columns) != sorted(header):
        raise ValueError('MEAN_TABLE_USE_EVERY_COLUMN_ONCE')
    evidence = claim.get('evidence')
    if not isinstance(evidence, list):
        raise ValueError('MEAN_TABLE_EVIDENCE_REQUIRED')
    ids = {e['source_id'] for e in evidence if isinstance(e, dict) and isinstance(e.get('source_id'), str)}
    if sid+'#L2' not in ids or not (ids & prose):
        raise ValueError('MEAN_TABLE_CITE_HEADER_AND_POPULATION_SOURCE')
    result, seen = [], set()
    for i, row in enumerate(records, 3):
        cells = dict(zip(header, row))
        unit, number = cells[spec['node']], cells[spec['value']]
        flags = [cells[c] for c in states]
        if unit not in nodes or not re.fullmatch(r'-?\d+(?:\.\d+|/[1-9]\d*)?', number):
            raise ValueError(f'MEAN_TABLE_INVALID_ID_OR_VALUE: {sid}#L{i}')
        if any(v not in ('0', '1') for v in (flags if full else flags[:1])) or (
                not full and not re.fullmatch(r'0|[1-9]\d{0,8}', flags[1])):
            raise ValueError(f'MEAN_TABLE_INVALID_STATE: {sid}#L{i}')
        key = (unit, *flags)
        if key in seen:
            raise ValueError(f'MEAN_TABLE_DUPLICATE_CELL: {sid}#L{i}')
        seen.add(key)
        if full:
            result.append(dict(node=unit, assignment=dict(zip(nodes, map(int, flags))),
                               context=None, value=number))
        else:
            result.append(dict(node=unit, own=int(flags[0]), exposure=int(flags[1]), value=number))
        if f'{sid}#L{i}' not in ids:
            evidence.append({'source_id': f'{sid}#L{i}'})
    if full:
        claim['value'] = result
    else:
        claim['value']['values'] = result
