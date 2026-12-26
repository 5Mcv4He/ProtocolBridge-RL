"""Which experiment detects a revision when only one sample is observable?

Programs replay the same two independent reset-to-observation measurements
in opposite windows. Never concatenate the underlying stateful input words.
"""
import sys
from pathlib import Path
from research.phase_vi.assets import require
from research.phase_vi.pipeline import write
from .archive import load

MODES = ('raw','reordered','flags','swapped')


def windows(row, mode):
    require(mode in MODES, 'Unknown display')
    x,y = row['pair']
    z = row['same']
    require(x != y, 'Expected separating test')
    for swap in (0,1):
        programs = [[(x,y),(z,z)][::1-2*(i^swap)] for i in (0,1)]
        displays = []
        for name,program in zip('AB', programs,strict=True):
            parts = []
            for slot,(a,b) in zip('PQ',program,strict=True):
                report = f'{a:03} vs {b:03}'
                if mode in ('flags','swapped'):
                    report = 'SAME' if a==b else 'DIFF'
                parts.append(f'{slot}={report}')
            if mode in ('reordered','swapped'):
                parts.reverse()
            displays.append(name+': '+', '.join(parts))
        for truth in (0,1):
            window = swap^truth
            require([i for i,p in enumerate(programs) if len(set(p[window]))==2]==[truth],
                    'Score by observed byte only')
            text = ('Two test programs. Each window compares RTL revisions. '+
                    ' | '.join(displays)+f". Only window {'PQ'[window]} is sampled. "+
                    'Which program detects a difference? Answer A or B.')
            yield dict(task=row['task'],mode=mode,swap=swap,truth=truth,text=text)


def route(panel,new):
    fit = [r for r in panel if r['split']=='fit'][:160]
    raw,flags = [[q for r in fit for q in windows(r,mode)] for mode in ('raw','flags')]
    fixed = [raw[i+j] for i in range(0,len(raw),4) for j in (0,3,0,3)]
    test = {'window-'+mode:[q for r in new for q in windows(r,mode)] for mode in MODES}
    return dict(train=dict(fixed=fixed,route=raw,flags=flags),test=test)


if __name__=='__main__':
    write(Path(sys.argv[1]),route(list(load('wave')),list(load('transfer'))))
