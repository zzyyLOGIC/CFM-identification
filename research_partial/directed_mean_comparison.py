"""Same directed-event target, explicit aggregate-mean bridge sensitivity.

This is an outer relaxation of a network model, NOT sharp network bounds or an
automatic consequence of declining randomization. No latent Y_i(exposure) model
is substituted for the original full-assignment response. All sample plug-ins
remain estimates, not known population parameters or confidence intervals.
"""
from copy import deepcopy
from fractions import Fraction as F
import math

from cfm_id import symbolic_mean_joint as lp
from cfm_id.symbolic_mean_contract import validate
from cfm_id.directed_event_contract import validate as validate_directed, fingerprint
from cfm_id.directed_event_binding import digest
from cfm_id.directed_event_verify import replay as replay_directed
from cfm_id.directed_event_exchange import execute_local
from .mean_restriction_edits import compile_deviation

VERSION = 'directed-mean-bridge-comparison/1'
INTERPRETATION = 'OUTER_BOUNDS_UNDER_EXPLICIT_AGGREGATE_MEAN_BRIDGE_SCENARIO'


def affine(constant='0', **coefficients):
    return dict(constant=constant, coefficients=coefficients)


def model(problem, target_id, domain):
    p = validate_directed(problem)
    if set(domain) != {'lower', 'upper', 'source'} or len(domain['source'].strip()) < 12:
        raise ValueError('EXPLICIT_COUNTERFACTUAL_OUTCOME_RANGE_SOURCE_REQUIRED')
    lo, hi = F(domain['lower']), F(domain['upper'])
    if lo >= hi:
        raise ValueError('NONEMPTY_OUTCOME_RANGE_REQUIRED')
    targets = [t for t in p.study['targets'] if t['id'] == target_id]
    if len(targets) != 1:
        raise ValueError('EXACT_ORIGINAL_TARGET_REQUIRED')
    target = targets[0]
    binding = digest(dict(problem_sha256=fingerprint(p), target=target, outcome_range=domain))
    scenario = (
        'Hypothetical aggregate mean bridge error, NOT attributed to the paper. '
        'Keep the original full-assignment response target, actual source design Q, '
        'directed event, evaluation roster and equal-person weights. '
        'u1,u0 are the original design-averaged potential outcome means; '
        'r1,r0 are unknown population means of the corresponding recorded event means. '
        'Instead of imposing the exact bridge, impose |u1-r1|<=delta and '
        '|u0-r0|<=delta. delta=0 restores that mean equality only; it does not '
        'establish randomization, accurate measurement or exposure sufficiency. '
        'This abstracts away possible cross-coordinate constraints induced by a '
        'full network schedule, hence gives conservative outer bounds only. '
        'It does not derive partial identification merely from an unresolved review. '
        'No no-interference or school independence assumption is added. '
        'Sample HT means are never known population means. Binding: ' + binding)
    constraints = []
    for unknown, observed in (('u1', 'r1'), ('u0', 'r0')):
        compiled = compile_deviation([dict(coefficients={unknown:'1'},relation='EQ',rhs=affine(**{observed:'1'}))],
            affine(delta='1'), le_only=True, parameter_domains={'delta':['0',str(hi-lo)]})
        for side, row in zip(('_upper','_lower'), compiled['generated_rows']):
            constraints.append(dict(id=unknown+side, **row, adoption='ADOPTED', source_ids=['scenario']))
    value = dict(version=lp.VERSION, model=lp.MODEL, outcome_domain='REAL',
        context='Directed original target outer relaxation; binding='+binding,
        target_description='Same equal-person event contrast; '+binding,
        target={'u1':'1','u0':'-1'}, target_offset=affine(),
        parameters=[dict(id=k,description=label,lower=lower,upper=upper,source_ids=['scenario'])
            for k,label,lower,upper in (
                ('r1','Unknown population recorded first-event mean',str(lo),str(hi)),
                ('r0','Unknown population recorded second-event mean',str(lo),str(hi)),
                ('delta','Hypothetical absolute aggregate mean bridge deviation','0',str(hi-lo)))],
        coordinates=[dict(id=k,description='Original design-averaged potential mean '+k,
            lower=affine(str(lo)),upper=affine(str(hi)),known=None,source_ids=['range','scenario'])
            for k in ('u1','u0')], constraints=constraints,
        sources={'scenario':scenario,'range':domain['source']}, information='POPULATION_MEANS',
        model_complete=True,unresolved=[],additional_restrictions=[])
    return validate(value).model_dump(mode='json')


