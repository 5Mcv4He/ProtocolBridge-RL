"""Turn failed receiver programs into directional fault-reproduction contracts."""
from dataclasses import dataclass
from pathlib import Path
import json

from . import cells, receiver
from .cells import generate, verify, fingerprint, require, v
from task_families.sampled_cell.session import Grader as ProgramGrader

GOALS = {'miss': (1,), 'extra': (0,), 'both': (1,0)}
DESCRIPTION = ('a false assertion (required 0, observed 1)',
               'a missed assertion (required 1, observed 0)')


@dataclass(frozen=True)
class Case:
    cell: generate.Cell
    origin: str
    faulty: str
    goal: str
    parent_tokens: int

    @property
    def name(self):
        return f'{self.cell.name}_{self.goal}_{self.origin.replace("-","_")}'

    def spec(self):
        contract = self.cell.spec().split('Each evaluation uses ')[1].split('Read both files')[0]
        rules = ' then '.join(DESCRIPTION[b] for b in GOALS[self.goal])
        return f"""# Reproduce the {self.cell.kind} controller defect

Each evaluation uses {contract}The implemented controller drives 1 when ANY printed term matches all
input bits, and drives 0 otherwise. A dash matches either bit. The terms are
fixed. From left to right both terms and test words use this order.

`{' '.join(self.cell.pins)}`

Faulty terms from a real submission

{json.dumps(verify.parse(self.cell,self.faulty.encode()))}

Find {rules}. Use only reset=0. Each word is an independent
snapshot. All other combinations are allowed. Supply exactly one concrete
{len(self.cell.pins)}-bit binary string per requested fault, in the order requested,
as a JSON array in witness.json (ASCII, at most 128 bytes). No wildcards.
Read the files, edit your test, run a public test and explicitly submit.
"""

    def solutions(self):
        bad = cells.failures(self.cell, self.faulty)
        require(bad, 'No observed mismatch')
        return {b: sorted(k for k in bad if k[3]=='0' and self.cell.truth(tuple(map(int,k)))==b)
                for b in GOALS[self.goal]}

    def input(self, valid):
        sols = self.solutions()
        return json.dumps([xs[0] if valid else '0'*len(self.cell.pins)
                           for xs in sols.values()])+'\n'

    def parse(self, raw):
        if len(raw)>128 or not raw.isascii():
            return
        try:
            words = json.loads(raw.decode('ascii'))
        except ValueError:
            return
        if (type(words) is list and len(words)==len(GOALS[self.goal]) and
                all(type(k) is str and len(k)==len(self.cell.pins) and
                    set(k)<={'0','1'} and k[3]=='0' for k in words)):
            return words


def catalog():
    for slot in receiver.assignment():
        data = v.read(receiver.ROOT/'cells'/(slot['trial']+'.json'))
        require(data['slot']==slot, 'Parent drift')
        row = cells.analyze(data)
        if row['reward']!=0:
            continue
        for goal in GOALS:
            case = Case(generate.Cell(slot['kind']),row['trial'],data['submission'],goal,row['tokens'])
            if all(case.solutions().values()):
                require(any(k not in xs for k,xs in zip(case.parse(case.input(False).encode()),
                                                         case.solutions().values())), 'Solved seed')
                yield case


