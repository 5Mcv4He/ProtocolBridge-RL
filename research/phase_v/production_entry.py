"""Deliver the test program or diagnose the measured device without access to the oracle."""
from pathlib import Path
import sys

from research.phase_iv6.coverage import require,read,digest
from . import production_gate as programs,retest_gate as retest
from .channels import main
from .text_bank import TextBank

DATA = Path(__file__).resolve().parents[2]/'experiments/phase-v/production-test'
PINS = {
    'program-controls':'6939bfd885bfc5ce0369a415e866cf36326f908845a559223bad6d2f32b818be',
    'retest-controls':'f367930a4432532042b23a1b427019277e4c09037403858b08647f89e8d46975',
    'catalogue':'9dc48286722354fe83b21d91b57b93dc0727ec306a5412b89f63b75c6d2edd8a',
    'comparison':'814f3346bca3d2250f01b3c938fa520e199782f81b3bebeeb2c38ae4d28c1fd4',
}


class Bank(TextBank):
    def receipts(self):
        return [DATA/f'{self.stem}-{k}.jsonl' for k in ('open','vcs')]

    def audit(self,prefix=None,replay=False):
        super().audit(prefix,replay)
        index,generate = ('catalogue',programs.catalogue) if self.stem=='program' else (
                           'comparison',retest.comparison)
        for name in (index,self.stem+'-controls'):
            path = DATA/(name+'.jsonl')
            require(digest(path)==PINS[name],'Changed evidence')
            if name==index or replay:
                expected = generate() if name==index else self.engine.controls(prefix)
                require(list(read(path))==list(expected),'Coverage drift')

    def catalog(self):
        path = DATA/'panel.jsonl'
        require(digest(path)=='ab822be6071d4ef1148628386f8890e883fcafe52f0ea7b435b676d73cd37b24',
                'Changed production panel')
        approved = [r for r in read(path) if r['file']==self.filename]
        current = list(self.entries())
        require(approved==[dict(i,slot=s) for i,s,_ in current],'Unqualified task or verifier')
        yield from current

    def entries(self):
        for item,slot,job in super().catalog():
            if self.stem=='program' and job.objective=='isolate':
                item = dict(item,activity='fault_isolation')
            yield item,slot,job


PROGRAM = Bank(programs,'program',
               '2f2f7ca1a3845f24c65a45f19ab90978ea6ed58920975513b8c326e79080a3d3',
               '34e06f21ffa6341644a8259be5c28b261cfb88b86c4d1be132d2e11480d57b18',
               'stimulus.json','pattern_generation')
RETEST = Bank(retest,'retest',
              '24d17380756fecf11857a2eb733ec26b692395e32d37c1fd5658959c558e755d',
              'b9024f3a68e87ddaef348f1796e902e0779dc97765c24e9f850eea68a67e13b2',
              'diagnosis.json','fault_diagnosis')


if __name__=='__main__':
    if sys.argv[1:2]==['retest']:
        del sys.argv[1]
        main(RETEST)
    else:
        main(PROGRAM)
