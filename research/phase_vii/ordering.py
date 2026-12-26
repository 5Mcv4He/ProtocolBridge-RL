"""Follow-up to the given-word floor. Reduce prediction to assignment or format conversion."""
from pathlib import Path
import json
import random
import sys

from research.phase_vi.sequences import Sequence, WORDS, fresh, ports, pin, require
from research.phase_vi.pipeline import read, write
from .follow import Variant


def decompose(v, root):
    out = root/'ordering'
    order = []
    rng = random.Random(292)
    for name in read(root/'probes/order.json')[::4]:
        gate = read(root/'probes'/name/'gate')
        job = Sequence(**read(v/'allpairs'/gate['base']/'job'))
        x,y = fresh(job.ref),fresh(job.second)
        i = next(i for i in range(len(x)) if x[i]!=y[i])
        fields = [int(x[i],2),int(y[i],2)]
        hint = 'One shortest input word is '+json.dumps(WORDS[i])+'. All shortest solutions still count.\n'
        unordered = 'For that word the two packed decimal outputs in ascending order are '
        unordered += json.dumps(sorted(fields))+'. Determine which belongs to A and which to B.\n'
        labeled = 'Measured output buses before decimal conversion for that word:\n'
        labeled += f'B (MSB first): {y[i]}\nA (MSB first): {x[i]}\n'
        checks = [job.grade(json.dumps([WORDS[i], *s])) for s in (fields[::-1],fields)]
        require([r[0] for r in checks]==[0,1], 'Assignment not identifiable')
        pair = []
        for kind, report in [('unordered',unordered),('binary_report',labeled)]:
            j = Variant(vars(job),kind,hint+report)
            write(out/j.name/'job',vars(j))
            write(out/j.name/'gate',dict(name=j.name,base=job.name,spec=pin(j.spec()),
                start=pin(j.initial()),family=gate['family'],parents=j.parents,results=checks))
            pair.append(j.name)
        rng.shuffle(pair)
        order.extend(pair)
    write(out/'order.json',{'sort'+str(i//8):order[i:i+8] for i in range(0,len(order),8)})


if __name__=='__main__':
    decompose(*map(Path,sys.argv[1:]))
