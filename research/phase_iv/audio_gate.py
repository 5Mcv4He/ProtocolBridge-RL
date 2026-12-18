"""Recover both simulators' control matrix and recompute every expectation."""
import json
import re

from . import audio_suite as a
from .audio_suite import require, fingerprint, c, check

ROOT = a.audio_wire.ROOT
ROLES = ('terminal','public','heldout')


def matrix():
    for obj in a.inventory().values():
        for label in c.LEGAL+c.FAULTS:
            text = c.program(obj,label)
            trees = check.parse(text.encode())
            module = check.circuit(trees)
            for role in ROLES:
                bench,vec,_ = check.material(obj,role)
                obs = check.first_error(obj,role,trees)
                expected = label in c.LEGAL
                require((obs['status']=='pass')==expected,'Invalid control')
                if not expected:
                    mask = int(obs['expected'],16)^int(obs['actual'],16)
                    require(obs['check']=='serial' and
                            mask in ({1} if label=='clear_order' else
                                     {2} if label=='retention' else {1,2,3}),
                            'Wrong detection mechanism')
                yield dict(task=obj.name,label=label,role=role,reward=int(expected),
                           initial=fingerprint(text),source=fingerprint(module),
                           bench=fingerprint(bench),vectors=fingerprint(vec),result=obs)


def timing(r):
    return all(0<r[k]<180 for k in ('compile_seconds','run_seconds'))


def audit(report):
    require(report['verifier']==check.identity() and report['bank']==a.v.sha(ROOT/'audio.json'),
            'Changed origin')
    controls = {}
    for item,expected in zip(report['open'],matrix(),strict=True):
        require(expected.items()<=item.items() and timing(item),'Open control drift')
        if item['role']=='terminal':
            controls[item['task'],item['label']] = item
    for z,(obj,label,_) in zip(report['industrial'],a.commercial(),strict=True):
        r = controls[obj.name,label]
        require(all(z[k]==r[k] for k in ('task','label','source','bench','vectors'))
                and r['result'].items()<=z.items() and z['compile_exit']==z['run_exit']==0
                and timing(z) and all(re.fullmatch('[a-f0-9]{64}',z[k+'_sha256'])
                                      for k in ('compile','run')),'VCS control drift')
    for result,slot in zip(report['sessions'],a.allocation(),strict=True):
        require(result['condition']==slot['condition'] and
                all(re.fullmatch('[a-f0-9]{64}',result[k]) for k in ('trace','outcome')),
                'Different SDK start')
    for name in ('open','industrial'):
        rows = report[name]
        yield dict(engine=name,runs=len(rows),compile=round(sum(r['compile_seconds'] for r in rows),3),
                   execute=round(sum(r['run_seconds'] for r in rows),3))


if __name__=='__main__':
    print(list(audit(json.loads((ROOT/'stereo.json').read_text()))))
