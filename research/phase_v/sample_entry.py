"""Operator-side sample history registry. See sample_release for later model observations."""
from pathlib import Path

from research.phase_iv6.coverage import digest, read, require
from . import sample_gate, screen_gate
from .channels import Bank
from .text_bank import TextBank

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v/sample-history'
PANEL = '94b8d931b5c55f4672a90c63cd96308ff36a00034fc3c7d12609158e74c30293'


class Pinned:
    def receipts(self):
        return [DATA/f'{self.stem}-{kind}.jsonl' for kind in ('open','vcs')]

    def entries(self):
        for item,slot,problem in super().catalog():
            if self.stem=='screen':
                item = dict(item,activity='fault_isolation' if problem.goal=='diagnose' else 'fault_detection')
            yield dict(item,partition='engineering_controls', mechanism=problem.family), slot, problem

    def catalog(self):
        path = DATA/'panel.jsonl'
        require(digest(path)==PANEL, 'Changed panel')
        expected = [r for r in read(path) if r['file']==self.filename]
        actual = list(self.entries())
        require(expected==[dict(i,slot=s) for i,s,_ in actual], 'Task drift')
        yield from actual


class DeviceBank(Pinned,Bank):
    filename = 'target.sv'

    def audit(self,prefix=None,replay=False):
        path = DATA/'tables.jsonl'
        require(digest(path)=='402f280ca2ca44c5c6755d7a2d92cde85aae8ac57fe0b2b8d2f2973c26acb654' and
                list(read(path))==list(sample_gate.tables()), 'Changed reference machine')
        super().audit(prefix,replay)


class ScreenBank(Pinned,TextBank):
    def audit(self,prefix=None,replay=False):
        path = DATA/'controls.jsonl'
        require(digest(path)=='978f35e9b5df836374efa4057aaab56e4711bff53c824b42145758464683a472',
                'Changed program controls')
        if replay:
            require(list(read(path))==list(screen_gate.controls(prefix)), 'Program grade drift')
        super().audit(prefix,replay)


DEVICES = DeviceBank(sample_gate,'sample',
                     '5aa3373d04d2d621ea6966cf6cdd03d6c06caa905914a0ba7d1ae9cce390d3d7',
                     '4c97501b30285677b31f169acd8be7cf9b9c76d674b383f68dda6c56b6aca735')
SCREENS = ScreenBank(screen_gate,'screen',
                     '82f51eb39b358414edc5e512ac87a5e6f645828f2f6eb78337da082812ae04ed',
                     'f876d49c510aa1b83d33f91d98797e263038f16c6eb685c45383ac96110819cc','stimulus.json','fault_detection')
