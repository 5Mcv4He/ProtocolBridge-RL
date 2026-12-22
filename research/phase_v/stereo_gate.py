"""Exhaust the driver space, then force each single-axis receiver substitution."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import require, fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read
from task_families.framed_capture.isolation_grade import Grade,design,hardware,diagnose,base
from . import production_gate,semantics


def universe():
    for word in design.programs():
        result = design.arithmetic(word)
        require(result==design.partition(word),'Disagreement on legal input')
        yield dict(word=list(word),task=result.name if result else None,
                   optimal=result is not None and word in design.solutions(result))


def coverage():
    records = list(universe())
    require(len({tuple(x['word']) for x in records})==648,'Incomplete legal input space')
    for job in design.objects():
        answers = [x['word'] for x in records if x['task']==job.name]
        best = min(sum(w[:4]) for w in answers)
        shortest = [tuple(w) for w in answers if sum(w[:4])==best]
        require(tuple(shortest)==design.solutions(job),'Minimum disagreement')
        yield dict(task=job.name,minimum=best,optimal=len(shortest),hits=len(answers),
                   answers=semantics.key(shortest),spec=fingerprint(job.spec()),
                   starts={s:fingerprint(job.source(s)) for s in design.STARTS})


def expect(mat,pair):
    if pair is None:
        return dict(status='pass',observations=mat[2])
    i,j = pair
    for index,line in enumerate(mat[1].splitlines()):
        word = line[6:]
        groups = [word[p:p+19] for p in range(0,152,19)]
        if groups[i]!=groups[j]:
            groups[i] = groups[j]
            return dict(status='counterexample',check='pins',index=index,expected=word,actual=''.join(groups))
    raise ValueError('Indistinguishable device substitution')


@lru_cache(maxsize=1)
def examples():
    jobs = []
    def add(tag,words,style,pair=None):
        mat,src = hardware(words,style,pair)
        info = dict(task='stereo_isolation',control=tag,bench=fingerprint(mat[0]),
                    vectors=fingerprint(mat[1]),source=fingerprint(src),length=mat[2],expect=expect(mat,pair))
        jobs.append((info,mat,src))
    for style in design.design.LEGAL:
        add(style,design.programs(),style)
    words = design.solutions(design.Job('both','both'))
    for i in range(8):
        for bit in (1,2,4):
            if i<(i^bit):
                add(f'alias-{i}-{i^bit}',words,'reverse',(i,i^bit))
    return tuple(jobs)


def verify(info,result):
    require(observation(result)==info['expect'],'Unexpected receiver observations')


def opened(prefix):
    for info,mat,src in examples():
        result = base.challenge.simulate(prefix,mat,src)
        verify(info,result)
        yield dict(info,**result)


def audit(opened,industrial,prefix=None,replay=False):
    production_gate.audit(opened,industrial,prefix,replay,examples)
    for r in read(industrial):
        require(all(r[k+'_seconds']>0 and len(r[k+'_sha256'])==64 for k in ('compile','run')),
                'Incomplete industrial receipt')


def controls(prefix):
    with TemporaryDirectory() as td:
        f = Path(td)/'stimulus.json'
        for job in design.objects():
            opts = design.solutions(job)
            cases = [('shortest',design.encode(opts[0]),1),('alternative',design.encode(opts[-1]),1),
                     ('blank',job.source('blank'),None),('debug',job.source('debug'),0),
                     ('other',design.encode(next(w for w in design.programs()
                          if design.arithmetic(w) not in (None,job))),0)]
            for tag,text,reward in cases:
                f.write_text(text)
                result = Grade(job,prefix).evaluate(f,'terminal')
                require(result['reward']==reward,'Incorrect receiver program grade')
                yield dict(task=job.name,role=tag,source=fingerprint(text),reward=reward,
                           category=result['category'])
