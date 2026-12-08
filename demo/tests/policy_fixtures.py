"""Synthetic source-bound fixtures shared by both repository layouts."""
from cfm_id import network_existing_entry as entry, joint_natural_entry as workflow
from cfm_id_llm import network_existing_reading as reader
from cfm_id_llm.compact_study import digest

def fixture(observational=False):
    text='仅供适配器测试：完整网络、政策概率、总体信息与科学前提均在原材料声明。'+('' if observational else '各店独立抽签，各有一半机会启用。')
    case=dict(case_id='adapter',business_question='政策平均结果',sources=[dict(source_id='s',text=text,kind='OTHER')],response_language='zh')
    ev=[dict(source_id='s',quote=text)];claim=lambda v:dict(value=v,evidence=ev)
    conditions=['consistency','fixed_network','finite_means','full_vector_exchangeability' if observational else 'randomization']
    s=dict(family=claim('NETWORK_OBSERVATIONAL_POLICY' if observational else 'NETWORK_FINITE_POLICY'),
        study=claim(dict(treatment='助手0/1',outcome='准时0/1',outcome_kind='binary',period='下周',fixed_background='同一处理前背景',regime='OBSERVATIONAL' if observational else 'EXPERIMENTAL')),
        network=claim(dict(nodes=['A','B'],edges=[['A','B']],complete=True,undirected=True)),
        design=None if observational else claim(dict(kind='heterogeneous_bernoulli_binary_v1',propensities={'A':'1/2','B':'1/2'})),exposure=None,
        target=claim(dict(description='全用政策平均数' if observational else '1/4全用加3/4全不用的政策均值',quantity='MEAN',
            components=[dict(assignment={'A':1,'B':1},probability=None)] if observational else [dict(assignment={'A':1,'B':1},probability='1/4'),dict(assignment={'A':0,'B':0},probability='3/4')],
            weights={'A':'1/2','B':'1/2'},distribution_complete=True)),
        information=claim(dict(availability='SYMBOLIC_POPULATION_OPERATOR',operator='OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS' if observational else 'ASSIGNMENT_NODE_MEANS',outcome_nodes=['A','B'],
            assignment_cells=[] if observational else [{'A':0,'B':0},{'A':1,'B':1}],
            assignment_masses=[dict(assignment={'A':a,'B':b},probability='1/4') for a,b in [(0,0),(0,1),(1,0),(1,1)]] if observational else [],same_scope=True,complete=True)),
        conditions=[dict(code=k,statement=text,status='ADOPTED',evidence=ev) for k in conditions],remaining=[],material_notes=[])
    return case,s

def prepared(case,s):
    s=reader.inspect(case,s)
    audit=dict(binding=reader.binding(case,s),scientific_approval=False,findings=[dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),reason='unit fixture',question=None) for k,v in reader.fields(s).items()])
    reader.check_audit(case,s,audit)
    r=dict(version='test',draft={},draft_sha256=digest({}),checks=[])
    return entry.plan(case,workflow.base(r,case,s,audit))
