"""Convert actually observed public repair tradeoffs into independent review tasks."""
from functools import lru_cache
import json
from task_families.patch_review import contract
from . import change_sets as cs
from .exchange import v,require,fingerprint

ROOT = cs.keep.ROOT


def pair(row):
    profile = row['profile']
    doc = v.read(ROOT/profile/(row['trial']+'.json'))
    slot = doc['slot']
    text = doc['initial'][doc['task']['deliverable']]
    versions = []
    for e in doc['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            text = a['content']
        if e['action_index']==row['first' if not versions else 'after']['action']:
            require(a['tool']=='test' and e['observation']['source_sha256']==fingerprint(text),
                    'Wrong tested version')
            versions.append(cs.table(profile,slot,text))
            if len(versions)==2:
                break
    left,right = versions
    c = left[-1]
    require(left[1]==right[1] and row['pair']==cs.measure(left[0],right[0]),
            'Past result incompatible')
    if profile=='keep-study':
        pins = tuple(c.pins)
        rule = 'Bits of pins, most significant first: '+' '.join(pins)+'. Output b is the decision.\n'
        rule += 'Each evaluation uses'+cs.keep.pair.sv.spec(c).split('Each evaluation uses')[1].split('Read both files')[0]
    else:
        pins = tuple(c.inputs)
        rule = 'The serial front end'+c.spec().split('serial front end')[1].split('Deliver exactly')[0]
    return contract.Review(row['trial'],profile,slot['kind'],slot.get('variant'),pins,rule.strip(),
                           left[2],right[2],frozenset(left[0]),frozenset(right[0]))


@lru_cache(maxsize=1)
def inventory():
    out = {}
    for raw in (ROOT/'decision-transitions.jsonl').read_text().splitlines():
        r = json.loads(raw)
        if r['pair'] and r['pair']['cleared'] and r['pair']['added']:
            doc = v.read(ROOT/r['profile']/(r['trial']+'.json'))
            cs.confirm(cs.observe(r['profile'],doc),r)
            item = pair(r)
            require(item.minimum>=1 and item.name not in out,'Duplicate or vacuous')
            out[item.name] = item
    require(len(out)==53,'Wrong parent inventory')
    return out


def acceptance(t):
    return v.api.digest([t.pins,sorted(x for x,d in t.changes.items() if d==t.minimum)])


@lru_cache(maxsize=1)
def selected():
    out = []
    for profile in cs.PROFILES:
        targets,distances,kinds = set(),set(),set()
        items = [t for t in inventory().values() if t.profile==profile
                 and t.minimum<max(t.changes.values())]
        for _ in range(6):
            t = min((t for t in items if acceptance(t) not in targets),
                    key=lambda x:(x.kind in kinds,x.minimum in distances,
                                  -len(set(x.changes.values())),x.parent))
            targets.add(acceptance(t))
            distances.add(t.minimum)
            kinds.add(t.kind)
            out.append(t)
    return out


def allocation():
    from task_families.patch_review import verify
    for b in range(2):
        for i,t in enumerate(selected()):
            for k,a in enumerate('AB' if (i+b)%2==0 else 'BA'):
                key = dict(task=t.name,kind=t.kind,variant=t.variant,origin=t.parent,
                           profile_source=t.profile,acceptance=acceptance(t),
                           initial=fingerprint(t.encode(t.target)),spec=fingerprint(t.spec(a=='B')),
                           verifier=v.api.digest(verify.identity(t)))
                yield dict(key,trial=f'patch-{b}-{i:02d}-{k}',condition=v.api.digest(key),block=b,
                           arm=a,limits=vars(v.Limits(4,False)),feedback='category')


def materialize(slot,root,prefix=None):
    from task_families.patch_review import verify
    t = inventory()[slot['task']]
    require(t in selected() and slot['verifier']==v.api.digest(verify.identity(t)) and
            slot['origin']==t.parent and slot['acceptance']==acceptance(t),'Incorrect case')
    folder = root/slot['condition']
    folder.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text,key in [('spec.md',t.spec(slot['arm']=='B'),'spec'),
                          ('witness.json',t.encode(t.target),'initial')]:
        path = folder/name
        if not path.exists():
            path.write_bytes(text.encode())
        require(v.sha(path)==fingerprint(text)==slot[key],'Changed package')
        files[name] = path
    return dict(task_id=t.name,deliverable='witness.json'),files,verify.Grader(t,prefix),verify.Grader.replay
