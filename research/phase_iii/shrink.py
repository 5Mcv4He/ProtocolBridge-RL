"""Separate search length from first pairwise difference on real failing traces."""
from functools import lru_cache
from task_families.trace_shrink import contract as ct, verify
from . import reduction as red
from .exchange import v,require,fingerprint

CAUSE = 'deletion_class_v1'
FIRST = 'deletion_pair_first_v1'


@lru_cache(maxsize=1)
def inventory():
    bank = {}
    for name,r in red.seeds().items():
        t = ct.Contract(red.wave.inventory()[name],r['text'])
        require((t.minimum==len(r['language'][0]))==bool(r['reducible']),'Different optimum')
        bank[t.name] = t
    return bank


def allocation():
    for b in range(2):
        for i,t in enumerate(inventory().values()):
            c = t.case
            seed = red.seeds()[c.name]
            order = 'ACDB' if b==0 else 'BDCA'
            for j in range(4):
                arm = order[(j-i if b else i+j)%4]
                known = arm in 'BD'
                key = dict(task=t.name,kind=c.c.kind,variant=c.c.variant,origin=seed['parent'],
                           parent_action=seed['action'],capture=fingerprint(t.raw),
                           spec=fingerprint(t.spec(known)),initial=fingerprint(t.start()),
                           verifier=v.api.digest(verify.identity(t)))
                yield dict(key,condition=v.api.digest(key),trial=f'shrink-{b}-{i:02d}-{j}',
                           arm=arm,block=b,limits=vars(v.Limits(4,False)),
                           feedback=FIRST if arm in 'CD' else CAUSE)


def materialize(slot,root,prefix=None):
    t = inventory()[slot['task']]
    require(slot['capture']==fingerprint(t.raw) and slot['verifier']==v.api.digest(verify.identity(t)),
            'Wrong capture or verifier')
    folder = root/slot['condition']
    folder.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text,h in [('spec.md',t.spec(slot['arm'] in 'BD'),slot['spec']),
                        ('keep.json',t.start(),slot['initial'])]:
        f = folder/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(v.sha(f)==h==fingerprint(text),'Changed start')
        files[name] = f
    return dict(task_id=t.name,deliverable='keep.json'),files,verify.Grader(t,prefix),verify.Grader.replay


def attach(s,slot):
    t = inventory()[slot['task']]
    require(s.actions==0 and s.filename=='keep.json' and s.task['task_id']==t.name and
            v.sha(s.work/'spec.md')==slot['spec'],'Wrong trace')
    previous = s.handle

    def handle(action):
        obs = previous(action)
        if obs.get('status')=='FAIL':
            f = s.work/s.filename
            require(action==dict(tool='test') and obs['category']=='insufficient_detection'
                    and v.sha(f)==obs['source_sha256'] and obs is s.trace[-1]['observation'],
                    'Unbound diagnostic')
            idx = t.parse(f.read_bytes())
            category = t.result(idx)
            require(category in ('long','collision'),'Wrong failing result')
            receipt = s.out/f'public-{s.actions:02d}'/'result.json'
            if receipt.exists():
                r = v.read(receipt)
                h,_ = red.wave_review.evidence(t.case,t.sequence(idx))
                require(r['evaluation_role']=='public' and r['source_sha256']==v.sha(f)
                        and r['evidence_sha256']==h and r['observation']['cause']==category,
                        'Wrong waveform')
            obs['diagnosis'] = ('not_all_distinct' if category=='collision' else
                                'all_distinct_but_too_long')
            if slot['feedback']==FIRST:
                obs['first_output_difference_in_reduced_cycles'] = dict(zip(
                    ('correct_vs_A','correct_vs_B','A_vs_B'),t.domain[idx],strict=True))
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle
