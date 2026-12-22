"""Check reachable test-controller states, optimal programs and mutation visibility."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze,read
from task_families.production_test.verify import Grade,design,search,hardware,challenge
from .semantics import key


def answers(job):
    return search.solutions(job.model,job.pairs)


def catalogue():
    for c in design.objects():
        best,n,count = search.shortest(c.model,c.pairs)
        programs = answers(c)
        # Independent comparator uses the actual read strings, not the search bit masks.
        for program in programs:
            reads = list(zip(*search.observe(c.model,program),strict=True))
            require(all(reads[a]!=reads[b] for a,b in c.pairs),'Aliased optimal answer')
        yield dict(task=c.name,family=c.family,objective=c.objective,spec=fingerprint(c.spec()),
                   faults=list(c.faults),pairs=len(c.pairs),minimum=len(best),programs=n,visited=count,
                   answers=key(sorted(programs)),example=list(best))


def state_check(model):
    paths,edges = search.graph(model)
    full = tuple(combinations(range(len(model.FAULTS)),2))
    covered = 0
    traces = []
    for state,prefix in paths.items():
        for op,(_,samples) in edges[state].items():
            covered |= search.improves(samples,full)
            traces.append(prefix+(op,))
    alias = [[model.FAULTS[a],model.FAULTS[b]] for i,(a,b) in enumerate(full) if not (covered>>i)&1]
    return dict(states=len(paths),edges=len(traces),aliases=alias),traces


def examples():
    for model in design.TARGETS:
        stats,traces = state_check(model)
        options = {p for c in design.objects() if c.model is model for p in answers(c)}
        for label,programs in [('transitions',traces),('solutions',sorted(options))]:
            mat,rtl = hardware(model,programs)
            meta = dict(task=model.NAME,control=label,programs=len(programs),length=mat[2],
                        bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),source=fingerprint(rtl))
            if label=='transitions':
                meta.update(stats)
            yield dict(meta,expect=dict(status='pass',observations=mat[2])),mat,rtl
        # Replace each physical fault by the clean chip. Expect a mismatch only
        # on its own lane, at the first cycle that distinguishes it from clean.
        for i,k in enumerate(model.FAULTS[1:],1):
            old = f'device #({i}) d{i}('
            require(rtl.count(old)==1,'Wrong hardware profile')
            damaged = rtl.replace(old,f'device #(0) d{i}(')
            n = len(model.FAULTS)
            for at,row in enumerate(mat[1].splitlines()):
                pins = row[-n:]
                if pins[-1]!=pins[-1-i]:
                    observed = format(int(pins,2)^(1<<i),f'0{n}b')
                    expected = dict(status='counterexample',index=at,check='pins',expected=pins,actual=observed)
                    yield dict(meta,source=fingerprint(damaged),control='missing-'+k,expect=expected),mat,damaged
                    break
            else:
                raise ValueError('Unobserved hypothesis '+k)


def run(prefix):
    for meta,material,src in examples():
        result = challenge.simulate(prefix,material,src)
        require(observation(result)==meta['expect'],'Inconclusive hardware result')
        yield dict(meta,**result)


def audit(opened,industrial,prefix=None,replay=False,generate=examples):
    for (info,mat,src),a,b in zip(generate(),read(opened),read(industrial),strict=True):
        for r in (a,b):
            require(info.items()<=r.items() and observation(r)==info['expect'],'Unmatched event')
        require(b['compile_exit']==b['run_exit']==0,'Abnormal industrial run')
        if replay:
            require(observation(challenge.simulate(prefix,mat,src))==info['expect'],'Replay drift')


def controls(prefix):
    with TemporaryDirectory() as td:
        path = Path(td)/'stimulus.json'
        for c in design.objects():
            good = answers(c)
            redundant = (good[0]+(good[0][-1],) if c.model is design.memory else good[0]+('N',))
            cases = [('minimum',design.encode(good[0]),1),('redundant',design.encode(redundant),0),
                     ('undetected',design.encode(['UR' if c.model is design.memory else 'N']),0),
                     ('initial',c.source('diagnose'),0),('blank',c.source('blank'),None)]
            if len(good)>1:
                cases.append(('alternative',design.encode(good[-1]),1))
            for name,text,expect in cases:
                path.write_text(text)
                r = Grade(c,prefix).evaluate(path,'terminal')
                require(r['reward']==expect,'Incorrect reward')
                if name=='redundant':
                    f = r['coverage']
                    require(not f['within_budget'] and f['separated']==f['required'],'Lost a distinction')
                if name=='undetected':
                    require(r['coverage']['separated']==0,'Unexpected observation')
                yield dict(task=c.name,source=r['source_sha256'],control=name,reward=expect,
                           classification=r['category'],coverage=r.get('coverage'))


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    args = cli.parse_args()
    args.out.mkdir()
    for k,jobs in [('catalogue',catalogue()),('open',run(args.prefix)),('controls',controls(args.prefix))]:
        print(k,freeze(args.out/(k+'.jsonl'),jobs))