def prepare(problem, certificate, domain):
    replay_directed(certificate, problem)
    models = {t['id']:model(problem,t['id'],domain) for t in problem.study['targets']}
    certified = {}
    for name, value in models.items():
        proof = lp.solve(value)
        if not lp.replay(proof,value):
            raise ValueError('OUTER_BOUND_CERTIFICATE_INVALID')
        certified[name] = dict(problem=value,certificate=proof,
                              public_review_state=lp.submit(value,None)['state'])
    result = dict(version=VERSION, original_problem_sha256=fingerprint(problem),
        original_certificate_sha256=certificate['binding'], outcome_range=deepcopy(domain),
        targets=deepcopy(problem.study['targets']), models=certified,
        sharp_for_full_network=False, paper_reports_this_sensitivity=False,
        scientific_approval=False, public_estimation_handoff=False,
        interpretation=INTERPRETATION)
    result['binding'] = digest(result)
    return result


def verify(package, problem, certificate, expected_domain):
    if (package['binding'] != digest({k:v for k,v in package.items() if k != 'binding'})
            or package['original_problem_sha256'] != fingerprint(problem)
            or package['original_certificate_sha256'] != certificate['binding']
            or package['outcome_range'] != expected_domain
            or package['targets'] != problem.study['targets']
            or package['version'] != VERSION
            or package['interpretation'] != INTERPRETATION
            or package['sharp_for_full_network'] is not False
            or package['scientific_approval'] is not False
            or package['paper_reports_this_sensitivity'] is not False
            or package['public_estimation_handoff'] is not False):
        raise ValueError('SOURCE_TARGET_OR_CLAIM_CHANGED')
    replay_directed(certificate,problem)
    if set(package['models']) != {t['id'] for t in problem.study['targets']}:
        raise ValueError('TARGET_COVERAGE_CHANGED')
    for name, part in package['models'].items():
        expected = model(problem,name,expected_domain)
        if part['problem'] != expected or part['public_review_state'] != 'REVIEW_REQUIRED':
            raise ValueError('MEAN_SCENARIO_TRANSLATION_CHANGED')
        if not lp.replay(part['certificate'],expected):
            raise ValueError('OUTER_BOUND_CERTIFICATE_INVALID')
    return True


def sample_means(problem, certificate, records, expected_records_sha256):
    baseline = execute_local(certificate,problem,records,expected_records_sha256=expected_records_sha256)
    support = certificate['support_and_composition']['joint_support']
    means = {}
    for target in problem.study['targets']:
        members = target['members']; axis = 0 if target['kind'] == 'OWN_INVITATION' else 1
        totals = {0:F(0),1:F(0)}
        for node in members:
            observed = records[node]['invited'] if axis == 0 else int(any(
                records[r]['invited'] for r in problem.study['references'][node]))
            probability = sum((F(p) for cell,p in support[node].items()
                if int(cell.split(':')[axis]) == observed),F(0))
            totals[observed] += F(str(records[node]['outcome'])) / probability / len(members)
        native = baseline['numerical_receipt']['estimates'][target['id']]['ht']
        if not math.isclose(float(totals[1]-totals[0]),native,rel_tol=1e-12,abs_tol=1e-12):
            raise ValueError('ORIGINAL_HT_TARGET_CHANGED')
        means[target['id']] = dict(r1=str(totals[1]),r0=str(totals[0]),
            ht=native,population=len(members))
    return means, baseline


def evaluate_samples(package, problem, certificate, records, *, expected_records_sha256,
                     expected_domain, deltas):
    verify(package,problem,certificate,expected_domain)
    means, baseline = sample_means(problem,certificate,records,expected_records_sha256)
    lo, hi = F(expected_domain['lower']), F(expected_domain['upper'])
    if any(not lo <= F(x[k]) <= hi for x in means.values() for k in ('r1','r0')):
        # HT can leave a bounded outcome's population domain in finite samples.
        # Never clip it or relabel Hájek to obtain a convenient plot.
        raise ValueError('HT_PLUGIN_OUTSIDE_POPULATION_DOMAIN_NO_CLIPPING')
    rows = []
    for d in deltas:
        d = str(F(d))
        if not 0 <= F(d) <= hi-lo:
            raise ValueError('DELTA_OUTSIDE_DECLARED_DOMAIN')
        values = {}
        for name, m in means.items():
            part=package['models'][name]
            result=lp.evaluate(part['certificate'],part['problem'],dict(r1=m['r1'],r0=m['r0'],delta=d))
            if result['status'] == 'INCOMPATIBLE':
                raise ValueError('OUTER_MEAN_SCENARIO_INCOMPATIBLE')
            values[name] = dict(lower=result['lower'],upper=result['upper'])
        rows.append(dict(delta=d,estimates=values))
    return dict(state='SAMPLE_PLUGIN_OUTER_ENDPOINTS',records_sha256=expected_records_sha256,
        means=means,rows=rows, original_problem_sha256=fingerprint(problem),
        baseline_conditional_receipt=baseline, symbolic_certificates_verified=True,
        confidence_interval=False,population_endpoints_known=False,sharp_for_full_network=False,
        delta_estimated_from_data=False,paper_reports_this_sensitivity=False,
        scientific_approval=False, public_estimation_handoff=False)
