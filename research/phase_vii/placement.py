"""Report location × numeral representation. Preserve every byte of the DUTs."""
import json
from pathlib import Path
import random
import sys
from dataclasses import asdict
from research.phase_vi.pipeline import read,write
from research.phase_vi.sequences import pin,require,Sequence,fresh,WORDS
from .follow import Variant


class Layout(Variant):
    def spec(self):
        if self.kind.endswith('_tail'):
            return self.parent().spec()+'\n'+self.report
        return super().spec()


def prepare(root):
    out = root/'placement'
    order = []
    rng = random.Random(671)
    for v in sorted((root/'ordering').glob('*/job')):
        loaded = read(v)
        if loaded['kind']!='binary_report':
            continue
        gate = read(v.parent/'gate')
        j = Sequence(**loaded['base'])
        x,y = fresh(j.ref),fresh(j.second)
        i = next(k for k in range(len(x)) if x[k]!=y[k])
        hint = 'One shortest input word is '+json.dumps(WORDS[i])+'. All shortest solutions still count.\n'
        require(loaded['report']==hint+'Measured output buses before decimal conversion for that word:\n'
                +f'B (MSB first): {y[i]}\nA (MSB first): {x[i]}\n','Unmatched intervention')
        decimal = (hint+'Measured output buses after decimal conversion for that word:\n'
                   +f'B (decimal): {int(y[i],2)}\nA (decimal): {int(x[i],2)}\n')
        block = []
        for mode in ('binary_tail','decimal_head','decimal_tail'):
            job = Layout(loaded['base'],mode,loaded['report'] if mode=='binary_tail' else decimal)
            write(out/job.name/'job',asdict(job))
            write(out/job.name/'gate',dict(gate,name=job.name,spec=pin(job.spec())))
            block.append(job.name)
        rng.shuffle(block)
        order.extend(block)
    require(len(order)==48, 'Missing matched controls')
    write(out/'order.json',{'layout'+str(i//6):order[i:i+6] for i in range(0,len(order),6)})


if __name__=='__main__':
    prepare(Path(sys.argv[1]))
