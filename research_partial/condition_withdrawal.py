"""A hypothetical adoption overlay; source text and all other fields are frozen."""
from copy import deepcopy


def withdraw(reading,options,changes):
    opts={o['id']:o for o in options};s=deepcopy(reading)
    if not isinstance(changes,list) or not 1<=len(changes)<=len(opts):
        raise ValueError('请选择已采用且可对照的条件。')
    seen=set();records=[]
    for change in changes:
        if (not isinstance(change,dict) or set(change)!={'id','adopted'} or change['id'] not in opts
                or change['id'] in seen or change['adopted'] is not False):
            raise ValueError('本入口仅允许撤去列出的条件，不允许改来源、范围或补新假设。')
        seen.add(change['id']);o=opts[change['id']]
        condition=next(c for c in s['conditions'] if c['code']==change['id'])
        if condition['status']!='ADOPTED':raise ValueError('该条件在原分析中未明确采用。')
        condition['status']='NOT_ADOPTED'
        records.append(dict(id=o['id'],label=o['label'],kind=o['kind'],scope=o.get('scope'),
            sources=deepcopy(o['sources']),source_status=o['source_status'],before={'adopted':True},after={'adopted':False}))
    restored=deepcopy(s)
    for c in restored['conditions']:
        if c['code'] in seen:c['status']='ADOPTED'
    if restored!=reading:raise ValueError('对照改变了所选条件以外的信息。')
    return s,records,seen
