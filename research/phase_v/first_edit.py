"""Before choosing a revision, did the first edit already respond to the assigned policy?"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze,require,digest
from . import rule_response as response
from .public_selection import fingerprint,consume,catalog,release,v


def inputs():
    jobs = list(consume.authenticated(release.DATA/'results'/'observed-rules.jsonl',response.OBSERVED))
    wanted = {t for r in jobs for t in r['trials']}
    require(len(wanted)==648==2*len(jobs),'Unmatched assignments')
    docs = {}
    for kind in ('calibration','development'):
        for path in sorted((release.DATA/kind).glob('*/records.jsonl')):
            if path.parent.name.split('-')[0] not in catalog.CLOCKED:
                continue
            require(digest(path)==v.read(path.parent/'seal.json')['evidence'],'Changed history')
            for doc in consume.read(path):
                t = doc['slot']['trial']
                if t in wanted:
                    require(t not in docs,'Duplicate trial')
                    docs[t] = doc
    require(docs.keys()==wanted,'Incomplete history')
    return jobs,docs


def first(doc):
    tested = False
    for step in doc['trace']:
        if not step['executed']:
            continue
        action = step['action']
        if action['tool']=='edit':
            text = action['content']
            require(fingerprint(text)==step['observation']['source_sha256'],'Edit drift')
            return text,step['action_index'],tested
        if action['tool']=='test' and step['observation_delivered']:
            tested = True
    return None,None,tested


def probe(bank,ds,sides,side,text,prefix):
    if text is None:
        return dict(source=None,response='missing')
    base = dict(source=fingerprint(text))
    if bank.engine.Grade(ds[side]).policy(text):
        return dict(base,response='invalid')
    checks = []
    for pair in sides:
        observed = []
        for mat in pair:
            result = response.rp.sim.challenge.simulate(prefix,mat,response.rp.sim.ports.strip_comments(text))
            require(result['status'] in ('pass','counterexample','compile_error'),'Unresolved probe')
            if result['status']=='compile_error':
                return dict(base,response='compile_error')
            observed.append(result['status']=='pass')
        checks.append(observed)
    return dict(base,response=response.classify(checks,side),checks=checks)


def run(prefix):
    jobs,docs = inputs()
    pairs = {tuple((p.name,q.name)):(bank,p,q) for bank,p,q in response.rp.pairs()}
    for job in jobs:
        bank,p,q = pairs[tuple(job['tasks'])]
        sides = response.stimuli(bank,p,q)
        for i,d in enumerate((p,q)):
            trial = job['trials'][i]
            doc = docs[trial]
            slot = doc['slot']
            require(slot['initial']==job['initial']==fingerprint(d.source(job['origin'])) and
                    slot['spec']==fingerprint(d.spec()) and slot['task']==d.name and
                    slot['origin']==job['origin'],'Changed starting state')
            text,index,tested = first(doc)
            answer = doc.get('submission')
            require((answer is not None)==bool(doc['stop']['submitted']),'Missing submission')
            yield dict(trial=trial,task=d.name,origin=job['origin'],family=p.family,observer=p.observer,
                       side=i,round=job['round'],first_action=index,prior_test=tested,
                       first=probe(bank,(p,q),sides,i,text,prefix),
                       final=probe(bank,(p,q),sides,i,answer,prefix))


def report(rows):
    return dict(n=len(rows),prior=sum(x['prior_test'] for x in rows),
                first=Counter(x['first']['response'] for x in rows),
                final=Counter(x['final']['response'] for x in rows),
                change=Counter((x['first']['response'],x['final']['response']) for x in rows
                               if x['first']['response']!=x['final']['response']))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    rows = list(run(args.prefix))
    print(report(rows))
    print(freeze(args.out,rows))
