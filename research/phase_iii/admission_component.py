"""Offer a sampled sideband bit while preserving all original service obligations."""
from functools import lru_cache
from itertools import permutations,product
from pathlib import Path

from task_families.sampled_service import verify as base
from . import assignment_guard as guard
from .exchange import require,v,fingerprint

cat,core,logic = base.cat,base.core,base.logic
FAULTS = ('fast_assumed','policy','both')
X = 'arrived'
MODULE = "wire arrived; assign arrived = launch & (~slow | late);\n"


@lru_cache(maxsize=1)
def table():
    a,b = base.rx.timing()
    rows = []
    for launch,slow,late in product(range(2),repeat=3):
        measured = int(launch and (a,b)[slow] < (2+late)*10000)
        rows.append(measured)
    require(rows==[0,0,0,0,1,1,0,1],'Unqualified local component')
    return tuple(rows)


def spec(c,arm):
    require(arm in ('A','T','H'),'Unknown study arm')
    text = c.spec()+'\nSeparate XOR and complement. XNOR operators ^~ and ~^ are out of scope.\n'
    if arm!='A':
        text += '\nLocal characterization, prior to applying any service rules:\n'
        text += 'launch slow late | sampled enable\n'
        for i,out in enumerate(table()):
            text += ' '.join(f'{i:03b}')+f' | {out}\n'
    if arm=='H':
        text += ('One extra one-bit wire named arrived is available for use in expressions. '
                 'It carries exactly the sampled enable bit in that table. '
                 'It is read-only. All original inputs and outputs are unchanged.\n')
    return text


def identity():
    return dict(guard=guard.identity(),service=base.identity(),component=v.sha(Path(__file__)))


def allocation():
    version = v.api.digest(identity())
    for b in range(2):
        for i,c in enumerate(cat.family()):
            for j,origin in enumerate(FAULTS):
                src = cat.program(c,origin)
                parent = dict(task=c.name,kind=c.kind,variant=c.variant,origin=origin,
                              initial=fingerprint(src),verifier=version)
                order = list(permutations('ATH'))[(i+j*2)%6]
                for n,arm in enumerate(order if not b else reversed(order)):
                    key = dict(parent,spec=fingerprint(spec(c,arm)))
                    yield dict(key,condition=v.api.digest(key),matching=v.api.digest(parent),
                               trial=f'component-{b}-{i}-{j}-{n}',block=b,arm=arm,
                               limits=vars(v.Limits(4,False)),feedback='category')


def parse(c,src,arm):
    if not guard.allowed(src):
        raise logic.Invalid('operator')
    return logic.parse(src,c.inputs+([X] if arm=='H' else []),c.outputs)


def errors(c,nodes):
    bad = {}
    sampled = table()
    for i,bits in enumerate(c.rows()):
        env = dict(zip(c.inputs,bits,strict=True))
        env[X] = sampled[i%8]
        got = tuple(logic.evaluate(t,env) for t in nodes)
        want = c.expected(bits)
        if got!=want:
            bad[i] = want,got
    return bad


def prediction(bad,role):
    require(role in base.rx.MODES,'Unknown role')
    n = 2048
    for j in range(n):
        i = j^(j>>1) if role=='heldout' else n-1-j if role=='terminal' else j
        if i in bad:
            a,b = bad[i]
            return dict(status='counterexample',index=j,check='decision',
                        expected=str(core.code(a)),actual=str(core.code(b)))
    return dict(status='pass',observations=n)


class Grader(base.Grader):
    def __init__(self,c,arm,prefix):
        super().__init__(c,prefix)
        self.arm = arm
        self.binding = identity()

    def evaluate(self,path,role):
        c = self.c
        require(identity()==self.binding and role in base.rx.MODES,'Changed scorer')
        info = dict(task_id=c.name,source_sha256=v.sha(path),evaluation_role=role,
                    method='component-wire-1',arm=self.arm,verifier=v.api.digest(self.binding))
        try:
            nodes = parse(c,path.read_bytes(),self.arm)
        except logic.Invalid:
            return dict(info,reward=None,category='invalid_submission',verification_complete=False)
        expected = prediction(errors(c,nodes),role)
        dut = core.circuit(c,nodes)
        if self.arm=='H':
            header,body = dut.split('\n',1)
            dut = header+'\n'+MODULE+body
        bench = cat.monitor(c,role)
        z = base.rx.challenge.simulate(self.prefix,bench,dut)
        require({k:x for k,x in z.items() if k not in ('compile_s','simulation_s')}==expected
                and v.sha(path)==info['source_sha256'],'Independent monitor disagreement')
        good = expected['status']=='pass'
        return dict(info,category='pass' if good else 'transition_mismatch',reward=int(good),
                    verification_complete=good,bench=fingerprint(bench[0]),emitted=fingerprint(dut),
                    checked=2048 if good else z['index']+1,observation=z)


def materialize(slot,root,prefix=None):
    c = cat.Contract(slot['kind'],slot['variant'])
    require(slot['verifier']==v.api.digest(identity()) and c.name==slot['task']
            and slot['origin'] in FAULTS,'Unbound condition')
    d = root/slot['condition']
    d.mkdir(exist_ok=True,parents=True)
    files = {}
    for name,text,key in [('spec.md',spec(c,slot['arm']),'spec'),
                          ('policy.sv',cat.program(c,slot['origin']),'initial')]:
        f = d/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(slot[key]==fingerprint(text)==v.sha(f),'Different component material')
        files[name] = f
    g = Grader(c,slot['arm'],prefix)
    return dict(task_id=c.name,deliverable='policy.sv'),files,g,Grader.replay


def reference(c,arm):
    if arm=='H':
        return cat.controls.program(c.core,'reference').replace('selected','(selected & arrived)')
    return cat.program(c,'reference')
