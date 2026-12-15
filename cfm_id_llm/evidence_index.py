"""Run-local index for validated, consented table sources.

The study, validators and replay continue using the original files and line
IDs. This object is never a provider output or a grant of row access.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import re


TABLES = frozenset(('shared_roster', 'shared_edges', 'shared_observations'))
INDEX = '$file_lines'
ENUM = 'x-source-line-enum'
SUPPORT = '$support_runs'
ARM_CELLS = '$arm_runs'
EDGES = '$file_edges'
NODES = '$file_nodes'
MARKERS = (INDEX, ENUM, SUPPORT, ARM_CELLS, EDGES, NODES)
ARM_GUIDE = (
    '\nInside arm_cells, $arm_runs expands [node,own,first,last] to one '
    '{node,own,exposure} per integer from first to last inclusive, in that order. '
    'These are the candidate’s claims, not computed support or new observations. '
    'Verify coverage and omissions against the sources. Never return this notation.')
_ACTIVE = ContextVar('active_study_file_index', default=None)
GUIDE = (
    '\nThe file index is input notation. $file_lines gives the number of lines in the '
    'complete CSV at that same source_catalog ID, including the header, excluding the '
    'final newline. Its original ID#L1 is the header, ID#L2 the first record, etc. '
    'Every row is accessible by counting CSV lines even if not separately quoted. '
    'Cite original ID#Ln only. Do not output index markers. '
    '$file_nodes and $file_edges denote every ID or ordered pair, respectively, '
    'from the named CSV in file order after its header. '
    '$support_runs lists [node,own,first,last] for every integer exposure from first '
    'through last inclusive, in order. This is computed support, not measured data. '
    'Verify every field against the original evidence. A file does not approve a condition.'
)


@dataclass(frozen=True)
class Table:
    name: str
    original: str
    text: str
    fragments: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class EvidenceIndex:
    tables: tuple[Table, ...]
    nodes: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]

    @classmethod
    def build(cls, shared, network=None):
        """Only the loader can supply these normalized tables. No source ID heuristics."""
        tables = []
        edges = nodes = ()
        for source in shared or ():
            name = source['source_id']
            if name not in TABLES:
                continue
            text = source['text'].replace('\r\n', '\n')
            # A multi-line quoted cell is not an independently citable CSV row.
            if not text.endswith('\n') or '\r' in text or '"' in text:
                continue
            lines = tuple(text[:-1].split('\n'))
            if len(lines) < 3 or not all(line.strip() for line in lines):
                continue
            if name == 'shared_roster' and network is not None and lines[1:] == tuple(network.nodes):
                nodes = lines[1:]
            if name == 'shared_edges' and network is not None:
                pairs = tuple(network.edges)
                if len(pairs) + 1 == len(lines) and all(
                        line == a + ',' + b for line, (a,b) in zip(lines[1:], pairs)):
                    edges = pairs
            fragments = tuple((f'{name}#L{i}', line) for i, line in enumerate(lines, 1))
            tables.append(Table(name, source['text'], text, fragments))
        return cls(tuple(tables), nodes, edges)

    def bind(self, catalog):
        """Never use a stale, partial, reordered or differently scoped projection."""
        for table in self.tables:
            name = table.name
            if (catalog.get(name) == table.text
                    and all(catalog.get(sid) == line for sid, line in table.fragments)
                    and sum(k.startswith(name + '#L') for k in catalog) == len(table.fragments)):
                yield table


@contextmanager
def use(index):
    """Isolate selectors across runs, including a failed review or a reply."""
    token = _ACTIVE.set(index)
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def current_tables(sources):
    index = _ACTIVE.get()
    if not index:
        return {}
    return {t.name: t for t in index.tables if sources.get(t.name) == t.original}


def _range_pattern(n):
    """Exactly 1..n as base-10 source line numbers without leading zeros."""
    digits = str(n)
    parts = ['[1-9][0-9]{' + str(i) + '}' for i in range(len(digits)-1)]
    for i, digit in enumerate(digits):
        low, high = int(i == 0), int(digit)-1
        if high >= low:
            parts.append(digits[:i] + f'[{low}-{high}]' + '[0-9]{' + str(len(digits)-1-i) + '}')
    return '(?:' + '|'.join(parts + [digits]) + ')'


def _ids(schema):
    for row in schema.get('$defs', {}).values():
        field = row.get('properties', {}).get('source_id')
        if isinstance(field, dict):
            yield field


def _line_choices(counts, ids):
    roots = tuple(name+'#L' for name in counts)
    other = [sid for sid in ids if not sid.startswith(roots)]
    patterns = [re.escape(name)+'#L'+_range_pattern(n) for name,n in counts.items()]
    # A strict end anchor, including for strings ending in a newline.
    return ([{'enum': other}] if other else []) + [
        {'pattern': '^(?:'+'|'.join(patterns)+r')(?![\s\S])'}]


def _factor_ids(schema, counts, ids):
    # Only replace the exact sorted full line set. A narrower per-field list
    # (e.g. permitted assignment tables) retains every original restriction.
    choices = _line_choices(counts, ids)
    for field in _ids(schema):
        if (field.get('type') != 'string' or field.get('enum') != ids
                or 'anyOf' in field):
            continue
        field.pop('enum')
        field[ENUM] = True
        field['anyOf'] = choices


def _runs(rows, marker=SUPPORT):
    if not isinstance(rows, list) or len(rows) < 8 or any(
            not isinstance(r, dict) or r.keys() != {'node', 'own', 'exposure'}
            or not isinstance(r['node'], str) or type(r['own']) is not int
            or type(r['exposure']) is not int for r in rows):
        return rows
    runs = []
    for row in rows:
        node, own, e = row['node'], row['own'], row['exposure']
        if runs and runs[-1][:2] == [node, own] and runs[-1][3]+1 == e:
            runs[-1][3] = e
        else:
            runs.append([node, own, e, e])
    return {marker: runs} if len(runs) < len(rows) else rows


def _expand_runs(value, marker):
    if not isinstance(value, dict) or set(value) != {marker}:
        return value
    return [dict(node=node, own=own, exposure=e)
            for node, own, lo, hi in value[marker] for e in range(lo, hi + 1)]


def candidate_cells(body, *, unpack=False):
    """Transform only typed claims, never raw sources, schema or observed values."""
    changed = False

    def visit(item):
        nonlocal changed
        if isinstance(item, list):
            for row in item:
                visit(row)
        elif isinstance(item, dict):
            if item.get('operator') == 'NODE_ARM_MEANS' and 'arm_cells' in item:
                rows = item['arm_cells']
                item['arm_cells'] = (_expand_runs(rows, ARM_CELLS) if unpack
                                     else _runs(rows, ARM_CELLS))
                changed |= item['arm_cells'] is not rows
            for key, child in item.items():
                if key not in ('arm_cells', 'evidence'):
                    visit(child)

    for section in ('fields', 'candidate', 'gaps', 'previous_candidate_not_evidence',
                    'prior_context_not_evidence', 'context_not_evidence'):
        visit(body.get(section))
    return changed


def _roster(value, nodes, *, unpack=False):
    if isinstance(value, list):
        if not unpack and value == nodes:
            return {NODES: 'shared_roster'}
        return [_roster(item, nodes, unpack=unpack) for item in value]
    if isinstance(value, dict):
        if unpack and value == {NODES: 'shared_roster'}:
            return nodes
        return {k: _roster(v, nodes, unpack=unpack) for k,v in value.items()}
    return value


def pack(body, index):
    catalog = body['source_catalog']
    tables = tuple(index.bind(catalog)) if index else ()
    if tables:
        ids = sorted(key for key in catalog if '#L' in key)
        body[INDEX] = {s.name: len(s.fragments) for s in tables}
        _factor_ids(body['output_schema'], body[INDEX], ids)
        # Leave all original candidate citations directly readable, including
        # any rows a prior review or targeted follow-up specifically names.
        cited = set()
        def visit(value):
            if isinstance(value, str):
                cited.update(re.findall(r'\bshared_(?:edges|roster|observations)#L[0-9]+\b', value))
            elif isinstance(value, list):
                for child in value:
                    visit(child)
            elif isinstance(value, dict):
                for child in value.values():
                    visit(child)
        for key, value in body.items():
            if key not in ('source_catalog', 'output_schema'):
                visit(value)
        for table in tables:
            for sid, _ in table.fragments[1:]:
                if sid not in cited:
                    del catalog[sid]
        if index.nodes and 'shared_roster' in body[INDEX]:
            for section in ('fields', 'candidate', 'previous_candidate_not_evidence'):
                if section in body:
                    body[section] = _roster(body[section], list(index.nodes))
        # Only refer to a file after checking identity, orientation AND order.
        if index.edges and 'shared_edges' in body[INDEX]:
            fields = body.get('fields') or {}
            candidate = ((fields.get('coverage') or {}).get('candidate') or {})
            for claim in (candidate, body.get('candidate') or {}, body.get('previous_candidate_not_evidence') or {}):
                value = ((claim.get('network') or {}).get('value') or {})
                if value.get('edges') == [list(edge) for edge in index.edges]:
                    value['edges'] = {EDGES: 'shared_edges'}
    support = body.get('computed_support_by_field')
    if isinstance(support, dict):
        for field, rows in support.items():
            support[field] = _runs(rows)


def expand(body):
    """For checking our own outgoing notation only, never for model responses."""
    tables = body.pop(INDEX, {})
    catalog = body['source_catalog']
    for sid, count in tables.items():
        lines = catalog[sid].split('\n')
        if len(lines) != count + 1 or lines[-1]:
            raise ValueError('FILE_LINE_COUNT')
        for i, line in enumerate(lines[:-1], 1):
            catalog.setdefault(f'{sid}#L{i}', line)
    if tables:
        ids = sorted(k for k in catalog if '#L' in k)
        choices = _line_choices(tables, ids)
        for field in _ids(body['output_schema']):
            if field.pop(ENUM, False):
                if field.pop('anyOf') != choices:
                    raise ValueError('FILE_LINE_SCHEMA_CHANGED')
                field['enum'] = ids
    if 'shared_roster' in tables:
        nodes = catalog['shared_roster'].split('\n')[1:-1]
        for section in ('fields', 'candidate', 'previous_candidate_not_evidence'):
            if section in body:
                body[section] = _roster(body[section], nodes, unpack=True)
    fields = body.get('fields') or {}
    candidate = ((fields.get('coverage') or {}).get('candidate') or {})
    for claim in (candidate, body.get('candidate') or {}, body.get('previous_candidate_not_evidence') or {}):
        value = ((claim.get('network') or {}).get('value') or {})
        if value.get('edges') == {EDGES: 'shared_edges'}:
            value['edges'] = [line.split(',') for line in catalog['shared_edges'].split('\n')[1:-1]]
    support = body.get('computed_support_by_field')
    if isinstance(support, dict):
        for field, rows in support.items():
            support[field] = _expand_runs(rows, SUPPORT)
    candidate_cells(body, unpack=True)
    return body
