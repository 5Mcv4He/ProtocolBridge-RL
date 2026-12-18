"""An independent experimental profile for real, interrupted public candidates."""
from pathlib import Path
from random import Random
import json
from . import page_suite as a,crc_path
from .audio_wire import ROOT
from .audio_suite import require,v,fingerprint
from task_families.page_ingress import return_path

SEED = 91480
FILE = ROOT/'page-feedback.jsonl'


class Grader(a.check.Grader):
    steps = return_path
    method = 'page-acyclic-1'

    @classmethod
    def identity(cls):
        base = a.check.identity().copy()
        for path in (Path(__file__),Path(return_path.__file__)):
            base[str(path.relative_to(Path(__file__).parents[2]))] = v.sha(path)
        return base


def interrupted():
    rows = list(map(json.loads,FILE.read_text().splitlines()))
    require(len(rows)==72,'Missing review')
    trials = {}
    for (p,code,case),row in zip(crc_path.sources(),rows,strict=True):
        tb,vec,n = crc_path.probe(p)
        require(row['task']==p.name and row['source']==fingerprint(code) and
                row['case']==case and row['count']==n and row['probe']==fingerprint(tb)
                and row['rows']==fingerprint(vec),'Changed diagnostic evidence')
        if case.startswith('page-') and row['observed']:
            require(row['identity']==65536 and not row['fixed'] and not row['unknown']
                    and not row['body'] and row['warned'],'Wrong failure mode')
            trials[case] = p,code,row
    require(len(trials)==5,'Inconsistent linkage')
    for d in map(json.loads,(ROOT/'page-budget.jsonl').read_text().splitlines()):
        if d['schema']=='public-stop-1':
            s = d['slot']
            p,code,row = trials.pop(s['trial'])
            require(p.name==s['task'] and not d['audit']['submitted'],'Not an interrupted edit')
            yield p,code,row,s
    require(not trials,'Lost issue')


def spec(p,row,arm):
    rule = """
Additional integration requirement: crc_in must not depend combinationally
on the current crc_next, even when the value of crc_in is unspecified.
The receiver must still use the external CRC engine as specified. The
testbench varies its return value off-clock, then applies the engine result
before the rising edge. An observed dependency fails the check. The starter
was interrupted in a prior session. Other errors may also be present.
"""
    if arm=='B':
        rule += f"""
Public diagnostic of this exact starter: at zero-based public edge {row['edge']},
outside an accepted body byte, all 65536 trial drives on crc_next were
mirrored by crc_in. No binary return value was stable with the engine.
"""
    return p.spec('repair')+rule


def allocation():
    rng = Random(SEED)
    items = list(interrupted())
    rng.shuffle(items)
    for i,(p,code,row,s) in enumerate(items):
        base = dict(kind='page_acyclic',task=p.name,origin='interrupted_revision',
                    initial=fingerprint(code),verifier=v.api.digest(Grader.identity()),
                    bank=v.sha(FILE),parent_trial=s['trial'],parent_study='page-budget',
                    parent_condition=s['condition'])
        for arm in rng.sample(['A','B'],2):
            yield dict(base,trial=f'page-path-{i}-{arm}',arm=arm,condition=v.api.digest(base),
                       spec=fingerprint(spec(p,row,arm)),limits=vars(v.Limits(4,False)),
                       feedback='category',starter_diagnostic=(arm=='B'))


def materialize(slot,root,prefix=None):
    require(slot in list(allocation()),'Altered interruption')
    p,code,row,_ = next(z for z in interrupted() if z[-1]['trial']==slot['parent_trial'])
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,text in [('spec.md',spec(p,row,slot['arm'])),('target.sv',code)]:
        path = root/name
        if not path.exists():
            path.write_bytes(text.encode())
        require(path.read_bytes()==text.encode(),'Altered material')
        files[name] = path
    return dict(task_id=p.name,deliverable='target.sv'),files,Grader(p,prefix),Grader.replay


def challenge_cases():
    for p in a.inventory().values():
        for name in a.c.LEGAL+a.c.FAULTS:
            yield p,p.program(name),name
    for p,code,row,_ in interrupted():
        yield p,code,row['case']


def audit(rows):
    index = {(r['name'],r['task'],r['role']):r for r in rows}
    require(len(rows)==len(index)==207,'Incomplete CRC challenge')
    for p,code,name in challenge_cases():
        for role in ('public','terminal','heldout'):
            r = index.pop((name,p.name,role))
            tb,vec,n = return_path.material(p,role)
            require(r['bench']==fingerprint(tb) and r['vectors']==fingerprint(vec)
                    and r['source']==fingerprint(code) and min(r['compile_s'],r['simulation_s'])>0,
                    'Changed challenge')
            if name in a.c.LEGAL:
                require(r['status']=='pass' and r['observations']==n,'No legal completion')
            else:
                require(r['status']=='counterexample' and 0<=r['index']<n and
                        r['actual']!=r['expected'],'Missing counterexample')
                if name.startswith('page-'):
                    require(r['check']=='dependency' and r['expected']=='0'*16 and
                            r['actual']=='1'*16,'Wrong dependency witness')
                else:
                    a.cause(p,name,dict(observation=r,reward=0))
    require(not index,'Unexpected challenge')
    return len(rows)
