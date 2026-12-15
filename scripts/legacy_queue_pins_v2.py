"""Separate the write offer cursor from total acceptance during simultaneous queue pressure."""
from hashlib import sha256
from pathlib import Path

from scripts import legacy_capsule_pins_v1 as base
from task_families.diagnostics_v3.pool import ROOT, sha, require, read, HOME


def render(spec):
    require('aw' in spec and 'ar' in spec, 'Only queue capsules')
    src = base.render(spec)
    for old,new in (
        ('integer cycle,', 'integer accepted_aw=0;\n  integer cycle,'),
        ('if(s_wvalid && s_wready)', 'if(s_awvalid && s_awready) accepted_aw <= accepted_aw+1;\n    if(s_wvalid && s_wready)'),
        ('s_awvalid=offered<','s_awvalid=accepted_aw<'),
        ('+4*offered;', '+4*accepted_aw;')):
        require(src.count(old)==1,'Ambiguous driver')
        src = src.replace(old,new)
    return src


def design(config):
    original = HOME/'transfer-pin2-plan.json'
    proof = HOME/'transfer-partial.json'
    require(read(proof)['plan']==sha(original) and read(original)['config']==sha(config),
            'Wrong original challenge')
    source = read(original)['sources']
    require(all(sha(ROOT/k)==h for k,h in source.items()),'Changed parent')
    source[str(Path(__file__).resolve().relative_to(ROOT))] = sha(__file__)
    items = {k:v for k,v in read(original)['objects'].items() if 'aw' in v['spec']}
    for row in items.values():
        row['bench'] = sha256(render(row['spec']).encode()).hexdigest()
    require(len(items)==4,'Unexpected queue count')
    return dict(parent=sha(proof),sources=source,objects=items,config=sha(config),builds=8,simulations=8,
                window=sha(HOME/'window.json'),scope='Only the AW offer cursor changes. '
                'Rebuild all four queue pairs. Recheck total handshakes and every pin with the same observer.')


def challenge(folder,config,target,frozen,before=None):
    # Keep the frozen checker and launch path unmodified. Bind the new driver
    # only for this invocation, without modifying the module other callers use.
    from types import FunctionType
    require(design(config)==frozen,'Unfrozen driver')
    invoke = FunctionType(base.challenge.__code__,dict(base.challenge.__globals__,render=render))
    return invoke(folder,config,target,frozen,before)
