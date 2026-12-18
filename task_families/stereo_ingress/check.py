"""A serial scoreboard plus an isolated control check over all declared input valuations."""
from functools import lru_cache
from pathlib import Path
from itertools import product
from research.phase_ii import challenge,intervention as v
from research.phase_ii.audit import require,fingerprint
from research.phase_iii.assignment_guard import allowed
from task_families.lin_service import logic
from task_families.sampled_cell.session import stable
from . import stream
from .contract import INPUTS, OUTPUTS


def isolated(c,b):
    reset,start,end,now,previous,config,select,valid,busy,read,protected,flag,clear = b
    if reset:
        return (0,0,0)
    ready = valid and end and select==(previous if c.lag else now)
    collision = bool(ready and busy and not read)
    drop = collision and (c.retention=='drop' or (c.retention=='guard' and protected))
    if collision and clear:
        pending = int(not c.clear_wins)
    elif clear:
        pending = 0
    else:
        pending = collision or flag
    return (config if start else select,int(ready and not drop),int(pending))


def bits(seq):
    return ''.join(str(int(i)) for i in seq)


@lru_cache(maxsize=40)
def table(c,role):
    serial = tuple(stream.sequence(c,role))
    injected = []
    for vbits in product((0,1),repeat=len(INPUTS)):
        if vbits[1] and vbits[2]:
            continue
        injected.append((vbits,0,isolated(c,vbits),None))
    for b,_,goal,_ in serial:
        require(isolated(c,b)==goal,'Word-level and control oracles disagree')
    require(len(injected)==6144,'State enumeration drift')
    if role=='terminal':
        injected.reverse()
    if role=='heldout':
        injected = injected[1::2]+injected[::2]
    return serial,tuple(injected)


def pack(entry):
    b,bit,goal,word = entry
    return bits((*b,bit,*goal,int(word is not None)))+format(word or 0,'08b')


@lru_cache(maxsize=40)
def material(c,role):
    serial,local = table(c,role)
    vectors = ''.join(pack(z)+'\n' for z in serial+local)
    size = len(serial)+len(local)
    tb = Path(__file__).with_name('monitor.sv').read_text()
    return tb.replace('N_TRACE',str(len(serial))).replace('N_ROWS',str(size)),vectors,size


def parse(raw):
    if not allowed(raw):
        raise logic.Invalid('ambiguous operator')
    return logic.parse(raw,INPUTS,OUTPUTS)


def circuit(trees):
    assignments = '\n'.join('assign '+k+' = '+logic.render(t)+';' for k,t in zip(OUTPUTS,trees,strict=True))
    return f"module policy(input {','.join(INPUTS)},output {','.join(OUTPUTS)});\n{assignments}\nendmodule\n"


def first_error(c,role,trees):
    serial,local = table(c,role)
    for n,(b,_,goal,_) in enumerate(serial+local):
        env = dict(zip(INPUTS,b,strict=True))
        actual = tuple(logic.evaluate(t,env) for t in trees)
        if actual!=goal:
            return dict(status='counterexample',check='serial' if n<len(serial) else 'isolated',
                        index=n,expected='%x'%int(bits(goal),2),actual='%x'%int(bits(actual),2))
    return dict(status='pass',observations=len(serial)+len(local))


def identity():
    root = Path(__file__).parent
    source = list(root.glob('*.py'))+[root/'monitor.sv',Path(logic.__file__),
             Path(challenge.__file__),Path(__file__).parents[2]/'research/phase_iii/assignment_guard.py']
    return {str(p.relative_to(root.parents[1])):v.sha(p) for p in source}


class Grader:
    def __init__(self,c,prefix=None):
        self.c,self.prefix = c,prefix
        self.files = identity()

    def evaluate(self,path,role):
        require(self.files==identity() and role in ('public','terminal','heldout'),'Wrong version or role')
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=v.sha(path),
                    verifier=self.files,method='serial-audio-mailbox-1')
        try:
            trees = parse(path.read_bytes())
        except logic.Invalid:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        rtl = circuit(trees)
        monitor = material(self.c,role)
        expected = first_error(self.c,role,trees)
        obs = challenge.simulate(self.prefix,monitor,rtl)
        require({k:z for k,z in obs.items() if k not in ('compile_s','simulation_s')}==expected,
                f"Unconfirmed role {role} for {self.c.name}: {obs!r} vs {expected!r}")
        good = obs['status']=='pass'
        return dict(base,reward=int(good),category='pass' if good else 'transition_mismatch',
                    verification_complete=good,bench=fingerprint(monitor[0]),vectors=fingerprint(monitor[1]),
                    emitted=fingerprint(rtl),observation=obs)

    def grade(self,path,dest,role):
        dest.mkdir()
        copy = dest/'policy.sv'
        copy.write_bytes(path.read_bytes())
        result = self.evaluate(copy,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'policy.sv',role)),
                'Source or receipt drift')
        return r
