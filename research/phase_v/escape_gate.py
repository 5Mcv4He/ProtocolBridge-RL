"""Bind witness tasks to their parents and test both sides without model calls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze,require
from task_families.checker_escape.verify import Grade,design,execute,fingerprint,jobs,observation
from . import semantics


def identity(job):
    info = semantics.identity(job.spec(),'stimulus.json',job.source(),job.device.name,
                              design.VERSION,job.group(),'single_pin_miss',
                              [r['trial'] for r in job.parents])
    return dict(info,name=job.name,family=job.family,arm='AB'[job.side],partition='diagnostic',
                spec_sha256=fingerprint(job.spec()),initial_sha256=fingerprint(job.source()),
                answer=job.answer())


def control(job,prefix):
    good,other = job.answer(),job.answer(1-job.side)
    later = dict(good,cycle=good['cycle']-1)
    require(good!=other,'Ambiguous assignment')
    rows = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'stimulus.json'
        grade = Grade(job,prefix)
        for name,value,outcome in [('own',good,1),('copied',other,0),('early',later,0),('boolean',dict(good,bit=False),None)]:
            path.write_text(design.compact(value))
            score = grade.evaluate(path,'terminal')
            require(score['reward']==outcome,'Missed control')
            rows[name] = dict(source=score['source_sha256'],reward=score['reward'])
    return dict(identity(job),controls=rows)


def shortcuts(panel):
    """Retrospective leave-pair-out baselines. No HDL, rules, assignment index or parent name."""
    for j,job in enumerate(panel):
        others = [x for x in panel if x.group()!=job.group()]
        guesses = {}
        def mode(values):
            return min(Counter(values).items(),key=lambda kv:(-kv[1],kv[0]))[0]
        for name,candidates in [('constant',others),
                                ('port_layout',[x for x in others if x.device.outputs==job.device.outputs]),
                                ('same_recording',[x for x in others if x.base==job.base and
                                                   x.device.outputs==job.device.outputs])]:
            if candidates:
                pred = mode([design.compact(x.answer()) for x in candidates])
                guesses[name] = dict(pool=len(candidates),label=pred,success=pred==design.compact(job.answer()))
            else:
                guesses[name] = None
        require(panel[j^1].group()==job.group() and panel[j^1].answer()!=job.answer(),'Unpaired')
        yield dict(task=job.name,guesses=guesses)


def produce(out,prefix):
    out.mkdir(parents=True)
    panel = list(design.objects())
    require(len(panel)==len({j.name for j in panel})==66,'Scope drift')
    print(freeze(out/'controls.jsonl',[control(j,prefix) for j in panel]))
    print(freeze(out/'shortcuts.jsonl',shortcuts(panel)))


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    produce(args.out,args.prefix)
