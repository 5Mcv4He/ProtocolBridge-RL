"""Complement the original page grader with every single-bit corruption of a valid trailer."""
from dataclasses import asdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from research.phase_ii import challenge
from . import bit_walk,consumer,progress,trailer
from .matched import v,require,fingerprint

GATE = consumer.ROOT/'sweep-controls.json'
NEW = 'trailer-3-matched-r1-0-flash-4-scaffold'


def vectors(role):
    tb,public,n = bit_walk.material()
    if role=='public':
        return tb,public,n
    rows = []
    for bias in {'terminal':(7,198),'heldout':(34,199)}[role]:
        data = b'ONFI'+bytes((x+bias)%256 for x in range(250))
        crc = bit_walk.tail_check.checksum(data)
        for i in range(-1,16):
            value = crc if i<0 else crc^(1<<i)
            rows.append(data+value.to_bytes(2,'little'))
    return tb,''.join(f'{x:02x}\n' for row in rows for x in row),n


class Grader(trailer.Grader):
    method = 'page-checksum-all-bits-1'

    @classmethod
    def identity(cls):
        return {**super().identity(),**{'research/phase_iv5/'+p.name:v.sha(p)
                 for p in (Path(__file__),Path(bit_walk.__file__))}}

    def evaluate(self,path,role):
        result = super().evaluate(path,role)
        if result['reward']==1 or result['category']=='transition_mismatch':
            sample = challenge.simulate(self.prefix,vectors(role),path.read_text())
            failure = sample['status']=='counterexample'
            require(sample['status']=='pass' or (failure and sample['check']=='publish'
                    and 0<=sample['index']<34),'Incomplete bit sweep')
            result['sweep'] = {k:x for k,x in sample.items() if k not in ('compile_s','simulation_s')}
            if failure:
                result.update(reward=0,verification_complete=False,category='transition_mismatch')
                if role=='public':
                    bit = sample['index']%17-1
                    result['checked'] = dict(page_end='clean' if bit<0 else 'single_bit_corruption',
                                             bit_lsb_zero=None if bit<0 else bit,
                                             observed_done_bad_pending=sample['actual'])
        return result


def seeds():
    yield from trailer.cases()
    r,d = next((r,d) for r,d in consumer.read('trailer',set()) if r['trial']==NEW)
    require(r['public_gap'] and r['reward']==0 and fingerprint(d['submission'])==r['source'],
            'Changed failure')
    p = trailer.page_path.a.inventory()[r['task']]
    yield p,d['initial']['spec.md'],dict(parent=NEW,text=d['submission'],sha=r['source'])


def controls(prefix=None):
    for p,spec,r in seeds():
        g = Grader(p,prefix)
        for name,src in [('negative',r['text']),('linear',p.program('linear')),
                         ('parallel',p.program('parallel'))]:
            with TemporaryDirectory() as tmp:
                f = Path(tmp)/'target.sv'
                f.write_text(src)
                for role in trailer.ROLES:
                    z = g.evaluate(f,role)
                    hit = z['sweep'].get('index')
                    require(z['reward']==int(name!='negative') and
                            (hit is not None)==(name=='negative') and
                            (hit is None or hit%17!=0),'Wrong checksum result')
                    yield dict(parent=r['parent'],control=name,source=v.sha(f),role=role,
                               first_case=hit,reward=z['reward'],verifier=v.api.digest(g.files),
                               spec=fingerprint(spec),input=v.api.digest(vectors(role)))


def catalog():
    gate = v.read(GATE)
    require(len(gate)==63,'Incomplete sweep')
    for p,spec,r in seeds():
        verifier = v.api.digest(Grader.identity())
        checks = [x for x in gate if x['parent']==r['parent']]
        require(len(checks)==9 and all(x['verifier']==verifier and x['spec']==fingerprint(spec)
                and x['input']==v.api.digest(vectors(x['role'])) and
                x['reward']==int(x['control']!='negative') and
                x['source']==(r['sha'] if not x['reward'] else fingerprint(p.program(x['control'])))
                for x in checks) and len({(x['control'],x['role']) for x in checks})==9,
                'Mismatched gate')
        z = dict(task=p.name,origin='failure_repair',kind='page_acyclic',spec=fingerprint(spec),
                 initial=r['sha'],parent_trial=r['parent'],verifier=verifier)
        yield dict(z,condition=v.api.digest(z),bank=v.sha(GATE)),p,spec,r['text']


def panel():
    items = list(catalog())
    rng = Random(4559)
    for i in range(4):
        for s,*_ in rng.sample(items,len(items)):
            for policy in rng.sample(['class','event'],2):
                yield dict(s,trial=f"sweep-{i}-{s['parent_trial']}-{policy}",arm=policy,
                           policy=policy,adapter=v.sha(Path(__file__)),feedback='category',
                           limits=asdict(v.Limits(2,False,actions=16,requests=16)))


def materialize(s,root,prefix=None):
    item,p,spec,text = next(x for x in catalog() if x[0]['condition']==s['condition'])
    require(item.items()<=s.items() and s['policy'] in ('class','event')
            and s['adapter']==v.sha(Path(__file__)),'Changed page binding')
    root.mkdir(exist_ok=True,parents=True)
    files = {}
    for k,raw in [('spec.md',spec),('target.sv',text)]:
        path = root/k
        if not path.exists():
            path.write_bytes(raw.encode())
        require(v.sha(path)==fingerprint(raw),'Changed starter')
        files[k] = path
    return dict(task_id=p.name,deliverable='target.sv'),files,Grader(p,prefix),Grader.replay


def attach(session,slot):
    from research.phase_iii import observe
    observe.attach(session,slot)
    if slot['policy']=='class':
        return
    require(slot['policy']=='event','Unknown policy')
    base,judge = session.handle,session.grader
    signals = {}

    def grade(path,dest,role):
        z = judge(path,dest,role)
        if role=='public' and 'checked' in z:
            require(z['source_sha256']==v.sha(path) and z['evaluation_role']=='public'
                    and z['reward']==0,'Unbound public observation')
            signals[z['source_sha256']] = z['checked']
        return z

    def handle(action):
        z = base(action)
        if action.get('tool')=='test' and z.get('status')=='FAIL' and z['source_sha256'] in signals:
            z['page_observation'] = signals[z['source_sha256']]
            v.save(session.out/'trace.json',session.trace)
        return z
    session.grader,session.handle = grade,handle


def adapters():
    live,replay = progress.adapters()
    live.attach = replay.attach = attach
    return live,replay
