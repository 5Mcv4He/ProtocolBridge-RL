"""An ablation with byte-identical public stimuli and expected outputs across rules."""
from functools import lru_cache
from pathlib import Path
import sys
from research.phase_iv6.coverage import digest, require
from . import verify, score, design


@lru_cache(maxsize=6)
def schedule(d):
    modes = tuple(d.RULES)
    require(len(modes)==2,'Expected paired rules')
    states = [None,None]
    rows = []
    for word in score.drivers(d,modes[0],'public'):
        steps = [d.step(mode,s,word) for mode,s in zip(modes,states,strict=True)]
        if steps[0][1]!=steps[1][1]:
            # A reset keeps length constant and prevents contamination of the suffix.
            word = d.RESET
            steps = [d.step(mode,s,word) for mode,s in zip(modes,states,strict=True)]
        require(steps[0][1]==steps[1][1], 'Unresolved disagreement')
        states = [x[0] for x in steps]
        rows.append((score.pins.bits(d.INPUTS,word),score.pins.bits(d.OUTPUTS,steps[0][1])))
    return tuple(rows)


@lru_cache(maxsize=12)
def public(c):
    bench, vectors, count = score.material(c,'public')
    rows = schedule(c.device)
    lines = [x+y for x,y in rows]
    if c.observer:
        # Keep the existing corruption masks, including their zero positions.
        original = vectors.splitlines()
        off = len(rows)
        require(len(original)==2*off,'Unexpected number of observations')
        lines = [line+'0' for line in lines]
        for i,(x,y) in enumerate(rows):
            clean, disturbed = original[i], original[off+i]
            mask = int(clean[len(x):-1],2)^int(disturbed[len(x):-1],2)
            got = format(int(y,2)^mask,f'0{len(y)}b')
            lines.append(x+got+str(int(mask!=0)))
    require(len(lines)==count,'Different public budget')
    return bench,'\n'.join(lines)+'\n',count


def material(c, role):
    return public(c) if role=='public' else score.material(c,role)


class Grade(verify.Grade):
    method = 'sample-common-public-1'
    steps = sys.modules[__name__]

    @classmethod
    def identity(cls):
        files = super().identity()
        for mod in (verify,score):
            path = Path(mod.__file__)
            files[str(path.relative_to(Path(__file__).parents[2]))] = digest(path)
        return files
