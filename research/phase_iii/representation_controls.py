"""Check outcome and source bindings for two delivery adapters."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from . import active_inputs as a,logic_pair as lp
from .exchange import v,require,fingerprint


def compact(r):
    obs = r.get('observation',{})
    return {k:r[k] for k in ('label','task_id','source_sha256','evaluation_role','verifier','reward',
            'category','verification_complete','translated','bench','source_rtl','errors') if k in r} | {
        'activity':{k:z for k,z in obs.items() if k not in ('compile_s','simulation_s')},
        'compile_s':obs.get('compile_s'),'simulation_s':obs.get('simulation_s')}


def active(prefix=None,simulate=False):
    pool = {c.name:c for c in a.w.catalog()}
    for s in a.allocation(pool):
        if s['arm']!='N':
            continue
        c = pool[s['task']]
        a.bijection(c)
        g = a.Grader(c,prefix)
        for label,text,value in a.w.controls(c):
            start = a.encode(c,json.loads(text)) if value is not None else '[["reset"]]'
            for role in a.w.verify.MODES:
                key = dict(label=label,task_id=c.name,evaluation_role=role,
                    source_sha256=fingerprint(start),verifier=s['verifier'],reward=value)
                if value is not None:
                    key['translated'] = fingerprint(json.dumps(json.loads(text)))
                if simulate:
                    with TemporaryDirectory() as tmp:
                        path = Path(tmp)/'witness.json'
                        path.write_text(start)
                        key = compact(dict(g.evaluate(path,role),label=label))
                        require(key['reward']==value,'Wrong polarity decision')
                yield key


def logic(prefix=None,simulate=False):
    if simulate:
        for r in lp.controls(prefix):
            yield compact(r)
        return
    for k in lp.cells.generate.RULES:
        cell = lp.cells.generate.Cell(k)
        for label,raw in lp.cells.controls.examples(cell):
            text = lp.sv.convert(cell,raw)
            errors = lp.cells.failures(cell,raw.decode())
            require(errors==lp.sv.errors(cell,lp.sv.tree(cell,text.encode())),'Unmatched errors')
            for role in lp.sv.verify.MODES:
                yield dict(label=label,task_id=cell.name,source_sha256=fingerprint(text),
                    evaluation_role=role,verifier=v.api.digest(lp.sv.identity()),reward=int(not errors),
                    errors=len(errors))


def verify(name,prefix=None,simulate=False):
    folder = lp.receiver.ROOT
    records = [json.loads(line) for line in (folder/(name+'-controls.jsonl')).read_text().splitlines()]
    n = 0
    for r,e in zip(records,dict(active=active,logic=logic)[name](prefix,simulate),strict=True):
        for k in ('compile_s','simulation_s'):
            if r['reward'] is None:
                require(r[k] is None and not r['activity'],'Unexpected simulation')
            else:
                require(r[k]>0,'Missing timing')
            e.pop(k,None)
        require(e.items()<=r.items(),'Changed control')
        require(r['verification_complete']==(r['reward']==1),'Wrong completion')
        expected = {None:None,0:'counterexample',1:'pass'}[r['reward']]
        require(r['activity'].get('status')==expected,'Wrong activity')
        if expected=='counterexample':
            require(r['activity']['actual']!=r['activity']['expected'] and
                    r['activity']['check']==('decision' if name=='logic' else 'polarity'),
                    'Not a functional error')
        n += expected is not None
    return dict(records=len(records),simulated=n,
                seconds=round(sum((r['compile_s'] or 0)+(r['simulation_s'] or 0) for r in records),4))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('study',choices=['active','logic'])
    cli.add_argument('--simulate',action='store_true')
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    print(verify(args.study,args.prefix,args.simulate))
