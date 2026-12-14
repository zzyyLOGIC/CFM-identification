"""Common file references for existing network readers; native facts stay unchanged."""
from copy import deepcopy
import json
from .network_files import NetworkFileError
from . import network_evidence as evidence
from . import network_mean_tables as tables


_SAME_NETWORK = {'from_network_of': 'nodes'}


def _resolve(schema,node):
    while '$ref' in node:node=schema['$defs'][node['$ref'].rsplit('/',1)[-1]]
    if 'anyOf' in node:
        node=next((x for x in node['anyOf'] if x.get('type')!='null'),node)
        if '$ref' in node:return _resolve(schema,node)
    return node


def _offer_target_operators(schema, fields):
    """Only expose operators on claims which actually have those fields."""
    offered = {}
    for key in ('targets', 'target', 'network_target'):
        if key not in fields:
            continue
        field = _resolve(schema, fields[key])
        claim = _resolve(schema, field.get('items', field))
        target = _resolve(schema, claim.get('properties', {}).get('value', {}))
        props = target.get('properties', {})
        if 'weights' not in props:
            continue
        operators = {'weights': evidence.EQUAL}
        if 'population' in props:
            operators['population'] = evidence.ALL_NODES
        for name, code in operators.items():
            props[name] = {'anyOf': [props[name], {'type': 'string', 'const': code}]}
        offered[key] = operators
    return offered


def _target_operators(answer, offered):
    for key, operators in offered.items():
        claims = answer.get(key)
        for claim in claims if isinstance(claims, list) else [claims]:
            if not isinstance(claim, dict) or not isinstance(claim.get('value'), dict):
                continue
            if any(claim['value'].get(k) == code for k, code in operators.items()):
                yield claim


def prepare_claim_request(request, network, *, scope_binding=None):
    """Use the same file token in default source readers and bounded repairs.

    The file supplies only nodes and edges. Separate target instructions
    require independent support in the source, never just the file token.
    """
    if network is None:return request,None
    result=deepcopy(request);body=json.loads(result['user_prompt']);schema=body['output_schema']
    fields=schema.get('properties',{});path=['network']
    if 'updates' in fields:
        fields=fields['updates'].get('properties',{});path=['updates','network']
    if 'network' not in fields:return request,None
    claim=_resolve(schema,fields['network']);value=claim.get('properties',{}).get('value')
    if value is None:return request,None
    graph=_resolve(schema,value)
    if not {'nodes','edges'}<=graph.get('properties',{}).keys():return request,None
    source_ids=[sid for sid,text in body['source_catalog'].items() if text==network.source()['text']]
    if not source_ids:raise NetworkFileError('NETWORK_FILE_SOURCE_NOT_IN_REQUEST')
    # A combined request has a mandatory digest covering the complete source
    # catalog, including the full network token. Only there may a model point
    # at that exact source ID instead of transcribing a second digest twice.
    source_id=network.source()['source_id']
    scoped=bool(scope_binding and source_id in source_ids
                and network.token in body['source_catalog'][source_id])
    marker='from_study_file' if scoped else 'from_network'
    reference=source_id if scoped else network.token
    for field in ('nodes','edges'):
        graph['properties'][field]={'anyOf':[graph['properties'][field],dict(type='object',additionalProperties=False,
            required=[marker],properties={marker:dict(type='string',const=reference)})]}
    body['network_file_binding']=dict(reference=network.token,source_ids=source_ids,
        node_count=len(network.nodes),edge_count=len(network.edges),scientific_approval=False,
        instruction='network.value.nodes与network.value.edges可各用{"from_network":"reference的值"}引用本次文件；'
            '若本轮是updates局部修正，该格式位于updates.network.value。程序按文件精确展开数组。'
            '在network.evidence引用相应文件说明。不能以空数组或材料备注替代关系，也不能自行省略文件对象。'
            'complete、undirected及有向网络的方向、目标和条件仍从原文分别读取，引用文件不批准这些声明。')
    if scoped:
        body['network_file_binding'].update(
            file_reference={marker: reference},
            instruction='Use the exact file_reference object for both reading.network.value.nodes '
            'and reading.network.value.edges when using this file. Cite its source in network.evidence. '
            'Copy the study binding once into scope.binding. Do not transcribe file hashes. '
            'Read completeness, direction, exposure, target and assumptions separately from the sources.')
    else:
        # A standalone reading still needs the entire file digest. Bind it
        # once on nodes and refer to that same binding for the edges.
        graph['properties']['edges']['anyOf'].append(dict(type='object',additionalProperties=False,
            required=['from_network_of'],properties={'from_network_of':dict(type='string',const='nodes')}))
        body['network_file_binding'].update(
            file_reference=dict(nodes={'from_network':network.token},edges=dict(_SAME_NETWORK)),
            instruction='Use the nodes and edges objects in file_reference as the two corresponding '
            'fields of network.value (updates.network.value for a repair). Copy the full reference '
            'only once, on nodes. Cite the file in network.evidence. The file supplies only the two '
            'arrays. Read coverage, direction, target and assumptions separately from the sources.')
    offered = _offer_target_operators(schema, fields) if path == ['network'] else {}
    repeated = evidence.offer_repeated_fields(schema) if path == ['network'] else []
    description = network.description_source()
    note_id = description['source_id']
    note = description['text'].replace('\r\n','\n').replace('\r','\n')
    if note_id in body['source_catalog']:
        if not note.strip() or body['source_catalog'][note_id] != note:
            raise NetworkFileError('NETWORK_DESCRIPTION_BINDING_MISMATCH')
        body['network_file_binding']['user_declaration'] = dict(
            source_id=note_id, instruction=(
                'Cite network_description#L lines for what the user says about these links. '
                'The same words in the upload summary are one declaration, not a second source. '
                'For fixed_network, check both when the links were set and whether they stayed '
                'fixed, including which units and periods are covered. The roster alone proves neither.'))
    if offered:
        body['network_file_binding']['target_operators'] = dict(
            fields=offered, instruction=(
                'Use these exact strings for a stated full roster or equal averaging, respectively. '
                'Cite the target text, not just the network. Equal means 1/n over the selected population '
                '(all file nodes when this schema has no population field). Give a subgroup explicitly. '
                'Use a map and PROPORTIONAL_AVERAGE for explicit ratios only where weight_basis is offered. '
                'Otherwise retain actual evaluation shares as exact fractions. Never infer scope, timing or equal '
                'weights from file membership. The program expands operators before source review.'))
    table = tables.offer(body, fields, network.nodes, lambda node: _resolve(schema, node)) if path == ['network'] else None
    result['user_prompt']=json.dumps(body,ensure_ascii=False)
    binding=dict(network=network,source_ids=source_ids,path=path,target_operators=offered,
                 repeated_fields=repeated)
    if note_id in body['source_catalog']:
        binding['description_id'] = note_id
    if table:
        binding['mean_table'] = table
    if scoped:binding.update(scope_binding=scope_binding,file_reference={marker: reference})
    else:binding['allow_same_network']=True
    return result,binding


