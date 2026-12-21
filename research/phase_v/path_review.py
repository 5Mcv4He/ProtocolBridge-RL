"""Short hand-derived pin traces outside the generated simulation schedules."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze,require,read
from task_families.clocked_services.score import pack
from .channels import PATHS,paths
from .calibration import DATA,calibration


def witnesses(p):
    if p.family=='queue':
        z = (0,0,0,0)
        inp = [(1,1,1,1,6),(0,0,1,1,99),(0,1,1,1,100),
               (0,0,1,0,255),(0,0,1,0,0),(0,0,1,0,189),
               (0,0,1,0,44),(0,0,1,1,43),(0,0,0,1,237),(0,0,0,1,9),
               (0,0,0,1,25),(0,0,1,0,67),(0,1,1,1,88),(0,0,0,1,0)]
        both = (1,1,99,0) if p.mode=='fallthrough' else (1,0,0,0)
        return inp,[z,both,z,(1,0,0,0),(1,0,0,1),(1,0,0,2),(0,0,0,3),
                    (1,1,255,3),(0,1,0,3),(0,1,189,2),(0,1,43,1),(1,0,0,0),z,z]
    z = (0,)*6
    inp = [(1,3,2,1,1,1,90,3),(0,3,8,1,1,1,4,3),(0,3,10,7,1,1,5,2),
           (0,2,0,2,1,0,88,3),(0,3,3,4,1,1,99,2),(0,1,13,4,1,1,9,3),
           (0,0,7,5,0,1,8,3),(0,0,0,0,1,1,0,2),(0,0,2,1,0,1,72,1),
           (0,2,0,3,1,0,0,0),(1,1,8,2,1,1,8,3),(0,3,0,0,1,1,255,3)]
    bit,tag = (2,7) if p.mode=='rotate' else (1,10)
    return inp,[z,(1,0,0,0,0,0),(bit,1,8,5,0,1),(2,0,0,0,0,2),(0,1,8,99,0,3),
                (1,1,8,9,1,3),(0,bit,tag,8,1,3),(0,2,2,0,1,2),(0,1,13,72,1,1),
                (2,0,0,0,0,0),z,(1,0,0,0,0,0)]


def material(p):
    seq,expected = witnesses(p)
    return pack(p,seq*5,expected*5,319)


def review(folder,prefix):
    index = folder/'paths-4.jsonl'
    rows,_ = calibration(PATHS,1,folder,index,
                         '89f9f688f9ca83cdab8b08b302a035e1c9e85a9d91ea9b9aba0b16aad404d937',set())
    cases = {p.name:p for p in paths.design.objects()}
    for p in cases.values():
        for variant in paths.design.LEGAL:
            obs = challenge.simulate(prefix,material(p),paths.ports.strip_comments(p.source(variant)))
            require(obs['status']=='pass','Hand calculation conflicts with legal control')
    for window in sorted({r['window'] for r in rows}):
        for doc in read(folder/window/'records.jsonl'):
            if 'submission' not in doc:
                continue
            p = cases[doc['slot']['task']]
            source = doc['submission']
            require(not paths.Grade(p).policy(source),'Not in checked subset')
            rtl = paths.ports.strip_comments(source)
            terminal = paths.score.material(p,'terminal')
            fresh = material(p)
            old,new = (observation(challenge.simulate(prefix,m,rtl)) for m in (terminal,fresh))
            require(old['status'] in ('pass','counterexample') and
                    new['status'] in ('pass','counterexample') and
                    int(old['status']=='pass')==doc['audit']['reward'],'Unconfirmed original')
            yield dict(trial=doc['slot']['trial'],task=p.name,source=fingerprint(source),
                       terminal=old,supplement=new,bench=fingerprint(fresh[0]),vectors=fingerprint(fresh[1]))


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path)
    a = p.parse_args()
    results = list(review(DATA/'calibration',a.prefix))
    print(freeze(a.out,results))
    print(Counter((r['terminal']['status'],r['supplement']['status']) for r in results))
