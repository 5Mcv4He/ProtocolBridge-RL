"""Probe the reset boundary without using the regular transaction oracle."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read,freeze,digest
from task_families.clocked_services.score import pack
from verification_components.rtl_interface_v1 import ports
from . import workbench
from .channels import v

SOURCES = ('paths','services','bridges','media','slots','handoffs','frames')


def material(p):
    require(p.inputs[0]==(1,'rst'),'Unsupported reset port')
    extremes = product(*[(0,2**w-1) for w,k in p.inputs[1:]])
    cases = [(1,*row) for row in extremes]
    bits = [tuple([1]+[int(i==j)<<b for j in range(len(p.inputs)-1)])
            for i,(w,k) in enumerate(p.inputs[1:]) for b in range(w)]
    seq = cases+bits
    if p.observer:
        seq *= 1+(2*sum(w for w,k in p.outputs))//len(seq)
    want = tuple(int(k=='tx' and p.family=='uart_spool') for w,k in p.outputs)
    require(sum(want)==int(p.family=='uart_spool'),'Missing idle level')
    return pack(p,seq,[want]*len(seq),31017)


def audit(rows,root,prefix):
    eligible = [r for r in rows if r['component'] in SOURCES and
                r['category'] in ('pass','transition_mismatch')]
    names = {r['trial'] for r in eligible}
    require(len(names)==len(eligible),'Duplicate observation')
    docs = {}
    for w in sorted({r['window'] for r in eligible}):
        base = root if (root/w).is_dir() else root.parent/'calibration'
        for d in read(base/w/'records.jsonl'):
            t = d['slot']['trial']
            require(t not in docs,'Duplicate exchange')
            if t in names:
                docs[t] = d
    require(set(docs)==names,'Incomplete exchange')
    for name in SOURCES:
        bank = workbench.BANKS[name]
        indexed = {i['config']:(s,p) for i,s,p in bank.catalog()}
        checked = set()
        for r in eligible:
            if r['component']!=name:
                continue
            t = r['trial']
            doc = docs[t]
            raw = doc['submission']
            s,p = indexed[r['config']]
            require(doc['slot']==dict(s,trial=t) and r['source']==fingerprint(raw) and
                    r['reward']==doc['terminal']['reward'] and r['reward'] in (0,1),'Wrong history')
            grade = bank.engine.Grade(p,prefix)
            require(not grade.policy(raw) and v.api.digest(grade.files)==s['verifier'],'Source drift')
            m = material(p)
            if p.name not in checked:
                for k in bank.engine.design.LEGAL:
                    control = challenge.simulate(prefix,m,ports.strip_comments(p.source(k)))
                    require(observation(control)==dict(status='pass',observations=m[2]),'Bad reset oracle')
                checked.add(p.name)
            fresh = challenge.simulate(prefix,m,ports.strip_comments(raw))
            require(fresh['status'] in ('pass','counterexample'),'Unresolved probe')
            yield dict(trial=t,task=p.name,family=p.family,component=name,config=r['config'],
                       observer=p.observer,original=r['reward'],source=r['source'],
                       vectors=fingerprint(m[1]),bench=fingerprint(m[0]),length=m[2],probe=fresh)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for k in ('rows','root','out'):
        parser.add_argument(k,type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    require(args.sha256==digest(args.rows),'Unrecognized enrollment')
    panel = list(audit(read(args.rows),args.root,args.prefix))
    print(Counter((r['original'],r['probe']['status']) for r in panel))
    print(freeze(args.out,panel))
