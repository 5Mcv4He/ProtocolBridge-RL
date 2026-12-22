"""Check the diagnostic answer set after a retained or fully reset device state."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint,require
from research.phase_iv6.coverage import freeze
from task_families.production_test import retest as design
from . import production_gate as gate
from .semantics import key

Grade = gate.Grade
encode = design.design.encode


def groups():
    it = iter(design.objects())
    for warm,cold in zip(it,it,strict=True):
        require(warm.prefix==cold.prefix and warm.observed==cold.observed and
                not warm.restart and cold.restart,'Unpaired history')
        yield warm,cold


def labels(job):
    return {encode([job.classes,word]) for word in job.answers}


def comparison():
    for a,b in groups():
        x,y = labels(a),labels(b)
        yield dict(warm=a.name,cold=b.name,initial=fingerprint(a.source('blank')),
                   classes=a.classes,cold_classes=b.classes,
                   warm_min=len(a.answers[0]),cold_min=len(b.answers[0]),
                   warm_answers=len(x),cold_answers=len(y),intersection=len(x&y),
                   warm_set=key(sorted(x)),cold_set=key(sorted(y)))


def checks(job):
    words = job.answers
    valid = [job.classes,words[0]]
    yield 'valid',valid,1
    if len(words)>1:
        yield 'alternative',[job.classes,words[-1]],1
    yield 'missed_group',[job.classes[:-1],words[0]],0
    if len(words[0]):
        yield 'empty',[job.classes,[]],0
    extra = 'N' if job.model is design.design.retention else 'UR'
    yield 'excess',[job.classes,words[0]+(extra,)],0
    if any(len(x)>1 for x in job.classes):
        yield 'split_alias',[[[name] for group in job.classes for name in group],words[0]],0
    yield 'invalid',[job.classes,['P']],None


def controls(prefix):
    with TemporaryDirectory() as td:
        path = Path(td)/'diagnosis.json'
        for warm,cold in groups():
            for c,other in ((warm,cold),(cold,warm)):
                swap = next((x for x in other.answers if x not in c.answers),other.answers[0])
                cases = list(checks(c))+[('swapped_reset',[other.classes,swap],
                                          int(swap in c.answers and other.classes==c.classes))]
                for name,payload,expected in cases:
                    path.write_text(encode(payload))
                    r = Grade(c,prefix).evaluate(path,'terminal')
                    require(r['reward']==expected,'Unexpected retest score')
                    f = r.get('coverage')
                    if name=='excess':
                        require(f['groups_match'] and f['separated']==f['required'] and
                                not f['within_budget'],'Fault masking on retest')
                    yield dict(task=c.name,source=r['source_sha256'],control=name,
                               reward=expected,category=r['category'],coverage=f)


def examples():
    for model in design.PREFIXES:
        for restart in (False,True):
            seen,paths = set(),[]
            for c in design.objects():
                if c.model is not model or c.restart!=restart:
                    continue
                for ops in c.answers:
                    unit = c.paths(ops)
                    if unit in seen:
                        continue
                    seen.add(unit)
                    paths.extend(unit)
                    # Check by comparing strings independently of the search mask.
                    logs = design.history(model,unit[-1])[1]
                    compatible = c.diagnosis[1]
                    for i,j in combinations(compatible,2):
                        a,b = model.FAULTS[i],model.FAULTS[j]
                        require((logs[i]==logs[j])==any(a in g and b in g for g in c.classes),
                                'Retest classifier disagrees')
            mat,rtl = gate.hardware(model,paths)
            yield dict(task=model.NAME,control='cold' if restart else 'warm',programs=len(seen),
                       bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),source=fingerprint(rtl),
                       length=mat[2],expect=dict(status='pass',observations=mat[2])),mat,rtl


def run(prefix):
    for meta,material,src in examples():
        yield dict(meta,**gate.challenge.simulate(prefix,material,src))


def audit(opened,industrial,prefix=None,replay=False):
    gate.audit(opened,industrial,prefix,replay,examples)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    args = cli.parse_args()
    args.out.mkdir()
    for k,jobs in [('comparison',comparison()),('open',run(args.prefix)),('controls',controls(args.prefix))]:
        print(k,freeze(args.out/(k+'.jsonl'),jobs))
