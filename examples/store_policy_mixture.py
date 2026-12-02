"""Task A synthetic source-to-certificate example; no live model is called."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path
import sys

from cfm_id import joint_natural_entry as entry
from cfm_id_llm import joint_reading as reader
from cfm_id_llm.compact_study import digest


def materials(first_probability='1/2', second_probability=None, *, known_x=False, conflict=False):
    text = (
        '合成教学研究。完整门店名单为A、B，两店相邻，关系无向且在干预前固定。'
        '历史每次等概率抽一家促销，总名额为1。完整抽签独立于潜在结果，采用一致性。'
        '暴露定义为促销邻店的个数。采用全安排均值充分性，同店相同本店状态和邻店促销个数共用均值。'
        '结果为购买指示0/1，所有店、所有安排的均值在0到1之间。'
        '历史总体均值已知：A与B在本人促销邻店不促销时均为1/5，'
        '本人不促销邻店促销时也均为1/5。全部均值与目标属于同一研究人群、同一期、同一结果和背景。'
        '令x为A在两店都促销时的购买率，y为A在都不促销时的购买率。本题采用x+y=1。'
        '评价同一期A店平均购买率，A权重1，B权重0。未来只在两店都促销与都不促销之间抽签。'
    )
    text += f'第一套目标名单都促销概率{first_probability}，都不促销概率{1-Fraction(first_probability)}。'
    if second_probability is not None:
        text += f'第二套目标名单都促销概率{second_probability}，都不促销概率{1-Fraction(second_probability)}。求第一套减第二套。'
    if known_x:
        text += '额外采用x=1。'
    if conflict:
        text += '额外采用x+y=3。'
    text += '上述均值条件为本次完整有限模型，无其他限制；科学审核仅为合成测试。'
    case = dict(case_id='store-policy-mixture', business_question='按材料指定方向评价未来抽取名单的购买率或差值。',
                sources=[dict(source_id='study', kind='OTHER', text=text)], response_language='zh')
    evidence = [dict(source_id='study', quote=text)]

    def claim(value):
        return dict(value=value, evidence=deepcopy(evidence))

    def mixture(p):
        return [dict(assignment={'A':1, 'B':1}, probability=p),
                dict(assignment={'A':0, 'B':0}, probability=str(1-Fraction(p)))]

    reading = dict(family=claim('NETWORK_JOINT_MEANS'), dag_target=None, graph=None, dag_information=None,
        network=claim(dict(nodes=['A','B'], edges=[['A','B']], complete=True, undirected=True)),
        exposure=claim(dict(grouping='exact_treated_neighbor_count', core_collaborators=None)),
        design=claim(dict(kind='complete_randomization_binary_v1', m=1)),
        network_target=claim(dict(description=case['business_question'], context='同一门店研究人群', period='同一期',
            outcome='购买指示', first=mixture(first_probability),
            second=None if second_probability is None else mixture(second_probability), weights={'A':'1','B':'0'})),
        mean_information=claim(dict(kind='POPULATION_MEANS_ONLY', matches_target=True,
            values=[dict(node=n, own=a, exposure=1-a, value='1/5') for n in ['A','B'] for a in (0,1)])),
        bounds=claim(dict(outcome_domain='BINARY', kind='CONDITIONAL_MEAN',
            by_node={'A':['0','1'],'B':['0','1']}, all_assignments=True)),
        conditions=[dict(code=c, statement=entry.LABELS[c], status='ADOPTED', evidence=deepcopy(evidence))
                    for c in entry.NET_REQUIRED], constraints=[], remaining=[])
    terms = [dict(node='A', own=a, exposure=a, coefficient='1') for a in (1,0)]
    reading['constraints'].append(dict(description='x+y=1', terms=terms, relation='EQ', rhs='1',
                                       status='ADOPTED', evidence=deepcopy(evidence)))
    if known_x:
        reading['constraints'].append(dict(description='x=1', terms=terms[:1], relation='EQ', rhs='1',
                                           status='ADOPTED', evidence=deepcopy(evidence)))
    if conflict:
        reading['constraints'].append(dict(description='x+y=3', terms=terms, relation='EQ', rhs='3',
                                           status='ADOPTED', evidence=deepcopy(evidence)))
    return case, reading


def run_synthetic(case, candidate):
    reading = reader.inspect(case, candidate)
    audit = dict(binding=reader.binding(case, reading), scientific_approval=False, findings=[
        dict(field=k, verdict='MATCH', evidence=v.get('evidence', []), reason='SYNTHETIC_TEST fixture audit', question=None)
        for k,v in reader.fields(reading).items()])
    reader.check_audit(case, reading, audit)
    report = dict(version='direct-verification/25', draft={}, draft_sha256=digest({}), checks=[])
    planned = entry.plan(case, entry.base(report, case, reading, audit))
    sheet = planned['condition_review']
    review = dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                  decisions={x['code']:'ADOPTED' for x in sheet['items']})
    result = entry.complete(case, planned, review)
    if not entry.replay(case, result['draft'], result):
        raise AssertionError('Independent replay failed')
    return dict(source_materials=case, request=reader.request(case), synthetic_candidate=candidate,
                source_audit=audit, synthetic_review=review, result=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-synthetic-reviews', action='store_true', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = {'half': materials(), 'three_quarters': materials('3/4'),
             'difference': materials('3/4','1/2'), 'known_x': materials('3/4','1/2', known_x=True),
             'reverse': materials('1/2','3/4', known_x=True),
             'same_conflicting': materials('1/2','1/2', conflict=True)}
    for name, (case, candidate) in cases.items():
        started = datetime.now(timezone.utc).isoformat()
        record = run_synthetic(case, candidate)
        record['execution'] = dict(command=[sys.executable, '-m', 'examples.store_policy_mixture', *sys.argv[1:]],
                                   started_utc=started, finished_utc=datetime.now(timezone.utc).isoformat(),
                                   model_called=False, review_authority='SYNTHETIC_TEST')
        (args.output / (name+'.json')).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf8')
        print(name, record['result']['joint_entry']['state'])


if __name__ == '__main__':
    main()
