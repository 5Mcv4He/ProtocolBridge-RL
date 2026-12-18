"""Validate complete good-circuit and pin-fault results independently."""
import json
import re

from . import atpg_suite as a
from .atpg_suite import v,require,fingerprint,c,check
from .audio_wire import ROOT


def minimum(p):
    """Reachable coverage sets by length, independent of rare-fault branching."""
    values = set(c.masks(p).values())
    reached = {0}
    for n in range(1,len(p.sites)+1):
        reached = {x|y for x in reached for y in values}
        if c.full(p) in reached:
            return n
    raise ValueError('Unreachable fault')


def summary(text):
    def count(rule):
        found = re.findall(rule,text,re.M)
        require(len(found)==1,'Missing or repeated measurement')
        return int(found[0])
    require('Error:' not in text and 'No violations occurred during DRC process.' in text
            and 'End parsing STIL file lab.stil with 0 errors.' in text,'DRC or pattern error')
    n = count(r' End reading (\d+) patterns')
    require(n>0 and n==count(r'Fault simulation completed: #patterns=(\d+)')
            ==count(r' Simulation completed: #patterns=(\d+)')
            and count(r'#rejected_pats=(\d+)')==0,'Incomplete simulation')
    return dict(patterns=n,failed=count(r'#fail_pats=(\d+)'),mismatches=count(r'#failing_meas=(\d+)'),
                total=count(r'^ total faults +(\d+)'),detected=count(r'^ Detected +DT +(\d+)'))


def patterns(p,k):
    return (json.dumps([x+' '+p.read(x) for x in c.masks(p)])
            if k=='all' else check.encode(p,k))


def matrix():
    for p in a.inventory().values():
        require(minimum(p)==len(c.optimum(p)),'Wrong pattern limit')
        for k in ('good','omit','expected','long','reverse','all'):
            text = patterns(p,k)
            rows = check.parse(p,text)
            category,wrong,mask = check.evaluate(p,rows)
            require((category=='pass')==(k in ('good','reverse'))
                    and (mask==c.full(p))==(k!='omit')
                    and wrong==int(k=='expected'),'Control not effective')
            yield p,k,rows,dict(task=p.name,label=k,source=fingerprint(text),
                netlist=fingerprint(p.netlist()),artifact=fingerprint(check.stil.emit(p.pins,p.outputs,rows)),
                patterns=len(rows),detected=mask.bit_count(),total=len(p.sites),mismatches=wrong,failed=wrong)


def audit(record):
    require(record['evaluator']==check.identity(),'Changed netlist or evaluator')
    industrial = iter(record['industrial'])
    local = iter(record['open'])
    for p,k,rows,z in matrix():
        if k!='all':
            r = next(industrial)
            require(z.items()<=r.items() and r['exit']==0 and 0<r['seconds']<60
                    and re.fullmatch('[0-9a-f]{64}',r['log']),'Industrial coverage drift')
        for role in ('terminal','public','heldout'):
            r = next(local)
            tb,vec,n = check.bench(p,rows,role)
            require(r['task']==p.name and r['label']==k and r['role']==role and
                    r['source']==z['source'] and r['artifact']==z['artifact']
                    and r['bench']==fingerprint(tb) and r['inputs']==fingerprint(vec)
                    and r['implementation']==fingerprint(check.module(p))
                    and r['reward']==int(k in ('good','reverse')) and r['count']==n and
                    r['mask']==check.evaluate(p,rows)[2] and 0<r['seconds']<20,'Local mismatch')
    require(next(industrial,None) is None and next(local,None) is None,'Extra control')
    for r,slot in zip(record['sessions'],a.allocation(),strict=True):
        require(slot['condition']==r['condition'] and
                all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('trace','outcome')),'Session drift')
    return {k:dict(jobs=len(record[k]),seconds=round(sum(r['seconds'] for r in record[k]),3))
            for k in ('industrial','open')}


if __name__=='__main__':
    print(audit(v.read(ROOT/'atpg.json')))
