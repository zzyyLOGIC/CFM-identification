"""Bounded ordinary tables and text. Never infer designs, effects or approvals."""
import base64
import json
import math
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .tabular_files import selected_table, dictionary_text
from .network_files import _table, _id
from .document_intake import AttachmentRequestV07, create_intake


def load(payload):
    if not isinstance(payload.get('question'),str) or not payload['question'].strip():
        raise ValueError('请填写想回答的问题。')
    declaration=payload.get('network',{})
    if declaration.get('kind')!='DIRECTED':
        raise ValueError('本入口保留有向关系，不把无向关系擅自改成提名关系。')
    if payload.get('use_example_network') or payload.get('use_example_data'):
        raise ValueError('请上传本次研究文件，取消其他示例文件。')
    files=payload.get('files',[])
    if not isinstance(files,list) or not 1<=len(files)<=10:
        raise ValueError('请上传数据表、关系表和需要的研究说明，合计最多10份。')
    total=0; tables={}; manifest=[]; attachments=[]; dictionary=[]
    with TemporaryDirectory(prefix='directed-input-') as temporary:
        for index,item in enumerate(files):
            name=item.get('name','');role=item.get('role','document')
            if (not isinstance(name,str) or not name or name!=Path(name).name
                    or any(c in name for c in '/\\:') or any(ord(c)<32 for c in name)):
                raise ValueError('上传文件名无效。')
            raw=base64.b64decode(item['content'],validate=True);total+=len(raw)
            if len(raw)>8*1024*1024 or total>20*1024*1024:
                raise ValueError('单文件最多8MB，全部文件最多20MB。')
            path=Path(temporary)/f'{index}_{name}';path.write_bytes(raw)
            manifest.append(dict(name=name,role=role,sha256=sha256(raw).hexdigest()))
            if role in ('table_data','network_nodes','network_edges'):
                if role in tables:raise ValueError('同一种文件重复上传。')
                if role=='table_data':
                    m=payload.get('table_mapping',{})
                    t=selected_table(raw,name,sheet=m.get('sheet'),header_row=m.get('header_row',1))
                    if not t['rows']:raise ValueError('数据表没有记录。')
                    id_index=t['headers'].index(m['id_column'])+1 if m.get('id_column') in t['headers'] else None
                    if id_index and any(id_index in row['numeric'] for row in t['rows']):
                        raise ValueError('Excel中的对象编号请保存为文本，以保留前导零。')
                    tables[role]=(t['headers'],[(r['row'],r['values']) for r in t['rows']])
                else:tables[role]=_table(path)[:2]
            elif role=='document':
                attachments.append(AttachmentRequestV07(path=str(path),label=name,purpose='DOCUMENT',
                    sheet=item.get('sheet'),header_row=item.get('header_row',1)))
            elif role=='data_dictionary':
                text,_=dictionary_text(raw,name,item.get('sheet'),item.get('header_row',1))
                dictionary.append(dict(source_id=f'dictionary_{index}',kind='DATA_DICTIONARY',label=name,text=text))
            else:raise ValueError('有向关系分析请上传普通数据表，不使用NPZ或内部研究JSON。')
        if 'table_data' not in tables or 'network_edges' not in tables:
            raise ValueError('请上传数据表和关系表；数据表同时提供完整对象名单。')
        intake=create_intake(case_id='directed-tables',business_question=payload['question'],attachments=attachments)
        sources=intake.case.model_dump(mode='json')['sources']+dictionary
        # Attachment failure must not silently discard research conditions.
        report=intake.model_dump(mode='json',exclude={'case'})
        if any(a.get('mode')=='NO_EXTRACTABLE_TEXT' or a.get('warnings')
               for a in report.get('attachments',[])):
            raise ValueError('说明文件未能完整读取，请提供可读取的文字版。')
    fields=payload.get('study_fields',{})
    if set(fields)-{'design','data','conditions'}:raise ValueError('研究说明字段无效。')
    for key,text in fields.items():
        if not isinstance(text,str) or len(text)>30000:raise ValueError('研究说明过长或格式无效。')
        if text.strip():sources.append(dict(source_id='form_'+key,kind='STUDY_PROTOCOL',label=key,text=text))
    common={'consistency':'本次采用一致性：记录结果对应实际执行的完整处理安排。',
            'finite_means':'本次采用所问全部均值存在且有限。'}
    for key in payload.get('common_assumptions',[]):
        if key not in common:raise ValueError('未知常用假设。')
        sources.append(dict(source_id='choice_'+key,kind='STUDY_PROTOCOL',label=key,text=common[key]))
    sources.append(dict(source_id='question',kind='STUDY_PROTOCOL',label='问题',text=payload['question']))
    sources.append(dict(source_id='relations',kind='STUDY_PROTOCOL',label='关系说明',
                        text=declaration.get('description','')+'\n关系记录范围：'+declaration.get('completeness','UNKNOWN')))
    mapping=payload.get('table_mapping',{})
    headers,rows=tables['table_data']; rolekeys=('id_column','treatment_column','outcome_column')
    if any(mapping.get(k) not in headers for k in rolekeys) or len({mapping[k] for k in rolekeys})!=3:
        raise ValueError('请分别选择对象编号、实际处理和结果列。')
    on,off=mapping.get('treated_value'),mapping.get('untreated_value')
    if not isinstance(on,str) or not isinstance(off,str) or on==off or not on or not off:
        raise ValueError('请明确处理与未处理的两个不同编码。')
    data={};records={};ids=[];missing=set(mapping.get('missing_outcome_values',['']))
    for rowno,values in rows:
        row=dict(zip(headers,values));node=_id(row[mapping['id_column']],rowno)
        if node in data:raise ValueError('对象编号重复，不能随意保留其中一条。')
        value=row[mapping['treatment_column']]
        if value not in (on,off):raise ValueError(f'第{rowno}行的处理值不符合所选编码。')
        value=row[mapping['outcome_column']]
        if value in missing:raise ValueError('此有向事件估计入口要求完整结果记录；不能擅自删除缺失对象或填值。')
        try:y=float(value)
        except ValueError:raise ValueError(f'第{rowno}行的结果不是数值。') from None
        if not math.isfinite(y):raise ValueError('结果必须是有限数值。')
        if mapping.get('outcome_kind')=='BINARY' and y not in (0,1):raise ValueError('二元结果含有0/1之外的值。')
        data[node]=row;ids.append(node);records[node]=dict(invited=int(row[mapping['treatment_column']]==on),outcome=y)
    if 'network_nodes' in tables:
        h,rs=tables['network_nodes']
        key=next((c for c in ('node_id','对象编号',mapping['id_column']) if c in h),None)
        if key is None:raise ValueError('对象表需要明确编号列。')
        if len(h)!=1:raise ValueError('单独的对象表只提供编号名单；分层和其他属性请放入数据表，不能忽略对象表中的额外列。')
        ns=[_id(v[h.index(key)],n) for n,v in rs]
        if len(set(ns))!=len(ns) or set(ns)!=set(ids):raise ValueError('对象表与数据表的名单不一致。')
    eh,erows=tables['network_edges']
    if set(eh)!={'source','target'}:
        raise ValueError('有向关系表需使用source和target两列。带权重或时期的关系需先明确含义，不能删列后继续。')
    pairs=[];seen=set()
    known_nodes=set(data)
    for rowno,values in erows:
        row=dict(zip(eh,values));pair=(_id(row['source'],rowno),_id(row['target'],rowno))
        if not set(pair)<=known_nodes:raise ValueError('关系文件有数据表中不存在的编号，不能默默删除。')
        if pair in seen:raise ValueError('关系表有重复的有向对象对，请核对原文件。')
        seen.add(pair);pairs.append(list(pair))
    metadata=dict(mapping=mapping,columns=headers,record_count=len(ids),edge_count=len(pairs),
        distinct_values={c:sorted({r[c] for r in data.values()}) if len({r[c] for r in data.values()})<=20 else '超过20种，不向模型发送逐行值'
                         for c in headers if c not in {mapping[k] for k in rolekeys}},
        direction_not_assumed=True,completeness=declaration.get('completeness','UNKNOWN'))
    sources.append(dict(source_id='columns',kind='DATA_DICTIONARY',label='用户选择的列及本地文件统计',
                        text=json.dumps(metadata,ensure_ascii=False)))
    if sum(len(s['text']) for s in sources)>120000:raise ValueError('说明文字超过本入口120000字符上限，不会截断后读取。')
    if len({s['source_id'] for s in sources})!=len(sources):raise ValueError('材料来源编号重复。')
    return dict(version='directed-tabular-input/1',question=payload['question'],sources=sources,metadata=metadata,
        node_order=ids,data=data,records=records,pairs=pairs,files=manifest,
        synthetic=payload.get('synthetic') is True)
