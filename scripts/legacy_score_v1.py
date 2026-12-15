"""Audit the full historical X2P-001 campaign without importing the working verifier."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from scripts.legacy_material_v1 import ROOT, git
from task_families.diagnostics_v3.pool import HOME, read, require, sha

REV = '8d5586777bf2e397ebdfed67c557ccb432316516'
FREEZE = ROOT/'experiments/industrial-v3/agent/freeze.json'
TASK = 'axil_to_apb4_001'


def snapshot(folder, create=False):
    folder = Path(folder).resolve()
    files = read(FREEZE)['files']
    if create:
        folder.mkdir(parents=True)
    for name, digest in files.items():
        loc = folder/name
        if create:
            data = git('show', REV+':'+name)
            require(sha256(data).hexdigest() == digest, 'Wrong revision')
            loc.parent.mkdir(parents=True, exist_ok=True)
            with loc.open('xb') as stream:
                stream.write(data)
        require(sha(loc) == digest and not loc.is_symlink() and loc.resolve() == loc, 'Snapshot mismatch')
    actual = {str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file() and p.suffix != '.pyc'}
    require(actual == set(files), 'Extraneous snapshot files')
    return folder


def suite_check(folder, root, public, seed):
    """Execute only the trusted pinned parser in an isolated import path."""
    code = '''
import json,sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from verifier.campaign import interpret, suite
root=Path(sys.argv[1])
cases=suite(sys.argv[2]=='True',int(sys.argv[3]))
if json.loads((root/'cases.json').read_text())!=cases:raise ValueError('Campaign changed')
items=[]
for case in cases:
 p=root/case['name']
 r=json.loads((p/'result.json').read_text())
 text=''.join('%d %08x %08x %x %d %d %d %d %d %d %d\\n'%tuple(row) for row in case['rows'])
 if text!=(p/'vectors.txt').read_text():raise ValueError('Different simulation input')
 observed=interpret((p/'simulation.log').read_text(),r['simulation_exit'],case)
 observed.update(name=case['name'],requirements=case['requirements'])
 if observed!=r:raise ValueError('Parser mismatch')
 items.append(r)
 if r['reward']!=1:break
print(json.dumps(items))
'''
    raw = subprocess.check_output([sys.executable, '-I', '-B', '-c', code, str(root.resolve()), str(public),
                                   str(seed)], cwd=snapshot(folder), timeout=30)
    return json.loads(raw)


def verify(folder, root, digest, public=False, seed=20261124):
    result = read(root/'result.json')
    require(result['public'] == public and result['source_sha256'] == digest == sha(root/'bridge.sv')
            and sha(root/'cases.json') == result['suite_sha256'] and result['compile_exit'] == 0,
            'Build or source differs')
    require(read(root/'runtime.json')['inputs'] == read(root/'backend.json')['inputs'] ==
            dict(candidate=digest, **{n:sha(folder/'verifier/v3'/n) for n in ('tb.sv','vip.sv')}),
            'Unexpected executable inputs')
    checked = suite_check(folder, root, public, seed)
    require(result['cases'] == checked and result['reward'] == checked[-1]['reward']
            and result['category'] == checked[-1]['category'], 'Verdict differs')
    logs = []
    for item in checked:
        log = root/item['name']/'simulation.log'
        require(re.findall(r'Compiler version (\S+); Runtime version (\S+);', log.read_text()) ==
                [('O-2018.09-SP2_Full64',)*2], 'Version mismatch')
        logs.append(sha(log))
    if result['reward'] == 1:
        require(result['verification_complete'] and len(checked) == (17 if public else 22)
                and sum(v['scoreboard']['planned'] for v in checked) == (132 if public else 2868),
                'Incomplete campaign')
        if not public:
            bins = {b for c in checked if c['name'].startswith('strobe_cross') for b in c['cross_bins']}
            expected = {'strobe=%d order=%d error=%d wait=%d stall=%d'%(s,o,e,w,b)
                        for s in range(16) for o in range(3) for e in range(2) for w in range(3) for b in range(2)}
            require(expected <= bins and result['functional_cross'] ==
                    dict(required=len(expected), observed=len(expected), missing=[]), 'Missing cross bins')
    else:
        require(result['reward'] == 0 and (checked[-1]['failures'] or checked[-1]['timing_failures']
                or checked[-1]['vip_protocol_errors']), 'No attributable negative witness')
    return dict(source_sha256=digest, suite_sha256=result['suite_sha256'], result_sha256=sha(root/'result.json'),
                category=result['category'], reward=result['reward'], cases=len(checked),
                checked=sum(c.get('scoreboard',{}).get('checked',0) for c in checked),
                aborted=sum(c.get('scoreboard',{}).get('aborted',0) for c in checked),
                cross=result.get('functional_cross',{}).get('observed'),
                logs_sha256=sha256(json.dumps(logs).encode()).hexdigest())


def proof(folder, out):
    design = read(HOME/'legacy-plan.json')
    require(design['commit'] == REV and design['freeze_sha256'] == sha(FREEZE), 'Different campaign')
    checks = {}
    for key in design['cases']:
        row = verify(folder, out/key, sha(folder/'fixtures'/(key+'.sv')))
        require(row['reward'] == int(key=='reference'), 'Wrong control verdict')
        checks[key] = dict(row, seconds=read(out/(key+'-meter.json'))['seconds'])
    return dict(checks=checks, plan_sha256=sha(HOME/'legacy-plan.json'), audit_sha256=sha(__file__))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--results', type=Path)
    opts = parser.parse_args()
    if opts.results:
        print(json.dumps(proof(opts.folder, opts.results), indent=2))
    else:
        snapshot(opts.folder, True)
