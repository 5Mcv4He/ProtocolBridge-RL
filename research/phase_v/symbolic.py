"""Reset-relative bounded comparison of frozen Standard synchronous deliveries."""
from dataclasses import dataclass
from pathlib import Path
import re

from research.phase_ii.audit import fingerprint, require
from task_families.transaction_paths.score import slices
from verification_components.rtl_interface_v1.ports import strip_comments
from . import response_report, replay, suite, workbench, catalog

DEPTH = 12


@dataclass
class Check:
    key: str
    task: object
    bank: str
    label: str
    text: str
    prior: int

    @property
    def design(self):
        return workbench.BANKS[self.bank].engine.design

    def reference(self, i):
        return self.task.source(self.design.LEGAL[i])

    @property
    def inputs(self):
        p = self.task
        return p.inputs+([(w,'got_'+n) for w,n in p.outputs] if p.observer else [])

    @property
    def outputs(self):
        return [(1,'bad')] if self.task.observer else self.task.outputs

    def identity(self):
        return dict(key=self.key,task=self.task.name,bank=self.bank,role=self.label,
                    prior=self.prior,source=fingerprint(self.text),
                    reference=fingerprint(self.reference(0)),spec=fingerprint(self.task.spec()))

    def miter(self):
        n = sum(w for w,_ in self.inputs)
        m = sum(w for w,_ in self.outputs)
        require(self.inputs[0]==(1,'rst'),'Expected active high reset')
        def module(src, name):
            changed, count = re.subn(r'\bmodule\s+target\s*\(',f'module {name}(',strip_comments(src))
            require(count==1,'Unexpected top')
            return changed
        def instance(name,bus):
            return name+' u'+bus+'(clk,'+','.join([*slices('stimulus',self.inputs),
                                                     *slices(bus,self.outputs)])+');'
        return '\n'.join([module(self.reference(0),'gold'),module(self.text,'testee'),
            f'module compare(input clk, input [{n-1}:0] stimulus, output rst, output mismatch);',
            f'assign rst = stimulus[{n-1}];',f'wire [{m-1}:0] x,y;',
            instance('gold','x'),instance('testee','y'),
            'assign mismatch = x != y;', 'endmodule',''])


def panel():
    inventory = {x['trial']:x for x in response_report.load('maps')}
    items = {i['key']:i for i in suite.roster() if i.get('bank') in catalog.CLOCKED}
    seen = set()
    for doc in replay.documents():
        slot = doc['slot']
        trial = slot['trial']
        if trial not in inventory:
            continue
        row = inventory.pop(trial)
        item = items[row['key']]
        k = item['bank']
        engine = workbench.BANKS[k].engine
        p, = (p for p in engine.design.objects() if p.name==row['task'])
        text = doc['submission']
        grade = engine.Grade(p)
        require(slot==dict(item['slot'],trial=trial) and slot['task']==p.name and
                fingerprint(text)==row['source'] and not grade.policy(text) and
                slot['verifier']==suite.v.api.digest(grade.files),'Changed submission or evaluator')
        if p.name not in seen:
            seen.add(p.name)
            yield Check(p.name+'_alternate',p,k,'alternate',p.source(engine.design.LEGAL[1]),1)
            yield Check(p.name+'_compound',p,k,'compound',p.source('compound'),0)
        yield Check(trial,p,k,'submission',text,row['current'])
    require(not inventory and len(seen)==len(items),'Incomplete panel')


def script(name, depth=DEPTH):
    return f"""design -reset
read_verilog -sv {name}.sv
prep -top compare -flatten
memory_map
opt
check -assert
sat -seq 2 -set-at 1 rst 1 -set-at 2 rst 0 -show rst
sat -seq {depth} -set-at 1 rst 1 -prove mismatch 0 -show stimulus -show mismatch -timeout 25
"""


def decode(text, width, depth=DEPTH):
    require(text.count('SAT solving finished - model found:')==1,'Missing reset release')
    success = text.count('SAT proof finished - no model found: SUCCESS!')
    fail = text.count('SAT proof finished - model found: FAIL!')
    if 'timeout' in text.lower() and success+fail==0:
        return dict(status='inconclusive')
    require(success+fail==1,'Ambiguous proof')
    if success:
        return dict(status='bounded_match')
    values = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields)==5 and fields[1] in (r'\mismatch',r'\stimulus') and fields[0].isdigit():
            key = int(fields[0]),fields[1][1:]
            require(key not in values and set(fields[-1])<={'0','1'},'Invalid SAT model')
            values[key] = fields[-1]
    require(len(values)==2*depth,'Missing pin trace')
    seq = [values[t,'stimulus'] for t in range(1,depth+1)]
    bad = [t-1 for t in range(1,depth+1) if values[t,'mismatch']=='1']
    require(bad and seq[0][0]=='1' and all(len(x)==width for x in seq),'Bad witness')
    return dict(status='witness',inputs=seq,indices=bad)
