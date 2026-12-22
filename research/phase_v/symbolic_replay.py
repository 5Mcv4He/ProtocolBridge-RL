"""Replay public solver-generated words with both legal RTLs and a transaction predictor."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import freeze, read
from task_families.clocked_services.score import pack
from . import edge_audit
from .symbolic import panel, strip_comments, workbench, fingerprint, require


def unpack(fields,word):
    require(len(word)==sum(w for w,_ in fields) and set(word)<={'0','1'},'Invalid pin word')
    values = []
    for width,_ in fields:
        values.append(int(word[:width],2))
        word = word[width:]
    return tuple(values)


def material(case,words):
    p = case.task
    seq = [unpack(case.inputs,x) for x in words]
    require(seq and seq[0][0]==1,'Uninitialized input')
    pins = [x[:len(p.inputs)] for x in seq]
    engine = workbench.BANKS[case.bank].engine
    want = list(engine.Grade(p).steps.predict(p,pins))
    if p.observer:
        want = [(int(x[len(p.inputs):]!=tuple(y)),) for x,y in zip(seq,want,strict=True)]
    io = SimpleNamespace(observer=False,inputs=case.inputs,outputs=case.outputs)
    return edge_audit.separate(pack(io,seq,want,1))


def check(case, words, prefix):
    mat = material(case,words)
    for i in (0,1):
        result = observation(challenge.simulate(prefix,mat,strip_comments(case.reference(i))))
        require(result==dict(status='pass',observations=len(words)), 'Legal control failed '+case.key)
    actual = observation(challenge.simulate(prefix,mat,strip_comments(case.text)))
    require(actual['status'] in ('pass','counterexample'),'Inconclusive replay '+case.key)
    return dict(bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),**actual)


def findings(case,row,prefix):
    require(case.identity().items()<=row.items() and row['miter']==fingerprint(case.miter()),
            'Source or role mismatch')
    status = row['status']
    info = dict(case.identity(),proof=status)
    if status!='witness':
        require(status in ('inconclusive','tool_error','timeout','bounded_match'),'Unknown outcome')
        return info
    result = check(case,row['inputs'],prefix)
    if result['status']=='counterexample':
        require(result['check']=='pins' and result['actual']!=result['expected'],'Missing mismatch')
    return dict(info,replay=result,same_first=result.get('index')==row['indices'][0])


def collected(path):
    for file in sorted(path.glob('batch-*.jsonl')):
        for batch in read(file):
            yield from batch.get('results',[])


def inspect(path,prefix):
    manifest, = read(path/'manifest.jsonl')
    for case,row in zip(panel(),collected(path),strict=True):
        require(row['status']!='witness' or len(row['inputs'])==manifest['depth'],'Wrong depth')
        yield findings(case,row,prefix)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('path',type=Path)
    cli.add_argument('prefix',type=Path)
    cli.add_argument('out',type=Path)
    args = cli.parse_args()
    rows = list(inspect(args.path,args.prefix))
    print(freeze(args.out,rows))
    print(Counter((r['role'],r['proof'],r.get('same_first')) for r in rows))
