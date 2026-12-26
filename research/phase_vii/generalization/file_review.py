"""Report archived system checks separately from strict range-and-scope acceptance."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import re
import sys
from . import native,whole
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import pin,require


@lru_cache(None)
def functional(name,text):
    from research.phase_ii import swd
    import os
    # Do not compile arbitrary off-scope text. Require the original interface
    # and pass both the common screening rules and the task verifier.
    original=next(s[5] for s in native.examples() if s[0]==name)
    src=whole.ports.strip_comments(text)
    if not src.isascii() or ';' not in src or len(src)>16000:
        return 'screen'
    header,body=src.split(';',1)
    if re.findall(r'\w+|\S',header)!=re.findall(r'\w+|\S',original.split(';',1)[0]):
        return 'interface'
    if whole.policy(whole.design.HEADER+body):
        return 'screen'
    if name=='read':
        if swd.source_policy(src):
            return 'screen'
        observed=[swd.simulate(Path(os.environ['IV']),swd.material(k),src)['status'] for k in (1,9)]
        if 'compile_error' in observed:
            return 'compile_error'
        require(set(observed)<={'pass','counterexample'},'Inconclusive run')
        return 'pass' if observed==['pass','pass'] else 'transition_mismatch'
    return native.terminal(name,src)


def replay(runs,validate,prior=None):
    j=0
    for r in runs:
        for y,g in zip(r['result']['rows'],r['grade']['rows'],strict=True):
            src=y['text'].strip()
            require(y['id']==g['id'] and pin(src)==g['source'],'Different answer')
            record=dict(run=r['run'],id=y['id'],source=pin(src),strict=g['category'],truncated=y['stop']=='length')
            if validate:
                outcome=functional(y['id'].split('/')[0],src)
            else:
                outcome=prior[j]['system']
            require(record['strict']!='pass' or outcome=='pass','Lost original pass')
            yield dict(record,system=outcome)
            j+=1


def audit(runs,records,validate):
    out={}
    for record,prior in zip(replay(runs,validate,records),records,strict=True):
        require(record==prior,'System review changed')
        key=record['id'].split('/',1)[1]
        b=out.setdefault(record['run'],{}).setdefault(key,Counter())
        ok=record['system']=='pass'
        b.update(n=1,passed=ok,strict=record['strict']=='pass',truncated=record['truncated'],
                 extra=ok and record['strict']!='pass')
        b['system_'+record['system']]+=1
    return out


if __name__=='__main__':
    from .qualification import files
    name=sys.argv[1]
    require(name in ('native','inline'),'Unsupported series')
    records=list(replay(files(name),True))
    print(Counter(r['system'] for r in records))
    save(REPORT/(name+'-system.ndjson.gz'),records)