def expand_claim_answer(answer,binding,*,verified_scope_binding=None):
    if binding is None:return answer
    result=deepcopy(answer);claim=result
    for key in binding['path']:
        if not isinstance(claim,dict) or key not in claim:return answer
        claim=claim[key]
    if not isinstance(claim,dict) or not isinstance(claim.get('value'),dict):return answer
    value=claim['value'];net=binding['network']
    references=[k for k in ('nodes','edges') if isinstance(value.get(k),dict)]
    targets = list(_target_operators(result, binding.get('target_operators', {})))
    repeated = list(evidence.repeated_fields(result, binding.get('repeated_fields', ())))
    table = binding.get('mean_table')
    from_table = tables.reference(result, table) is not None
    if not references and not targets and not repeated and not from_table:return answer
    ids={e.get('source_id','').split('#L')[0] for e in claim.get('evidence',[]) if isinstance(e,dict)}
    if not set(binding['source_ids']) & ids:raise NetworkFileError('NETWORK_FILE_CITATION_REQUIRED: /network/evidence')
    if binding.get('allow_same_network') and value.get('edges')==_SAME_NETWORK:
        # Never repair a missing, partial or mismatched digest by guessing
        # which upload was intended. Legacy explicit references stay strict.
        if value.get('nodes')!={'from_network':net.token}:
            raise NetworkFileError('NETWORK_REFERENCE_STALE_OR_WRONG: /network/nodes')
        value['edges']=deepcopy(value['nodes'])
    for key in references:
        if value[key] == binding.get('file_reference'):
            if not verified_scope_binding or verified_scope_binding != binding.get('scope_binding'):
                raise NetworkFileError('NETWORK_FILE_SCOPE_NOT_VERIFIED')
        elif value[key]!={'from_network':net.token}:
            raise NetworkFileError('NETWORK_REFERENCE_STALE_OR_WRONG: /network/'+key)
        value[key]=list(net.nodes) if key=='nodes' else [list(e) for e in net.edges]
    if targets or repeated or from_table:
        if value.get('nodes') != list(net.nodes) or value.get('edges') != [list(e) for e in net.edges]:
            raise NetworkFileError('TARGET_NETWORK_FILE_MISMATCH')
        try:
            if from_table:
                tables.expand(result, table, net.nodes)
            for target in targets:
                evidence.expand_target(target, net.nodes, binding['source_ids'])
            for kind, item in repeated:
                # A reference to the full generated line also cites its verbatim
                # declaration. Expose exactly those lines to the independent
                # reviewer. Never turn file membership into a premise.
                if (kind == 'condition_scope' and item.get('code') == 'fixed_network'
                        and binding.get('description_id') and not evidence.has_text_evidence(
                            item, binding['source_ids'])
                        and item.get('evidence') == [{'source_id': 'uploaded_network#L1'}]):
                    source = net.description_source()
                    text = source['text'].replace('\r\n','\n').replace('\r','\n')
                    item['evidence'].extend(
                        {'source_id': source['source_id'] + '#L' + str(i)}
                        for i, line in enumerate(text.split('\n'), 1) if line.strip())
                evidence.expand_repeated(kind, item, net.nodes, binding['source_ids'])
        except ValueError as exc:
            raise NetworkFileError(str(exc)) from exc
    return result


