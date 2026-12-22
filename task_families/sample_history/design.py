"""One pin contract, two engineering roles and six starting points."""
from dataclasses import dataclass
from task_families.transaction_paths.design import Contract, decl, require
from . import timebase, decimator, retention

DEVICES = (timebase, decimator, retention)
LEGAL = ('primary','alternate')
STARTS = ('design','scaffold','shared','rewrite','state','compound')


@dataclass(frozen=True)
class Sample(Contract):
    def __post_init__(self):
        require(self.mode in self.device.RULES, 'Unknown rule')

    @property
    def device(self):
        return next(x for x in DEVICES if x.FAMILY==self.family)

    @property
    def inputs(self):
        return self.device.INPUTS

    @property
    def outputs(self):
        return self.device.OUTPUTS

    def spec(self):
        task = ('Build an independent scoreboard. got_* are observed device outputs and '
                'may be corrupted independently, including on reset. Drive bad exactly '
                'when any observed output differs. Advance from true inputs only.'
                if self.observer else 'Implement the device. Drive all outputs every cycle.')
        return f"""{task}
Sample inputs and required outputs immediately before each rising clock
edge. State changes on that edge. All input combinations are legal.
The first sample has rst asserted. Active high synchronous rst dominates,
clears all state and forces zero device outputs in that same cycle.

{self.device.TEXT}
{self.device.RULES[self.mode]}

Deliver target.sv, one synthesizable ASCII SystemVerilog module (at most
24000 bytes). Use the exact ordered interface below. No directives, system
calls, delays, hierarchy, external files, additional modules, initial blocks,
loops, typedefs or functions.
{self.header}endmodule
"""

    def source(self, kind):
        require(kind in STARTS+LEGAL, 'Unknown starter')
        text = self.header
        if kind!='design':
            if self.observer:
                text += ''.join(decl('', w, n).strip()+';\n' for w,n in self.outputs)
            text += self.device.rtl(self.mode, kind)
            if self.observer and kind!='scaffold':
                text += 'assign bad = '+' || '.join(f'(got_{n} != {n})' for _,n in self.outputs)+';\n'
        return text+'endmodule\n'


def objects():
    for d in DEVICES:
        for mode in d.RULES:
            for observer in (False, True):
                yield Sample(d.FAMILY, mode, observer)
