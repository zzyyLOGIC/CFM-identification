"""Same real study/data/target, conditional symbolic bounds and sample plug-ins.

No LLM call, web change, production approval, new estimator, or Core change.
"""
import argparse
from fractions import Fraction as Q
import json
from pathlib import Path

from . import run_centola_policy_chain as chain
from . import network_mean_sensitivity as sensitivity


def run(supplement, output):
    if output.exists():
        raise ValueError('OUTPUT_ALREADY_EXISTS')
    # Re-read the real table and re-run the retained native ID + estimator.
    chain.run(supplement, output / 'original_protocol')
    original = json.loads((output/'original_protocol/mathematical_package.json').read_text(encoding='utf-8'))
    records = json.loads((output/'original_protocol/records.json').read_text(encoding='utf-8'))
    result = json.loads((output/'original_protocol/estimate.json').read_text(encoding='utf-8'))
    target = original['target']
    sources = original['sources']
    evidence = {c['condition']: c for c in sources['condition_evidence']}
    separated = evidence['separate_diffusion_processes']['status'] == 'EXPLICIT_PROTOCOL'
    prepared = sensitivity.prepare(target, {
        'paper_protocol': sources['paper'] + '; ' + json.dumps(evidence, ensure_ascii=False),
        'bounds_reference': 'Richardson et al. (2014), Statistical Science 29(4), '
                            '596-618, section 2, equations 1-3; doi:10.1214/14-STS499',
    }, first_share='1/2', separated_networks=separated)
    certified = sensitivity.certify(prepared)
    means = {a: sum(Q(str(r['Adoption'])) for r in records if r['Topology'] == a) /
             len([r for r in records if r['Topology'] == a]) for a in (0, 1)}
    evaluations = [sensitivity.evaluate_sample(certified, target=target,
        m1=means[1], m0=means[0], delta=d, source_binding=original['binding'])
        for d in ('0', '1/20', '1/10', '3/20', '1/5', '1/2', '1')]
    if abs(float(Q(evaluations[0]['lower'])) - result['estimate']) > 1e-12:
        raise ValueError('ORIGINAL_ESTIMATOR_COMPARISON_FAILED')
    without_isolation = sensitivity.prepare(target, prepared['problem']['sources'],
                                           separated_networks=None)
    summary = dict(state='CONDITIONAL_COMPARISON_COMPLETED',
        target_sha256=certified['target_sha256'], input_binding=original['binding'],
        original_estimator_value=result['estimate'],
        original_protocol_plugin=evaluations[0],
        without_mean_comparability_plugin=evaluations[-1],
        without_network_separation=without_isolation,
        symbolic_certificate_replay=True,
        symbolic_domain={'m1':[0,1], 'm0':[0,1], 'delta':[0,1]},
        mean_parameters_are_unknown=True, finite_data_marked_as_population=False,
        scientific_approval=False, production_admission=False,
        public_review_state=certified['public_review']['state'],
        public_pipeline_executed=False, pfn_executed=False, project_llm_calls=0,
        positive_delta_justified_by_paper=False,
        new_network_spillover_method=False)
    for name, value in [('symbolic_package',certified), ('sample_comparisons',evaluations), ('summary',summary)]:
        (output/(name+'.json')).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 同一研究的条件对照（本地试点）', '',
        '数据：Centola 2010 Table S1，六组配对、12个网络汇总；目标及等权方式不变。', '',
        '**下面数值是界限端点的样本代入估计，不是总体已知界限，也不是置信区间。**', '',
        '| 均值可比性的偏差上限 δ | 样本代入的下端点（百分点） | 上端点（百分点） |',
        '|---|---:|---:|']
    for value in evaluations:
        lines.append(f"| {float(Q(value['parameters']['delta'])):g} | "
                     f"{100*float(Q(value['lower'])):.3f} | {100*float(Q(value['upper'])):.3f} |")
    lines += ['', 'δ=0：保留均值可比性，与原随机协议下的估计一致。',
        'δ=1：不再用均值可比性，只保留网络间隔离、一致性及结果在[0,1]内。',
        '中间的δ为假设对照参数，不是论文提供或数据估出的数值。',
        '若不保留网络之间的隔离条件：当前模型停止，不继续给出以上界限。',
        '符号证书已独立重放；现实条件没有获得外部科学批准。默认审核入口仍要求审核。',
        '未调用PFN、未改网页、未调用LLM、未上传GitHub。']
    (output/'RESULT_ZH.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.supplement, args.output), ensure_ascii=False, indent=2))
