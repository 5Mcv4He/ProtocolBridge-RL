"""Replay observed DUT pin traffic separately from the original VIP transaction monitor."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import re

from research import bridge_idle as v
from task_families.legacy_repair_v1.grade import intervals
from scripts.legacy_score_v1 import require, read, sha


def inspect(log):
    """Count setups, including transactions which will be cancelled in access."""
    pending = {}
    stats = Counter()
    bins = set()
    errors = Counter()
    for line in log.splitlines():
        if not line.startswith('IDLE_'):
            continue
        tag,*args = line.split()
        if tag=='IDLE_RESET':
            pending.clear()
            continue
        if tag in ('IDLE_A','IDLE_R','IDLE_W'):
            require(len(args)==(2 if tag=='IDLE_W' else 1) and tag not in pending,'Repeated acceptance')
            pending[tag]=[int(a,16) for a in args]
            continue
        require(tag=='IDLE_SETUP' and len(args)==9 and args[0] in ('0','1'),'Bad setup log')
        write = args[0]=='1'
        require(set(pending)==({'IDLE_A','IDLE_W'} if write else {'IDLE_R'}),'Unmatched request')
        stats['writes' if write else 'reads']+=1
        addr, = pending['IDLE_A' if write else 'IDLE_R']
        require(args[1]=='000','Source not idle')
        observed_idle = args[2:6]
        a = int(args[6],16)
        require(int(observed_idle[0 if write else 3],16)==addr^0xfffffffc,'Address challenge absent')
        if a!=addr:
            errors['address']+=1
        if write:
            data,strb = pending['IDLE_W']
            require(int(observed_idle[1],16)==data^0xffffffff and int(observed_idle[2],16)==strb^15,
                    'Write challenge absent')
            if int(args[7],16)!=data:
                errors['data']+=1
            if int(args[8],16)!=strb:
                errors['strobe']+=1
            bins.add(strb)
        else:
            require(int(args[8],16)==0,'Read strobes')
        pending.clear()
    return stats,bins,errors


def replay(original,root,seed):
    tb = v.snapshot(original,root/'snapshot')
    plan = v.plan()
    jobs = {}
    for label,digest in plan['candidates'].items():
        out = root/label/'grade'
        info = read(out/'result.json')
        run = read(out/'runtime.json')
        require(run==read(out/'backend.json') and run['inputs']=={
            'candidate':digest,'tb.sv':tb,'vip.sv':sha(original/'verifier/v3/vip.sv')},
            'Build inputs differ')
        require(info['source_sha256']==digest==sha(out/'bridge.sv') and not info.get('compile_reused')
                and info['compile_exit']==0 and not info['public']
                and sha(out/'cases.json')==info['suite_sha256']==plan['terminal_suite'],'Wrong suite')
        cases = v.legacy.suite_check(original,out,False,seed)
        require(cases==info['cases'] and cases and cases[-1]['reward']==info['reward'] and
                cases[-1]['category']==info['category'],'Unexpected campaign result')
        changed = Counter()
        errors = Counter()
        masks = set()
        logs = []
        for case in cases:
            p = out/case['name']/'simulation.log'
            log = p.read_text()
            require(re.findall(r'Compiler version (\S+); Runtime version (\S+);',log)==
                    [('O-2018.09-SP2_Full64',)*2],'Changed toolchain')
            logs.append(sha(p))
            n,b,e = inspect(log)
            if case['reward']==1:
                require(not e and sum(n.values())>=case['scoreboard']['apb'],'Lost pin activity')
            changed.update(n)
            masks.update(b)
            errors.update(e)
        if label=='reference':
            require(info['reward']==1 and len(cases)==22 and info['verification_complete']
                    and info['checked']==2842 and info['aborted']==26 and len(masks)==16 and not errors
                    and info['functional_cross']==dict(required=576,observed=576,missing=[]),'Incomplete reference')
        else:
            field = 'data' if label=='address_first_zero' else label
            require(info['reward']==0 and info['category']=='transaction_functional_error' and
                    cases[-1]['failures'] and set(errors)=={field},'No aligned functional witness')
        jobs[label]=dict(source=digest,reward=info['reward'],category=info['category'],
                         cases=len(cases),checked=info.get('checked'),cross=info.get('functional_cross'),
                         logs=sha256(''.join(logs).encode()).hexdigest(),masks=len(masks),
                         setups=changed,violations=errors,result=sha(out/'result.json'),
                         wall_seconds=read(root/label/'meter.json')['seconds'],**intervals(out))
    return dict(plan=plan,bench=tb,observer=sha(__file__),builder=sha(v.__file__),jobs=jobs)
