"""Export an existing finite-mean certificate for independent Lean kernel checking.

This adapter does not solve, approve, or alter a study. Its serialization and the
causal-to-LP reduction remain outside the Lean theorem. See lean_pilot/README.md.
"""
import argparse
import json
import hashlib
from fractions import Fraction as Q
from pathlib import Path
from cfm_id.finite_mean_joint_contract import validate
from cfm_id_bridge.scientific_binding import sha


def _rat(value):
    q = Q(value)
    return f'({q.numerator} / {q.denominator} : Rat)'


def _vec(values):
    return '#v[' + ', '.join(values) + ']'


def _rows(p):
    """Rebuild from original declarations; do not import solver-generated LP rows."""
    rows = []
    for c in p.coordinates:
        lo, hi = Q(c.lower), Q(c.upper)
        if p.outcome_domain == 'BINARY':
            lo, hi = max(lo, Q(0)), min(hi, Q(1))
        rows += [('lower:'+c.id, {c.id: Q(-1)}, -lo), ('upper:'+c.id, {c.id: Q(1)}, hi)]
        if c.known is not None:
            rows += [('known+:'+c.id, {c.id: Q(1)}, Q(c.known)),
                     ('known-:'+c.id, {c.id: Q(-1)}, -Q(c.known))]
    for c in p.constraints:
        if c.adoption != 'ADOPTED':
            continue
        a = {k: Q(v) for k, v in c.coefficients.items()}
        if c.relation in ('LE', 'EQ'):
            rows.append(('constraint+:'+c.id, a, Q(c.rhs)))
        if c.relation in ('GE', 'EQ'):
            rows.append(('constraint-:'+c.id, {k:-v for k,v in a.items()}, -Q(c.rhs)))
    return rows


def render(problem, certificate):
    p = validate(problem)
    if certificate.get('problem_sha256') != sha(p):
        raise ValueError('CERTIFICATE_IS_FOR_ANOTHER_PROBLEM')
    if certificate.get('certificate_sha256') != sha({k:v for k,v in certificate.items() if k!='certificate_sha256'}):
        raise ValueError('CERTIFICATE_HASH_MISMATCH')
    if certificate.get('version') != p.version or certificate.get('model') != p.model:
        raise ValueError('CERTIFICATE_TYPE_MISMATCH')
    if any(certificate.get(k) is not False for k in ('scientific_approval','production_admission','estimation_handoff_allowed')):
        raise ValueError('UNEXPECTED_APPROVAL_CLAIM')
    ids = [c.id for c in p.coordinates]
    rows = _rows(p)
    n, m = len(ids), len(rows)
    sparse = ', '.join(f'Problem.entry {i} {j} {_rat(a[k])}' for i,(_,a,_) in enumerate(rows)
                       for j,k in enumerate(ids) if a.get(k))
    text = [
        'import LPVerify', 'open LP LP.Verify',
        'set_option maxRecDepth 10000', 'set_option maxHeartbeats 4000000',
        '-- Original problem SHA256: '+sha(p),
        '-- Original certificate SHA256: '+certificate['certificate_sha256'],
        f'def model : Problem {m} {n} :=',
        '  { c := '+_vec(_rat(p.target.get(k,'0')) for k in ids),
        '    objOffset := '+_rat(p.target_offset),
        '    a := #['+sparse+']',
        '    rowBounds := '+_vec('(none, some '+_rat(b)+')' for _,_,b in rows),
        '    colBounds := '+_vec('(none, none)' for _ in ids)+' }']
    def dual(name, weights):
        if type(weights) is not dict or not set(weights) <= {k for k,_,_ in rows}:
            raise ValueError('UNKNOWN_DUAL_ROW')
        return [f'def {name} : DualBundle {m} {n} :=',
                '  { rowLower := '+_vec('0' for _ in rows),
                '    rowUpper := '+_vec(_rat(weights.get(k,'0')) for k,_,_ in rows),
                '    colLower := '+_vec('0' for _ in ids),
                '    colUpper := '+_vec('0' for _ in ids)+' }']
    if certificate['status'] == 'INCOMPATIBLE':
        text += dual('farkas', certificate['farkas'])
        text += ['theorem infeasible : IsInfeasible model :=',
                 '  checkInfeasible_sound (d := farkas) (by decide +kernel)', '#print axioms infeasible']
    else:
        if certificate['status'] not in ('POINT','PARTIAL') or certificate.get('sharp') is not True:
            raise ValueError('UNSUPPORTED_CERTIFICATE_STATUS')
        lo,hi=Q(certificate['lower']),Q(certificate['upper'])
        if lo>hi or certificate['status']!=('POINT' if lo==hi else 'PARTIAL'):
            raise ValueError('ENDPOINT_STATUS_MISMATCH')
        for side, sense in (('lower','minimize'),('upper','maximize')):
            world = certificate[side+'_world']
            if set(world) != set(ids):
                raise ValueError('EXACT_WORLD_COORDINATES_REQUIRED')
            text += [f'def {side}World : Vector Rat {n} := '+_vec(_rat(world[k]) for k in ids)]
            text += dual(side+'Dual',certificate[side+'_dual'])
            text += [f'theorem {side}Optimal : IsOptimal model .{sense} {side}World.toArray :=',
                     f'  (checkOptimal_sound (p := canonicalize .{sense} model)',
                     f'    (x := {side}World) (d := {side}Dual) (by decide +kernel)).2',
                     f'theorem {side}Value : primalObj model {side}World.toArray = {_rat(certificate[side])} := by decide +kernel',
                     f'#print axioms {side}Optimal', f'#print axioms {side}Value']
    return '\n'.join(text)+'\n'


def export(problem, certificate, destination):
    p=validate(problem)
    dest=Path(destination)
    source=render(p,certificate)
    dest.mkdir(parents=True, exist_ok=False)
    (dest/'Certificate.lean').write_text(source,encoding='utf-8')
    (dest/'problem.json').write_text(json.dumps(p.model_dump(),ensure_ascii=False,indent=2),encoding='utf-8')
    (dest/'certificate.json').write_text(json.dumps(certificate,ensure_ascii=False,indent=2),encoding='utf-8')
    (dest/'binding.json').write_text(json.dumps(dict(problem_sha256=sha(p),
        certificate_sha256=certificate['certificate_sha256'],
        lean_source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        theorem_scope='EXPORTED_FINITE_RATIONAL_LINEAR_PROGRAM',
        causal_reduction_formalized=False,scientific_approval=False,
        lean_executed=False),indent=2),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('problem',type=Path);parser.add_argument('certificate',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    export(json.loads(args.problem.read_text(encoding='utf-8')),
           json.loads(args.certificate.read_text(encoding='utf-8')),args.output)