def prepare(entry, network):
    if network is None or not entry.get('reader_id', '').startswith('NETWORK_'):
        return entry, None
    wire = deepcopy(entry)
    request = wire['request']; key = 'user' if 'user' in request else 'user_prompt'
    text = request[key].lstrip()
    body, end = json.JSONDecoder().raw_decode(text)
    schema = body['output_schema']
    study = schema['properties']['study']
    if '$ref' in study: study = schema['$defs'][study['$ref'].rsplit('/', 1)[-1]]
    if not {'nodes', 'edges'} <= study.get('properties', {}).keys():
        raise NetworkFileError('NETWORK_READER_STUDY_CONTRACT_MISSING')
    source_ids = [sid for sid, row in body['source_catalog'].items()
                  if row['text'] == network.source()['text']]
    if not source_ids: raise NetworkFileError('NETWORK_FILE_SOURCE_NOT_IN_REQUEST')
    for field in ('nodes', 'edges'):
        previous = study['properties'][field]
        study['properties'][field] = dict(anyOf=[previous, dict(type='object', additionalProperties=False,
            required=['from_network'], properties={'from_network': {'const': network.token}})],
            description='可直接引用本次已导入文件对象，避免重新填写；仍须在study对应来源字段引用网络文件说明。')
    body['network_file_binding'] = dict(reference=network.token, source_ids=source_ids,
        node_count=len(network.nodes), edge_count=len(network.edges),
        instruction='study.nodes和study.edges可填{"from_network":"reference的值"}；程序仅按原文件展开这两个数组。'
                    '不改变graph_kind、edge_list_complete、目标、评价范围或科学态度。'
                    '名单来源放study.source_ids；有network_source_ids字段时，关系来源放该字段，否则放study.source_ids。'
                    '文件完整性只按用户声明读取；不完整/未知不能变成完整。其他原文与文件矛盾仍须报告。',
        scientific_approval=False)
    request[key] = json.dumps(body, ensure_ascii=False) + text[end:]
    return wire, dict(network=network, source_ids=source_ids)


def expand(answer, binding):
    if binding is None: return answer
    if not isinstance(answer, dict) or not isinstance(answer.get('study'), dict): return answer
    result = deepcopy(answer); study = result['study']; net = binding['network']
    for key, expected in (('nodes', list(net.nodes)), ('edges', [list(e) for e in net.edges])):
        value = study.get(key)
        source_key = 'network_source_ids' if key == 'edges' and 'network_source_ids' in study else 'source_ids'
        refs = study.get(source_key)
        if not isinstance(refs, list) or not set(binding['source_ids']).intersection(refs):
            raise NetworkFileError(f'NETWORK_FILE_CITATION_REQUIRED: /study/{source_key}')
        if isinstance(value, dict):
            if value != {'from_network': net.token}:
                raise NetworkFileError(f'NETWORK_REFERENCE_STALE_OR_WRONG: /study/{key}')
            study[key] = expected
        elif key == 'nodes':
            if value != expected: raise NetworkFileError('NETWORK_FILE_NODE_ORDER_MISMATCH: /study/nodes')
        else:
            if (not isinstance(value, list) or len(value) != len(expected)
                    or any(not isinstance(e, list) or len(e) != 2 or not all(isinstance(n, str) for n in e) for e in value)
                    or {frozenset(e) for e in value} != {frozenset(e) for e in expected}):
                raise NetworkFileError('NETWORK_FILE_EDGES_MISMATCH: /study/edges')
    if study.get('graph_kind') != 'SIMPLE_UNDIRECTED':
        raise NetworkFileError('NETWORK_FILE_GRAPH_KIND_MISMATCH: /study/graph_kind')
    complete = {'COMPLETE': True, 'INCOMPLETE': False, 'UNKNOWN': None}[net.completeness]
    if study.get('edge_list_complete') is not complete:
        raise NetworkFileError('NETWORK_FILE_COMPLETENESS_MISMATCH: /study/edge_list_complete')
    return result


def audit_evidence(network, candidate, sources):
    """Recheck file equality for the auditor; not a model's assertion of equality."""
    refs=[sid for sid,row in sources.items() if row['text']==network.source()['text']]
    expand(candidate,dict(network=network,source_ids=refs))
    return dict(reference=network.token,source_ids=refs,
        exact_file_coordinates_checked=['/study/nodes','/study/edges'],
        declaration_states_checked=['/study/graph_kind','/study/edge_list_complete'],
        node_count=len(network.nodes),edge_count=len(network.edges),scientific_approval=False,
        instruction='这是本地程序重新核对候选与上传文件得到的结果，不是模型自述。nodes/edges逐项来自完整原文件，'
                    '源文件行号保存在network_file_manifest；摘要不列全部边。关系的业务含义、时期、是否与其他材料矛盾，'
                    '以及科学条件仍需对照用户原文核对；结构一致不证明用户的完整性声明真实。')
