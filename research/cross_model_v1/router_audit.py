"""Check the response-ownership capsule's actual vectors, pin parser and coverage."""
import hashlib
import json
import re
import subprocess
import sys
from task_families.router_v3.toolchain import check, observed
from .episode import read, sha
from .transport import require

# Imported from the source-checked package, never from candidate directories.
PARSER = """
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from verifier.task002.campaign import interpret
folder=Path(sys.argv[1])
cases=json.loads((folder/'cases.json').read_text())
results=json.loads((folder/'result.json').read_text())['cases']
for case,r in zip(cases,results):
    p=folder/case['name']
    v=interpret((p/'simulation.log').read_text(),r['simulation_exit'],case)
    v.update(name=case['name'],requirements=case['requirements'])
    if v!=r:raise ValueError('Different pin verdict')
"""


def review(b,d,role,source):
    r=read(d/'result.json')
    cases=read(b.inputs[role])
    require(read(d/'cases.json')==cases and sha(d/'cases.json')==r['suite_sha256']
            and sha(d/'bridge.sv')==source and r['required_cases']==[c['name'] for c in cases]
            and not r.get('compile_reused'),'Wrong router test or source')
    cfg=read(b.config)
    inputs=read(d/'runtime.json')['inputs']
    base=b.package/'verifier/task002'
    config={k:v for k,v in cfg.items() if k not in ('variant','remote_root')}
    expected={p.name:sha(p) for p in base.glob('*.sv')}
    expected.update(candidate=source,campaign=sha(base/'campaign.py'),
                    build_configuration=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest())
    require(set(inputs)==set(expected)|{'environment_entry'} and expected.items()<=inputs.items(),
            'Changed router build')
    if r['category']=='compile_error':
        log=(d/'compile.log').read_text()
        errors=re.findall(r'Error-\[.*?(?=\nError-|\Z)',log,re.S)
        require(r['compile_exit'] and errors and all('bridge.sv' in e[:300] for e in errors)
                and not re.search(r'LICENS|Cannot find',log) and r['reward']==0 and not r['cases'],
                'Unattributed compilation error')
        return
    runs=r['cases']
    require(dict(read(d/'runtime.json'),execution_adapter='router-deployment-v1')==read(d/'backend.json') and r['compile_exit']==0
            and 0<len(runs)<=len(cases),'Missing build or simulation')
    for c,v in zip(cases,runs):
        loc=d/c['name']
        lines=''.join('%d %08x %08x %x %d %d %d %d %d %d %d\n'%tuple(row) for row in c['rows'])
        require(v['name']==c['name'] and read(loc/'result.json')==v and (loc/'vectors.txt').read_text()==lines,
                'Changed router scenario')
        check(observed((loc/'simulation.log').read_text()),cfg['toolchain'])
    subprocess.run([sys.executable,'-I','-B','-c',PARSER,str(d.resolve())],cwd=b.package,check=True,timeout=60)
    require(all(v['reward']==1 for v in runs[:-1]) and
            all(r[k]==runs[-1][k] for k in ('reward','category')),'Changed final verdict')
    if r['reward']==1:
        require(r['verification_complete'] and len(runs)==len(cases) and all(
            r[k]==sum(v['scoreboard'][k] for v in runs) for k in ('planned','checked','aborted')),
            'Incomplete router checks')
        if role!='public':
            bins={b for v in runs if v['name'].startswith('strobe_cross') for b in v['cross_bins']}
            expected={'target=%d strobe=%d order=%d error=%d wait=%d stall=%d'%(t,s,o,e,w,a)
                      for t in range(3) for s in range(16) for o in range(3)
                      for e in range(2) for w in range(3) for a in range(2)}
            require(expected<=bins and r['functional_cross']==dict(required=len(expected),
                    observed=len(expected),missing=[]),'Incomplete ownership interaction coverage')
    else:
        require(r['failed_case']==runs[-1]['name'],'Unattributed failure')
