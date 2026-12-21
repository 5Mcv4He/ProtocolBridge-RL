"""Retain sampling instants but separate input changes from clock transitions."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read,freeze,digest
from research.phase_iii.challenges import observation
from . import submission_audit,reset_review
from .submission_audit import challenge


def separate(material):
    tb,vectors,count = material
    for old,new in [('reg clk;','reg clk = 0;'),('  clk=0;',''),
                    ('    {stimulus,answer}=rows[i];','    #1 {stimulus,answer}=rows[i];'),
                    ('    #4;','    #3;')]:
        require(tb.count(old)==1,'Unexpected clock driver')
        tb = tb.replace(old,new)
    return tb,vectors,count


def enroll(rows):
    for r in rows:
        if r['component'] in reset_review.SOURCES and r['category'] in ('pass','transition_mismatch'):
            yield {k:r[k] for k in ('component','family','trial','source','task','reward','config','window')}


def compare(jobs,prefix):
    seen = set()
    for info,m,src in jobs:
        t = info['trial']
        require(t not in seen,'Repeated delivery')
        seen.add(t)
        n = separate(m)
        obs = challenge.simulate(prefix,n,src)
        require(obs['status'] in ('counterexample','pass'),'Inconclusive fresh run')
        yield dict(info,separated=fingerprint(n[0]),fresh=obs,
                   identical=observation(obs)==observation(info['opened']))


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for k in ('rows','root','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--prefix',type=Path)
    p.add_argument('--sha256',required=True)
    a = p.parse_args()
    require(digest(a.rows)==a.sha256,'Unrecognized evidence')
    items = list(enroll(read(a.rows)))
    rows = list(compare(submission_audit.replay(a.root,items,a.prefix),a.prefix))
    print(Counter((r['reward'],r['fresh']['status'],r['identical']) for r in rows))
    print(freeze(a.out,rows))
