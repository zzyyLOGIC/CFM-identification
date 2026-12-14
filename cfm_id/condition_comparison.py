"""Optional conditional calculations from a retained, already verified result.

The host must obtain baseline records from its own stored run, not accept a new
certificate/problem supplied by the browser. Comparisons never modify the run,
inherit empirical approval, or authorize estimation/Policy.
"""
from copy import deepcopy

from .condition_comparison_adapter import ConditionComparisonAdapter
from .condition_comparison_adapter import digest as _digest
from .condition_catalog import finite_catalog, route_catalog
from .randomized_policy_bounds import VERSION as FULL_ASSIGNMENT_PROJECTION


def _fixed_policy_bounds(entry):
    # This projection only contains known plan means, assignment support
    # and outcome definitions. None is an editable local exposure constraint.
    return ((entry or {}).get('projection') or {}).get('version') == FULL_ASSIGNMENT_PROJECTION


def _routes(result):
    if not isinstance(result, dict) or result.get('independent_replay') is not True:
        return {}
    report = result.get('direct_verification') or result
    e = report.get('joint_entry') or {}
    if _fixed_policy_bounds(e):
        return {}  # Even if both bounds coincide, this is not a native point-policy proof.
    if e.get('operation')=='NETWORK_OBSERVATIONAL_EFFECTS' and e.get('state')!='POINT' and ((report.get('proof') or {}).get('certificate') or {}).get('kind') not in ('ADJUSTED_LOCAL_OUTER_BOUNDS','ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'):
        return {}
    _,states=ConditionComparisonAdapter.ROUTES.get(e.get('operation'),(None,()))
    if (e.get('state') not in states or not e.get('completed')
            or result.get('state') not in (None,*states)):
        return {}
    return {_digest(dict(route_report=report)): report}


def _entries(result):
    if not isinstance(result, dict) or result.get('independent_replay') is not True:
        return {}
    if result.get('state') not in ('POINT', 'PARTIAL', 'BUNDLE_COMPLETE'):
        return {}
    entries = []
    direct = result.get('direct_verification') or {}
    joint = direct.get('joint_entry') or {}
    if joint.get('completed') and (joint.get('native_result') or {}).get('independent_replay') is True:
        entries.append((joint.get('problem'), joint['native_result'].get('certificate'), joint))
    for answer in result.get('answers', []):
        if answer.get('independent_replay') is True:
            entries.append(((answer.get('native_evidence') or {}).get('problem'), answer.get('certificate'), None))
    # Public finite-mean native outcome (also useful to callers with their own UI).
    if isinstance(result.get('problem'), dict):
        entries.append((result['problem'], result.get('certificate'), None))
    found = {}
    for problem, cert, source_entry in entries:
        if _fixed_policy_bounds(source_entry):
            continue
        # This wrapper certifies an outer set for the retained causal model.
        # The ordinary finite-model comparison must not unwrap it and silently
        # promote the projected LP's sharpness to the original research model.
        if isinstance(cert,dict) and cert.get('kind') in ('NETWORK_MEAN_OUTER_BOUND','RESPONSIVE_POLICY_OUTER_BOUND'):
            continue
        if (isinstance(problem, dict) and isinstance(cert, dict)
                and problem.get('version') in ('mean-order-d2-e1-1', 'finite-mean-joint-1')):
            key = _digest(dict(problem=problem, certificate=cert))
            found.setdefault(key, (problem, cert, source_entry))
    return found


class ConditionComparison:
    def __init__(self, *, locations=None):
        self.adapter = ConditionComparisonAdapter(locations=locations)

    def _binding(self, result, context):
        return _digest(dict(version='condition-comparison/4', result=result, context=context,
                            backend=self.adapter.fingerprint))

    def prepare(self, result, *, context):
        targets = []
        for key, (problem, cert, source_entry) in _entries(result).items():
            view = self.adapter.describe(problem, cert, source_entry)
            targets.append(dict(id=key, target=view['target'], options=view['options'],
                                fixed_information=view['fixed_information'],
                                condition_catalog=finite_catalog(view),
                                state=view['state'], interval=view['interval']))
        for key, report in _routes(result).items():
            view = self.adapter.describe_route(context['problem'], report)
            if view['options']:
                targets.append(dict(id=key, target=view['target'], options=view['options'],
                    fixed_information=view['fixed_information'], condition_catalog=route_catalog(view),
                    state=view['state'], interval=view['interval'], formula=view['formula'],
                    formula_latex=view['formula_latex'], formula_view=view.get('formula_view'),parameters=view['parameters'],
                    parameter_conditions=view.get('parameter_conditions',[]),
                    numeric_values=self.adapter.describe_numeric_route(context['problem'], report)))
        return dict(version='condition-comparison/4', available=bool(targets),
            binding_digest=self._binding(result, context), targets=targets,
            message=None if targets else '这项结果暂不支持条件对照。原分析仍然保留。')

    def compare(self, result, *, context, binding_digest, target_id, changes, confirmed):
        if confirmed is not True:
            raise ValueError('请明确提交本次对照条件。')
        if binding_digest != self._binding(result, context):
            raise ValueError('原分析或程序版本已变化，请重新打开条件对照。')
        entry = _entries(result).get(target_id)
        route = _routes(result).get(target_id)
        if entry is None and route is None:
            raise ValueError('没有找到当前结果中可对照的目标。')
        before = _digest(result)
        if route is not None:
            report = self.adapter.compare_route(deepcopy(context['problem']), deepcopy(route), deepcopy(changes))
        else:
            report = self.adapter.compare(deepcopy(entry[0]), deepcopy(entry[1]), deepcopy(changes), deepcopy(entry[2]))
        if _digest(result) != before:
            raise ValueError('原分析发生变化，已停止对照。')
        return dict(report, binding_digest=binding_digest, target_id=target_id,
                    original_result_sha256=before, original_context_sha256=_digest(context))

    def calculate_values(self, result, *, context, binding_digest, target_id,
                         values, value_basis, variant=None):
        """The host supplies its stored version, never a browser certificate."""
        if value_basis != 'CONDITIONAL_PARAMETER_VALUES':
            raise ValueError('此处只代入总体均值参数试算，不接受样本均值或估计结果替代总体信息。')
        if binding_digest != self._binding(result, context):
            raise ValueError('原分析或程序版本已变化，请重新打开条件对照。')
        route = _routes(result).get(target_id)
        if route is None:
            raise ValueError('当前目标尚未接入共同概率的数值求界。')
        before = _digest(dict(result=result, context=context, variant=variant))
        native_variant = deepcopy(variant)
        if variant is not None:
            expected = dict(binding_digest=binding_digest, target_id=target_id,
                original_result_sha256=_digest(result), original_context_sha256=_digest(context))
            if any(native_variant.pop(k, None) != v for k, v in expected.items()):
                raise ValueError('所选条件版本与原分析不一致。')
        report = self.adapter.calculate_numeric_route(deepcopy(context['problem']), deepcopy(route),
                                                      native_variant, deepcopy(values))
        if _digest(dict(result=result, context=context, variant=variant)) != before:
            raise ValueError('原分析或条件版本发生变化，已停止计算。')
        return dict(report, binding_digest=binding_digest, target_id=target_id,
                    original_result_sha256=_digest(result), original_context_sha256=_digest(context))
