"""Validate the evidence from fresh terminal pairs on legacy activity entries."""
from collections import Counter, defaultdict
from .coverage import ROOT, digest, read, require

PIN = '56c123d46b619b289fdeb3967a64c8605713e69c816c7eb91275a7b32910f81e'


def audit(x):
    m = x['observed']
    schema = m['schema']
    positive = m['reward']==1
    require(m['verification_complete'] and m['reward'] in (0,1)
            and positive==(m['category']=='pass') and x['seconds']>0 and
            all(len(t['sha'])==64 for t in x['logs']),'Not a functional verdict')
    logs = sorted(t['name'] for t in x['logs'])
    if schema in ('io-constraint-v1','io-patch-v1'):
        require(logs==['dc.log','pt.log'] and m['checks']==8 and m['pt_seconds']>0 and
                (positive or m['category']=='transaction_mismatch'),'Incomplete timing check')
        return
    require(logs==['compile.log','simulation.log'] and m['compile_exit']==m['simulation_exit']==0,
            'Compilation failure is not a detected fault')
    if schema=='diagnostic-grade-v1':
        # A long witness can distinguish every defect and still fail minimization.
        require(m['checked']>0 and m['distinct_signatures']>=1 and
                (m['detected']>0 if positive else m['category']=='insufficient_detection'),
                'Missing diagnostic activity')
    elif schema=='serial-property-v1':
        require(m['required_failures']>0 and m['actual_hits']>0 and
                positive==(m['actual_hits']==m['required_hits'] and not m['missed'] and
                           not m['false_alarms']),'Vacuous or misclassified assertion')
    elif schema=='readback-check-v1':
        require(m['corruptions'] and m['known_good_reads'] and m['unknown_reads'] and m['rewrites']
                and positive==(m['slot_errors']==m['missed']==m['false_alarms']==m['known_errors']==0)
                and (positive or m['slot_errors']>0),'Scoreboard alias not witnessed')
    elif schema=='uart-active-v1':
        require(m['pulse_violations_detected']==m['frames'] and m['pin_samples']==10*m['frames']
                and len(m['hits'])==4 and positive==(all(m['hits']) and m['joint']),
                'Missing frame or pulse observations')
    else:
        raise ValueError('Unsupported activity')


def controls():
    path = ROOT/'activity-controls.jsonl'
    require(digest(path)==PIN and digest(ROOT/'bindings.jsonl')==
            '4a8ec1a40fc7b08a8214daa911d3d2ff4c95436ad182c754c13c8a56e07755ce','Unrecognized evidence')
    roster = {x['condition']:x for x in read(ROOT/'bindings.jsonl') if x['scope']=='activity'}
    groups = defaultdict(list)
    for row in read(path):
        b = roster[row['condition']]
        require(b['bound'] and not b['paused'] and b['task']==row['task'] and b['version']==row['gate'],
                'Unbound control')
        audit(row)
        groups[row['condition']].append(row)
    require(len(roster)==71 and len(groups)==60,'Changed coverage')
    for g in groups.values():
        require([r['observed']['reward'] for r in g]==[1,0] and g[0]['observed']['schema']==g[1]['observed']['schema']
                and all(g[0][k]!=g[1][k] for k in ('seal','archive','source')),'Missing paired evidence')
    return groups


if __name__=='__main__':
    groups = controls()
    records = [x for group in groups.values() for x in group]
    print(len(groups),Counter(x['observed']['schema'] for x in records),
          Counter(t['name'] for x in records for t in x['logs']),sum(x['seconds'] for x in records))
