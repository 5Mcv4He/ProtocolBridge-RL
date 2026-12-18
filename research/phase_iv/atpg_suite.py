"""Create compact parallel production tests for a fixed gate-level design."""
from dataclasses import asdict
from functools import lru_cache
from task_families.pin_atpg import design as c, verify as check
from .audio_suite import v, require, fingerprint


@lru_cache(maxsize=1)
def inventory():
    return {p.name:p for p in c.targets()}


ORIGINS = ('blank','omit','long','expected')


def spec(p):
    return f"""Create a compact manufacturing test for a {p.role}.

{p.netlist()}
Submit patterns.json as a JSON array of at most {len(c.optimum(p))} strings.
Each string contains exactly {len(p.pins)} binary input digits, one ASCII space
and {len(p.outputs)} expected binary output digits. No wildcards. Use ASCII,
at most 4096 bytes. Pin order is left to right as printed:
inputs  {' '.join(p.pins)}
outputs {' '.join(p.outputs)}

Every expected value must agree with the fault-free netlist. Jointly
detect all {len(p.sites)} single stuck faults on the primary pins. Consider
each input or output separately, permanently forced to 0 or to 1.
An input fault overrides the applied bit before all its fanouts. An output
fault changes only the observed bit. Internal nodes are not fault sites.
A vector detects a fault when at least one output differs from the fault-free
response for that vector. All binary stimuli are allowed. No sequential state.

The initial file may be empty, contain incomplete or excessive patterns,
or include incorrect expected responses. Replace the whole array. You may
change all rows. Order does not matter and duplicates consume capacity.
"""


def start(p,k):
    if k=='long':
        rows = check.json.loads(check.encode(p,k))
        return check.json.dumps(rows[2:]+rows[:2],indent=2)+'\n'
    return check.encode(p,k)


def describe(p,k):
    require(k in ORIGINS,'Unknown start')
    row = dict(task=p.name,kind='pin_atpg',origin=k,initial=fingerprint(start(p,k)),
               spec=fingerprint(spec(p)),verifier=v.api.digest(check.identity()),bank=fingerprint(p.netlist()))
    return dict(row,condition=v.api.digest(row))


def allocation(tests=4):
    for j in range(len(ORIGINS)):
        for i,p in enumerate(inventory().values()):
            s = describe(p,ORIGINS[(i+j)%len(ORIGINS)])
            yield dict(**s,trial=f'pin-{tests}-{j}-{i}',feedback='category',
                       limits=asdict(v.Limits(tests,False)),arm=f'T{tests}')


def materialize(slot,root,prefix=None):
    p = inventory()[slot['task']]
    k = slot['origin']
    require(describe(p,k).items()<=slot.items(),'Stale source')
    root.mkdir(parents=True,exist_ok=True)
    files = {}
    for name,text in [('spec.md',spec(p)),('patterns.json',start(p,k))]:
        f = root/name
        if not f.exists():
            f.write_bytes(text.encode())
        require(f.read_bytes()==text.encode(),'Changed material')
        files[name] = f
    return dict(task_id=p.name,deliverable='patterns.json'),files,check.Grader(p,prefix),check.Grader.replay
