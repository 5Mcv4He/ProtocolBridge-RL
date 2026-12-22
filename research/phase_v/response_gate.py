"""Admission and cross-tool checks for specification-sensitive response probes."""
from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint, require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze, read
from task_families.response_slots.probe_grade import Grade, base, design, search, hardware, diagnose
from . import production_gate, semantics


def expect(material, bits, pair):
    if pair is None:
        return dict(status='pass',observations=material[2])
    i,j = pair
    for k, row in enumerate(material[1].splitlines()):
        word = row[-4*bits:]
        parts = [word[n*bits:(n+1)*bits] for n in range(4)]
        if parts[i] != parts[j]:
            parts[i] = parts[j]
            return dict(status='counterexample', index=k, check='pins', expected=word, actual=''.join(parts))
    raise ValueError('Undetected lane collapse')


@lru_cache(maxsize=1)
def cases():
    jobs = []
    for family in design.OPS:
        words = [w for w, _, _ in search.programs(family)]
        require(len(set(words))==len(words), 'Duplicated program')
        width = sum(w for w,_ in design.devices(family)[0].outputs)
        witnesses = [search.solutions(job)[0] for job in design.objects() if job.base==family]
        for style in design.design.LEGAL:
            mat, rtl = hardware(family, words, style)
            jobs.append((family,style,mat,rtl,expect(mat,width,None)))
        for i,j in combinations(range(4),2):
            mat, rtl = hardware(family,witnesses,substitute=(i,j))
            jobs.append((family,f'alias-{i}-{j}',mat,rtl,expect(mat,width,(i,j))))
    return tuple(jobs)


def examples():
    for family, name, mat, rtl, expected in cases():
        yield dict(task=family,control=name,bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                   source=fingerprint(rtl),length=mat[2],expect=expected), mat, rtl


def audit(opened,industrial,prefix=None,replay=False):
    production_gate.audit(opened,industrial,prefix,replay,examples)
    for r in read(industrial):
        require(all(r[k+'_seconds']>0 and len(r[k+'_sha256'])==64 for k in ('compile','run')),
                'Missing industrial evidence')


def opened(prefix):
    for meta, mat, rtl in examples():
        result = base.challenge.simulate(prefix,mat,rtl)
        require(observation(result)==meta['expect'], 'Unexpected interface behavior')
        yield dict(meta,**result)


def coverage():
    for job in design.objects():
        programs = search.programs(job.base)
        counts = Counter()
        for word, mask, error in programs:
            result = design.evaluate(job.base, word)
            require(result is not None, 'Transaction generator produced an illegal program')
            goal = design.expected(job.goal)
            accepted = (not job.overlap or set(word[:2])=={'A','B'}) and result == goal
            independent = ((not job.overlap or set(word[:2])=={'A','B'})
                           and mask == (0 if job.goal=='error' else 3) and error == (job.goal!='admission'))
            require(accepted == independent, 'Pin and transaction predictions disagree')
            if accepted:
                counts[len(word)] += 1
        answers = search.solutions(job)
        require(counts[min(counts)] == len(answers) and min(counts)==len(answers[0]), 'Minimum drift')
        yield dict(task=job.name,family=job.family,parent=job.base,spec=fingerprint(job.spec()),
                   legal=len(programs),minimum=min(counts),hits={str(k):n for k,n in sorted(counts.items())},
                   optimal=len(answers),answer_set=semantics.key(sorted(answers)),
                   starts={s:fingerprint(job.source(s)) for s in design.STARTS})


def exhaustive():
    """Check completeness, including illegal prefixes pruned by the transaction search."""
    for family, ops in design.OPS.items():
        valid = {word for word, _, _ in search.programs(family)}
        for n in range(1,design.LIMIT[family]+1):
            legal = Counter()
            for word in product(ops,repeat=n):
                result = design.evaluate(family,word)
                require((result is not None)==(word in valid), 'Language mismatch')
                if result is not None:
                    legal[str(len(result))] += 1
            yield dict(family=family,length=n,checked=len(ops)**n,legal=sum(legal.values()),
                       differing_pairs=legal)


def controls(prefix):
    with TemporaryDirectory() as folder:
        path = Path(folder)/'stimulus.json'
        for job in design.objects():
            answers = search.solutions(job)
            code = design.encode
            cases = [('minimum',code(answers[0]),'pass'),('blank',job.source('blank'),'invalid_submission'),
                     ('unserved',code(['A']),'illegal_schedule'),
                     ('start',job.source('debug'),'missing_overlap' if job.overlap else 'incorrect_partition')]
            if len(answers)>1:
                cases.append(('other',code(answers[-1]),'pass'))
            for other in design.objects():
                if other.base == job.base and other.overlap == job.overlap and other.goal != job.goal:
                    cases.append((other.goal,code(search.solutions(other)[0]),'incorrect_partition'))
            longer = next((w for w,_,_ in search.programs(job.base) if len(w)>len(answers[0])
                           and diagnose(job,w)=='nonminimal'),None)
            if longer:
                cases.append(('redundant',code(longer),'nonminimal'))
            for kind, text, expected in cases:
                path.write_text(text)
                r = Grade(job,prefix).evaluate(path,'terminal')
                require(r['category']==expected and
                        r['reward']==(None if expected=='invalid_submission' else int(expected=='pass')),
                        'Incorrect classification')
                yield dict(task=job.name,control=kind,delivery=r['source_sha256'],category=expected,reward=r['reward'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--exhaustive',action='store_true')
    args = cli.parse_args()
    args.out.mkdir(parents=True)
    for name, records in [('coverage',coverage()),('open',opened(args.prefix)),('controls',controls(args.prefix))]:
        print(name,freeze(args.out/(name+'.jsonl'),records),flush=True)
    if args.exhaustive:
        print('universe',freeze(args.out/'universe.jsonl',exhaustive()))
