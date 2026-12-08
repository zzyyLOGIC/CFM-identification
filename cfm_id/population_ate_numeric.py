"""Substitute exact population probabilities into an already verified program.

The interval expression is obtained from Core, not a second Manski formula.
No eval, sample estimation, imputation, normalization or new ID rule is used.
"""
import ast
import operator
import re
from fractions import Fraction as F


def table(s):
    claim=s.get('population_table');data=(claim or {}).get('value')
    if data is None:return None
    info=s['information']['value']
    if info['kind']!='POPULATION_JOINT' or info['matches_target'] is not True or data['complete'] is not True:
        raise ValueError('EXACT_JOINT_POPULATION_SCOPE_REQUIRED')
    if s['outcome_domain']['value']['kind']!='binary':raise ValueError('NUMERIC_ATE_NONBINARY_TABLE_NOT_CONNECTED')
    cells={}
    for r in data['cells']:
        k=(r['treatment'],r['outcome']);p=F(r['probability'])
        if k in cells or not 0<=p<=1:raise ValueError('POPULATION_CELL_DUPLICATE_OR_INVALID')
        cells[k]=p
    if set(cells)!={(0,0),(0,1),(1,0),(1,1)} or sum(cells.values())!=1:
        raise ValueError('COMPLETE_NORMALIZED_POPULATION_JOINT_REQUIRED')
    domain=s['outcome_domain']['value']
    for (t,y),p in cells.items():
        if p and ((domain['lower'] is not None and y<F(str(domain['lower']))) or
                  (domain['upper'] is not None and y>F(str(domain['upper']))) or
                  (domain['values'] is not None and y not in domain['values'])):
            raise ValueError('POPULATION_CELL_OUTSIDE_OUTCOME_DOMAIN')
    if s['design']['value']['kind']=='RANDOMIZED' and s['design']['value']['probability'] is not None:
        if cells[(1,0)]+cells[(1,1)]!=F(s['design']['value']['probability']):
            raise ValueError('POPULATION_TABLE_DIFFERS_FROM_ASSIGNMENT_PROBABILITY')
    return cells


def substitute(result,s):
    cells=table(s)
    if cells is None:return None
    from pfn_pipeline._internal.identification.schemas import DifferenceFunctional,ManskiBinaryATEBoundsProgram
    if result.verification_status!='VERIFIED':raise ValueError('NUMERIC_PROGRAM_NOT_VERIFIED')
    p=result.identified_functional or result.bound_program
    if isinstance(p,DifferenceFunctional):
        def mean(term):
            if (term.treatment,term.outcome)!=('T','Y'):raise ValueError('NUMERIC_PROGRAM_SCOPE_CHANGED')
            t=term.treatment_value;mass=cells[(t,0)]+cells[(t,1)]
            if mass<=0:raise ValueError('NUMERIC_ZERO_CONDITIONING_EVENT')
            return cells[(t,1)]/mass
        value=mean(p.left)-mean(p.right)
        if s['target']['value']['direction']=='0-1':value=-value
        return str(value)
    if not isinstance(p,ManskiBinaryATEBoundsProgram) or (p.treatment,p.outcome)!=('T','Y'):
        raise ValueError('NUMERIC_ATE_PROGRAM_NOT_CONNECTED')
    expressions=p.to_text()[1:-1].split(', ')
    if len(expressions)!=2:raise ValueError('NATIVE_INTERVAL_FORMAT_CHANGED')
    def endpoint(expression):
        atoms={}
        def replace(match):
            y,t=map(int,match.groups());name='p'+str(len(atoms));atoms[name]=cells[(t,y)];return name
        expression=re.sub(r'P\(Y=([01]),T=([01])\)',replace,expression)
        def visit(n):
            if isinstance(n,ast.Name) and n.id in atoms:return atoms[n.id]
            if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
                v=visit(n.operand);return -v if isinstance(n.op,ast.USub) else v
            if isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Add,ast.Sub)):
                return (operator.add if isinstance(n.op,ast.Add) else operator.sub)(visit(n.left),visit(n.right))
            raise ValueError('NATIVE_INTERVAL_EXPRESSION_NOT_SUPPORTED')
        return visit(ast.parse(expression,mode='eval').body)
    low,high=map(endpoint,expressions)
    if s['target']['value']['direction']=='0-1':low,high=-high,-low
    return [str(low),str(high)]
