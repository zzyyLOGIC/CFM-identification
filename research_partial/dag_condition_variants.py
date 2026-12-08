"""Explicit latent-edge scenarios on a source-reviewed graph; existing ID only.

Missing bidirected edges are model restrictions, not discovered causal facts.
The user selects exactly which absence to relax. No directed edge, target,
observed variable, information declaration or real scientific decision changes.
"""
from copy import deepcopy
from itertools import combinations
from types import SimpleNamespace
from cfm_id_llm.compact_study import digest
from cfm_id import joint_natural_entry as workflow,dag_id_contract,dag_id_solver,dag_id_verify,dag_joint

OPERATIONS=('DAG_SINGLE_SOURCE','DAG_JOINT_ID')


def _baseline(case,report):
    e=report.get('joint_entry') or {}
    if (e.get('operation') not in OPERATIONS or e.get('state') not in ('POINT','NONIDENTIFIABLE')
            or not e.get('completed') or not report.get('independent_replay')
            or not workflow.replay(case,report.get('draft'),report)):
        raise ValueError('原图、目标、资料、条件或证书未通过重新核验。')
    s=deepcopy(e['reading'])
    if workflow.active_graph_restrictions(s):raise ValueError('不能忽略原图模型的额外限制。')
    if next(c for c in s['conditions'] if c['code']=='graph_complete')['status']!='ADOPTED':
        raise ValueError('原图的完整性尚未明确采用。')
    return s


def describe(case,report):
    s=_baseline(case,report);g=s['graph']['value'];t=s['dag_target']['value']
    present={frozenset(e) for e in g['bidirected']};options=[]
    completeness=next(c for c in s['conditions'] if c['code']=='graph_complete')
    for a,b in combinations(g['nodes'],2):
        if frozenset((a,b)) in present:continue
        options.append(dict(id='no_hidden_common_cause:'+digest([a,b])[:20],kind='dag_absence',
            label=a+'与'+b+'之间没有未测共同原因',adopted=True,can_relax=False,scope=None,pair=[a,b],
            role='原图完整性与缺失双向边共同表达的模型限制',
            scope_note='撤去后，只允许这对变量存在未测共同原因；不要求它一定存在，也不判断它在现实中存在。其余图结构保留。',
            sources=deepcopy(s['graph']['evidence']+completeness['evidence']),source_status='SOURCE_BOUND_GRAPH_RESTRICTION',
            action_support={'WITHDRAW':dict(state='CHECK_ON_RUN',scope='SINGLE_CHANGE',reason=
                '原干预和数据不变，重新检查允许这对未测共同原因后的图；能否给出公式或不可识别见证，以独立核验为准。')}))
    cert=report['joint_entry']['native_result']['certificate'];state=report['joint_entry']['state']
    return dict(problem=s,frozen_sha256=digest(s),options=options,fixed_information=[],parameters=[],state=state,interval=None,
        target=dict(description='设定 '+','.join(t['treatments'])+' 后 '+','.join(t['outcome'])+' 的分布',
            population=None,weights=None,outcome=','.join(t['outcome']),context=t['context']+'；'+t['period'],
            definition=deepcopy(t),information=deepcopy(s['dag_information']['value']),scale='distribution'),
        formula='原图下的识别公式' if state=='POINT' else '原图下不能唯一确定所问分布。',formula_latex=False,
        formula_view=deepcopy(cert) if state=='POINT' else None)


def _solve(original,graph,operation):
    if operation=='DAG_SINGLE_SOURCE':
        p=dag_id_contract.as_problem(graph['nodes'],graph['directed'],graph['bidirected'],
            original['treatment'],original['outcome'],original['context'])
        c=dag_id_solver.identify_or_report(p)
        if c['status']=='POINT':
            passed=dag_id_verify.replay(c,p).get('passed') is True
            view={**deepcopy(c),'target':{**c['target'],'treatments':[p.treatment]}}
            return c,passed,view,p.model_dump(mode='json')
        checked=dag_id_verify.check_failure(c.get('witness'),p)
        passed=c.get('nonidentification_proved') is True and checked.get('passed') is True
        return c,passed,None,p.model_dump(mode='json')
    # solve/validate need a declared graph, but no Review is manufactured. The
    # wrapper records that this graph was selected ONLY as a hypothetical model.
    changed=deepcopy(original);changed['bidirected']=deepcopy(graph['bidirected'])
    changed['graph_source']='User-selected hypothetical latent-edge scenario; not approval of the real research graph'
    p=dag_joint.validate(changed);c=dag_joint.solve(p)
    if c['status']=='POINT':return c,dag_joint.replay(c,p),deepcopy(c),p.model_dump(mode='json')
    subject=SimpleNamespace(nodes=p.nodes,directed=p.directed,bidirected=p.bidirected,treatment=p.treatments,outcome=p.outcome)
    checked=dag_id_verify.check_hedge((c.get('witness') or {}).get('hedge'),subject)
    return c,c.get('nonidentification_proved') is True and checked.get('passed') is True,None,p.model_dump(mode='json')


