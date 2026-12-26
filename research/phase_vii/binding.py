"""Adversarial label ordering after the fixed-order pilot. Independent of the held-out labels."""
from pathlib import Path
import random
import sys
from research.phase_vi.pipeline import read, write
from .corpus import material
from .evidence import cases


def bind(panel):
    data = material(panel)
    fit = [x for x in panel if x['split']=='fit'][:160]
    paired = []
    alternate = []
    for i, item in enumerate(fit):
        normal = list(cases(item, 'direct'))
        reverse = list(cases(item, 'reverse'))
        # Same displayed values, opposite correct label. Both observations are mandatory.
        j = 2*(i%2)
        paired.extend(normal[j:j+2]+reverse[2-j:4-j])
        alternate.extend(normal if i%2 else reverse)
    for i in range(0, len(paired), 4):
        assert [x['truth'] for x in paired[i:i+4]] == [0,1,0,1]
        for a,b in ((0,3),(1,2)):
            text = paired[i+a]['text']
            assert text.replace('A=', 'X=').replace('B=', 'A=').replace('X=', 'B=') == paired[i+b]['text']
    shuffle = paired.copy()
    random.Random(9243).shuffle(shuffle)
    data['train'].update(binding=paired, randomized=shuffle, alternate=alternate)
    return data


if __name__ == '__main__':
    write(Path(sys.argv[2]), bind(read(Path(sys.argv[1]))))
