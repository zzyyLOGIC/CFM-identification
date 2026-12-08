"""Source-reviewed route binding for optional parameter-value calculations."""
from copy import deepcopy
from cfm_id_llm.compact_study import digest
from . import adjusted_mean_condition_variants as variants
from . import numeric_probability_bounds as numeric


def _projected(case, report, variant=None):
    variants.describe(case, report)  # Replays source, target and scientific scope.
    if variant is not None:
        if not variants.replay(case, report, variant) or not variant['independent_replay']:
            raise ValueError('所选条件版本未通过核验，不能代入数值。')
        return deepcopy(variant['comparison_certificate'])
    c = report['proof']['certificate']
    return dict(problem=deepcopy(c['problem']), certificate=deepcopy(c['bounds_certificate']),
                projection=deepcopy(c['projection']))


def describe(case, report):
    return numeric.describe(_projected(case, report))


def calculate(case, report, variant, values):
    projected = _projected(case, report, variant)
    proof = numeric.calculate(projected, values)
    return dict(version='condition-parameter-values/1', state=proof['result']['status'],
        result=proof['result'], original_evaluation=proof['original_evaluation'],
        parameters=numeric.describe(projected)['parameters'], parameter_values=proof['parameter_values'],
        tightened=proof['tightened'], optimization=proof['optimization'], reason=proof['reason'],
        bound_scope=proof['bound_scope'], value_basis=proof['value_basis'],
        original_report_sha256=digest(report), selected_variant_sha256=digest(variant),
        independent_replay=numeric.replay(projected, proof), numeric_proof=proof,
        scientific_approval=False, estimation_handoff_allowed=False,
        sharp_for_original_model=False, parameter_values_source_verified=False,
        original_analysis_unchanged=True)
