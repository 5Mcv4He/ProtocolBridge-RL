"""A simultaneous restart and read command carries no write data, even if wv is high."""
from pathlib import Path
from .restart import design, simulate, strip_comments
from .coverage import require

SECOND = 'c21d53fb26e81999e47033e5693da9b6d2ab8a332c75068013424d56f001cab1'


def material(restart, valid):
    rows = [
        (1,0,0,0,0,0,0,0,0,0,0,0),
        (0,0,0,1,0,0,0,0,0,0,0,0),
        (0,0,0,int(restart),0,int(valid),255,0,1,0,0,0),
        (0,0,0,0,0,0,0,0,0,0,1,0),
    ]
    # For the old-data policy even an actual write on the snapshot edge
    # is too late. The read returns zero checked lanes, regardless of rd.
    widths = (1,1,1,1,1,1,32,4,1,1,1,32)
    result = ('00000000000','10000000000','11000000000','11000000000')
    vectors = ''.join(''.join(f'{v:0{w}b}' for v,w in zip(r,widths,strict=True))+e+'\n'
                      for r,e in zip(rows,result,strict=True))
    bench = Path(design.__file__).with_name('monitor.sv').read_text().replace('N_ROWS','4')
    return bench,vectors,4


def programs(src):
    profile = design.Profile(False, False, True)
    old = 'if(wc && (dest==ra))'
    require(src.count(old) == 1, 'Wrong candidate')
    cases = {k:profile.program(k) for k in design.LEGAL}
    cases['submitted'] = src
    cases['research_edit'] = src.replace(old,"if(1'b0)")
    return cases


def controls(prefix, src):
    cases = programs(src)
    results = {}
    for k,s in cases.items():
        for restart in (False,True):
            for valid in (False,True):
                result = simulate(prefix,material(restart,valid),strip_comments(s))
                if k == 'submitted' and restart:
                    require(result['status']=='counterexample' and result['index']==3 and
                            result['actual']=='11111100011', 'Missing phantom word')
                else:
                    require(result['status']=='pass', 'Unexpected failure')
                results[k,restart,valid] = result['status']
    return results
