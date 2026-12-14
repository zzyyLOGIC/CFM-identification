"""File facts for graph identification. No causal premises are inferred here."""
from fractions import Fraction
from math import prod
import re

from cfm_id_llm import joint_reading, target_data_scope
from cfm_id_llm.compact_study import digest
from cfm_id_llm.shared_materials import cited_table

FLAG = 'dag_source_checks_version'
VERSION = 'dag-source-checks/1'
CODE = 'strict_positivity'


def unresolved_settings(s):
    """Only a requested concrete event needs a mapping to the recorded levels."""
    target = s['dag_target']['value']
    requested = (s.get('requested_probability') or {}).get('value') or {}
    if target['query_kind'] != 'INTERVENTIONAL_DISTRIBUTION' or not requested:
        return []
    definitions = s['graph']['value'].get('variable_definitions', {})
    setting = requested.get('intervention', {})
    encoded = target['intervention_values']
    return [name for name in target['treatments'] if name in setting
            and set(definitions.get(name, {}).get('values', ())) == {'0', '1'}
            and (setting[name] not in ('0', '1') or encoded.get(name) != setting[name])]


def _cells(header, rows, domains):
    """The distinct rows must exhaust the declared product, in any order."""
    coordinates = [header.index(v) for v in domains]
    column = next(i for i, v in enumerate(header) if v not in domains)
    seen = set()
    total = Fraction(0)
    zeros = 0
    for row in rows:
        key = tuple(row[i] for i in coordinates)
        raw = row[column].strip()
        if (key in seen or any(x not in allowed for x, allowed in zip(key, domains.values()))
                or len(raw) > 64 or not re.fullmatch(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+|[0-9]+/[1-9][0-9]*)',raw)):
            return 'INVALID', None
        seen.add(key)
        mass = Fraction(raw)
        total += mass
        zeros += int(mass == 0)
    if total != 1 or len(seen) != prod(map(len, domains.values())):
        return 'INVALID', None
    return ('ZERO' if zeros else 'POSITIVE'), zeros


def check(case, s, audit):
    """Require one complete, independently cited, target-aligned population table.

    A matching header, finite sample proportions or a support declaration on
    their own cannot establish positivity. Do not infer a domain from the rows.
    """
    info = s['dag_information']
    law = info['value']
    graph = s['graph']['value']
    nodes = graph['nodes']
    if (law['kind'] != 'FULL_JOINT_POPULATION_LAW' or law['matches_target'] is not True
            or law.get('sample_size') is not None or law.get('jointly_observed') is False
            or graph['finite_discrete'] is not True or not nodes
            or len(set(nodes)) != len(nodes) or sorted(law['variables']) != sorted(nodes)
            or audit.get('binding') != joint_reading.binding(case, s)
            or audit.get('target_data_scope_version') != target_data_scope.VERSION):
        return None
    findings = {f['field']: f for f in audit['findings']}
    if (not {'graph','dag_target','dag_information','coverage','target_scope_crosscheck'} <= findings.keys()
            or any(f['verdict'] != 'MATCH' for f in findings.values())):
        return None
    domains = {}
    for node in nodes:
        levels = graph.get('variable_definitions', {}).get(node, {}).get('values', [])
        if len(levels) < 2 or len(set(levels)) != len(levels) or any(not v.strip() for v in levels):
            return None
        domains[node] = set(levels)
    catalog = joint_reading.sources(case)
    sheets = []
    for sid, name in joint_reading.source_descriptions(case).items():
        if not isinstance(name, str) or not name.lower().endswith(('.csv','.tsv','.xlsx')):
            continue
        table = cited_table(catalog, sid)
        if not table:
            continue
        header, rows = table
        if len(header) == len(nodes)+1 and set(nodes) <= set(header):
            sheets.append((sid, header, rows))
    if len(sheets) != 1:
        return None
    sid, header, rows = sheets[0]
    col = next(k for k in header if k not in domains)
    if col.strip().casefold() not in {'p','prob','probability','joint_probability','mass','share',
                                     'proportion','概率','联合概率','占比'}:
        return None
    def refs(item):
        return {x['source_id'] for x in item['evidence'] if x.get('quote')}
    both = refs(info) & refs(findings['dag_information'])
    required = {f'{sid}#L{i}' for i in range(2, len(rows)+3)}
    if not required <= both or not any(
            k.split('#')[0] != sid and not catalog[k.split('#')[0]].startswith('工作表 ') for k in both):
        return None
    status, zeros = _cells(header, rows, domains)
    return dict(code=CODE, rule='CITED_JOINT_TABLE_SUPPORT', status=status, cells=len(rows),
                zero_cells=zeros, source_id=sid, column=col, table_sha256=digest(catalog[sid]),
                reading_binding=audit['binding'])


def review_item(case, entry, code, text):
    proof = next((v for v in entry.get('derived_conditions', []) if v['code']==code), None)
    if code == CODE and proof and proof['rule']=='CITED_JOINT_TABLE_SUPPORT':
        n = proof['cells']
        return (f'All {n} combinations in the population table have positive probabilities. They sum to 1.'
                if case.get('response_language')=='en' else f'总体表覆盖全部 {n} 种组合，每种概率都大于零，合计为 1。')
    return text