class Grader(ProgramGrader):
    def __init__(self, case, prefix=None):
        super().__init__(case.cell,prefix)
        self.case = case
        self.source['witness.py'] = v.sha(Path(__file__))

    def evaluate(self, path, role):
        case = self.case
        require(role in verify.MODES and self.source==Grader(case).source
                and self.bank==v.sha(verify.BANK),'Verifier drift')
        base = dict(task_id=case.name, source_sha256=v.sha(path), evaluation_role=role,
                    method='witness-v1', bank=self.bank, verifier=self.source,
                    parent=fingerprint(case.faulty))
        words = case.parse(path.read_bytes())
        if words is None:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        bench = verify.material(self.cell,role)[0].split('integer i;')[0]
        require('decide dut(' in bench and 'initial' not in bench,'Monitor drift')
        bench += 'initial begin\n'
        obligations = list(zip(GOALS[case.goal],words))
        if role=='terminal':
            obligations.reverse()
        expected = dict(status='pass', observations=len(words))
        solutions = case.solutions()
        for i,(b,key) in enumerate(obligations):
            code = 2 if b else 1
            bench += f""" pins={len(key)}'d{int(key,2)}; #1;
 if ({{want,got}}!==2'd{code}) begin
   $display("DIFF {i} polarity {code} %h",{{want,got}});
   $finish;
 end
"""
            if expected['status']=='pass' and key not in solutions[b]:
                want = self.cell.truth(tuple(map(int,key)))
                actual = int(any(all(p in ('-',x) for p,x in zip(term,key))
                                 for term in json.loads(case.faulty)))
                expected = dict(status='counterexample',index=i,check='polarity',
                                expected=str(code),actual=str(2*want+actual))
        bench += f' $display("COMPLETE {len(words)}"); $finish;\nend\nendmodule\n'
        rtl = verify.render(self.cell,verify.parse(self.cell,case.faulty.encode()))
        obs = verify.challenge.simulate(self.prefix,(bench,'',len(words)),rtl)
        require({k:x for k,x in obs.items() if k not in ('compile_s','simulation_s')}==expected,
                'Simulated polarity disagrees with enumeration')
        ok = expected['status']=='pass'
        return dict(base,reward=int(ok),category='pass' if ok else 'insufficient_detection',
                    verification_complete=ok,bench=fingerprint(bench),source_rtl=fingerprint(rtl),
                    observation=obs)

    def grade(self,path,dest,role):
        dest.mkdir()
        copy = dest/'witness.json'
        copy.write_bytes(path.read_bytes())
        result = self.evaluate(copy,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,source):
        from task_families.sampled_cell.session import stable
        result = v.read(dest/'result.json')
        require(result['source_sha256']==source and
                stable(result)==stable(self.evaluate(dest/'witness.json',role)), 'Receipt drift')
        return result


def materialize(case, root, prefix=None):
    files = {}
    root.mkdir(parents=True,exist_ok=True)
    for name,text in [('spec.md',case.spec()), ('witness.json',case.input(False))]:
        p = root/name
        if not p.exists():
            p.write_bytes(text.encode())
        require(p.read_bytes()==text.encode(), 'Changed material')
        files[name] = p
    meta = dict(task_id=case.name,deliverable='witness.json')
    return meta,files,Grader(case,prefix),Grader.replay


def controls(case):
    yield 'start',case.input(False),0
    yield 'valid',case.input(True),1
    yield 'invalid',json.dumps(['1'*len(case.cell.pins)]*len(GOALS[case.goal])),None
    if case.goal=='both':
        a,b = json.loads(case.input(True))
        yield 'duplicate',json.dumps([a,a]),0
        yield 'reversed',json.dumps([b,a]),0


def policies(pool, size=10):
    """Declare memberships on parent data only. Overlaps share one future outcome."""
    def key(c):
        return fingerprint('W1-receiver-20261218/'+c.name)
    require(len({c.name for c in pool})==len(pool)>=size,'Invalid pool')
    orders = {'shuffle':sorted(pool,key=key),
              'parent_cost':sorted(pool,key=lambda c:(c.parent_tokens,key(c))),
              'rare':sorted(pool,key=lambda c:(min(map(len,c.solutions().values())),key(c)))}
    ordered = []
    while len(ordered)<size:
        def priority(c):
            return (sum(d.cell==c.cell for d in ordered),sum(d.goal==c.goal for d in ordered),
                    sum(d.origin==c.origin for d in ordered),key(c))
        ordered.append(min((c for c in pool if c not in ordered),key=priority))
    orders['breadth'] = ordered
    return {k:[c.name for c in order[:size]] for k,order in orders.items()}


def allocation(pool):
    picks = policies(pool)
    for i,c in enumerate(sorted(pool,key=lambda c:fingerprint('order-W1/'+c.name))):
        g = Grader(c)
        identity = dict(kind=c.cell.kind,task=c.name,origin=c.origin,goal=c.goal,
                        parent=fingerprint(c.faulty),spec=fingerprint(c.spec()),
                        initial=fingerprint(c.input(False)),bank=g.bank,verifier=v.api.digest(g.source))
        yield dict(identity,condition=v.api.digest(identity),trial=f'witness-{i:02d}',
                   policies=[k for k,names in picks.items() if c.name in names],arm='A',
                   limits=vars(v.Limits(4,False)),feedback='category')
