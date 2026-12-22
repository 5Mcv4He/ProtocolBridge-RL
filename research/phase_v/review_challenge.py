"""Challenge maintenance submissions beyond the traces that distinguish the two rules."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import freeze,require
from . import paired_audit as audit,review_results as study,consume

ROOT = audit.snapshots.PAIRED.directory


def exercise(prefix,industrial=False):
    index = ROOT.parent/'development/review-4.jsonl'
    rows = consume.authenticated(ROOT/'review.jsonl',audit.ANSWERS)
    for (_,params,r,d),result in zip(study.documents(index.parent,index,audit.REVIEW,3),rows,strict=True):
        require(result['trial']==r['trial'] and r['source']==result['source'],'Unrelated review')
        if not result['submitted']:
            continue
        _,bank,p,_,_ = params
        text = d['submission']
        sim = study.rp.sim
        for kind in ('terminal','interruption'):
            if industrial and not (result['response']=='own' if kind=='terminal' else r['reward']==1):
                continue
            material = (bank.engine.Grade(p).steps.material(p,kind) if kind=='terminal'
                        else sim.schedules(bank,p))
            obs = sim.run(bank,p,material,text,prefix)
            require(obs['source']==r['source'],'Source mismatch')
            if kind=='terminal':
                require((obs['status']=='pass')==(result['checks'][0]=='pass'),'Terminal drift')
            yield dict(task=p.name,control=r['trial']+'-'+kind,trial=r['trial'],kind=kind,
                       delivery=r['source'],length=material[2],source=obs['rtl'],bench=obs['bench'],
                       vectors=obs['vectors'],expect=sim.observation(obs)),material,sim.ports.strip_comments(text)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    opt = parser.parse_args()
    print(freeze(opt.out,[i for i,_,_ in exercise(opt.prefix)]))
