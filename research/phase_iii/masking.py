"""Ask for a discriminating input rather than editing a faulty state equation."""
from functools import lru_cache
from task_families.service_interaction import case, verify
from .exchange import v,require,fingerprint

POLICY = 'public_mismatch_flags_v1'
INITIAL = '[]\n'


@lru_cache(maxsize=1)
def inventory():
    return {t.name:t for t in case.cases()}


def allocation():
    for block in range(2):
        for i,t in enumerate(inventory().values()):
            key = dict(task=t.name,kind=t.c.kind,variant=t.c.variant,origin='empty',
                       goal=t.goal,spec=fingerprint(t.spec()),initial=fingerprint(INITIAL),
                       verifier=v.api.digest(verify.identity()))
            for j,arm in enumerate('AF' if (block+i)%2==0 else 'FA'):
                yield dict(key,condition=v.api.digest(key),trial=f'mask-{block}-{i:02d}-{j}',
                           block=block,arm=arm,limits=vars(v.Limits(4,False)),
                           feedback=POLICY if arm=='F' else 'category')


def materialize(slot,root,prefix=None):
    t = inventory()[slot['task']]
    require(slot['goal']==t.goal and slot['spec']==fingerprint(t.spec()) and
            slot['initial']==fingerprint(INITIAL) and
            slot['verifier']==v.api.digest(verify.identity()),'Changed objective')
    folder = root/slot['condition']
    folder.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text in [('spec.md',t.spec()),('witness.json',INITIAL)]:
        f = folder/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(f.read_bytes()==text.encode(),'Changed start')
        files[name] = f
    return dict(task_id=t.name,deliverable='witness.json'),files,verify.Grader(t,prefix),verify.Grader.replay


def attach(s,slot):
    t = inventory()[slot['task']]
    require(s.actions==0 and s.filename=='witness.json' and s.task['task_id']==t.name and
            v.sha(s.work/'spec.md')==fingerprint(t.spec()),'Wrong signature profile')
    base = s.handle

    def handle(action):
        obs = base(action)
        if obs.get('status')=='FAIL':
            f = s.work/s.filename
            require(action==dict(tool='test') and obs['category']=='insufficient_detection'
                    and v.sha(f)==obs['source_sha256'] and obs is s.trace[-1]['observation'],
                    'Wrong public result')
            flags = case.signature(case.outcome(t.c,t.parse(f.read_bytes())))
            receipt = s.out/f'public-{s.actions:02d}'/'result.json'
            if receipt.exists():
                item = v.read(receipt)
                require(item['evaluation_role']=='public' and item['source_sha256']==v.sha(f)
                        and item['signature']==flags,'Unbound flags')
            obs['observed_mismatch_TPB'] = flags
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = handle
