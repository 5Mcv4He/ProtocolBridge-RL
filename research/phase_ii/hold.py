"""Audit signed I/O timing boundaries and derive matched failed starts from public trajectories."""
import json
from dataclasses import asdict
from itertools import product
import re
from .audit import fingerprint,require
from .report import ck,load,STUDY
from .intervention import arm,api

TASK='two_channel_io_budget_v1'
PARENTS=('deepseek-54be526a6d3f48094660-01','qwen-54be526a6d3f48094660-01')
GOAL='\n\nRepair this previously rejected file. Submit all four port pairs.\n'
NOTE=('\nWhen checking an output hold bound, draw the receiving edge, first possible '
      'device pin transition and first possible arrival at the receiver. '
      'Check whether moving the device pin transition later helps or hurts. '
      'Distinguish the earliest permissible pin time from its signed delay constraint.\n')


def boundary(spec):
    """Enumerate arrivals at both external corners, solve for limiting legal pin transitions."""
    result={}
    for name,c1,c2,w1,w2 in re.findall(r'\| ([ab]) \| (\d+) to (\d+) \| (\d+) to (\d+) \|',spec):
        arrivals=[int(q)+int(w) for q,w in product((c1,c2),(w1,w2))]
        result[name]=[min(arrivals),max(arrivals)]
    for name,low,high,hold,setup in re.findall(
            r'\| ([yz]) \| (\d+) to (\d+) \| (\d+) \| (\d+) \|',spec):
        # Absolute time measured from launch in ps. Output min = -earliest legal pin time.
        wire=int(low),int(high)
        answers=set()
        for period in (8000,10000,12000):
            earliest=next(t for t in range(-3000,3001) if all(t+w>=int(hold) for w in wire))
            latest=next(t for t in range(period+3000,period-3001,-1)
                        if all(t+w+int(setup)<=period for w in wire))
            answers.add((-earliest,period-latest))
        require(len(answers)==1,'Period dependence')
        result[name]=list(answers.pop())
    require(set(result)==set('abyz'),'Unknown pin table')
    return result


def parse(spec,text,patch):
    require(text.isascii() and 0<len(text)<=512,'Bad encoding')
    def unique(pairs):
        require(len(dict(pairs))==len(pairs),'Duplicate key')
        return dict(pairs)
    obj=json.loads(text,object_pairs_hook=unique)
    require(type(obj)==dict,'Not an object')
    if patch:
        base=json.loads(spec.split('```json')[1].split('```')[0])
        for k,v in obj.items():
            require(re.fullmatch(r'[abyz][.](min|max)',k) and type(v)==int and v,'Invalid delta')
            base[k[0]][int(k.endswith('max'))]+=v
        obj=base
    require(set(obj)==set('abyz') and all(type(pair)==list and len(pair)==2 and
            all(type(x)==int for x in pair) and -3000<=pair[0]<=pair[1]<=3000
            for pair in obj.values()),'Bad port values')
    return obj


def mismatches(expected,actual):
    return [p+'.'+field for p in 'abyz' for i,field in enumerate(('min','max'))
            if expected[p][i]!=actual[p][i]]


def observations():
    for row in load()[0]:
        if row['family']!='timing' or not row['submitted']:
            continue
        rec=ck.read(STUDY/'training'/(row['trial']+'.json'))
        spec=rec['initial']['spec.md']
        target=boundary(spec)
        text=rec['submission']
        require(fingerprint(text)==row['source'],'Different artifact')
        try:
            values=parse(spec,text,row['file']=='patch.json')
        except ValueError:
            bad=None
            require(row['category']=='invalid_submission' and row['reward'] is None,
                    'Potential format discrepancy')
        else:
            bad=mismatches(target,values)
            require(row['reward']==int(not bad),'Review functional disagreement')
        yield dict(trial=row['trial'],task=row['task'],source=row['source'],miss=bad)


def inventory():
    rows={r['trial']:r for r in load()[0]}
    obs={r['trial']:r for r in observations()}
    for key in PARENTS:
        r=rows[key]
        data=ck.read(STUDY/'training'/(key+'.json'))
        require(r['task']==TASK and r['reviewed'] and not r['review_condition'] and
                r['reward']==0 and obs[key]['miss']==['y.min','z.min'],'Not isolated')
        for hint in (False,True):
            text=data['initial']['spec.md']+GOAL+(NOTE if hint else '')
            identity=dict(task=TASK,parent=r['condition'],parent_trial=key,file=r['file'],
                          initial=r['source'],spec=fingerprint(text),hint=hint)
            files={'spec.md':text,r['file']:data['submission']}
            yield dict(identity,condition=api.digest(identity)),files


def slots():
    records=list(inventory())
    order=(0,3,1,2,2,1,3,0)
    return [dict(task=TASK,condition=records[k][0]['condition'],arm='A',trial=f'hold-{i:02d}',
                 limits=asdict(arm(4,'A')),hint=bool(k%2),origin=PARENTS[k//2],repeat=i//4)
            for i,k in enumerate(order)]


if __name__=='__main__':
    print(json.dumps(list(observations()),indent=2))