def compare(case,report,changes):
    b=describe(case,report);s=deepcopy(b['problem']);g=s['graph']['value'];opts={o['id']:o for o in b['options']};records=[];seen=set()
    if not isinstance(changes,list) or not 1<=len(changes)<=len(opts):raise ValueError('请选择原图中要放开的未测共同原因限制。')
    for c in changes:
        if (not isinstance(c,dict) or set(c)!={'id','adopted'} or c['id'] not in opts or c['id'] in seen or c['adopted'] is not False):
            raise ValueError('只能撤去选定变量对的无未测共同原因限制；不能改目标或其他图边。')
        seen.add(c['id']);o=opts[c['id']];g['bidirected'].append(deepcopy(o['pair']))
        records.append(dict(id=o['id'],label=o['label'],kind=o['kind'],scope=None,pair=o['pair'],sources=o['sources'],
            source_status=o['source_status'],before={'adopted':True},after={'adopted':False}))
    restored=deepcopy(s);restored['graph']['value']['bidirected']=deepcopy(b['problem']['graph']['value']['bidirected'])
    if restored!=b['problem']:raise ValueError('DAG_SCENARIO_CHANGED_OTHER_FIELDS')
    out=dict(version='dag-condition-variant/1',target=b['target'],baseline_state=b['state'],baseline_interval=None,
        baseline_formula=b['formula'],baseline_formula_view=b['formula_view'],baseline_parameters=[],
        comparison_interval=None,comparison_formula=None,comparison_formula_view=None,parameters=[],
        changes=records,relation='WEAKENED',unchanged_target_and_information=True,
        baseline_problem_sha256=digest(b['problem']),comparison_problem_sha256=digest(s),original_source_sha256=digest(case),
        comparison_reading=s,graph_interpretation='USER_SELECTED_HYPOTHETICAL_SUPERGRAPH_NOT_NEW_SOURCE',
        baseline_certificate=deepcopy(report['joint_entry']['native_result']['certificate']),comparison_certificate=None,
        scientific_approval=False,estimation_handoff_allowed=False,independent_replay=False,methods=['graph.general_id'],
        declaration_scope='USER_SELECTED_HYPOTHETICAL_WITHDRAWAL')
    try:c,passed,view,p=_solve(report['joint_entry']['problem'],g,report['joint_entry']['operation'])
    except (dag_id_contract.Unavailable,ValueError) as e:
        return dict(out,state=getattr(e,'state','UNSUPPORTED'),reason_codes=[getattr(e,'reason',str(e))],
            diagnostics=['现有图方法未完成本组对照；没有把规模限制或输入问题当作不可识别证明。'])
    state='POINT' if c['status']=='POINT' and passed else 'NONIDENTIFIABLE' if passed else c['status']
    if not passed and state in ('POINT','NONIDENTIFIABLE','UNSUPPORTED'):state='CHECK_BLOCKED'
    explanation=('允许所选未测共同原因后，原干预目标仍能由同一观测分布识别，公式已重新核验。' if state=='POINT' else
        '在这张对照图的模型类中，原干预分布不再有通用的唯一识别公式；不可识别见证已核验。这不是任何特定数值分布下都不可能识别的断言。' if state=='NONIDENTIFIABLE' else
        '当前算法未完成对照核验；没有签发不可识别证明。')
    return dict(out,state=state,independent_replay=passed,comparison_formula_view=view if passed else None,
        comparison_formula='对照图下的识别公式' if state=='POINT' else '对照图模型下不可点识别。' if state=='NONIDENTIFIABLE' else None,
        formula_latex=False,comparison_certificate=dict(kind='DAG_CONDITION_SCENARIO',problem=p,native=c,
            original_graph=deepcopy(b['problem']['graph']['value']),scenario_graph=deepcopy(g),
            original_target=deepcopy(b['target']['definition']),source_sha256=digest(case),verified=passed) if passed else None,
        diagnostics=[explanation,'只放开所选变量对；原来的干预、结果、资料范围和其余模型条件保持不变。这是假设情境，不改原研究决定。'])


def replay(case,baseline,variant):
    try:return digest(compare(case,baseline,[dict(id=c['id'],adopted=c['after']['adopted']) for c in variant['changes']]))==digest(variant)
    except (ValueError,KeyError,TypeError,IndexError):return False
