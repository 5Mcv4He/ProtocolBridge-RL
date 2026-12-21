"""Diagnose a real synthesis report or deliver a cost-minimal partition manifest."""
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
import json
from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read
from . import cells

ROOT = Path(__file__).resolve().parents[2]/'experiments/phase-v'
OPEN = ROOT/'mapping-open.jsonl'
DC = ROOT/'mapping-dc.jsonl'
STARTS = ('generate','repair')
CODES = dict(clean='ok',bypass='disconnected',hold='storage',both='both',wrong='logic')
GOALS = ('diagnose','minimum','separate')


def objects():
    for design in cells.DESIGNS:
        for goal in GOALS:
            yield Task(design,goal)


@dataclass(frozen=True)
class Task:
    design: str
    goal: str
    family = 'mapped_netlist_audit'

    def __post_init__(self):
        require(self.design in cells.DESIGNS and self.goal in GOALS,'Unknown partition problem')

    @property
    def name(self):
        return f'{self.design}_{self.goal}_partition_v1'

    def parts(self):
        rows = []
        for case,r,i in zip(cells.cases(),read(OPEN),read(DC),strict=True):
            if case[0]!=self.design:
                continue
            net,m = r['open_net'],i['structure']
            require(cells.key(*case)==r['task']==i['control'],'Bad report join')
            row = [list(case[1]),int(m['CELLS']),int(m['REGISTERS']),int(m['QUAL']),
                   int(net['control']),int(r['observation']['status']=='pass')]
            rows.append((fingerprint(r['source']),row,case))
        return sorted(rows)

    def spec(self):
        table = '\n'.join(f'{j} '+','.join(map(str,r[0]))+' '+' '.join(map(str,r[1:]))
                          for j,(_,r,_) in enumerate(self.parts()))
        goal = """Audit every row. Submit a JSON array of labels in row order.
Use "both" for storage with the control disconnected, "storage" for
storage with the control connected, "disconnected" for missing control
without storage. For remaining rows use "logic" on functional mismatch,
"ok" otherwise. Report all structural defects even on functional mismatch."""
        if self.goal!='diagnose':
            extra = (' Exactly two blocks are required, each driving two outputs.'
                     if self.goal=='separate' else ' Any number of blocks may be used.')
            goal = f"""Deliver the partition as a JSON array of distinct integer row IDs.
Use only rows with no storage, both control paths present and matching
function. Drive outputs 0,1,2,3 each exactly once.{extra}
Minimize total mapped cells. Ties accepted. Rows are indivisible.
Blocks remain separate after assembly and share the same inputs."""
        return f"""# {self.design} partition audit
A four-output combinational function is split across precompiled blocks.
No output may depend on previous inputs. Every output must respond to
qual, the active-high output enable. These are measured report extracts:
id outputs cells registers combinational_path control_path matches
{table}
Cells and registers are counts after mapping. Registers include latches.
combinational_path indicates qual in the backwards output cone up to
the first storage boundary. control_path also follows storage enables
and data inputs in the independent open synthesis graph. Use this latter
column to decide whether qual is disconnected. matches compares simulated
output to required function. The three flags use 1 for yes and 0 for no.

{goal}
Write partition.json. ASCII JSON, at most 1024 bytes. Public and final
checks enforce the same requirements. Existing entries may be replaced.
"""

    def feasible(self):
        parts = self.parts()
        legal = [j for j,(_,_,case) in enumerate(parts) if case[2]=='clean']
        for size in range(2,3 if self.goal=='separate' else 5):
            for ids in combinations(legal,size):
                if sorted(pin for j in ids for pin in parts[j][2][1])==list(range(4)):
                    yield sum(parts[j][1][1] for j in ids),list(ids)

    def source(self,k):
        require(k in STARTS+('answer','alternate'),'Unknown manifest')
        if k=='generate':
            return '[]\n'
        if self.goal=='diagnose':
            a = [CODES[z[2]] for _,r,z in self.parts()]
            if k=='repair':
                a = ['logic' if x=='both' else 'disconnected' if x=='storage' else x for x in a]
            return json.dumps(a,indent=2 if k=='alternate' else None)+'\n'
        _,a = min(self.feasible())
        if k=='repair':
            a = a[:-1]
        return json.dumps(a[::-1] if k=='alternate' else a)+'\n'

    def assemble(self,ids):
        """After acceptance, emit independent partitions with no shared internal nets."""
        parts = self.parts()
        body = ['module assembled(input [3:0] a,b,input qual,output [3:0] result);']
        sources = []
        for j in ids:
            case = parts[j][2]
            wires = ','.join(f'result[{i}]' for i in reversed(case[1]))
            body.append(f'block{j} p{j}(a,b,qual,{{{wires}}});')
            sources.append(cells.rtl(*case).replace('module target(',f'module block{j}('))
        return '\n'.join(body+['endmodule']+sources)
