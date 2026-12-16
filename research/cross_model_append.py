"""One additional write/read pair to resolve a witnessed diagnostic collision."""
from itertools import combinations
from hashlib import sha256
import json
from pathlib import Path

from research.cross_model_checkpoint import HOME, verify
from research.cross_model_v1.episode import read, save, sha
from research.cross_model_v1.transport import require
from task_families.diagnostics_v1.objects import controls, parse, predict

PARENT='diag_isolate_apb_register_mixed_v1'
ROOT=HOME/'paired-study'


def contract():
    return next(c for c in read(Path('experiments/activity-v1/objects.json'))
                if c['task_id']=='apb_register_mixed_v1')


def collisions(c,rows):
    values={k:predict(c,rows,k) for k in ['direct',*controls(c)]}
    return [[i,j] for i,j in combinations(values,2) if values[i]==values[j]]


def extract(provider):
    dataset=verify(ROOT,8)
    trial,=[name for name,r in dataset['results'].items()
            if r['task']==PARENT and r['provider']==provider]
    row=read(ROOT/'training'/(trial+'.json'))
    spec=row['initial']['spec.md']
    require(spec==(Path('tasks')/PARENT/'spec.md').read_text(),'Changed parent spec')
    trace=row['trace']
    last=[e for e in trace if e['executed'] and e['action']['tool']=='test'
          and e['observation']['status']=='FAIL' and e['observation_delivered']][-1]
    report=row['public']['public-%02d'%last['action_index']]
    require(report['category']=='insufficient_detection' and report['reward']==0
            and report['source_sha256']==last['observation']['source_sha256'],'Unwitnessed origin')
    origin=[e for e in trace if e['executed'] and e['action']['tool']=='edit'
            and e['action_index']<last['action_index']][-1]
    raw=origin['action']['content'].encode()
    require(sha256(raw).hexdigest()==report['source_sha256'],'Unmatched source')
    c=contract()
    prefix=parse(c,raw)
    pairs=collisions(c,prefix)
    require(len(pairs)==1 and len(prefix)<8,'Not a single open collision')
    positive=negative=None
    for reg in c['registers']:
        for strobe in range(16):
            for data in (0,0xffffffff):
                probe=prefix+[[reg['address'],strobe,data]]
                if collisions(c,probe):
                    negative=negative or probe
                else:
                    positive=positive or probe
    require(positive and negative,'No feasible one-row contrast')
    return dict(trial=trial,source=report['source_sha256'],action=last['action_index'],
                evidence=report['evidence_sha256'],pair=pairs[0],prefix=prefix,
                positive=positive,negative=negative,raw=raw,spec=spec)


def produce(out,provider):
    info=extract(provider)
    # Do not encode the service or missing fault in the visible materials.
    out.mkdir(parents=True,exist_ok=False)
    spec=info['spec'].replace('Replace only `tests.json`','Edit only `tests.json`')
    spec+='''

## One additional observation

Keep every original row, in its original order, at the beginning of the file.
Append exactly one row. Reformatting the JSON is allowed. Replacing, inserting,
deleting or changing existing rows is invalid. The original valid plan was
executed but left one pair of traces indistinguishable. Use the additional
write and readback to distinguish all traces. The full diagnostic goal applies.
'''
    (out/'spec.md').write_text(spec)
    (out/'tests.json').write_bytes(info['raw'])
    return dict(task_id='mixed_apb_extend_'+info['source'][:12],deliverable='tests.json')


def extension(data,prefix):
    try:
        actual=parse(contract(),data)
    except (ValueError,TypeError,RecursionError):
        return False
    return len(actual)==len(prefix)+1 and actual[:-1]==prefix


class Bound:
    def __init__(self,backend,replay,info):
        require(backend.c==contract() and backend.goal=='isolate','Different engineering contract')
        self.backend,self.replay,self.info=backend,replay,info

    def grade(self,src,dest,role):
        if extension(src.read_bytes(),self.info['prefix']):
            return self.backend.grade(src,dest,role)
        dest.mkdir()
        (dest/'candidate.json').write_bytes(src.read_bytes())
        r=dict(source_sha256=sha(src),evaluation_role=role,category='invalid_submission',
               verification_complete=False,reward=None)
        save(dest/'result.json',r)
        return r

    def review(self,dest,role,h):
        src=dest/'candidate.json'
        require(sha(src)==h,'Wrong extension source')
        if extension(src.read_bytes(),self.info['prefix']):
            return self.replay(self.backend,dest,role,h)
        expected=dict(source_sha256=h,evaluation_role=role,category='invalid_submission',
                      verification_complete=False,reward=None)
        require(read(dest/'result.json')==expected and not (dest/'deployment.json').exists(),
                'Invalid extension reached hardware')
        return expected
