"""Reproducible local condition comparison and Lean accept/reject experiment.

All cases are synthetic, independent of the real-study data audit. No downloads,
LLM requests, source edits, or scientific approval of actual studies.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import time
from cfm_id.finite_mean_joint_solver import solve
from cfm_id_bridge.scientific_binding import sha
from .joint_pilot_example import variants, synthetic_review
from .joint_condition_comparison import compare
from .lean_joint_export import render


def cases():
    v=variants()
    for name,p in v.items():yield name,p,solve(p),True
    p=v['bounded_gap'].model_copy(update={'target_offset':'2/7'})
    base=solve(p)
    yield 'offset',p,base,True
    for kind in ('endpoint','primal','dual','negative_dual','target','constraint','offset'):
        c=deepcopy(base);q=p
        if kind=='endpoint':c['upper']='2'
        elif kind=='primal':c['upper_world']['a']='1'
        elif kind in ('dual','negative_dual'):
            k=next(iter(c['upper_dual']));c['upper_dual'][k]='0' if kind=='dual' else '-1'
        elif kind=='target':q=p.model_copy(update={'target':{'a':'2','b':'-1'}})
        elif kind=='offset':q=p.model_copy(update={'target_offset':'0'})
        else:q=p.model_copy(update={'constraints':[*p.constraints[:-1],p.constraints[-1].model_copy(update={'rhs':'0'})]})
        c['problem_sha256']=sha(q)
        c['certificate_sha256']=sha({k:x for k,x in c.items() if k!='certificate_sha256'})
        yield 'tampered_'+kind,q,c,False
    p=v['incompatible'];c=solve(p);c['farkas']={k:'0' for k in c['farkas']}
    c['certificate_sha256']=sha({k:x for k,x in c.items() if k!='certificate_sha256'})
    yield 'tampered_farkas',p,c,False


def run(output, *, lake, lean_project):
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    v=variants()
    comparisons=[]
    for a,b in [('baseline','order'),('order','bounded_gap'),('bounded_gap','point'),('order','incompatible')]:
        comparisons.append(dict(before_name=a,after_name=b,result=compare(v[a],v[b],
            before_review=synthetic_review(v[a]),after_review=synthetic_review(v[b]))))
    (out/'condition_comparisons.json').write_text(json.dumps(comparisons,indent=2),encoding='utf-8')
    records=[]
    for name,p,c,expected in cases():
        source=render(p,c);path=out/(name+'.lean');path.write_text(source,encoding='utf-8')
        (out/(name+'.json')).write_text(json.dumps(dict(problem=p.model_dump(),certificate=c),indent=2),encoding='utf-8')
        start=time.monotonic()
        try:
            proc=subprocess.run([str(lake),'env','lean',str(path)],cwd=lean_project,capture_output=True,
                text=True,encoding='utf-8',errors='replace',timeout=90)
            log=proc.stdout+proc.stderr
            # A tool/configuration error is not a successful rejection test.
            infrastructure_error=any(s in log for s in ('unknown module','failed to open','could not resolve','not found'))
            accepted=proc.returncode==0 and 'sorryAx' not in log
            negative_proof_failure=not infrastructure_error and 'error: Tactic `decide`' in log
            case_passed=accepted if expected else (proc.returncode!=0 and negative_proof_failure)
        except (OSError,subprocess.TimeoutExpired) as e:
            log=str(e);accepted=False;case_passed=False
        (out/(name+'.log')).write_text(log,encoding='utf-8')
        row=dict(case=name,expected_accepted=expected,accepted=accepted,case_passed=case_passed,
            lean_source_sha256=hashlib.sha256(source.encode()).hexdigest(),seconds=round(time.monotonic()-start,3))
        records.append(row);print(json.dumps(row),flush=True)
    summary=dict(cases=records,all_passed=all(r['case_passed'] for r in records),project_llm_calls=0,
        scientific_approval=False,real_studies_solved=False)
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--lake',type=Path,required=True)
    parser.add_argument('--lean-project',type=Path,required=True)
    args=parser.parse_args()
    result=run(args.output,lake=args.lake.resolve(),lean_project=args.lean_project.resolve())
    raise SystemExit(0 if result['all_passed'] else 1)
