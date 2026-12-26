"""Matched exposure controls. Four examples per optimizer step."""
import random
import sys
from pathlib import Path

from research.phase_vi.pipeline import read, write
from .evidence import cases


def material(panel):
    train = {}
    test = {}
    fit = [r for r in panel if r['split']=='fit'][:160]
    for mode in ('direct', 'bits', 'select', 'chain', 'reverse', 'blind'):
        for split in ('development', 'external'):
            test[f'{split}-{mode}'] = [q for row in panel if row['split']==split for q in cases(row, mode)]
        if mode in ('reverse','blind'):
            continue
        paired = [q for r in fit for q in cases(r, mode)]
        train[mode] = paired
        control = paired.copy()
        random.Random(9243).shuffle(control)
        train[mode+'-shuffle'] = control
        # Fixed observation for each task, retaining both labels by swapping A/B.
        train[mode+'-repeat'] = [paired[i+j] for i in range(0,len(paired),4) for j in (0,3,0,3)]
    return dict(train=train, test=test)


if __name__=='__main__':
    write(Path(sys.argv[2]), material(read(Path(sys.argv[1]))))
